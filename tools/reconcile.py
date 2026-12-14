"""Reconcile committed OS art with Brand without staging files."""
import argparse
from contextlib import contextmanager
import ctypes
from datetime import datetime, date, timezone
from difflib import unified_diff
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import signal
import sys
from tempfile import mkdtemp, NamedTemporaryFile

from markdown_it import MarkdownIt

if __name__ == '__main__':
    sys.dont_write_bytecode = True

import os_probe
from reconcile_paths import PathMap, checked, unique

ROOT = Path(__file__).resolve().parents[1]
STATE = 'reconcile/state.json'
MANIFEST = 'icons/color/SOURCES.sha256'


def git(repo, *args):
    code, data = os_probe.run_git(list(args), repo, 30)
    if code:
        raise ValueError(f'git {args[0]} failed for {" ".join(args[1:])}')
    return data


def read(root, name):
    path = root
    for part in checked(name).split('/'):
        path /= part
        if path.is_symlink():
            raise ValueError(f'unsafe link: {name}')
    try:
        path.stat()
    except FileNotFoundError:
        return None
    if not path.is_file():
        raise ValueError(f'unsafe file type: {name}')
    return path.read_bytes()


RENAME_NOREPLACE = 1
RENAME_EXCHANGE = 2


def rename_atomic(first, second, flags):
    """Use Linux/WSL rename flags to guard the destination or retain its old inode."""
    rename = ctypes.CDLL(None, use_errno=True).renameat2
    if rename(-100, os.fsencode(first), -100, os.fsencode(second), flags):
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), second)


def publish(path, data, expected=None, mode=None, *, staging=None, durable=False):
    """Never discard an unexpected occupant, including on concurrent saves."""
    path.parent.mkdir(parents=True, exist_ok=True)
    folder = Path(mkdtemp(dir=staging or path.parent, prefix='.reconcile-'))
    tmp = folder / 'asset'
    try:
        if data is not None:
            try:
                tmp.write_bytes(data)
                if mode is None:
                    mode = 0o644 if expected is None else path.stat().st_mode & 0o777
                tmp.chmod(mode)
                if durable:
                    with tmp.open("rb") as stream:
                        os.fsync(stream.fileno())
            except OSError:
                tmp.unlink(missing_ok=True)
                raise
        if expected is None:
            try:
                os.link(tmp, path)
            finally:
                tmp.unlink()
        else:
            if data is None:
                os.rename(path, tmp)
            else:
                try:
                    rename_atomic(tmp, path, RENAME_EXCHANGE)
                except OSError:
                    tmp.unlink()
                    raise
            if tmp.is_symlink() or not tmp.is_file() or tmp.read_bytes() != expected:
                if data is None:
                    os.link(tmp, path, follow_symlinks=False)
                elif not path.is_symlink() and path.read_bytes() == data:
                    rename_atomic(tmp, path, RENAME_EXCHANGE)
                else:
                    raise ValueError(f'conflict: {path}, displaced file saved in {folder}')
                tmp.unlink()
                raise ValueError(f'conflict: {path} changed during publication')
            tmp.unlink()
        if read(path.parent, path.name) != data:
            raise ValueError(f'write failed: {path}')
    finally:
        if not os.path.lexists(tmp):
            folder.rmdir()


def tree(repo, paths, commit):
    blobs = {}
    copies = {}
    entries = git(repo, 'ls-tree', '-rz', commit, '--', 'resources', 'docs', 'gh-pages')
    for entry in entries.split(b'\0')[:-1]:
        meta, raw = entry.split(b'\t', 1)
        name = os.fsdecode(raw)
        mode, kind, oid = meta.decode().split()
        if name == paths.document['os']:
            target = paths.document['brand']
        elif name in paths.derived:
            copies[name] = (mode, oid)
            continue
        elif name.startswith('resources/'):
            target = paths.to_brand(name)
        else:
            continue
        if target is not None:
            if mode not in ('100644', '100755') or kind != 'blob':
                raise ValueError(f'unsafe OS entry: {name}')
            blobs[target] = oid
    for name, (mode, oid) in copies.items():
        if mode not in ('100644', '100755') or oid != blobs.get(paths.to_brand(paths.derived[name])):
            raise ValueError(f'conflict: {name} differs from its canonical logo')
    return blobs


