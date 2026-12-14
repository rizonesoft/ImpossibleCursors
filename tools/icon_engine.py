"""Build system mains from strict definitions, preserve native drawings and render the pack."""
import argparse
import json
from pathlib import Path
import re
import runpy
import shutil
import sys


def draft_arguments(parser):
    parser.add_argument('name')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--metaphor')
    mode.add_argument('--floor', action='store_true')
    parser.add_argument('--category', choices=('system', 'files', 'media', 'tools'))
    parser.add_argument('--into', type=Path, default=Path('brand-drafts'))
    parser.add_argument('--requests', type=Path)
    parser.add_argument('--needed-by', required=True)
    parser.add_argument('--what')


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('build')
    for action in ('check', 'sync'):
        consumer = commands.add_parser(action)
        if action == 'sync':
            consumer.add_argument('commit')
        consumer.add_argument('--requests', type=Path)
    rejection = commands.add_parser('reject')
    rejection.add_argument('name')
    rejection.add_argument('reason')
    commands.add_parser('promote').add_argument('name')
    commands.add_parser('polish').add_argument('name')
    commands.add_parser('sheet').add_argument('name')
    commands.add_parser('score').add_argument('name')
    commands.add_parser('validate').add_argument('name')
    draft_arguments(commands.add_parser('draft'))
    part = commands.add_parser('part').add_subparsers(dest='action', required=True)
    new = part.add_parser('new')
    new.add_argument('name')
    new.add_argument('--needed-by')
    return parser.parse_args()


if __name__ == '__main__':
    sys.dont_write_bytecode = True
    args = arguments()
    if args.command not in ('draft', 'check', 'sync', 'part', 'reject'):
        marker = Path(__file__).with_name('brand-revision')
        if marker.exists() and marker.read_bytes() != b'$Format:%H$\n':
            sys.exit('icon_engine: run author commands in Impossible Brand')

import contract
import palette
import pack_inputs
import reconcile
import validate

if __name__ == '__main__' and args.command != 'build':
    try:
        if args.command == 'part':
            import part_new
            part_new.require_checkout()
        if args.command == 'reject':
            import part_new
            part_new.require_checkout('reject icons in Impossible Brand')
        validate.dependencies()
    except (ValueError, OSError) as error:
        sys.exit(f'icon_engine: {error}')

import render
from render import digest

ROOT = Path(__file__).resolve().parents[1]
VERSION = 1
LEDGER = 'icons/fingerprints.json'
EDIT = 'move this change into the definition, or mark the icon hand-authored'


def encode(value):
    return (json.dumps(value, sort_keys=True, indent=2) + '\n').encode()


def mapping(value, allowed=None):
    if not isinstance(value, dict):
        raise ValueError('expected an object')
    if allowed is not None:
        for key in value:
            if key not in allowed:
                raise ValueError(f'unknown key {key}')
    return value


def parse(data, path='definition'):
    try:
        return mapping(json.loads(data, object_pairs_hook=palette.unique))
    except (TypeError, ValueError) as exc:
        raise ValueError(f'{path}: {exc}') from exc


def ownership(root, only=None):
    status = parse(reconcile.read(root, 'icons/status.json'), 'icons/status.json')
    if only is not None:
        if only not in status:
            raise ValueError(f'unknown icon: {only}')
        status = {only: status[only]}
    for name, record in status.items():
        label = f'icons/status.json: {name}'
        if not render.NAME.fullmatch(name + '.svg') or '.' in name:
            raise ValueError(f'{label}: invalid status name')
        if not isinstance(record, dict) or record.get('status') not in ('generated', 'hand-authored', 'draft'):
            raise ValueError(f'{label}: invalid status')
        pack_inputs.category(name, record)
        requests = record.get('requested_by')
        if not isinstance(requests, list) or not all(isinstance(r, str) and r.strip() for r in requests):
            raise ValueError(f'{label}: invalid requested_by')
    return status


def definition(raw, part_type, status='generated'):
    item = mapping(parse(raw), {'status', 'parts', 'overlays', 'scope'})
    if item.get('status') != status:
        raise ValueError(f'expected {status} status')
    parts = item.get('parts')
    overlays = item.get('overlays', [])
    if not isinstance(parts, list) or not parts or not isinstance(overlays, list):
        raise ValueError('expected nonempty parts and optional overlays arrays')
    result = []
    for entry in parts + overlays:
        mapping(entry, {'name', 'params'})
        params = mapping(entry.get('params', {}))
        if 'name' in params or 'self' in params:
            raise ValueError('invalid parameter name or self')
        result.append(part_type(entry.get('name'), **params))
    return result, item.get("scope", "occurrence")


def colors(svg, roles, tokens):
    text = svg.decode()
    paints = {key: roles[key] for key in re.findall(r'palette:([a-z0-9.]+)', text)}
    used = {key: tokens['values'][key] for key in re.findall(r'var\(--(\w+)\)', text)}
    return digest(encode([paints, used, tokens['fallback_theme'] if used else None]))


