"""Build or verify the pinned cursor pack."""
import argparse
import hashlib
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

import pack_inputs
import palette
from safe_files import checked, render_lock
from xcursor import FrameCache, encode, load_drawings, rendered, validate_os

import contract

ROOT = Path(__file__).resolve().parents[1]
STAGED = '.pack-'  # the start of the name of a file that is not whole yet
DRAWN_EXPORTS = tuple(pack_inputs.REVIEWS)


def read(path):
    return json.loads(path.read_bytes())


def name(value):
    if not isinstance(value, str) or not re.fullmatch(r'[a-zA-Z0-9_-]+', value):
        raise ValueError(f'invalid asset name {value!r}')
    return value


def cursor_entry(key):
    if key == 'linux':
        return {'name': key, 'folder': 'cursors', 'licence': 'cursors/COPYING', 'source': 'Adwaita'}
    return {'name': key, 'folder': f'cursors/{key}/xcursor', 'licence': 'LICENSE', 'source': 'hand-authored'}


def cursor_catalogue(root, *, archive_aliases=None, archive_themes=None):
    """Validate every output destination before rendering or publishing any family."""
    base = root / 'cursors'
    required = {'linux', *(DRAWN_EXPORTS if archive_themes is None else archive_themes)}
    approved = pack_inputs.CURSOR_ALIASES if archive_aliases is None else archive_aliases
    registry = pack_inputs.unique_json('cursors/themes.json', (base / 'themes.json').read_bytes())
    if not isinstance(registry, dict) or set(registry) != {'names_sha256', 'themes'} or not isinstance(registry['themes'], list):
        raise ValueError('invalid cursors/themes.json')
    data = (base / 'names.json').read_bytes()
    names = pack_inputs.unique_json('cursors/names.json', data)
    if registry['names_sha256'] != approved or hashlib.sha256(data).hexdigest() != approved:
        raise ValueError('cursors/names.json: cursor alias map changed')
    for alias, drawing in names.items():
        name(alias)
        name(drawing)
    loose = {p.name for p in base.iterdir() if p.is_file() and p.name not in ('COPYING', 'names.json', 'themes.json')}
    if names.keys() != loose:
        raise ValueError(f'cursors/names.json and Linux cursor names disagree: {sorted(names.keys() ^ loose)}')
    catalogue = {}
    for row in registry['themes']:
        if not isinstance(row, dict) or set(row) != {'name', 'folder', 'licence', 'source'}:
            raise ValueError('invalid cursor theme entry')
        key = name(row['name'])
        if key in catalogue:
            raise ValueError(f'duplicate cursor theme {key}')
        if row != cursor_entry(key):
            raise ValueError(f'cursor theme {key}: invalid folder, licence or source')
        if not (root / row['licence']).read_bytes().strip():
            raise ValueError(f'cursor theme {key}: empty licence')
        catalogue[key] = row
    folders = {p.name for p in base.iterdir() if p.is_dir()}
    if 'linux' in folders:
        windows = base / 'linux/windows'
        # An interrupted first build may have created just the Linux parent.
        if any(windows.parent.iterdir()) and (not windows.is_dir() or set(windows.parent.iterdir()) != {windows}):
            raise ValueError('linux theme allows only windows exports below cursors/linux')
        folders.remove('linux')
    if required - catalogue.keys() or folders != catalogue.keys() - {'linux'}:
        mismatch = (required - catalogue.keys()) | (folders ^ (catalogue.keys() - {'linux'}))
        raise ValueError(f'missing or unregistered cursor themes: {sorted(mismatch)}')
    return names, catalogue


def cursor_sources(src, drawings):
    """Require exactly one static SVG or frame folder per approved drawing."""
    expected = {'hotspots.json'}
    for key in drawings:
        folder = src / key
        if folder.is_dir():
            expected.add(key)
            for path in folder.iterdir():
                if not path.is_file() or (path.name != 'frames.json' and path.suffix != '.svg'):
                    raise ValueError(f'unexpected cursor frame source: {path}')
        else:
            expected.add(f'{key}.svg')
    mismatch = expected ^ {p.name for p in src.iterdir()}
    if mismatch:
        raise ValueError(f'{src}: cursor source inventory mismatch: {sorted(mismatch)}')


def theme_drawings(root, theme, names, spec, colours=None):
    src = root / 'cursors' / theme / 'src'
    keys = set(names.values())
    cursor_sources(src, keys)
    roles = palette.read(root / 'palette.json')['roles']
    return load_drawings(src, keys, spec, roles, colours)


