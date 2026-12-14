"""Validate a pinned pack and retire proven consumer duplicates in a single commit."""

import fcntl
import os
import sys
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
    return brand_run.git(root, 'cat-file', 'blob', f'{ref}:{name}', optional=True)


def head(root):
    return brand_run.git(root, 'rev-parse', '--verify', 'HEAD').decode().strip()


def replace(root, name, previous, new):
    path = draft.destination(root, Path(reconcile.checked(name)))
    with render.anchored(path, root) as target:
        reconcile.publish(target, new, previous)
        render.verify_parent(path, target, root)


def state(raw):
    return None if raw is None else render.digest(raw)


def finish(root, journal):
    if not journal.exists():
        return
    raw = reconcile.read(journal.parent, journal.name)
    pending = parse(raw, 'sync journal')
    base = brand_run.commit(pending['parent'])
    planned = pending['paths']
    current = head(root)
    if current == base:
        for name, digest in planned.items():
            before = blob(root, base, name)
            live = reconcile.read(root, name)
            if before is None:
                raise ValueError(f'missing original {name}')
            if state(live) == digest:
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
    reconcile.publish(journal, None, raw)


def apply(root, journal, base, changes):
    if not changes:
        return
    paths = list(changes)
    if (
        head(root) != base
        or brand_run.git(root, '--literal-pathspecs', 'diff', '--cached', '--name-only', base, '--', *paths)
        or brand_run.git(root, '--literal-pathspecs', 'diff', '--name-only', '--', *paths)
    ):
        raise ValueError('dirty or staged sync paths')
    for name, (old, _) in changes.items():
        if old != blob(root, base, name) or old != reconcile.read(root, name):
            raise ValueError(f'uncommitted sync path: {name}')
    pending = {'parent': base, 'paths': {name: state(new) for name, (_, new) in changes.items()}}
    reconcile.publish(journal, encode(pending))
    try:
        for name, (old, new) in changes.items():
            replace(root, name, old, new)
        if head(root) != base or any(reconcile.read(root, p) != v for p, (_, v) in changes.items()):
            raise ValueError('consumer changed during sync')
        brand_run.git(
            root, '--literal-pathspecs', 'commit', '--only', '-m', 'Sync Brand ' + ROOT.name, '--', *paths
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
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        process(root, args, revision, system)
    finally:
        os.close(fd)
