"""Validate a pinned pack and retire proven consumer duplicates in a single commit."""

import errno
import fcntl
import os
import shutil
import signal
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

import brand_run
import check
import draft
import render
from icon_engine import encode, parse

import contract
import reconcile

ROOT = Path(__file__).resolve().parents[1]
PIN = 'brand.json'


def blob(root, ref, name):
    return brand_run.git(root, 'cat-file', '--filters', f'{ref}:{name}', optional=True)


def head(root):
    return brand_run.git(root, 'rev-parse', '--verify', 'HEAD').decode().strip()


def persist(directory):
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def place(target, data, mode, preparation):
    # The journal identifies the preparation name even before the first write.
    with preparation.open('xb') as file:
        os.fchmod(file.fileno(), 0o600)
        file.write(data)
        file.flush()
        os.fchmod(file.fileno(), mode)
        os.fsync(file.fileno())
    reconcile.rename_atomic(preparation, target, reconcile.RENAME_NOREPLACE)
    persist(target.parent)


def recover_preparation(journal, preparation):
    # A short write is neither the original nor a completed exchange. Keep
    # its bytes outside the worktree before making the name reusable.
    part = reconcile.read(preparation.parent, preparation.name)
    if part is None:
        return
    preserved = journal.parent / (
        'brand-partial-' + render.digest(preparation.name.encode()) + '-' + render.digest(part)
    )
    if not preserved.exists():
        reconcile.publish(preserved, part, mode=0o600, durable=True)
        persist(preserved.parent)
    if reconcile.read(preserved.parent, preserved.name) != part:
        raise ValueError(f'conflicting partial recovery copy {preserved}')
    print(f'interrupted preparation preserved at {preserved}', file=sys.stderr)
    release_slot(preparation, part, preparation.name)


def replace(root, name, previous, new, pending):
    # Publication and rollback share the same journal-owned exchange slot.
    with exchange(root, name, pending) as (target, slot):
        place(slot, new, target.stat().st_mode & 0o777, slot.with_suffix('.prepare'))
        reconcile.rename_atomic(slot, target, reconcile.RENAME_EXCHANGE)
        persist(target.parent)
        displaced_data = reconcile.read(slot.parent, slot.name)
        if displaced_data != previous:
            if reconcile.read(target.parent, target.name) == new:
                reconcile.rename_atomic(slot, target, reconcile.RENAME_EXCHANGE)
                release_slot(slot, new, name)
            raise ValueError(f'concurrent edit: {name}')
        try:
            release_slot(slot, previous, name)
        except WriterBusy:
            # Restore the writer's exact inode before rolling back the other files.
            if reconcile.read(target.parent, target.name) == new:
                reconcile.rename_atomic(slot, target, reconcile.RENAME_EXCHANGE)
                release_slot(slot, new, name)
            raise


@contextmanager
def exchange(root, name, pending):
    path = draft.destination(root, Path(reconcile.checked(name)))
    nonce = pending.get('nonce', pending['parent'])
    slot_name = '.brand-exchange-' + nonce + '-' + render.digest(name.encode())
    with render.anchored(path, root, create=False) as target:
        expected = pending.get('parents', {}).get(name)
        if expected and identity(target.parent) != expected:
            raise ValueError(f'changed directory: locate {slot_name} for {name}')
        yield target, target.with_name(slot_name)
        render.verify_parent(path, target, root)


def settle_exchange(root, journal, name, pending, before, digest):
    with exchange(root, name, pending) as (target, slot):
        recover_preparation(journal, slot.with_suffix('.prepare'))
        saved = reconcile.read(slot.parent, slot.name)
        live = reconcile.read(target.parent, target.name)
        if saved is not None:
            if saved != before and state(saved) != digest:
                if state(live) != digest and live != before:
                    raise ValueError(f'conflict: preserve {name} and {slot.name}')
                reconcile.rename_atomic(slot, target, reconcile.RENAME_EXCHANGE)
                release_slot(slot, live, name)
                return
            release_slot(slot, saved, name)
    if state(live) == digest:
        replace(root, name, live, before, pending)
    elif live != before:
        print(f'kept concurrent edit: {name}', file=sys.stderr)


def state(raw):
    return None if raw is None else render.digest(raw)


def identity(directory):
    info = directory.stat()
    return [info.st_dev, info.st_ino]


def slot_name(pending, name):
    return 'brand-retired-' + pending['nonce'] + '-' + render.digest(name.encode())