def outputs(root, cache=None, *, snapshot=None, archive_aliases=None, archive_themes=None):
    # Match git archive release verification before following any input path.
    for folder in pack_inputs.DIRECTORIES:
        for path in (root / folder, *(root / folder).rglob('*')):
            if path.is_symlink():
                raise ValueError(f'{path}: linked pack path')
    for file in pack_inputs.FILES:
        if (root / file).is_symlink():
            raise ValueError(f'{file}: linked pack path')
    try:
        spec, pin = snapshot if snapshot is not None else contract.load(root)
    except contract.ContractError as error:
        raise ValueError(str(error)) from error
    defaults = pack_inputs.defaults(root)
    names, registered = cursor_catalogue(root, archive_aliases=archive_aliases, archive_themes=archive_themes)
    # An archived release passes here too, so a pull that brought a new name stops both.
    missing = {item['name'] for item in spec['cursors']['files']} - names.keys()
    if missing:
        raise ValueError(f'cursors/names.json: missing contract cursor names {sorted(missing)}')
    from cursors import approval, verify_drawn, verify_linux
    archived = archive_aliases is not None
    verify_linux(root, names, registered, archived)
    if name(defaults['cursor_theme']) not in registered:
        raise ValueError(f"unknown cursor_theme: {defaults['cursor_theme']}")
    assets, themes, files = [], [], {}
    status = 'hand-authored'

    for theme, entry in sorted(registered.items()):
        drawn = entry['source'] == 'hand-authored'
        folder = entry['folder']
        own = pack_inputs.own_names(root, theme, names)
        themes.append({'name': theme, 'folder': folder, 'status': status, 'licence': entry['licence']})
        if drawn:
            destination = root / folder
            if destination.exists():
                for child in destination.iterdir():
                    if child.name not in own:
                        raise ValueError(f'{child}: extra Xcursor output')
                    if not child.is_file() or child.stat().st_nlink != 1:
                        raise ValueError(f'{child}: hardlink or non-regular Xcursor output')
            drawings = theme_drawings(root, theme, own, spec)
            if theme in DRAWN_EXPORTS:
                approval(root, theme, own)
                pixels = {key: {} for key in drawings}
                images = {key: encode(drawing, cache, straight=pixels[key], wanted=rendered(root, theme)) for key, drawing in drawings.items()}
                verify_drawn(root, theme, own, drawings, images, pixels, archived)
            else:
                images = {key: encode(drawing, cache) for key, drawing in drawings.items()}
        for alias, drawing in sorted(own.items()):
            path = root / folder / alias
            data = images[drawing] if drawn else path.read_bytes()
            found = validate_os(data, path)
            if drawn:
                files[path] = data
            assets.append({'name': path.stem, 'kind': 'cursor', 'source': path.relative_to(root).as_posix(),
                           'status': status, 'sha256': hashlib.sha256(data).hexdigest(),
                           'sizes': found, 'requested_by': [], 'theme': theme})
    assets.sort(key=lambda a: (a['kind'], a['name'], a['source']))
    manifest = {'schema': 1, 'defaults': defaults, 'themes': themes, 'assets': assets, 'contract': pin['commit']}
    files[root / 'pack/manifest.json'] = (json.dumps(manifest, sort_keys=True, indent=2) + '\n').encode()
    return files


def sweep(root):
    """What a killed build left half written. Only under the render lock, where no other build is writing. A linked
    folder is refused first: what it leads to is not ours to delete from."""
    for folder in (root / 'pack', root / 'build/cursor-frames', *(root / 'cursors').glob('*/xcursor')):
        for path in checked(folder, root).glob(STAGED + '*'):
            path.unlink()


def publish(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=STAGED, delete=False) as stream:
        temp = Path(stream.name)
        try:
            stream.write(data)
            stream.close()
            temp.chmod(0o644)
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)
    if path.read_bytes() != data:
        raise OSError(f'{path}: write verification failed')


def pack(root, build=False, *, snapshot=None, archive_aliases=None, archive_themes=None):
    if build and (archive_aliases, archive_themes) != (None, None):
        raise ValueError('historical approvals are for archive verification only')
    if build:
        with render_lock(root):
            sweep(root)
            return _pack(root, build, snapshot, archive_aliases, archive_themes)
    return _pack(root, build, snapshot, archive_aliases, archive_themes)


def _pack(root, build, snapshot, archive_aliases, archive_themes):
    files = outputs(root, FrameCache(root, publish) if build else None, snapshot=snapshot,
                    archive_aliases=archive_aliases, archive_themes=archive_themes)
    for path in files:
        if path.resolve() != path:
            raise ValueError(f'{path}: linked output path')
    errors = []
    for path, data in files.items():
        if not path.exists() or path.read_bytes() != data:
            if not build:
                errors.append(f'{path.relative_to(root)}: missing or stale, run python3 tools/pack.py build')
            else:
                publish(path, data)
    if errors:
        raise ValueError('\n'.join(errors))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['build', 'check'])
    args = parser.parse_args()
    try:
        pack(ROOT, args.command == 'build')
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        parser.exit(1, f'pack: {error}\n')
    print('Cursor pack verified')
