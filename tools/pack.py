"""Build or verify the pinned Brand pack."""
import argparse
import hashlib
import io
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

import pack_inputs
import palette
from icon_quality import hashes
from PIL import Image
from xcursor import FrameCache, encode, load_drawings, validate_os

import contract

ROOT = Path(__file__).resolve().parents[1]
DRAWN_EXPORTS = ('windows-11', 'mac')
WINDOWS_EXPORTS = ('linux', *DRAWN_EXPORTS)


def read(path):
    return json.loads(path.read_bytes())


def name(value):
    if not isinstance(value, str) or not re.fullmatch(r'[a-zA-Z0-9_-]+', value):
        raise ValueError(f'invalid asset name {value!r}')
    return value


STATUSES = ('draft', 'generated', 'hand-authored')


def drawing(root, path):
    return {'source': path.relative_to(root).as_posix(), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}


def identity_sizes(path):
    if path.suffix not in ('.png', '.ico'):
        return []
    try:
        with Image.open(path) as image:
            if image.format != path.suffix[1:].upper():
                raise ValueError('unexpected format')
            if image.format == 'ICO':
                sizes = image.ico.sizes()
                for size in sizes:
                    image.ico.getimage(size).load()
                return sorted(w for w, h in sizes)
            image.load()
            return list(image.size)
    except (OSError, ValueError) as error:
        raise ValueError(f'{path}: {error}') from error


def icon_key(path):
    prefix = 'app_' if path.parent.name == 'apps' else ''
    return prefix + name(path.name.split('.')[0])


def inventory(root, sizes, errors=None, *, before_categories=False, status=None):
    fingerprints = hashes(root)

    def report(message):
        if errors is None:
            raise ValueError(message)
        errors.append(message)

    def verify(file, digest):
        base = root / ('icons/color' if file.suffix == '.png' else 'icons')
        if fingerprints.pop(file.relative_to(base).as_posix(), None) != digest:
            report(f'fingerprint: missing or stale {file.relative_to(root)}')

    metadata = read(root / 'icons/status.json') if status is None else status.copy()
    if not isinstance(metadata, dict):
        raise TypeError('icons/status.json must map icon names to status records')
    for catalog in ('apps', 'system-icons'):
        approved = read(root / f'design/{catalog}.json')['files']
        for source in approved:
            if not (root / source).is_file():
                raise ValueError(f'missing approved icon {icon_key(Path(source))} at {source}')
    seen = set()
    for folder in ('src', 'apps'):
        sources = set((root / 'icons' / folder).glob('*'))
        for source in sources:
            if not source.is_file() or source.suffix != '.svg':
                raise ValueError(f'unexpected icon source: {source}')
        for path in sorted(sources):
            if '.' in path.stem:
                continue
            key = icon_key(path)
            if path.stem in seen:
                raise ValueError(f'{path}: duplicate PNG name')
            seen.add(path.stem)
            meta = metadata.pop(key, None)
            if not isinstance(meta, dict) or meta.get('status') not in STATUSES:
                raise ValueError(f'{key}: missing or invalid icon status')
            if not before_categories or 'category' in meta:
                pack_inputs.category(key, meta)
            requests = meta.get('requested_by')
            if not isinstance(requests, list) or not all(isinstance(r, str) and r.strip() for r in requests):
                raise ValueError(f'{key}: invalid requested_by')
            main = drawing(root, path)
            verify(path, main['sha256'])
            sources.remove(path)
            variants = {}
            for size in ('16', '24'):
                variant = path.with_suffix(f'.{size}.svg')
                variants[size] = drawing(root, variant)
                verify(variant, variants[size]['sha256'])
                sources.remove(variant)
            for size in sizes:
                png = root / 'icons/color' / str(size) / (path.stem + '.png')
                verify(png, hashlib.sha256(png.read_bytes()).hexdigest())
                with Image.open(png) as image:
                    if image.format != 'PNG' or image.size != (size, size):
                        raise ValueError(f'{png}: expected {size}px PNG')
                    image.load()
            yield dict(kind='icon', name=key, status=meta['status'], requested_by=requests,
                       sizes=sizes, variants=variants, **main)
        for orphan in sorted(sources):
            report(f'orphan icon drawing: {orphan.relative_to(root)}')
    if metadata or not seen:
        raise ValueError(f'icons/status.json: unmatched icons {sorted(metadata)}')

    for orphan in sorted(fingerprints):
        report(f'orphan fingerprint: {orphan}')

    identity = root / 'identity'
    statuses = read(root / 'pack/identity.json')
    if not isinstance(statuses, dict):
        raise TypeError('pack/identity.json must map identity paths to statuses')
    paths = {p.relative_to(identity).as_posix(): p for p in identity.rglob('*') if p.is_file()}
    if not paths or paths.keys() != statuses.keys():
        raise ValueError(f'identity inventory mismatch: {sorted(paths.keys() ^ statuses.keys())}')
    for key, path in paths.items():
        if statuses[key] not in STATUSES:
            raise ValueError(f'{key}: invalid identity status')
        yield dict(kind='identity', name=key, status=statuses[key],
                   requested_by=[], sizes=identity_sizes(path), **drawing(root, path))


