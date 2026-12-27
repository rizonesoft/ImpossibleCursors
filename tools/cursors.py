"""Publish the registered Xcursor themes and their Windows schemes."""
import argparse
import json
import re
import secrets
import subprocess
from pathlib import Path

import adwaita_quality
import wincursor
import xcursor

import contract
import pack
import pack_inputs
import safe_files
from safe_files import digest

ROOT = Path(__file__).resolve().parents[1]


def windows_files(theme, names, load, sizes, loose=(), documents=()):
    """The files of a theme for {name: drawing}. LOAD gives the steps and delays of a drawing. LOOSE have no role in Windows and are copied beside the scheme."""
    files, cache, suffixes = {}, {}, {}
    for stem, alias in [*((name, name) for name in names), *wincursor.roles(names)]:
        key = names[alias]
        if key not in cache:
            extension, payload = wincursor.convert(*load(key))
            if extension == '.ani':
                wincursor.read_ani(payload, wincursor.fitting(wincursor.held(payload), sizes))
            else:
                wincursor.read_cur(payload, sizes)
            cache[key] = extension, payload
        extension, payload = cache[key]
        suffixes[alias] = extension
        files[stem + extension] = payload
    scheme = [stem + suffixes[alias] for stem, alias in wincursor.roles(names)]
    files['install.inf'] = wincursor.scheme(theme, scheme, [*(f'{name}{suffixes[name]}' for name in loose), *documents])
    return files


def approval(root, theme, names):
    import os_probe
    path = root / f'design/cursors-{theme}.json'
    if path.is_symlink() or path.parent.is_symlink():
        raise ValueError(f'{path}: linked cursor approval')
    try:
        record = os_probe.design_manifest(f'cursors-{theme}', path.read_bytes())
    except os_probe.NotMet as error:
        raise ValueError(str(error)) from error
    expected = {'cursors/names.json'}
    src = root / 'cursors' / theme / 'src'
    expected.update(p.relative_to(root).as_posix() for p in src.rglob('*') if p.is_file())
    mismatch = expected.symmetric_difference(record['files'])
    if mismatch or len(record['files']) != len(expected):
        raise ValueError(f'{path}: duplicate or mismatched inputs {sorted(mismatch)}')
    if (record.get('drawings'), record.get('names')) != (len(set(names.values())), len(names)):
        raise ValueError(f'{path}: incorrect drawing or alias count')


def drawn_files(root, theme, names, drawings, pixels, sizes):
    return windows_files(theme, names, lambda key: wincursor.from_drawing(drawings[key], pixels[key]), sizes, pack_inputs.loose(root, theme))


def exports(root, theme, entry, names, spec):
    base, names = root / 'cursors' / theme, pack_inputs.own_names(root, theme, names)
    files, documents, sizes = {}, {}, (xcursor.sizes if entry['source'] != 'hand-authored' else xcursor.rendered)(root, theme)
    if entry['source'] == 'hand-authored':
        if theme in pack.DRAWN_EXPORTS:
            approval(root, theme, names)
        drawings = pack.theme_drawings(root, theme, names, spec)
        cache = xcursor.FrameCache(root, pack.publish)
        pixels = {key: {} for key in drawings}
        encoded = {key: xcursor.encode(drawing, cache, straight=pixels[key], wanted=sizes) for key, drawing in drawings.items()}
        sources = {alias: encoded[key] for alias, key in names.items()}
        folder = base / 'xcursor'
        if folder.exists() and {p.name for p in folder.iterdir()} - names.keys():
            raise ValueError(f'{folder}: unexpected Xcursor entry')
        files.update({folder / name: data for name, data in sources.items()})
        windows = drawn_files(root, theme, names, drawings, pixels, sizes)
    else:
        documents['COPYING'] = adwaita_quality.attribution(root)
        documents['AUTHORS.txt'] = (
            b'Adwaita cursors by the GNOME Project\r\n'
            b'https://gitlab.gnome.org/GNOME/adwaita-icon-theme\r\n'
            b'LGPL-3.0 or CC BY-SA 3.0 US. See COPYING.\r\n'
            b'Impossible Brand adjusted the vertical hotspots of copy and no-drop\r\n'
            b'and converted the theme to Windows cursor formats.\r\n')
        sources = {name: (root / 'cursors' / name).read_bytes() for name in names}
    for name, data in sources.items():
        xcursor.validate_os(data, name)
    if documents:
        mapping = {name: digest(data) for name, data in sources.items()}
        if digest(json.dumps(mapping, sort_keys=True).encode()) != adwaita_quality.FILES:
            raise ValueError('cursors: approved Adwaita mapping changed')
        windows = windows_files(theme, sources, lambda data: wincursor.from_xcursor(xcursor.decode(data, theme)), sizes, documents=documents)
    for name, data in (windows | documents).items():
        files[base / 'windows' / name] = data
    return files