@contextmanager
def displaced(root, journal, pending, name):
    # Bind all slot decisions and both names to one open directory.
    leaf = ('.' if pending.get('adjacent') else '') + slot_name(pending, name)
    try:
        path = draft.destination(root, Path(reconcile.checked(name)))
        with render.anchored(path, root, create=False) as target:
            expected = pending.get('parents', {}).get(name)
            if expected and identity(target.parent) != expected:
                raise ValueError('changed directory')
            render.verify_parent(path, target, root)
            slot = target.with_name(leaf) if pending.get('adjacent') else journal.parent / leaf
            yield target, slot
            render.verify_parent(path, target, root)
    except (ValueError, OSError) as exc:
        private = journal.parent / slot_name(pending, name)
        if pending.get('private') and private.exists():
            leaf = str(private)
        raise ValueError(f'{name}: inspect recovery slot {leaf} and original directory: {exc}') from exc


class WriterBusy(ValueError):
    pass


@contextmanager
def exclusive_read(path):
    # An advisory flock cannot detect ordinary, buffered writers. A read
    # lease requires the kernel to establish that nobody has write access.
    with path.open('rb') as file:
        previous = signal.signal(signal.SIGIO, signal.SIG_IGN)
        try:
            try:
                fcntl.fcntl(file, fcntl.F_SETLEASE, fcntl.F_RDLCK)
            except OSError as exc:
                if exc.errno in (errno.EOPNOTSUPP, errno.ENOSYS, errno.EINVAL, errno.EPERM):
                    yield None
                    return
                raise WriterBusy(f'cannot exclude an open writer for {path.name}: {exc.strerror}') from exc
            try:
                yield file
            finally:
                fcntl.fcntl(file, fcntl.F_SETLEASE, fcntl.F_UNLCK)
        finally:
            signal.signal(signal.SIGIO, previous)


@contextmanager
def preservation_directory(path):
    # Keep the actual inode so a delayed save always has a reachable name.
    parent = path.parent.resolve(strict=True)
    gitdir = Path(os.fsdecode(brand_run.git(parent, 'rev-parse', '--absolute-git-dir').rstrip(b'\n')))
    root = gitdir
    directory = gitdir / 'brand-preserved'
    if gitdir.stat().st_dev != parent.stat().st_dev:
        root = Path(os.fsdecode(brand_run.git(parent, 'rev-parse', '--show-toplevel').rstrip(b'\n')))
        directory = root / 'build/brand-preserved'
    if directory.resolve() != directory:
        raise ValueError(f'cannot preserve an open writer in linked directory {directory}')
    with render.anchored(directory, root) as entry:
        entry.mkdir(mode=0o700, exist_ok=True)
    selected = directory / 'retained'
    with render.anchored(selected, root, create=False) as pinned:
        if pinned.parent.stat().st_dev != parent.stat().st_dev:
            raise ValueError(f'cannot preserve an open writer across mounts: {directory}')
        yield directory, pinned.parent


def release_slot(slot, expected, name):
    # The slot is already displaced. Keep the inode leased until unlink.
    with exclusive_read(slot) as file:
        if file is None:
            with preservation_directory(slot) as (directory, opened):
                leaf = slot.name.lstrip('.') + '-' + os.urandom(8).hex()
                retained = opened / leaf
                if reconcile.read(slot.parent, slot.name) != expected:
                    raise ValueError(f'changed recovery file: {slot.name}')
                print(
                    f'no read lease: preserving {name} for late writers at {directory / leaf}',
                    file=sys.stderr,
                    flush=True,
                )
                reconcile.rename_atomic(slot, retained, reconcile.RENAME_NOREPLACE)
                try:
                    if directory.resolve() != directory or not directory.samefile(opened):
                        raise ValueError('retention directory replaced')
                except (OSError, ValueError) as error:
                    # Both endpoints are still held. Undo only this transfer.
                    reconcile.rename_atomic(retained, slot, reconcile.RENAME_NOREPLACE)
                    raise ValueError(f'retention directory changed: {directory}') from error
            return
        if (
            file.read() != expected
            or not os.path.samestat(os.fstat(file.fileno()), slot.lstat())
            or fcntl.fcntl(file, fcntl.F_GETLEASE) != fcntl.F_RDLCK
        ):
            raise ValueError(f'changed recovery file: {slot.name}')
        slot.unlink()


def restore_copy(private, target, data):
    # A restored file must never alias the private copy, even during cleanup.
    place(target, data, private.stat().st_mode & 0o777, target.with_name('.' + private.name + '.prepare'))