def cursor_entry(key):
    if key == 'linux':
        return {'name': key, 'folder': 'cursors', 'licence': 'cursors/COPYING', 'source': 'Adwaita'}
    return {'name': key, 'folder': f'cursors/{key}/xcursor', 'licence': 'LICENSE', 'source': 'hand-authored'}


def cursor_catalogue(root, *, before_themes=False, archive_aliases=None):
    """Validate every output destination before rendering or publishing any family."""
    base = root / 'cursors'
    required = {'mac', 'windows-11', 'linux'}
    approved = pack_inputs.CURSOR_ALIASES if archive_aliases is None else archive_aliases
    if before_themes:
        # The archived 59-name map predates the changeable current approval.
        approved = '790557d45e979b3b67bd310dd89e44e03b70a6f0fb7dab05fa0bd2eac1f50f05'
        registry = {'names_sha256': approved, 'themes': [cursor_entry(k) for k in required]}
    else:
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


def theme_drawings(root, theme, names, spec, *, historical=False):
    src = root / 'cursors' / theme / 'src'
    keys = set(names.values())
    cursor_sources(src, keys)
    roles = {} if spec is None else palette.read(root / 'palette.json')['roles']
    return load_drawings(src, keys, spec, roles, historical=historical)


def outputs(root, cache=None, *, subset=False, errors=None, snapshot=None, before_categories=False, status=None,
            before_themes=False, archive_aliases=None, archive_wallpapers=None, verify_windows=()):
    # Match git archive release verification before following any input path.
    for folder in pack_inputs.DIRECTORIES:
        for path in (root / folder, *(root / folder).rglob('*')):
            if path.is_symlink():
                raise ValueError(f'{path}: linked pack path')
    for file in pack_inputs.FILES:
        if (root / file).is_symlink():
            raise ValueError(f'{file}: linked pack path')
    assets = []
    spec = None
    if not subset:
        try:
            spec, pin = snapshot if snapshot is not None else contract.load(root)
        except contract.ContractError as error:
            raise ValueError(str(error)) from error
        assets.extend(inventory(root, spec['sizes'], errors, before_categories=before_categories, status=status))
    defaults = pack_inputs.unique_json('defaults.json', (root / 'defaults.json').read_bytes())
    if not isinstance(defaults, dict) or defaults.keys() != {'wallpaper', 'cursor_theme'}:
        raise ValueError('defaults.json must contain only wallpaper and cursor_theme')
    names, registered = cursor_catalogue(root, before_themes=before_themes, archive_aliases=archive_aliases)
    if 'linux' in verify_windows:
        from cursors import verify_linux
        verify_linux(root, names, registered)
    board = 'design/wallpapers.json'
    catalogue = pack_inputs.unique_json(board, (root / board).read_bytes())
    hashes_by_path, selected = pack_inputs.check_wallpapers(catalogue, archive_wallpapers)
    pairs = catalogue['pairs']
    actual = {p.relative_to(root).as_posix() for p in (root / 'wallpapers').glob('*')}
    expected = set(catalogue['files'])
    if actual != expected:
        raise ValueError(f'wallpapers: missing {sorted(expected - actual)}, unexpected {sorted(actual - expected)}')
    for key, choices in [('wallpaper', pairs), ('cursor_theme', registered)]:
        if name(defaults[key]) not in choices:
            raise ValueError(f'unknown {key}: {defaults[key]}')
    # Local builds may preview another pair. Releases must follow the archived selection.
    if archive_wallpapers is not None and defaults['wallpaper'] != selected:
        raise ValueError(f'wallpaper default must match design/wallpapers.json: expected {selected}')
    themes, wallpapers = [], []
    files = {}

    def asset(path, kind, digest, status, sizes, **fields):
        assets.append({'name': path.stem, 'kind': kind, 'source': path.relative_to(root).as_posix(),
                       'status': status, 'sha256': digest})
        if not subset:
            assets[-1].update(sizes=sizes, requested_by=[], **fields)

    for pair in pairs:
        item = {'name': name(pair)}
        status = catalogue['status'][pair]
        if status not in STATUSES:
            raise ValueError(f'{pair}: invalid wallpaper status')
        for mode in ('light', 'dark'):
            item[mode] = f'wallpapers/{pair}-{mode}.jpg'
            path = root / item[mode]
            if not path.is_file():
                raise ValueError(f'{path}: expected regular JPEG')
            with path.open('rb') as stream:
                data = stream.read(pack_inputs.MAX_JPEG_BYTES + 1)
            if len(data) > pack_inputs.MAX_JPEG_BYTES:
                raise ValueError(f'{path}: JPEG exceeds 32 MiB')
            digest = hashlib.sha256(data).hexdigest()
            if digest != hashes_by_path[item[mode]]:
                raise ValueError(f'{path}: differs from approved master')
            with Image.open(io.BytesIO(data)) as image:
                if image.format != 'JPEG':
                    raise ValueError(f'{path}: expected JPEG')
                image.load()
            asset(path, 'wallpaper', digest, status, list(image.size))
        wallpapers.append(item)

    for theme, entry in sorted(registered.items()):
        drawn = entry['source'] == 'hand-authored'
        folder = entry['folder']
        status = 'hand-authored'
        themes.append({'name': theme, 'folder': folder, 'status': status, 'licence': entry['licence']})
        if drawn:
            destination = root / folder
            if destination.exists():
                for child in destination.iterdir():
                    if child.name not in names:
                        raise ValueError(f'{child}: extra Xcursor output')
                    if not child.is_file() or child.stat().st_nlink != 1:
                        raise ValueError(f'{child}: hardlink or non-regular Xcursor output')
            drawings = theme_drawings(root, theme, names, spec, historical=before_themes)
            if theme in verify_windows:
                from cursors import approval, verify_drawn
                approval(root, theme, names)
                pixels = {key: [] for key in drawings}
                images = {key: encode(drawing, cache, straight=pixels[key]) for key, drawing in drawings.items()}
                verify_drawn(root, theme, names, images, pixels)
            else:
                images = {key: encode(drawing, cache) for key, drawing in drawings.items()}
        for alias, drawing in sorted(names.items()):
            path = root / folder / alias
            data = images[drawing] if drawn else path.read_bytes()
            sizes = validate_os(data, path)
            if drawn:
                files[path] = data
            asset(path, 'cursor', hashlib.sha256(data).hexdigest(), status, sizes, theme=theme)
    manifest = {'schema': 1, 'defaults': defaults, 'wallpapers': wallpapers, 'themes': themes, 'assets': assets}
    if not subset:
        manifest['contract'] = pin['commit']
        assets.sort(key=lambda a: (a['kind'], a['name'], a['source']))
    files[root / 'pack/manifest.json'] = (json.dumps(manifest, sort_keys=True, indent=2) + '\n').encode()
    return files