def bind_paper(parts, data):
    for part in parts:
        if part.uses_paper:
            part.bind_paper(parse(data, 'parts/paper.json'))


def generated(root, name, raw, current, old, roles, tokens, verify, library):
    parts, scope = definition(raw, library['Part'])
    files = {'tools/icon_engine.py', 'tools/parts.py', *(f'parts/{p.name}.py' for p in parts)}
    if any(part.uses_paper for part in parts):
        files.add('parts/paper.json')
    code = {}
    for path in sorted(files):
        data = reconcile.read(root, path)
        if data is None:
            raise ValueError(f'{path}: missing generator')
        code[path] = digest(data)
        if path == 'parts/paper.json':
            bind_paper(parts, data)
    inputs = dict(version=VERSION, definition=digest(raw), code=code)
    if current is not None:
        if digest(current) not in (old.get('output'), old.get('pending')):
            raise ValueError(EDIT)
        if not verify and old.get('inputs') == inputs and old.get('output') == digest(current):
            if old.get('colors') == colors(current, roles, tokens):
                return current, old, False
    svg = library['compose'](name, *parts, generated=True, scope=scope).encode()
    record = dict(inputs=inputs, colors=colors(svg, roles, tokens), output=digest(svg))
    return svg, record, True


def plan(root, spec, verify=False, only=None, mains=None, roles=None, incomplete=None):
    """Compute every change before publication, including deletions from the ledger."""
    icons = root / 'icons'
    status = ownership(root, only)
    prior = reconcile.read(root, LEDGER)
    old = {} if prior is None else parse(prior, LEDGER)
    if roles is None:
        roles = parse(reconcile.read(root, 'palette.json'), 'palette.json')['roles']
    definitions, sources = {}, {}
    for folder in ('defs', 'src', 'apps'):
        directory = icons / folder
        if directory.is_symlink():
            raise ValueError(f'unsafe directory: {directory}')
        if folder == 'defs' and not directory.exists():
            continue
        for path in sorted(directory.iterdir()):
            key = ('app_' if folder == 'apps' else '') + path.name.split('.')[0]
            if only is not None and key != only:
                continue
            if path.is_symlink() or not path.is_file():
                raise ValueError(f'unsafe file: {path}')
            if folder == 'defs':
                if path.suffix != '.json' or not render.NAME.fullmatch(path.stem + '.svg') or '.' in path.stem:
                    raise ValueError(f'invalid definition: {path}')
                if status.get(path.stem, {}).get('status') not in ('generated', 'draft'):
                    raise ValueError(f'{path}: remove definition or mark generated or draft in icons/status.json')
                definitions[path.stem] = path.read_bytes()
            elif not render.NAME.fullmatch(path.name):
                raise ValueError(f'invalid drawing: {path}')
            elif '.' not in path.stem:
                if key not in status or key in sources:
                    raise ValueError(f'{path}: missing or duplicate icons/status.json key {key}')
                sources[key] = path.relative_to(icons).as_posix()
    records, changes, rebuilt = {}, {}, []
    library = None
    for name, meta in sorted(status.items()):
        mode = meta['status']
        path = sources.get(name, f'src/{name}.svg')
        if name == incomplete and name not in sources and name.startswith('app_'):
            app = name[4:]
            if any(reconcile.read(icons, f'apps/{app}.{size}.svg') is not None for size in (16, 24)):
                path = f'apps/{app}.svg'
        current = reconcile.read(icons, path)
        if mains is not None:
            mains[path] = current
        if mode in ('hand-authored', 'draft') and name not in definitions:
            if mode == 'draft' and name in old:
                raise ValueError(f'{name}: missing draft definition, mark hand-authored to detach explicitly')
            if current is None and name != incomplete:
                raise ValueError(f'missing drawing: {path}')
            continue
        if path.startswith('apps/'):
            raise ValueError(f'icons/status.json: {name}: invalid status {mode}')
        try:
            if name not in definitions:
                raise ValueError('missing definition')
            if library is None:
                module = root / 'tools/parts.py'
                if module.resolve() != module or not module.is_file():
                    raise ValueError('unsafe parts module')
                library = runpy.run_path(str(module))
            svg, record, changed = generated(root, name, definitions[name], current,
                                             mapping(old.get(name, {})), roles, spec['tokens'], verify, library)
        except (TypeError, KeyError, ValueError) as exc:
            raise ValueError(f'icons/defs/{name}.json: {exc}') from exc
        records[name] = record
        if changed:
            rebuilt.append(name)
        if svg != current:
            changes[path] = (current, svg)
    return prior, records, changes, rebuilt


def verify(root, spec, only=None, roles=None, *, incomplete=None):
    mains = {}
    prior, records, changes, _ = plan(root, spec, verify=True, only=only, mains=mains, roles=roles,
                                     incomplete=incomplete)
    if only is not None:
        previous = parse(prior, LEDGER) if prior else {}
        prior = encode({only: previous[only]} if only in previous else {})
    if changes or prior != encode(records):
        raise ValueError('stale generation, run python3 tools/icon_engine.py build')
    return mains


