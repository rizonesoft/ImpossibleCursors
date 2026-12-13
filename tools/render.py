"""Render Brand icon families and their two-base SHA-256 inventory."""
import argparse
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile

from PIL import Image
import palette
from reconcile import rename_atomic, RENAME_EXCHANGE, RENAME_NOREPLACE

ROOT = Path(__file__).resolve().parents[1]
CANONICAL = ROOT / 'icons/color'
CACHE = ROOT / 'build/render-cache'
LIST = 'SOURCES.sha256'
SIZES = (16, 24, 32, 48, 64, 72, 96, 128, 256)
# Hash of the 26 source lines at Brand 0a43272, before native overrides.
SEED = '5099cb6a00693316f865f854f1f11dda440bc315eeda6e289efa369bf827198b'


def digest(data):
    return sha256(data).hexdigest()


def checked(path):
    try:
        relative = path.relative_to(ROOT)
    except ValueError:
        raise ValueError(f'output outside repository: {path}') from None
    node = ROOT
    for part in relative.parts:
        node /= part
        if part in ('..', '.git') or node.is_symlink():
            raise ValueError(f'unsafe output path: {path}')
    return path


def destination(path, theme):
    path = checked(ROOT / path)
    if path == CANONICAL:
        if theme != 'light':
            raise ValueError('use a separate --out directory for non-light output')
    elif (path == ROOT or path.is_relative_to(ROOT / 'icons') or path in CACHE.parents
          or path.is_relative_to(CACHE) or path.is_relative_to(ROOT / 'tools')):
        raise ValueError(f'unsafe output directory: {path}')
    if path.exists() and not path.is_dir():
        raise ValueError(f'expected output directory: {path}')
    return path


def convert(executable, source, size, timeout=30):
    with subprocess.Popen([executable, '-w', str(size), '-h', str(size)], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, start_new_session=True) as child:
        try:
            png, _ = child.communicate(source, timeout=timeout)
        except BaseException:
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            child.communicate()
            raise
        if child.returncode:
            raise ValueError(f'rsvg-convert failed at {size}px')
    with Image.open(io.BytesIO(png)) as image:
        if image.format != 'PNG' or image.size != (size, size):
            raise ValueError(f'invalid rsvg-convert output at {size}px')
        image.load()
    return png


def inventory(theme):
    icons = ROOT / 'icons'
    sources = {}
    for folder in ('apps', 'src'):
        for path in sorted(checked(icons / folder).glob('*.svg')):
            if path.is_symlink() or not path.is_file():
                raise ValueError(f'unsafe drawing: {path}')
            sources[path.relative_to(icons).as_posix()] = path.read_bytes()
    if not sources:
        raise ValueError('no icon drawings found')
    header = ''.join(f'{digest(data)}  {key}\n' for key, data in sources.items())
    seed = digest(header.encode()) == SEED
    if seed and theme != 'light':
        raise ValueError('the historical seed supports only light output')
    if not seed and palette.read(ROOT / 'contract/os.json')['sizes'] != list(SIZES):
        raise ValueError('pinned OS sizes differ from the nine export sizes')
    roles = {} if seed else palette.read()['roles']
    families = {}
    owners = {}
    for key in sources:
        folder, filename = key.split('/')
        name = re.sub(r'\.(16|24)$', '', Path(filename).stem)
        if not re.fullmatch('[A-Za-z0-9_-]+', name):
            raise ValueError(f'invalid icon name: {key}')
        if owners.setdefault(name, folder) != folder:
            raise ValueError(f'duplicate icon name: {name}')
    for name, folder in owners.items():
        drawings = {}
        for size in ([0] if seed else [0, 16, 24]):
            suffix = f'.{size}' if size else ''
            key = f'{folder}/{name}{suffix}.svg'
            if key not in sources:
                raise ValueError(f'missing drawing: {key}')
            raw = sources[key]
            try:
                if seed or folder == 'apps':
                    svg = palette.transform(raw, palette.theme_lookup(theme, roles),
                                            token_theme=theme, allow_literals=True)
                else:
                    svg = palette.resolve(raw, theme, roles, source=icons / key)
            except ValueError as exc:
                raise ValueError(f'{key}: {exc}') from exc
            drawings[size] = (digest(raw), svg)
        families[name] = drawings
    return header, families


