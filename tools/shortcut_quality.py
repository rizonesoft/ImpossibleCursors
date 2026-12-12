"""Build boot ICOs or verify each native frame and the pinned OS handoff."""
import argparse
import io
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import time

from PIL import Image

if __package__:
    from . import os_identity_quality as qa
else:
    import os_identity_quality as qa

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT/'identity/shortcuts'
REPORT = ROOT/'docs/quality/shortcuts.md'
BASE = '90078395e50ab8ef0c86edd5ca6c38c9d47d0f2b'
NAMES = ('boot-tcg', 'boot-vbox', 'boot-whpx')
SIZES = (16,24,32,48,64,256)
FILES = [name+ext for name in NAMES for ext in ('.svg','.ico')]
BADGE = b'<g id="badge-'
ENTRY = struct.Struct('<4B2H2I')
HEADER = struct.pack('<3H', 0, 1, len(SIZES))


def render(svg, size):
    return subprocess.check_output(['rsvg-convert', '-w', str(size), '-h', str(size)], input=svg)


def encode(pngs):
    directory = bytearray(HEADER)
    offset = len(HEADER) + len(SIZES)*ENTRY.size
    for n, data in zip(SIZES, pngs, strict=True):
        directory.extend(ENTRY.pack(n%256,n%256,0,0,1,32,len(data),offset))
        offset += len(data)
    return bytes(directory) + b''.join(pngs)


def frames(data, name):
    qa.require(data.startswith(HEADER), f'{name}: ICO header')
    offset = len(HEADER) + len(SIZES)*ENTRY.size
    qa.require(len(data) >= offset, f'{name}: truncated directory')
    for i,n in enumerate(SIZES):
        label = f'{name}/{n}'
        *fields,length,start = ENTRY.unpack_from(data,len(HEADER)+i*ENTRY.size)
        qa.require(fields == [n%256,n%256,0,0,1,32] and start == offset
                   and 0 < length <= len(data)-start, f'{label}: ICO directory')
        offset += length
        payload = data[start:offset]
        try:
            with Image.open(io.BytesIO(payload), formats=['PNG']) as image:
                qa.require(image.size == (n,n) and image.mode == 'RGBA' and not image.is_animated, label)
                image.load()
                yield n, image.copy()
        except (OSError, SyntaxError) as error:
            raise ValueError(f'{label}: {error}') from error
    qa.require(offset == len(data), f'{name}: trailing bytes')


def build(folder):
    for name in NAMES:
        svg = (folder/f'{name}.svg').read_bytes()
        data = encode([render(svg,n) for n in SIZES])
        path = folder/f'{name}.ico'
        if not path.exists() or path.read_bytes() != data:
            with tempfile.TemporaryDirectory(dir=folder) as tmp:
                staged = Path(tmp)/path.name
                staged.write_bytes(data)
                staged.replace(path)


def inventory(folder):
    qa.require(sorted(p.name for p in folder.iterdir()) == sorted(FILES), f'{folder}: expected {FILES}')
    return {path:(folder/path).read_bytes() for path in FILES}


def inspect(assets, folder=None):
    views = {}
    if folder:
        folder.mkdir(parents=True)
    for name in NAMES:
        for n, image in frames(assets[name+'.ico'], name):
            for mode, ground in qa.GROUNDS.items():
                key = f'{name}/{n}/{mode}'
                flat = qa.composite(image, ground)
                if folder:
                    flat.save(folder/(key.replace('/','_')+'.png'))
                views[key] = dict(rgb=qa.digest(flat.tobytes()), gaps=qa.gaps(image),
                                  bounds=list(image.getbbox()), solid=image.getchannel('A').histogram()[255])
    return views


def validate_sources(assets, logo, original):
    prefix = logo.removesuffix(b'\n').removesuffix(b'</svg>')
    for name in NAMES:
        path = name+'.svg'
        _, marker, badge = original[path].partition(BADGE)
        qa.require(marker and badge.startswith(name.encode()+b'"') and
                   assets[path] == prefix + marker + badge, f'{path}: logo or pinned badge changed')