def renames(repo, paths, base, tip):
    fields = iter(os.fsdecode(git(repo, 'diff', '-M', '--name-status', '-z', '--diff-filter=R',
                      base, tip, '--', 'resources')).split('\0')[:-1])
    for _, old, new in zip(fields, fields, fields):
        src, dest = paths.to_brand(old), paths.to_brand(new)
        if src and dest:
            yield src, dest


def sections(data):
    text = data.decode()
    lines = text.split('\n')
    tokens = MarkdownIt().parse(text)
    headings = [(token.map[0], tokens[i+1].content if token.tag == 'h2' else None)
                for i, token in enumerate(tokens) if token.type == 'heading_open'
                and token.level == 0 and token.tag in ('h1', 'h2')]
    spans = {}
    for i, (start, name) in enumerate(headings):
        if name is None:
            continue
        if name in spans:
            raise ValueError(f'ambiguous heading: {name}')
        end = headings[i+1][0] if i+1 < len(headings) else len(lines)
        spans[name] = (start, end, lines[start:end])
    return lines, spans


def family(name):
    return re.sub(r'\.(16|24)$', '', Path(name).stem)


def fingerprint(root, changed, old_manifest, incoming_manifest):
    families = {family(name) for name in changed if name != MANIFEST}
    manifest = read(root, MANIFEST) or b''
    if MANIFEST in changed:
        # Verify each entry that is absent or different in any of the three versions.
        versions = [set((data or b'').splitlines()) for data in (old_manifest, incoming_manifest, manifest)]
        for line in set.union(*versions) - set.intersection(*versions):
            families.add(family(line.decode().split('  ', 1)[-1]))
    entries = {}
    for line in manifest.decode().splitlines():
        digest, key = line.split('  ', 1)
        checked(key)
        name = ('icons/' if key.startswith(('src/', 'apps/')) else 'icons/color/') + key
        if name in entries:
            raise ValueError(f'duplicate fingerprint: {name}')
        entries[name] = digest
    files = {str(p.relative_to(root)) for folder, pattern in
             [('src', '*.svg'), ('apps', '*.svg'), ('color', '*.png')]
             for p in (root / 'icons' / folder).rglob(pattern)}
    stale = []
    for name in sorted(files | entries.keys()):
        if family(name) not in families:
            continue
        data = read(root, name)
        if data is None or entries.get(name) != sha256(data).hexdigest():
            stale.append(name)
    if stale:
        raise ValueError(f'regenerate icon families and {MANIFEST}: ' + ', '.join(stale))


@contextmanager
def publication_signals():
    """Signal handlers only request cancellation. Never interrupt commit or rollback."""
    handlers = {}
    requested = None

    def cancel(number, frame):
        nonlocal requested
        requested = number

    def checkpoint():
        if requested is not None:
            raise InterruptedError(f'{STATE} publication cancelled by {signal.Signals(requested).name}')

    try:
        for sig in (signal.SIGINT, signal.SIGHUP, signal.SIGTERM, signal.SIGQUIT):
            previous = signal.getsignal(sig)
            if previous is signal.SIG_IGN or previous is None:
                continue
            handlers[sig] = previous
            signal.signal(sig, cancel)
        yield checkpoint
    finally:
        for sig, handler in handlers.items():
            signal.signal(sig, handler)


def publish_state(path, data, previous):
    with publication_signals() as checkpoint:
        install_state(path, data, previous, checkpoint)