def secure_original(journal, pending, name, slot, old):
    # Persist the verified bytes outside the worktree before any hook can stage them.
    private = journal.parent / slot_name(pending, name)
    reconcile.publish(private, old, mode=slot.stat().st_mode & 0o777, durable=True)
    persist(private.parent)
    release_slot(slot, old, name)


def recover_slot(root, journal, pending, name, before, published):
    private = journal.parent / slot_name(pending, name)
    if published and pending.get('private'):
        if private.exists():
            reconcile.publish(private, None, before)
        return
    with displaced(root, journal, pending, name) as (target, slot):
        if pending.get('private'):
            recover_preparation(journal, target.with_name('.' + private.name + '.prepare'))
        original = reconcile.read(slot.parent, slot.name)
        live = None if published else reconcile.read(target.parent, target.name)
        if pending.get('private') and private.exists():
            if live is not None and private.samefile(target):
                # An older interrupted restoration hard-linked the live file.
                private.unlink()
                return
            if reconcile.read(private.parent, private.name) != before:
                raise ValueError(f'conflict: inspect {private}')
            if original is None and live is None:
                restore_copy(private, target, before)
            elif live is not None:
                print(f'kept concurrent edit: {name}', file=sys.stderr)
            reconcile.publish(private, None, before)
        if original is None:
            if pending.get('adjacent') and name not in pending.get('parents', {}):
                if not published and live is None:
                    raise ValueError(
                        f'legacy recovery: return the original directory or recover {name} from {pending["parent"]}'
                    )
                evidence = journal.with_name(
                    'brand-unconfirmed-' + render.digest(journal.read_bytes()) + '.json'
                )
                try:
                    os.link(journal, evidence)
                except FileExistsError:
                    if not evidence.samefile(journal):
                        raise ValueError(f'preserve conflicting recovery record: {evidence}') from None
                print(
                    f'legacy recovery: inspect backups for {slot.name} from {name}. Evidence retained at {evidence}',
                    file=sys.stderr,
                )
            return
        if not published and live is None:
            reconcile.rename_atomic(slot, target, reconcile.RENAME_NOREPLACE)
        elif original == before:
            release_slot(slot, before, name)
            if not published:
                print(f'kept concurrent edit: {name}', file=sys.stderr)
        else:
            raise ValueError(f'conflict: keep both {slot.name} and {name}')


def finish(root, journal):
    if not journal.exists():
        return
    raw = reconcile.read(journal.parent, journal.name)
    pending = parse(raw, 'sync journal')
    base = pending['parent']
    planned = pending['paths']
    current = head(root)
    # The journal parent belongs to the consumer's object database.
    if (
        not isinstance(base, str)
        or len(base) != len(current)
        or len(base) not in (40, 64)
        or any(c not in '0123456789abcdef' for c in base)
    ):
        raise ValueError('expected full consumer commit')
    ready = journal.with_suffix('.ready')
    if ready.exists() and not pending.get('exchange'):
        for name in planned:
            parent = draft.destination(root, Path(reconcile.checked(name))).parent
            for folder in parent.glob('.reconcile-*'):
                if folder.is_dir() and not folder.is_symlink() and (folder / 'asset').is_file():
                    raise ValueError(
                        f'preserve older interrupted file {folder / "asset"} outside the checkout before retrying'
                    )
    if not ready.exists():
        pass  # The index was never locked and checked, or recovery already finished.
    elif not ready.samefile(journal):
        raise ValueError('unexpected sync recovery marker')
    elif current == base:
        for name, digest in planned.items():
            before = blob(root, base, name)
            if before is None:
                raise ValueError(f'missing original {name}')
            if digest is None and 'nonce' in pending:
                recover_slot(root, journal, pending, name, before, False)
                continue
            if digest is None:
                if reconcile.read(root, name) is None:
                    print(f'legacy sync: inspect missing {name} against {base}', file=sys.stderr)
            else:
                settle_exchange(root, journal, name, pending, before, digest)
    else:
        changed = (
            brand_run.git(root, 'diff-tree', '-r', '--no-renames', '--name-only', '-z', base, current)
            .decode()
            .split('\0')[:-1]
        )
        if (
            brand_run.git(root, 'show', '-s', '--format=%P', current).decode().strip() != base
            or set(changed) != set(planned)
            or any(state(blob(root, current, p)) != d for p, d in planned.items())
        ):
            raise ValueError(f'unexpected sync commit, inspect {journal} and {current}')
        # Merge the committed paths into the original index. The same merge
        # also recovers a commit interrupted before index publication.
        if brand_run.git(
            root, '--literal-pathspecs', 'diff', '--cached', '--name-only', current, '--', *planned
        ):
            index = journal.parent / 'index'
            if not journal.samefile(journal.parent / 'index.lock'):
                raise ValueError('lost sync index lock')
            with tempfile.TemporaryDirectory(dir=journal.parent) as temp:
                copy = Path(temp) / 'index'
                shutil.copy2(index, copy)
                brand_run.git(root, 'read-tree', '-i', '-m', base, current, index=copy)
                with copy.open('rb') as merged:
                    os.fsync(merged.fileno())
                os.replace(copy, index)
                persist(index.parent)
        for name, digest in planned.items():
            if digest is None and 'nonce' in pending:
                recover_slot(root, journal, pending, name, blob(root, base, name), True)
    for parent in {Path(reconcile.checked(name)).parent for name in planned}:
        directory = root / parent
        if directory.resolve() == directory and directory.is_dir():
            persist(directory)
    ready.unlink(missing_ok=True)
    persist(journal.parent)
    lock = journal.parent / 'index.lock'
    if lock.exists() and lock.samefile(journal):
        lock.unlink()
    persist(journal.parent)
    reconcile.publish(journal, None, raw)
    persist(journal.parent)