def snapshot(folder):
    """Detect simultaneous edits to the directory before publishing its replacement."""
    files = {}
    for path in folder.rglob('*'):
        if path.is_symlink() or not (path.is_dir() or path.is_file()):
            raise ValueError(f'unsafe output entry: {path}')
        stat = path.stat()
        files[path.relative_to(folder)] = (stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_mode)
    return files


def previous_outputs(out):
    path = out / LIST
    if not path.exists():
        return set()
    owned = set()
    for line in path.read_text().splitlines():
        match = re.fullmatch(r'[a-f0-9]{64}  ([0-9]+)/([a-zA-Z0-9_-]+\.png)', line)
        if match and int(match[1]) in SIZES:
            owned.add(f'{match[1]}/{match[2]}')
    return owned


def render(out, theme, executable):
    out = destination(out, theme)
    cache = checked(CACHE / (digest(os.fsencode(out)) + '.json'))
    header, families = inventory(theme)
    before = snapshot(out)
    try:
        prior = json.loads(cache.read_bytes())
    except (FileNotFoundError, ValueError):
        prior = {}
    renderer = digest(Path(executable).read_bytes())
    hashes = {}
    records = {}
    updated = {}
    for name, drawings in families.items():
        inputs = [renderer, name, SIZES, [(size, raw, digest(svg)) for size, (raw, svg) in drawings.items()]]
        key = digest(json.dumps(inputs).encode())
        old = prior.get(name) if isinstance(prior, dict) else None
        paths = {size: f'{size}/{name}.png' for size in SIZES}
        current = {path: digest((out / path).read_bytes()) for path in paths.values() if (out / path).is_file()}
        if len(current) != len(paths) or old != [key, current]:
            for size, path in paths.items():
                svg = drawings.get(size, drawings[0])[1]
                updated[path] = convert(executable, svg, size)
                current[path] = digest(updated[path])
        records[name] = [key, current]
        for path in paths.values():
            hashes[path] = current[path]
    stale = previous_outputs(out) - hashes.keys()
    listing = (header + ''.join(f'{value}  {path}\n' for path, value in hashes.items())).encode()
    if updated or stale or not (out / LIST).exists() or (out / LIST).read_bytes() != listing:
        out.parent.mkdir(parents=True, exist_ok=True)
        stage = Path(tempfile.mkdtemp(dir=out.parent, prefix='.renders-'))
        try:
            if out.exists():
                shutil.copytree(out, stage, dirs_exist_ok=True, copy_function=os.link, symlinks=True)
            else:
                stage.chmod(0o755)
            for path in stale:
                (stage / path).unlink(missing_ok=True)
            for path, data in updated.items():
                (stage / path).parent.mkdir(exist_ok=True)
                palette.save(stage / path, data)
            palette.save(stage / LIST, listing)
            if snapshot(out) != before:
                raise ValueError('output changed during rendering')
            rename_atomic(stage, out, RENAME_EXCHANGE if out.exists() else RENAME_NOREPLACE)
        finally:
            if stage.exists():
                shutil.rmtree(stage)
    if records != prior:
        cache.parent.mkdir(parents=True, exist_ok=True)
        palette.save(cache, json.dumps(records, sort_keys=True).encode())
    print(f'{len(families)} families, {len(updated)} PNGs rendered')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=CANONICAL)
    parser.add_argument('--theme', choices=('light', 'dark', 'contrast'), default='light')
    args = parser.parse_args()
    try:
        executable = shutil.which('rsvg-convert')
        if not executable:
            raise ValueError('rsvg-convert missing. Install with sudo apt install librsvg2-bin')
        render(args.out, args.theme, executable)
        return 0
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as exc:
        print(f'render: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