def read_file(path, *, limit=None):
    if path.is_symlink():
        raise ValueError(f'{path}: linked cursor output')
    if not path.exists():
        return None
    if not path.is_file() or path.stat().st_nlink != 1:
        raise ValueError(f'{path}: expected independent cursor file')
    with path.open('rb') as stream:
        return stream.read(-1 if limit is None else limit + 1)


def inventory(theme, hashes, pending=False):
    return (json.dumps({'theme': theme, 'files': hashes, 'pending': pending}, indent=2, sort_keys=True) + '\n').encode()


def verify_linux(root, names, registry, archived=False):
    files = exports(root, 'linux', registry['linux'], names, None)
    verify_files(root, 'linux', files, archived)


def verify_drawn(root, theme, names, drawings, encoded, pixels, archived=False):
    base = root / 'cursors' / theme
    sources = {alias: encoded[key] for alias, key in names.items()}
    files = {base / 'xcursor' / name: data for name, data in sources.items()}
    for name, data in drawn_files(root, theme, names, drawings, pixels, xcursor.rendered(root, theme)).items():
        files[base / 'windows' / name] = data
    verify_files(root, theme, files, archived)


def verify_files(root, theme, files, archived=False):
    base = root / 'cursors' / theme
    scheme = base / 'windows/install.inf'
    if archived and read_file(scheme) == wincursor.former(files[scheme]):
        files[scheme] = wincursor.former(files[scheme])
    hashes, digests = {}, {}
    for path, data in files.items():
        if data not in digests:
            digests[data] = digest(data)
        hashes[path.relative_to(base).as_posix()] = [digests[data]]
    files[base / 'windows/outputs.json'] = inventory(theme, hashes)
    for path, data in files.items():
        # pack owns publication and readback of the drawn Xcursors.
        if path.parent == base / 'windows' and read_file(path, limit=len(data)) != data:
            raise ValueError(f'{path}: missing or stale, run python3 tools/cursors.py build --theme {theme}')
    for path in (base / 'windows').iterdir():
        if path not in files:
            raise ValueError(f'{path}: unexpected {theme} export')


def finished(root, theme):
    """Refuse a set that a build left half written, before anything is made from its files."""
    base = root / 'cursors' / theme
    again = f'run python3 tools/cursors.py build --theme {theme}'
    record = read_file(base / 'windows/outputs.json')
    state = None if record is None else json.loads(record)
    if not isinstance(state, dict) or state.get('pending') is not False or not isinstance(state.get('files'), dict):
        raise ValueError(f'cursors/{theme}: its build has not ended, {again}')
    for name, values in state['files'].items():
        data = read_file(base / name)
        if data is None or [digest(data)] != values:
            raise ValueError(f'cursors/{theme}/{name}: not as its build left it, {again}')