def checkout(root, name, data):
    if data is None:
        return None
    oid = brand_run.git(root, 'hash-object', '-w', '--path=' + name, '--stdin', data=data).decode().strip()
    return brand_run.git(root, 'cat-file', '--filters', '--path=' + name, oid)


def apply(root, journal, base, changes):
    if not changes:
        return
    paths = list(changes)
    # Establish a same-device home for unleased originals before mutation.
    for name in paths:
        path = draft.destination(root, Path(reconcile.checked(name)))
        if path.is_file():
            with exclusive_read(path) as file:
                if file is None:
                    with preservation_directory(path):
                        pass
    changes = {name: (old, checkout(root, name, new)) for name, (old, new) in changes.items()}
    pending = {
        'adjacent': True,
        'private': True,
        'direct': True,
        'exchange': True,
        'parents': {name: identity((root / name).parent) for name in paths},
        'nonce': os.urandom(16).hex(),
        'parent': base,
        'paths': {name: state(new) for name, (_, new) in changes.items()},
    }
    raw = encode(pending)
    reconcile.publish(journal, raw, durable=True)
    persist(journal.parent)
    try:
        os.link(journal, journal.parent / 'index.lock')
    except OSError:
        reconcile.publish(journal, None, raw)
        raise
    try:
        if (
            head(root) != base
            or brand_run.git(root, '--literal-pathspecs', 'diff', '--cached', '--name-only', base, '--', *paths)
            or brand_run.git(root, '--literal-pathspecs', 'diff', '--name-only', '--', *paths)
        ):
            raise ValueError('dirty or staged sync paths')
        for name, (old, _) in changes.items():
            if old != blob(root, base, name) or old != reconcile.read(root, name):
                raise ValueError(f'uncommitted sync path: {name}')
        with tempfile.TemporaryDirectory(dir=journal.parent) as temp:
            copy = Path(temp) / 'index'
            shutil.copy2(journal.parent / 'index', copy)
            os.link(journal, journal.with_suffix('.ready'))
            persist(journal.parent)
            for name, (old, new) in changes.items():
                if new is None:
                    with displaced(root, journal, pending, name) as (target, slot):
                        try:
                            reconcile.rename_atomic(target, slot, reconcile.RENAME_NOREPLACE)
                        except OSError as error:
                            raise ValueError(f'cannot retire {name}: {error.strerror}') from error
                        if reconcile.read(slot.parent, slot.name) != old:
                            raise ValueError(f'concurrent edit: {name}')
                        secure_original(journal, pending, name, slot, old)
                        persist(target.parent)
                else:
                    replace(root, name, old, new, pending)
                    persist((root / name).parent)
            if head(root) != base or any(reconcile.read(root, p) != v for p, (_, v) in changes.items()):
                raise ValueError('consumer changed during sync')
            brand_run.git(
                root,
                '--literal-pathspecs',
                '-c',
                'core.fsync=all',
                'commit',
                '--only',
                '-m',
                'Sync Brand ' + ROOT.name,
                '--',
                *paths,
                index=copy,
            )
    finally:
        finish(root, journal)
    if head(root) == base:
        raise ValueError('sync commit did not land')