def install_state(path, data, previous, checkpoint):
    """Keep the displaced state until read-back. Its unlink is the last operation."""
    stream = NamedTemporaryFile(dir=path.parent, prefix='.state-', delete=False)
    tmp = Path(stream.name)
    identity = os.fstat(stream.fileno())
    try:
        with stream:
            stream.write(data)
        tmp.chmod(0o644 if previous is None else path.stat().st_mode & 0o777)
        # Even abrupt process death can expose only a complete, verified record.
        if tmp.read_bytes() != data:
            raise ValueError(f'write failed before publication: {STATE}')
        checkpoint()
        rename_atomic(tmp, path, RENAME_NOREPLACE if previous is None else RENAME_EXCHANGE)
        if previous is not None and (tmp.is_symlink() or tmp.read_bytes() != previous):
            raise ValueError(f'conflict: {STATE} changed during publication')
        if read(path.parent, path.name) != data:
            raise ValueError(f'write failed: {STATE}')
        # This final checkpoint commits the verified change. Finish cleanup
        # even if a cancellation arrives during the irreversible unlink.
        checkpoint()
        if previous is not None:
            tmp.unlink()
    except BaseException:
        # A cancellation can arrive inside rename, before it returns to Python.
        # Identify the installed file by inode before undoing only our own swap.
        if os.path.lexists(tmp) and os.path.samestat(identity, tmp.lstat()):
            tmp.unlink()
        elif os.path.lexists(path) and os.path.samestat(identity, path.lstat()):
            if previous is None:
                path.unlink()
            elif os.path.lexists(tmp):
                os.replace(tmp, path)
        raise


def require_commit(repo, sha, label):
    if not isinstance(sha, str) or not re.fullmatch('[0-9a-f]{40}', sha) or os_probe.run_git(
            ['cat-file', '-t', sha], repo, 30) != (0, b'commit\n'):
        raise ValueError(f'invalid OS {label}: {sha}')


class Reconciliation:
    def __init__(self, root, bootstrap=False, checkout=None):
        self.root = root
        read(root, 'reconcile/paths.json')
        self.paths = PathMap.load(root / 'reconcile/paths.json')
        doc = self.paths.document
        if (doc['os'], doc['brand']) != ('docs/design/icons.md', 'docs/icons.md'):
            raise ValueError('unexpected document mapping')
        if checkout is None:
            self.repo = os_probe.locate(root)
        else:
            self.repo = checkout.resolve(strict=True)
            if not os_probe.is_checkout(self.repo) or not os_probe.names_remote(
                    os_probe.origin_url(self.repo), os_probe.OS_REMOTE):
                raise ValueError(f'--os must name a checkout of {os_probe.OS_REMOTE}')
        self.indexed = bootstrap or os_probe.is_checkout(root)
        self.state = read(root, STATE)
        self.guard_state()
        if self.state is None:
            if not bootstrap or git(root, 'ls-tree', 'HEAD', '--', STATE):
                raise ValueError(f'missing {STATE}')
            self.base = self.paths.seed
        else:
            try:
                record = json.loads(self.state, object_pairs_hook=unique)
                if not isinstance(record, dict) or set(record) != {'base', 'reconciled'}:
                    raise ValueError('expected base and reconciled')
                if date.fromisoformat(record['reconciled']).isoformat() != record['reconciled']:
                    raise ValueError('expected YYYY-MM-DD')
                self.base = record['base']
            except (ValueError, TypeError) as exc:
                raise ValueError(f'invalid {STATE}: {exc}') from exc
        require_commit(self.repo, self.base, f'base in {STATE}')
        if self.state is not None:
            require_commit(self.repo, self.paths.seed, 'seed')
            git(self.repo, 'merge-base', '--is-ancestor', self.paths.seed, self.base)

    def guard_state(self):
        if self.indexed and git(self.root, 'diff', '--cached', '--name-only', 'HEAD', '--', STATE):
            raise ValueError(f'conflict: {STATE} (staged)')
        if read(self.root, STATE) != self.state:
            raise ValueError(f'conflict: {STATE} changed during reconciliation')

    def art_path(self, name):
        if name == self.paths.document['os'] or name in self.paths.derived:
            return True
        if not name.startswith('resources/'):
            return False
        try:
            return self.paths.to_brand(name) is not None
        except ValueError:
            return True  # New unmapped art or a collision also prevents removal.

    def check(self, revision):
        require_commit(self.repo, revision, 'pre-removal commit')
        git(self.repo, 'merge-base', '--is-ancestor', self.base, revision)
        diff = git(self.repo, 'diff', '--raw', '--no-abbrev', '-M', '-z', self.base, revision, '--')
        fields = iter(diff.split(b'\0')[:-1])
        changes = []
        for entry in fields:
            oldmode, newmode, old, new, status = entry[1:].split()
            names = [os.fsdecode(next(fields))]
            if status.startswith(b'R'):
                names.append(os.fsdecode(next(fields)))
            elif old == new and {oldmode, newmode} == {b'100644', b'100755'}:
                continue
            if any(self.art_path(name) for name in names):
                for name in names:
                    plain = name.isprintable() and not name.startswith(("'", '"'))
                    changes.append(name if plain else ascii(name))
        self.guard_state()
        if changes:
            raise ValueError('\n'.join(changes))
        print(f'unchanged OS art from {self.base} through {revision}')