def prepare(root, theme, files, approved):
    base = root / 'cursors' / theme
    record = base / 'windows/outputs.json'
    previous = read_file(record)
    owned = {}
    if previous is not None:
        state = json.loads(previous)
        if (not isinstance(state, dict) or set(state) != {'theme', 'files', 'pending'}
                or state.get('theme') != theme or not isinstance(state.get('files'), dict)
                or type(state.get('pending')) is not bool):
            raise ValueError(f'{record}: invalid ownership record')
        owned = state['files']
        for name, values in owned.items():
            if (not isinstance(values, list) or not 1 <= len(values) <= 2
                    or not all(isinstance(v, str) and re.fullmatch('[0-9a-f]{64}', v) for v in values)):
                raise ValueError(f'{record}: invalid ownership entry {name}')
    final, pending, changes = {}, {}, []
    for path, data in files.items():
        name = path.relative_to(base).as_posix()
        old = read_file(path)
        final[name] = [digest(data)]
        pending[name] = final[name]
        if old is not None:
            actual = digest(old)
            if actual not in owned.get(name, []) and actual != approved.get(path):
                raise ValueError(f'{path}: unowned or edited cursor output')
            if old == data:
                continue
            pending[name] = [actual, digest(data)]
        changes.append((path, old, data))
    if owned.keys() - final.keys():
        raise ValueError(f'{record}: obsolete managed outputs, inspect before rebuilding')
    complete = inventory(theme, final)
    preparing = inventory(theme, pending, True)
    if changes and preparing != previous:
        changes.insert(0, (record, previous, preparing))
        previous = preparing
    return changes, (record, previous, complete)


def publish_change(root, path, before, data):
    # Stage outside the strict cursor inventory, including during a process stop.
    with safe_files.anchored(path, root) as target, safe_files.anchored(root / 'build/swap', root) as staging:
        if read_file(target) != before:
            raise ValueError(f'{path}: changed during cursor build')
        if before is None:
            slot = staging.with_name('.cursor-' + secrets.token_hex(16))
            safe_files.publish(slot, data, staging=staging.parent, durable=True)
            safe_files.rename_atomic(slot, target, safe_files.RENAME_NOREPLACE)
            if read_file(target) != data:
                raise ValueError(f'{path}: cursor write verification failed')
        else:
            safe_files.publish(target, data, before, staging=staging.parent, durable=True)
        safe_files.verify_parent(path, target, root)


def build(root, theme=None):
    with safe_files.render_lock(root):
        for folder in ('cursors', 'contract', 'pack'):
            base = root / folder
            if base.is_symlink() or any(p.is_symlink() for p in base.rglob('*')):
                raise ValueError(f'{base}: linked path')
        for name in ('palette.json', 'LICENSE', 'CREDITS.md', 'build/contract.lock'):
            safe_files.checked(root / name, root)
        names, registry = pack.cursor_catalogue(root)
        if len({key.casefold() for key in registry}) != len(registry):
            raise ValueError('Windows cursor scheme name collision')
        if theme is not None and theme not in registry:
            raise ValueError(f'unknown cursor theme: {theme}')
        spec, _ = contract.load(root)
        manifest = root / 'pack/manifest.json'
        approved = {root / item['source']: item['sha256'] for item in pack.read(manifest)['assets']
                    if item['kind'] == 'cursor'} if manifest.exists() else {}
        plans = []
        for key in sorted(registry) if theme is None else [theme]:
            files = exports(root, key, registry[key], names, spec)
            plans.append((files, *prepare(root, key, files, approved)))
        written = 0
        for files, changes, completion in plans:
            for change in changes:
                publish_change(root, *change)
                written += 1
            for path, data in files.items():
                with safe_files.anchored(path, root, create=False) as target:
                    if read_file(target) != data:
                        raise ValueError(f'{path}: changed before scheme completion')
            if completion[1] != completion[2]:
                publish_change(root, *completion)
                written += 1
        return written


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['build'])
    parser.add_argument('--theme')
    args = parser.parse_args()
    try:
        print(f'{build(ROOT, args.theme)} cursor files written')
    except (OSError, ValueError, TypeError, KeyError, contract.ContractError, subprocess.CalledProcessError) as error:
        parser.exit(1, f'cursors: {error}\n')