def publish(path, previous, data):
    if data == previous:
        if reconcile.read(ROOT, path) != data:
            raise ValueError(f'{path} changed during publication')
    else:
        # Keep a displaced drawing outside the pack even if killed inside the exchange.
        with render.anchored(ROOT / path) as target, render.anchored(ROOT / 'build/swap') as stage:
            reconcile.publish(target, data, previous, staging=stage.parent)


def inputs():
    paths = ['icons/status.json', 'palette.json', 'contract/os.json', 'contract/source.json',
             'tools/icon_engine.py', 'tools/parts.py', 'parts/paper.json', 'parts/registry.json']
    for folder, pattern in [('parts', '*.py'), ('icons/defs', '*')]:
        directory = render.checked(ROOT / folder)
        paths.extend(path.relative_to(ROOT).as_posix() for path in sorted(directory.glob(pattern)))
    return {path: reconcile.read(ROOT, path) for path in paths}


def build():
    executable = shutil.which('rsvg-convert')
    if not executable:
        raise ValueError('rsvg-convert missing')
    with render.render_lock():
        render.checked(ROOT / 'build/contract.lock')
        original = inputs()
        spec, _ = contract.load(ROOT)
        prior, records, changes, rebuilt = plan(ROOT, spec)
        if changes or prior != encode(records):
            render.inventory('light', {key: svg for key, (_, svg) in changes.items()})

        def check_inputs():
            current = inputs()
            for path in sorted(original.keys() | current.keys()):
                if current.get(path) != original.get(path):
                    raise ValueError(f'{path} changed during build')

        check_inputs()
        # Authorize both exact sides of a swap until all mains have landed.
        # A process killed between files can resume without trusting other edits.
        if changes:
            pending = {} if prior is None else parse(prior, LEDGER)
            for path, (current, svg) in changes.items():
                pending[Path(path).stem] = dict(output=digest(current) if current else None,
                                                pending=digest(svg))
            publish(LEDGER, prior, encode(pending))
            prior = encode(pending)
            for path, (current, svg) in changes.items():
                check_inputs()
                publish('icons/' + path, current, svg)
        check_inputs()
        final = encode(records)
        publish(LEDGER, prior, final)

        def verify_generation(families=None):
            # Check the exact source bytes the renderer captured, even if a later
            # save restores the original on disk before publication.
            for name, record in records.items():
                path = f'icons/src/{name}.svg'
                if families is None:
                    current = reconcile.read(ROOT, path)
                    actual = digest(current) if current is not None else None
                else:
                    actual = families[name][0][0] if name in families else None
                if actual != record['output']:
                    raise ValueError(f'{path}: {EDIT}')
            if reconcile.read(ROOT, LEDGER) != final:
                raise ValueError(f'{LEDGER} changed during build')
            check_inputs()

        print('generated: ' + ', '.join(rebuilt))
        render.render_locked(render.destination(render.CANONICAL, 'light'), 'light', executable, False,
                             verify_generation=verify_generation)
        # Cache writes follow the renderer's last publication callback.
        verify_generation()


def validate_one(name):
    if not render.NAME.fullmatch(name + '.svg') or '.' in name:
        raise ValueError(f'invalid icon name: {name}')
    with contract.pinned(ROOT) as (spec, pin):
        roles = parse(reconcile.read(ROOT, 'palette.json'), 'palette.json')['roles']
        mains = verify(ROOT, spec, only=name, roles=roles)
        (path, main), = mains.items()
        folder, name = Path(path).parent.name, Path(path).stem
        files = {name + '.svg': main}
        for size in (16, 24):
            file = f'{name}.{size}.svg'
            files[file] = reconcile.read(ROOT, f'icons/{folder}/{file}')
        lookup = palette.theme_lookup(roles=roles)
        problems = list(validate.family(folder, name, files, spec, lookup))
        if problems:
            raise ValueError('\n'.join(problems))


if __name__ == '__main__':
    try:
        if args.command == 'part':
            import part_new
            part_new.create(args.name, args.needed_by)
        elif args.command in ('check', 'sync'):
            import sync
            sync.run(args)
        elif args.command == 'draft':
            import draft
            draft.run(args)
        elif args.command == 'reject':
            import reject
            reject.run(args.name, args.reason)
        elif args.command == 'promote':
            import promote
            promote.run(args.name)
        elif args.command == 'polish':
            import polish
            polish.run(args.name)
        elif args.command == 'sheet':
            import sheet
            sheet.run(args.name)
        elif args.command == 'score':
            import score
            score.run(args.name)
        elif args.command == 'validate':
            validate_one(args.name)
            print(f'validated {args.name}')
        else:
            build()
    except (OSError, ValueError, TypeError, KeyError, RecursionError, contract.ContractError) as error:
        sys.exit(f'icon_engine: {error}')
