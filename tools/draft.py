"""File a consumer's local draft using only an extracted Brand revision."""
import fcntl
import os
from pathlib import Path
import re
import shutil
import subprocess

import contract
import palette
import reconcile
import render
import validate

ROOT = Path(__file__).resolve().parents[1]


def destination(root, relative):
    path = render.checked(root / relative, root)
    parts = path.relative_to(root).parts
    if (not parts or 'icons' in parts or path.is_relative_to(ROOT)
            or any(p.lower() == '.git' for p in parts)
            or parts[0] in ('build', 'pack', 'parts', 'contract') or ROOT.is_relative_to(path)):
        raise ValueError(f'unsafe destination: {path}')
    return path


def pin(root):
    from icon_engine import parse
    file = 'brand.json'
    raw = reconcile.read(root, file)
    if raw is not None:
        revision = parse(raw, file).get('commit')
    else:
        file = 'todo/imports.json'
        raw = reconcile.read(root, file)
        sources = parse(raw, file).get('sources')
        if not isinstance(sources, dict):
            raise ValueError(f'{file}: expected sources')
        matches = [v.get('commit') for v in sources.values() if isinstance(v, dict) and v.get('kind') == 'brand']
        if len(matches) != 1:
            raise ValueError(f'{file}: expected one Brand pin')
        revision = matches[0]
    archived = reconcile.read(ROOT, 'tools/brand-revision').decode().strip()
    if not contract.COMMIT.fullmatch(archived) or revision != archived:
        raise ValueError(f'{file}: use the Git archive matching the consumer pin')
    return file, raw


def compose_draft(args, spec, lookup, captures):
    from parts import available, Part, compose
    if args.metaphor is None:
        category = args.category or 'system'
        metaphor = 'tile:' + category
        items = [dict(name='tile', params=dict(category=category))]
    else:
        if args.category:
            raise ValueError('--category requires the floor')
        metaphor = args.metaphor
        names = metaphor.split(',')
        if len(names) > 2 or any(n not in available() for n in names):
            raise ValueError(f"invalid metaphor, available parts: {', '.join(available())}")
        items = [dict(name=n, params={'strong_edge': True} if n == 'document' else {}) for n in names]
    record = dict(status='draft', parts=items[:1], overlays=items[1:])
    raw = compose(args.name, *(Part(item['name'], **item['params']) for item in items)).encode()
    problems = list(validate.draft(args.name, raw, record, spec, lookup, captures=captures))
    if problems:
        raise ValueError('\n'.join(problems))
    return raw, metaphor


def settle(target):
    """Finish an interrupted request exchange or restore the displaced editor save."""
    prefix = '.' + target.name + '.brand-swap-'
    slots = [p for p in target.parent.iterdir() if p.name.startswith(prefix)]
    if not slots:
        return
    if len(slots) != 1 or not re.fullmatch('[0-9a-f]{64}-[0-9a-f]{64}', slots[0].name[len(prefix):]):
        raise ValueError(f'conflict: ambiguous request recovery beside {target.name}')
    slot = slots[0]
    old, new = slot.name[len(prefix):].split('-')
    pending = reconcile.read(slot.parent, slot.name)
    live = reconcile.read(target.parent, target.name)
    if render.digest(pending) == new:
        # Killed before exchange or after rollback. Leave the destination alone.
        reconcile.publish(slot, None, pending)
    elif live is not None and render.digest(live) == new:
        if render.digest(pending) == old:
            reconcile.publish(slot, None, pending)
        else:
            reconcile.rename_atomic(slot, target, reconcile.RENAME_EXCHANGE)
            reconcile.publish(slot, None, live)
            raise ValueError(f'conflict: restored concurrent edit to {target.name}')
    else:
        raise ValueError(f'conflict: keep both {slot.name} and {target.name}')


def publish(root, path, data, previous=None):
    with render.anchored(path, root) as target:
        if previous is None:
            reconcile.publish(target, data)
        else:
            # The slot name binds both byte versions even if killed inside renameat2.
            slot = target.with_name(f'.{path.name}.brand-swap-{render.digest(previous)}-{render.digest(data)}')
            reconcile.publish(slot, data, mode=target.stat().st_mode & 0o777)
            reconcile.rename_atomic(slot, target, reconcile.RENAME_EXCHANGE)
            settle(target)
        render.verify_parent(path, target, root)


def check_requests(entries, filename, *, committed=False):
    if not isinstance(entries, list):
        raise ValueError(f'{filename}: expected requests list')
    fields = ('name', 'kind', 'what', 'metaphor', 'needed_by', 'draft_sha256')
    seen = set()
    for item in entries:
        if (not isinstance(item, dict)
                or not all(isinstance(item.get(k), str) and item[k].strip() for k in fields)
                or item['kind'] not in ('icon', 'cursor', 'identity', 'wallpaper')
                or (item['kind'] == 'icon' and ('.' in item['name'] or
                    not render.NAME.fullmatch(item['name'] + '.svg')))
                or not re.fullmatch('[0-9a-f]{64}', item['draft_sha256'])
                or (item['kind'], item['name']) in seen):
            raise ValueError(f'{filename}: invalid or duplicate requests')
        if 'png_sha256' in item:
            hashes = item['png_sha256']
            if (not isinstance(hashes, dict) or set(hashes) != set(map(str, render.SIZES))
                    or not all(isinstance(h, str) and re.fullmatch('[0-9a-f]{64}', h) for h in hashes.values())):
                raise ValueError(f'{filename}: invalid requests PNG digests')
        if 'draft_path' in item:
            path = item['draft_path']
            try:
                reconcile.checked(path)
                if committed:
                    if any(p.lower() == '.git' for p in Path(path).parts) or ':' in path:
                        raise ValueError('unsafe committed path')
                else:
                    destination(Path.cwd(), Path(path))
                if item['kind'] == 'icon' and Path(path).name != item['name'] + '.svg':
                    raise ValueError('wrong SVG name')
            except (TypeError, ValueError) as error:
                raise ValueError(f'{filename}: invalid draft_path: {error}') from error
        seen.add((item['kind'], item['name']))