class Batch(Reconciliation):
    def __init__(self, root, accept):
        super().__init__(root, bootstrap=True)
        self.tip = git(self.repo, 'rev-parse', '--verify', 'refs/remotes/origin/main^{commit}').decode().strip()
        git(self.repo, 'merge-base', '--is-ancestor', self.base, self.tip)
        self.before = tree(self.repo, self.paths, self.base)
        self.after = self.before if self.tip == self.base else tree(self.repo, self.paths, self.tip)
        self.staged = self.staged_paths()
        self.accept = set(accept)
        self.errors = []
        self.observed = {}
        self.writes = {}
        self.moves = []
        self.changed = {name for name in self.before.keys() | self.after.keys()
                        if self.before.get(name) != self.after.get(name)}

    def staged_paths(self):
        return set(git(self.root, 'diff', '--cached', '--no-renames', '--name-only',
                       '-z', 'HEAD').decode().split('\0'))

    def check_index(self):
        staged = self.changed & self.staged_paths()
        if staged:
            raise ValueError(f'conflict: {sorted(staged)} (staged)')

    def blob(self, blobs, name):
        return git(self.repo, 'show', blobs[name]) if name in blobs else None

    def local(self, name):
        if name in self.staged:
            self.errors.append(f'conflict: {name} (staged)')
        try:
            self.observed[name] = read(self.root, name)
            return self.observed[name]
        except (ValueError, OSError) as exc:
            self.errors.append(f'conflict: {name} ({exc})')
            return None

    def key(self, *parts):
        return sha256(json.dumps([self.base, self.tip, *parts]).encode()).hexdigest()

    def conflict(self, name, data, reason):
        token = self.key(name, reason, sha256(data).hexdigest() if data is not None else None)
        if token in self.accept:
            self.accept.remove(token)
        else:
            self.errors.append(f'conflict: {name} ({reason}). To keep Brand use --accept {token}')

    def document(self, name):
        base, tip, local = self.blob(self.before, name), self.blob(self.after, name), self.local(name)
        if None in (base, tip, local):
            raise ValueError('missing document')
        _, old = sections(base)
        _, new = sections(tip)
        lines, here = sections(local)
        rule = self.paths.document
        manual = set(rule['manual_headings'])
        try:
            engine_changed = self.paths.engine(base.decode()) != self.paths.engine(tip.decode())
        except ValueError:
            engine_changed = True
        if engine_changed:
            manual.add(rule['manual']['heading'])
        replacements = []
        for heading in sorted(set(rule['headings']) | manual):
            original = old.get(heading, (0, 0, None))[2]
            proposed = new.get(heading, (0, 0, None))[2]
            if original == proposed:
                continue
            start, end, current = here.get(heading, (0, 0, None))
            if current == proposed:
                continue
            if heading in manual or current != original or None in (original, proposed):
                chosen = None if current is None else '\n'.join(current).encode()
                delta = unified_diff(original or [], proposed or [], fromfile='OS base', tofile='OS tip',
                                     lineterm='', n=1)
                print('\n'.join(delta), file=sys.stderr)
                self.conflict(name, chosen, f'OS section changed: {heading}')
            else:
                replacements.append((start, end, proposed))
                print(f'apply: {name} ({heading})')
        if replacements:
            for start, end, proposed in sorted(replacements, reverse=True):
                lines[start:end] = proposed
            self.writes[name] = (local, '\n'.join(lines).encode())

    def rename(self, src, dest):
        local, target = self.local(src), self.local(dest)
        original, incoming = self.blob(self.before, src), self.blob(self.after, dest)
        directory = Path(git(self.root, 'rev-parse', '--absolute-git-dir').decode().strip())
        receipt = 'reconcile-' + self.key(src, dest)
        if target is not None:
            if read(directory, receipt) == sha256(target).digest():
                if local is None:
                    return
                if local == target or (local == original and target == incoming):
                    self.writes[src] = (local, None)
                    return
            if local is None and original != incoming and src not in self.paths.protected:
                self.conflict(dest, target, f'manual merge from {src}')
            else:
                self.errors.append(f'conflict: {dest} (occupied rename from {src})')
        elif src in self.paths.protected or dest in self.paths.protected:
            self.errors.append(f'conflict: {src} (protected rename to {dest})')
        elif local is None or (original != incoming and local not in (original, incoming)):
            self.errors.append(f'conflict: {src} (merge at {dest} and remove {src})')
        else:
            result = local if original == incoming else incoming
            self.moves.append((src, dest, local, result, directory / receipt))

    def plan(self):
        pending = self.changed.copy()
        for src, dest in renames(self.repo, self.paths, self.base, self.tip):
            pending.remove(src)
            pending.remove(dest)
            self.rename(src, dest)
        for name in sorted(pending):
            if name == self.paths.document['brand']:
                try:
                    self.document(name)
                except (OSError, ValueError) as exc:
                    self.errors.append(f'conflict: {name} ({exc})')
                continue
            local, incoming = self.local(name), self.blob(self.after, name)
            if local == incoming:
                continue
            if self.paths.protected_change(name, local, incoming) or local != self.blob(self.before, name):
                self.conflict(name, local, 'OS deleted' if incoming is None else 'OS changed')
            else:
                self.writes[name] = (local, incoming)
        if self.accept:
            self.errors.append('unknown or stale --accept token')
        if self.errors:
            raise ValueError('\n'.join(self.errors))

    def verify(self, expected):
        self.guard_state()
        self.check_index()
        for name, content in expected.items():
            if read(self.root, name) != content:
                raise ValueError(f'conflict: {name} changed during reconciliation')

    def apply(self):
        self.verify(self.observed)
        expected = self.observed.copy()
        for src, dest, local, result, receipt in self.moves:
            if read(self.root, src) != local or read(self.root, dest) is not None:
                raise ValueError(f'conflict: {src} -> {dest}')
            expected[src], expected[dest] = None, result
            digest = sha256(result).digest()
            previous = read(receipt.parent, receipt.name)
            if previous != digest:
                publish(receipt, digest, previous, mode=0o600)
            if local == result:
                (self.root / dest).parent.mkdir(parents=True, exist_ok=True)
                rename_atomic(self.root / src, self.root / dest, RENAME_NOREPLACE)
                if read(self.root, dest) != result:
                    rename_atomic(self.root / dest, self.root / src, RENAME_NOREPLACE)
                    raise ValueError(f'conflict: {src} changed during move')
                continue
            publish(self.root / dest, result, mode=(self.root / src).stat().st_mode & 0o777)
            self.writes[src] = (local, None)
        for name, (local, incoming) in self.writes.items():
            if read(self.root, name) != local:
                raise ValueError(f'conflict: {name}')
            publish(self.root / name, incoming, local)
            expected[name] = incoming
        if any(name.startswith('icons/') for name in self.changed):
            fingerprint(self.root, {n for n in self.changed if n.startswith('icons/')},
                        self.blob(self.before, MANIFEST), self.blob(self.after, MANIFEST))
        self.verify(expected)
        if self.state is None or self.base != self.tip:
            record = {'base': self.tip, 'reconciled': datetime.now(timezone.utc).date().isoformat()}
            publish_state(self.root / STATE, (json.dumps(record, indent=2) + '\n').encode(), self.state)


def main(argv=None, root=ROOT):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('run').add_argument('--accept', action='append', default=[])
    check = commands.add_parser('check')
    check.add_argument('commit')
    check.add_argument('--os', type=Path, help='OS checkout when checking an extracted Brand pin')
    args = parser.parse_args(argv)
    try:
        if args.command == 'check':
            Reconciliation(root, checkout=args.os).check(args.commit)
            return 0
        batch = Batch(root, args.accept)
        batch.plan()
        batch.apply()
        print(f'reconciled OS {batch.tip}')
        return 0
    except (OSError, ValueError, KeyError, TypeError, os_probe.NotMet, os_probe.Unreadable) as exc:
        print(exc, file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