def retire(root, entries, finished, base):
    remaining = []
    changes = {}
    stale = []
    for entry in entries:
        name = entry['name']
        if entry['kind'] != 'icon' or name not in finished:
            remaining.append(entry)
            continue
        if 'draft_path' not in entry:
            raise ValueError(f'{name}: confirm draft_path before retirement')
        svg = entry['draft_path']
        draft.destination(root, Path(svg))
        data = reconcile.read(root, svg)
        if state(data) != entry['draft_sha256']:
            print(f'kept edited or missing draft: {svg}')
            remaining.append(entry)
            continue
        if base is None:
            stale.append(svg)
            continue
        if blob(root, base, svg) != data:
            raise ValueError(f'commit local draft before sync: {svg}')
        changes[svg] = (data, None)
        for size in render.SIZES:
            png = (Path(svg).parent / str(size) / (name + '.png')).as_posix()
            image = reconcile.read(root, png)
            if image is None:
                continue
            if state(image) == entry.get('png_sha256', {}).get(str(size)) and blob(root, base, png) == image:
                changes[png] = (image, None)
            else:
                print(f'kept edited or unverifiable PNG: {png}')
    if stale:
        raise ValueError('stale draft: ' + ', '.join(stale))
    return remaining, changes


def process(root, args, revision, system):
    syncing = args.command == 'sync'
    journal = None
    base = None
    if syncing:
        if brand_run.git(root, 'rev-parse', '--show-prefix') != b'\n':
            raise ValueError('sync from consumer Git root')
        journal = (
            Path(brand_run.git(root, 'rev-parse', '--absolute-git-dir').decode().rstrip('\n'))
            / 'brand-sync.json'
        )
        finish(root, journal)
        base = head(root)
    source = 'todo/imports.json' if system else PIN
    old = reconcile.read(root, source)
    pin = parse(old, source)
    current, is_os = brand_run.pin(root)
    if system != is_os or (not syncing and current != revision):
        raise ValueError('consumer pin changed')
    if syncing and (
        blob(root, base, PIN) != old or brand_run.git(root, 'diff', '--cached', '--name-only', '--', PIN)
    ):
        raise ValueError('dirty brand.json')
    default = 'docs/design/brand-requests.json' if system else PIN
    selected = draft.destination(root, args.requests or Path(default)).relative_to(root).as_posix()
    if not selected.endswith('.json') or selected == 'todo/imports.json':
        raise ValueError('invalid requests path')
    raw = reconcile.read(root, selected)
    doc = pin if selected == source else parse(raw, selected)
    entries = doc.get('requests')
    draft.check_requests(entries, selected)
    if any(path.exists() for path in contract.folders(ROOT)[1:] + (contract.old_folder(ROOT),)):
        raise ValueError('unfinished contract pull in archive')
    snapshot = contract._load(ROOT)
    if not snapshot or check.verify(ROOT, snapshot[:2]):
        raise ValueError('invalid Brand pack')
    assets = parse(reconcile.read(ROOT, 'pack/manifest.json'))['assets']
    finished = {
        a['name'] for a in assets if a['kind'] == 'icon' and a['status'] in ('generated', 'hand-authored')
    }
    if reconcile.read(root, source) != old or reconcile.read(root, selected) != raw:
        raise ValueError('pin or requests changed during verification')
    keep, changes = retire(root, entries, finished, base)
    if not syncing:
        return
    if keep != entries:
        doc['requests'] = keep
        changes[selected] = (raw, encode(doc))
    if current != revision:
        pin['commit'] = revision
        changes[PIN] = (old, encode(pin))
    apply(root, journal, base, changes)
    print(f'Brand {revision}: {"synced" if changes else "already current"}')


def run(args):
    root = Path.cwd()
    current, system = brand_run.pin(root)
    brand_run.commit(current)
    if system and args.command == 'sync':
        raise ValueError('use the OS importer')
    revision = brand_run.commit(args.commit if args.command == 'sync' else current)
    if ROOT != root / 'build/brand' / revision:
        brand_run.launch(sys.argv[1:])
    if reconcile.read(ROOT, 'tools/brand-revision') != f'{revision}\n'.encode():
        raise ValueError('wrong archive revision')
    if args.command == 'check':
        return process(root, args, revision, system)
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        process(root, args, revision, system)
    finally:
        os.close(fd)
