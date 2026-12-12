"""Build or verify the OS wallpaper and cursor pack."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from PIL import Image
from xcursor import FrameCache, encode, validate_os

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(path.read_bytes())


def name(value):
    if not isinstance(value, str) or not re.fullmatch(r'[a-zA-Z0-9_-]+', value):
        raise ValueError(f'invalid asset name {value!r}')
    return value


def outputs(root, cache=None):
    defaults = read(root / 'defaults.json')
    cursors = root / 'cursors'
    names = read(cursors / 'names.json')
    if not names or set(names) != {p.name for p in cursors.iterdir() if p.is_file()
                                   and p.name not in ('COPYING', 'names.json')}:
        raise ValueError('cursors/names.json and Linux cursor names disagree')
    for alias, drawing in names.items():
        name(alias)
        name(drawing)
    catalogue = read(root / 'design/wallpapers.json')
    pairs = catalogue['pairs']
    if set(catalogue['status']) != set(pairs):
        raise ValueError('wallpaper status must cover every pair')
    folders = {p.name for p in cursors.iterdir() if p.is_dir()}
    missing = {'windows-11', 'mac'} - folders
    if missing or 'linux' in folders:
        raise ValueError(f'expected loose linux and drawn themes, missing {sorted(missing)}')
    for key, choices in [('wallpaper', pairs), ('cursor_theme', folders | {'linux'})]:
        if name(defaults[key]) not in choices:
            raise ValueError(f'unknown {key}: {defaults[key]}')
    if len(set(pairs)) != len(pairs):
        raise ValueError('duplicate wallpaper pair')
    assets, themes, wallpapers = [], [], []
    files = {}

    def asset(path, kind, data, status):
        assets.append(dict(name=path.stem, kind=kind, source=path.relative_to(root).as_posix(),
                           status=status, sha256=hashlib.sha256(data).hexdigest()))

    for pair in pairs:
        item = dict(name=name(pair))
        status = catalogue['status'][pair]
        if status not in ('hand-authored', 'generated', 'draft'):
            raise ValueError(f'{pair}: invalid wallpaper status')
        for mode in ('light', 'dark'):
            item[mode] = f'wallpapers/{pair}-{mode}.jpg'
            path = root / item[mode]
            with Image.open(path) as image:
                if image.format != 'JPEG':
                    raise ValueError(f'{path}: expected JPEG')
                image.load()
            asset(path, 'wallpaper', path.read_bytes(), status)
        wallpapers.append(item)

    for licence in (root / 'LICENSE', cursors / 'COPYING'):
        if not licence.read_bytes().strip():
            raise ValueError(f'empty {licence}')
    for theme in sorted(folders | {'linux'}):
        drawn = theme != 'linux'
        folder = f'cursors/{name(theme)}/xcursor' if drawn else 'cursors'
        status = 'hand-authored'
        themes.append(dict(name=theme, folder=folder, status=status,
                           licence='LICENSE' if drawn else 'cursors/COPYING'))
        if drawn:
            src = cursors / theme / 'src'
            info = read(src / 'hotspots.json')
            if info['grid'] != 32 or set(info['hotspots']) != set(names.values()):
                raise ValueError(f'{src}: incomplete hotspot map')
            centres = set(info.get('pixel_centres', []))
            if not centres <= info['hotspots'].keys():
                raise ValueError(f'{src}: unknown pixel-centred drawing')
            images = {d: encode(src, d, info['hotspots'][d], cache, d in centres)
                      for d in sorted(set(names.values()))}
        for alias, drawing in sorted(names.items()):
            path = root / folder / alias
            data = images[drawing] if drawn else path.read_bytes()
            validate_os(data, path)
            if drawn:
                files[path] = data
            asset(path, 'cursor', data, status)
    manifest = dict(schema=1, defaults=defaults, wallpapers=wallpapers, themes=themes, assets=assets)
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


def pack(root, build=False):
    files = outputs(root, FrameCache(root, publish) if build else None)
    for path in files:
        if path.resolve() != path:
            raise ValueError(f'{path}: linked output path')
    for path, data in files.items():
        if not path.exists() or path.read_bytes() != data:
            if not build:
                raise ValueError(f'{path}: missing or stale, run python3 tools/pack.py build')
            publish(path, data)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['build', 'check'])
    args = parser.parse_args()
    try:
        pack(ROOT, args.command == 'build')
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        parser.exit(1, f'pack: {error}\n')
    print('OS pack verified')
