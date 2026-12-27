"""Render the native PNG previews of a drawn cursor theme, with the click point and delay of every frame."""
import argparse
import io
import json
import os
import shutil
import subprocess
import sys
from hashlib import sha256
from pathlib import Path

import safe_files
import pack
import pack_inputs
from safe_files import anchored, checked, digest, render_lock, verify_parent
from PIL import Image
from preview_stage import (check_cursor_links, cursor_previous, expire_publication, publish, recover_cursor_links,
                           snapshot)
from supervised import supervised
from xcursor import SIZES

import contract


def renderer_key(executable):
    """Include dynamically linked rasterizer and encoder libraries in the cache key."""
    binary = Path(executable)
    contents = binary.read_bytes()
    key = sha256(contents)
    linked = False
    ldd = shutil.which('ldd', path=os.defpath)
    if not contents.startswith(b'\x7fELF'):
        return None
    if ldd:
        try:
            dependencies = supervised([ldd, str(binary)], b'', 15)
        except ValueError:
            return None
        for line in dependencies.splitlines():
            path = line.partition(b'=>')[-1].strip().split(b' (0x')[0]
            if path.startswith(b'/'):
                library = Path(os.fsdecode(path))
                key.update(library.read_bytes())
                linked = True
            elif b'=> not found' in line:
                return None
    return key.hexdigest() if linked else None


def convert(executable, source, size, timeout=30):
    png = supervised([executable, '-w', str(size), '-h', str(size)], source, timeout)
    with Image.open(io.BytesIO(png)) as image:
        if image.format != 'PNG' or image.size != (size, size):
            raise ValueError(f'invalid rsvg-convert output at {size}px')
        image.load()
    return png


def cursor_inputs(theme):
    # Refuse links before opening any catalogue, source or palette member.
    checked(safe_files.ROOT / 'build/contract.lock')
    snapshot(checked(safe_files.ROOT / 'cursors'))
    for name in ('LICENSE', 'palette.json', 'catalogue.json'):
        checked(safe_files.ROOT / name)
    names, registered = pack.cursor_catalogue(safe_files.ROOT)
    if theme not in registered or registered[theme]['source'] != 'hand-authored':
        raise ValueError(f'expected a registered drawn cursor theme, got {theme!r}')
    spec, _ = contract.load(safe_files.ROOT)
    return pack.theme_drawings(safe_files.ROOT, theme, pack_inputs.own_names(safe_files.ROOT, theme, names), spec)


def render_cursors(theme, executable):
    with render_lock(safe_files.ROOT):
        drawings = cursor_inputs(theme)
        selected = checked(safe_files.ROOT / 'build/cursors' / theme)
        with anchored(selected, safe_files.ROOT) as out:
            recover_cursor_links(selected, out)
            before = snapshot(out)
            previous, inputs = cursor_previous(selected, out, before)
            if previous:
                expire_publication(out)
            renderer = renderer_key(executable)
            binary = digest(Path(executable).read_bytes())

            def verify():
                if (renderer_key(executable) != renderer or digest(Path(executable).read_bytes()) != binary
                        or cursor_inputs(theme) != drawings):
                    raise ValueError('cursor input changed during rendering, retry')

            outputs, current = {}, {}
            rendered = 0
            for size in SIZES:
                metadata = {}
                for key, drawing in drawings.items():
                    frames = []
                    for index, frame in enumerate(drawing.frames):
                        suffix = f'.{index:02}' if len(drawing.frames) > 1 else ''
                        filename = f'{key}{suffix}.png'
                        path = f'{size}/{filename}'
                        current[path] = [renderer, digest(frame.source)]
                        if renderer and path in previous and inputs.get(path) == current[path]:
                            png = previous[path]
                        else:
                            try:
                                png = convert(executable, frame.source, size)
                                with Image.open(io.BytesIO(png)) as image:
                                    if not image.convert('RGBA').getbbox():
                                        raise ValueError('blank cursor')
                            except (OSError, ValueError, subprocess.TimeoutExpired) as error:
                                raise ValueError(f'{frame.path} at {size}px: {error}') from error
                            rendered += 1
                        outputs[path] = png
                        frames.append({'file': filename, 'delay_ms': frame.delay})
                    metadata[key] = {'hotspot': drawing.position(size), 'frames': frames}
                outputs[f'{size}/frames.json'] = (json.dumps(metadata, indent=2, sort_keys=True) + '\n').encode()
            hashes = {p: digest(data) for p, data in outputs.items()}
            listing = (json.dumps({'inputs': current, 'files': hashes}, sort_keys=True) + '\n').encode()
            if outputs != previous or current != inputs:
                changed = {name: data for name, data in outputs.items() if previous.get(name) != data}
                retained = {name: data for name, data in outputs.items() if name not in changed}
                publish(selected, out, before, changed, listing, verify, retained)
                verify_parent(selected, out)
                check_cursor_links(out, snapshot(out), set())
                expire_publication(out)
            else:
                verify()
                verify_parent(selected, out)
                if snapshot(out) != before:
                    raise ValueError('cursor output changed during rendering')
            print(f'{len(drawings)} cursor drawings, {rendered} PNGs rendered')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--theme', required=True, help='registered drawn cursor theme')
    args = parser.parse_args()
    try:
        executable = shutil.which('rsvg-convert')
        if not executable:
            raise ValueError('rsvg-convert missing. Install with sudo apt install librsvg2-bin')
        render_cursors(args.theme, executable)
        return 0
    except (OSError, ValueError, KeyError, TypeError, contract.ContractError, subprocess.TimeoutExpired) as exc:
        print(f'preview: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