def publish(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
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


def pack(root, build=False, *, subset=False, snapshot=None, before_categories=False, before_themes=False,
         archive_aliases=None, archive_wallpapers=None, windows=WINDOWS_EXPORTS):
    if build and (windows != WINDOWS_EXPORTS or before_themes or archive_aliases is not None
                  or archive_wallpapers is not None):
        raise ValueError('historical approvals are for archive verification only')
    if build:
        from render import render_lock
        with render_lock(root):
            return _pack(root, build, subset, snapshot, before_categories, before_themes, archive_aliases, archive_wallpapers, windows)
    return _pack(root, build, subset, snapshot, before_categories, before_themes, archive_aliases, archive_wallpapers, windows)


def _pack(root, build, subset, snapshot, before_categories, before_themes, archive_aliases, archive_wallpapers, windows):
    errors = []
    try:
        files = outputs(root, FrameCache(root, publish) if build else None, subset=subset,
                        errors=None if build else errors, snapshot=snapshot, before_categories=before_categories,
                        before_themes=before_themes, archive_aliases=archive_aliases,
                        archive_wallpapers=archive_wallpapers, verify_windows=windows)
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as exc:
        if errors:
            raise ValueError('\n'.join([*errors, str(exc)])) from exc
        raise
    for path in files:
        if path.resolve() != path:
            raise ValueError(f'{path}: linked output path')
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
    print('OS pack verified')