def file_request(root, args):
    from icon_engine import parse, encode
    name = args.name
    if '.' in name or not render.NAME.fullmatch(name + '.svg'):
        raise ValueError(f'invalid icon name: {name}')
    what = name.replace('_', ' ') if args.what is None else args.what.strip()
    if not args.needed_by.strip() or not what:
        raise ValueError('expected nonempty --what and --needed-by')
    folder = destination(root, args.into)
    program = destination(root, Path('brand.json'))
    with render.anchored(program, root) as anchored:
        settle(anchored)
    source, original = pin(root)
    os_pin = source == 'todo/imports.json'
    default = 'docs/design/brand-requests.json' if os_pin else 'brand.json'
    target = destination(root, args.requests or Path(default))
    if os_pin and target == root / 'brand.json':
        raise ValueError('unsafe program pin in OS repository')
    if target.suffix != '.json' or target == root / 'todo/imports.json':
        raise ValueError(f'unsafe requests file: {target}')
    relative = target.relative_to(root).as_posix()
    if target != program and target.parent.is_dir():
        with render.anchored(target, root) as anchored:
            settle(anchored)
    previous = reconcile.read(root, relative)
    if source == relative and previous != original:
        raise ValueError('conflict: pin changed')
    doc = parse(previous, relative) if previous is not None else {'requests': []}
    entries = doc.get('requests')
    check_requests(entries, relative)
    # A Git archive is immutable. Validate both contract files without acquiring a writable pull lock.
    spec, _, _ = contract._load(ROOT)
    if any(i['name'] == name and i['provider'] == 'glyph' for i in spec['icons']):
        raise ValueError(f'{name} is a font-drawn glyph')
    status = parse(reconcile.read(ROOT, 'icons/status.json'), 'icons/status.json')
    if name in status and status[name]['status'] in ('generated', 'hand-authored'):
        raise ValueError(f'{name} already has finished artwork')
    lookup = palette.theme_lookup(roles=palette.read(ROOT / 'palette.json')['roles'])
    captures = {}
    raw, metaphor = compose_draft(args, spec, lookup, captures)
    drawing = folder / (name + '.svg')
    entry = dict(name=name, kind='icon', what=what, metaphor=metaphor, needed_by=args.needed_by.strip(),
                 draft_sha256=render.digest(raw), draft_path=drawing.relative_to(root).as_posix())
    matches = [r for r in entries if r['kind'] == 'icon' and r['name'] == name]
    if matches and {k: v for k, v in matches[0].items() if k != "png_sha256"} != entry:
        raise ValueError(f'conflict: existing request for {name}')
    resolved = palette.transform(raw, lookup, tokens=spec['tokens'], token_theme='light')
    outputs = {drawing: raw}
    converter = shutil.which('rsvg-convert')
    for size in render.SIZES:
        try:
            png = captures.get(size) or render.convert(converter, resolved, size)
            outputs[folder / str(size) / (name + '.png')] = png
        except subprocess.TimeoutExpired as exc:
            raise ValueError(f'{name}: rsvg-convert timed out at {size}px') from exc
    entry['png_sha256'] = {path.parent.name: render.digest(data)
                           for path, data in outputs.items() if path.suffix == '.png'}
    if matches and 'png_sha256' in matches[0] and matches != [entry]:
        raise ValueError(f'conflict: changed renders for {name}')
    # Install only absent files. A killed command can reuse exactly matching files on retry.
    missing = []
    for path, data in outputs.items():
        current = reconcile.read(root, path.relative_to(root).as_posix())
        if current is None:
            missing.append(path)
        elif current != data:
            raise ValueError(f'conflict: edited draft {path}')
    if reconcile.read(root, source) != original or reconcile.read(root, relative) != previous:
        raise ValueError('conflict: pin or requests changed')
    for path in missing:
        publish(root, path, outputs[path])
    for path, data in outputs.items():
        if reconcile.read(root, path.relative_to(root).as_posix()) != data:
            raise ValueError(f'conflict: draft changed at {path}')
    if reconcile.read(root, source) != original or reconcile.read(root, relative) != previous:
        raise ValueError('conflict: pin or requests changed')
    if not matches:
        entries.append(entry)
        updated = encode(doc)
        publish(root, target, updated, previous)
        if source != relative and reconcile.read(root, source) != original:
            with render.anchored(target, root) as anchored:
                reconcile.publish(anchored, previous, updated)
            raise ValueError('conflict: pin changed during publication')
        if reconcile.read(root, relative) != updated:
            raise ValueError('conflict: request changed during publication')
    print(f"{entry['draft_path']} requested in {relative}")


def run(args):
    root = Path.cwd()
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        file_request(root, args)
    finally:
        os.close(fd)
