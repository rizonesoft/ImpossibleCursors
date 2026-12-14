"""Validate a pinned pack and retire proven consumer duplicates in a single commit."""

import fcntl
import os
import shutil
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


def replace(root, name, previous, new):
    path = draft.destination(root, Path(reconcile.checked(name)))
    with render.anchored(path, root, create=False) as target:
        reconcile.publish(target, new, previous)
        render.verify_parent(path, target, root)


def state(raw):
    return None if raw is None else render.digest(raw)


def identity(directory):
    info = directory.stat()
    return [info.st_dev, info.st_ino]


def slot_name(pending, name):
    return 'brand-retired-' + pending['nonce'] + '-' + render.digest(name.encode())


def verify_directories(root, pending, journal, published):
    if not pending.get('adjacent'):
        return
    for name, digest in pending['paths'].items():
        path = root / reconcile.checked(name)
        parent = path.parent
        expected = pending.get('parents', {}).get(name)
        leaf = '.' + slot_name(pending, name) if digest is None else name
        if not parent.is_dir() or parent.resolve() != parent or (expected and identity(parent) != expected):
            raise ValueError(
                f'changed directory {parent}: locate {leaf}, return the original directory and retry sync'
            )
        if not expected and digest is None and not (parent / leaf).exists():
            # The old format cannot distinguish a move (even outside the
            # checkout) from an unpublished or already settled retirement.
            if not published and not path.is_file():
                raise ValueError(
                    f'legacy recovery: locate {leaf} and return its original directory to {parent}. '
                    f'If never moved, recover {name} from {pending["parent"]} before retrying'
                )
            evidence = journal.with_name('brand-unconfirmed-' + render.digest(journal.read_bytes()) + '.json')
            try:
                os.link(journal, evidence)
            except FileExistsError:
                if not evidence.samefile(journal):
                    raise ValueError(f'preserve conflicting recovery record: {evidence}') from None
            print(
                f'legacy recovery: inspect backups for {leaf} from {name}. Evidence retained at {evidence}',
                file=sys.stderr,
            )


@contextmanager
def displaced(root, journal, pending, name):
    # The moved inode is the evidence that this operation removed the file.
    path = draft.destination(root, Path(reconcile.checked(name)))
    leaf = slot_name(pending, name)
    with render.anchored(path, root, create=False) as target:
        expected = pending.get('parents', {}).get(name)
        if expected and identity(target.parent) != expected:
            raise ValueError(f'changed recovery directory for .{leaf}')
        slot = target.with_name('.' + leaf) if pending.get('adjacent') else journal.parent / leaf
        yield target, slot
        render.verify_parent(path, target, root)


def finish(root, journal):
    if not journal.exists():
        return
    raw = reconcile.read(journal.parent, journal.name)
    pending = parse(raw, 'sync journal')
    base = brand_run.commit(pending['parent'])
    planned = pending['paths']
    current = head(root)
    ready = journal.with_suffix('.ready')
    active = ready.exists()
    if active:
        verify_directories(root, pending, journal, current != base)
    if not active:
        pass  # The index was never locked and checked, or recovery already finished.
    elif not ready.samefile(journal):
        raise ValueError('unexpected sync recovery marker')
    elif current == base:
        for name, digest in planned.items():
            before = blob(root, base, name)
            live = reconcile.read(root, name)
            if before is None:
                raise ValueError(f'missing original {name}')
            if digest is None:
                if 'nonce' not in pending:
                    # Legacy transactions recorded intent only. Never guess who removed a file.
                    if live is None:
                        print(f'legacy sync: inspect missing {name} against {base}', file=sys.stderr)
                    continue
                with displaced(root, journal, pending, name) as (target, slot):
                    if not slot.exists() and not slot.is_symlink():
                        continue
                    if live is None:
                        reconcile.rename_atomic(slot, target, reconcile.RENAME_NOREPLACE)
                    elif reconcile.read(slot.parent, slot.name) == before:
                        reconcile.publish(slot, None, before)
                        print(f'kept concurrent edit: {name}', file=sys.stderr)
                    else:
                        raise ValueError(f'conflict: keep both {slot} and {name}')
            elif state(live) == digest:
                replace(root, name, live, before)
            elif live != before:
                print(f'kept concurrent edit: {name}', file=sys.stderr)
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
                os.replace(copy, index)
        for name, digest in planned.items():
            if digest is None and 'nonce' in pending:
                with displaced(root, journal, pending, name) as (_, slot):
                    if slot.exists() or slot.is_symlink():
                        reconcile.publish(slot, None, blob(root, base, name))
    ready.unlink(missing_ok=True)
    lock = journal.parent / 'index.lock'
    if lock.exists() and lock.samefile(journal):
        lock.unlink()
    reconcile.publish(journal, None, raw)


def checkout(root, name, data):
    if data is None:
        return None
    oid = brand_run.git(root, 'hash-object', '-w', '--path=' + name, '--stdin', data=data).decode().strip()
    return brand_run.git(root, 'cat-file', '--filters', '--path=' + name, oid)


def apply(root, journal, base, changes):
    if not changes:
        return
    paths = list(changes)
    changes = {name: (old, checkout(root, name, new)) for name, (old, new) in changes.items()}
    pending = {
        'adjacent': True,
        'parents': {name: identity((root / name).parent) for name in paths},
        'nonce': os.urandom(16).hex(),
        'parent': base,
        'paths': {name: state(new) for name, (_, new) in changes.items()},
    }
    raw = encode(pending)
    reconcile.publish(journal, raw)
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
            for name, (old, new) in changes.items():
                if new is None:
                    with displaced(root, journal, pending, name) as (target, slot):
                        try:
                            reconcile.rename_atomic(target, slot, reconcile.RENAME_NOREPLACE)
                        except OSError as error:
                            raise ValueError(f'cannot retire {name}: {error.strerror}') from error
                        if reconcile.read(slot.parent, slot.name) != old:
                            raise ValueError(f'concurrent edit: {name}')
                else:
                    replace(root, name, old, new)
            if head(root) != base or any(reconcile.read(root, p) != v for p, (_, v) in changes.items()):
                raise ValueError('consumer changed during sync')
            brand_run.git(
                root,
                '--literal-pathspecs',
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
