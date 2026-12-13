"""Build system mains from strict definitions, preserve native drawings and render the pack."""
import argparse
import json
from pathlib import Path
import re
import shutil
import sys

import contract
import palette
import reconcile
import render
from render import digest

ROOT = Path(__file__).resolve().parents[1]
VERSION = 1
LEDGER = 'icons/fingerprints.json'
EDIT = 'move this change into the definition, or mark the icon hand-authored'
# Approved §2 generator output at b52a767, until its migration to a definition.
BIN = 'recycle_bin_full'
APPROVED = '659271c9f2f3e404006fe46f9c5caf54c35de2dc85959b84c7d410ddf10d5ac6'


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


def parse(data):
    return mapping(json.loads(data, object_pairs_hook=palette.unique))


def definition(raw):
    from parts import Part
    item = mapping(parse(raw), {'status', 'parts', 'overlays'})
    if item.get('status') != 'generated':
        raise ValueError('expected generated status')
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
        result.append(Part(entry.get('name'), **params))
    return result


def colors(svg, roles, tokens):
    text = svg.decode()
    paints = {key: roles[key] for key in re.findall(r'palette:([a-z0-9.]+)', text)}
    used = {key: tokens['values'][key] for key in re.findall(r'var\(--(\w+)\)', text)}
    return digest(encode([paints, used, tokens['fallback_theme'] if used else None]))


def generated(root, name, raw, current, old, roles, tokens, verify):
    parts = definition(raw)
    files = {'tools/icon_engine.py', 'tools/parts.py', *(f'parts/{p.name}.py' for p in parts)}
    code = {}
    for path in sorted(files):
        data = reconcile.read(root, path)
        if data is None or (root != ROOT and data != reconcile.read(ROOT, path)):
            raise ValueError(f'{path}: missing or different staged generator')
        code[path] = digest(data)
    inputs = dict(version=VERSION, definition=digest(raw), code=code)
    if current is not None:
        if digest(current) not in (old.get('output'), old.get('pending')):
            raise ValueError(EDIT)
        if not verify and old.get('inputs') == inputs and old.get('output') == digest(current):
            if old.get('colors') == colors(current, roles, tokens):
                return current, old, False
    from parts import compose
    svg = compose(name, *parts, generated=True).encode()
    record = dict(inputs=inputs, colors=colors(svg, roles, tokens), output=digest(svg))
    return svg, record, True


def plan(root, spec, verify=False):
    """Compute every change before publication, including deletions from the ledger."""
    icons = root / 'icons'
    ownership = reconcile.read(root, 'icons/status.json')
    status = parse(ownership)
    prior = reconcile.read(root, LEDGER)
    old = {} if prior is None else parse(prior)
    roles = parse(reconcile.read(root, 'palette.json'))['roles']
    definitions, sources = {}, {}
    for folder in ('defs', 'src', 'apps'):
        directory = icons / folder
        if directory.is_symlink():
            raise ValueError(f'unsafe directory: {directory}')
        if folder == 'defs' and not directory.exists():
            continue
        for path in sorted(directory.iterdir()):
            if path.is_symlink() or not path.is_file():
                raise ValueError(f'unsafe file: {path}')
            if folder == 'defs':
                if path.suffix != '.json' or not render.NAME.fullmatch(path.stem + '.svg') or '.' in path.stem:
                    raise ValueError(f'invalid definition: {path}')
                if mapping(status.get(path.stem, {})).get('status') != 'generated':
                    raise ValueError(f'{path}: remove definition or mark generated')
                definitions[path.stem] = path.read_bytes()
            elif not render.NAME.fullmatch(path.name):
                raise ValueError(f'invalid drawing: {path}')
            elif '.' not in path.stem:
                key = ('app_' if folder == 'apps' else '') + path.stem
                if key not in status or key in sources:
                    raise ValueError(f'{path}: missing or duplicate status key {key}')
                sources[key] = path.relative_to(icons).as_posix()
    records, changes, rebuilt = {}, {}, []
    for name, meta in sorted(status.items()):
        if not render.NAME.fullmatch(name + '.svg') or '.' in name:
            raise ValueError(f'invalid status name: {name}')
        mode = mapping(meta).get('status')
        path = sources.get(name, f'src/{name}.svg')
        current = reconcile.read(icons, path)
        if mode in ('hand-authored', 'draft'):
            if current is None:
                raise ValueError(f'missing drawing: {path}')
            continue
        if mode != 'generated' or path.startswith('apps/'):
            raise ValueError(f'{name}: invalid status {mode}')
        if name == BIN and name not in definitions:
            if current is None or digest(current) != APPROVED:
                raise ValueError(f'{path}: {EDIT}')
            records[name] = dict(output=APPROVED)
            continue
        try:
            if name not in definitions:
                raise ValueError('missing definition')
            svg, record, changed = generated(root, name, definitions[name], current,
                                             mapping(old.get(name, {})), roles, spec['tokens'], verify)
        except (TypeError, KeyError, ValueError) as exc:
            raise ValueError(f'icons/defs/{name}.json: {exc}') from exc
        records[name] = record
        if changed:
            rebuilt.append(name)
        if svg != current:
            changes[path] = (current, svg)
    return ownership, prior, records, changes, rebuilt


def verify(root, spec):
    _, prior, records, changes, _ = plan(root, spec, verify=True)
    if changes or prior != encode(records):
        raise ValueError('stale generation, run python3 tools/icon_engine.py build')


def publish(path, previous, data):
    if data != previous:
        with render.anchored(ROOT / path) as target:
            reconcile.publish(target, data, previous)


def build():
    executable = shutil.which('rsvg-convert')
    if not executable:
        raise ValueError('rsvg-convert missing')
    with render.render_lock():
        render.checked(ROOT / 'build/contract.lock')
        spec, _ = contract.load(ROOT)
        ownership, prior, records, changes, rebuilt = plan(ROOT, spec)
        if changes or prior != encode(records):
            render.inventory('light', {key: svg for key, (_, svg) in changes.items()})

        def check_owner():
            if ownership != reconcile.read(ROOT, 'icons/status.json'):
                raise ValueError('icons/status.json changed during build')

        check_owner()
        # Authorize both exact sides of a swap until all mains have landed.
        # A process killed between files can resume without trusting other edits.
        if changes:
            pending = {} if prior is None else parse(prior)
            for path, (current, svg) in changes.items():
                pending[Path(path).stem] = dict(output=digest(current) if current else None,
                                                pending=digest(svg))
            publish(LEDGER, prior, encode(pending))
            prior = encode(pending)
            for path, (current, svg) in changes.items():
                check_owner()
                publish('icons/' + path, current, svg)
        check_owner()
        publish(LEDGER, prior, encode(records))
        print('generated: ' + ', '.join(rebuilt))
        render.render_locked(render.destination(render.CANONICAL, 'light'), 'light', executable, False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['build'])
    parser.parse_args()
    try:
        build()
    except (OSError, ValueError, TypeError, KeyError, RecursionError, contract.ContractError) as error:
        sys.exit(f'icon_engine: {error}')