def replay(assets, original, folder):
    for name in NAMES:
        for n, image in frames(original[name+'.ico'], name):
            png = render(original[name+'.svg'], n)
            qa.require(Image.open(io.BytesIO(png)).tobytes() == image.tobytes(), f'original {name}/{n}')
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp)/'resources/brand/shortcuts'
        target.mkdir(parents=True)
        for stage, bundle in [('original',original), ('staged',assets), ('restored',original)]:
            for path, data in bundle.items():
                (target/path).write_bytes(data)
            actual = inventory(target)
            qa.verify_files(target, bundle, stage)
            if stage == 'staged':
                for name in NAMES:
                    (target/(name+'.ico')).unlink()
                build(target)
                rebuilt = inventory(target)
                for name in NAMES:
                    path = name+'.ico'
                    for (n,a),(_,b) in zip(frames(actual[path],name), frames(rebuilt[path],name), strict=True):
                        qa.require(a.tobytes() == b.tobytes(), f'{name}/{n}: stale frame')
                qa.verify_files(target, assets, 'rebuild')
                build(target)
                qa.verify_files(target, rebuilt, 'repeat')
    return inspect(original, folder/'before' if folder else None)


def verify_views(expected, views):
    for key, row in views.items():
        qa.require(expected.get(key) == row, f'{key}: stale or missing observation')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--build', action='store_true')
    mode.add_argument('--check', action='store_true')
    mode.add_argument('--measure', action='store_true')
    parser.add_argument('--render', action='store_true')
    parser.add_argument('--previews', type=Path)
    args = parser.parse_args()
    start = time.monotonic()
    if args.build:
        qa.require(not args.render and not args.previews, 'use --build alone')
        build(ART)
        return
    assets = inventory(ART)
    original = {p:qa.pinned(ROOT,BASE,'identity/shortcuts/'+p) for p in FILES}
    validate_sources(assets, (ART.parent/'logo.svg').read_bytes(), original)
    with qa.previews(args.previews) as folder:
        views = inspect(assets, folder)
        if args.render:
            checkout = subprocess.check_output([sys.executable,ROOT/'tools/os_probe.py','locate'],text=True).strip()
            for path in FILES:
                qa.require(original[path] == qa.pinned(checkout,qa.OS,'resources/brand/shortcuts/'+path),path)
            before = replay(assets, original, folder)
        else:
            before = inspect(original)
        for key,row in views.items():
            qa.require(before[key]['gaps'] and not row['gaps'], f'{key}: ribbon join')
            name,size,ground = key.split('/')
            row.update(original=before[key], verdict='limited detail' if size in ('16','24') else 'keep',
                       observation=NOTES[name][SIZES.index(int(size))] + ' ' + GROUNDS[ground])
        record = dict(files={k:qa.digest(v) for k,v in assets.items()}, views=views,
                      report=qa.digest(REPORT.read_bytes()))
        if args.check:
            saved = json.loads(REPORT.with_suffix('.json').read_bytes())
            verify_views(saved['views'], views)
            qa.require(saved == record, 'stale inventory or report')
        else:
            print(json.dumps(record,indent=2))
    print(f'{len(views)} views in {time.monotonic()-start:.3f}s',file=sys.stderr)


GROUNDS = {'light':'White rim soft against light, coloured edge distinct.',
           'dark':'White rim distinct against dark, lower blue fold quieter.'}
NOTES = {
    'boot-tcg': ['Green dot with pale centre, pins merge.', 'Chip square emerges, pins crowd.',
                 'Chip centre separate, short pins.', 'All four banks of pins legible.',
                 'Square core and even pins.', 'Crisp core, even pin spacing and rounded stroke ends.'],
    'boot-vbox': ['Purple disc, cube faces merge.', 'Outline visible, thin face joins.',
                  'Three faces resolve.', 'Clear ridge and aligned vertical.',
                  'Balanced sides and even edges.', 'Smooth joins, separate faces and consistent border.'],
    'boot-whpx': ['Amber spot, soft bolt tips.', 'Bolt visible, short middle step.',
                  'Both tips distinguishable.', 'Clean diagonal and notch.',
                  'Even clearance around tapered bolt.', 'Sharp tips, centered bolt and uninterrupted outline.'],
}


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError) as error:
        sys.exit(str(error))
