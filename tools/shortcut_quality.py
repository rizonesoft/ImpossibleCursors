"""Build boot ICOs or verify each native frame and the pinned OS handoff."""
import argparse
import io
import json
import os
import stat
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
    return subprocess.check_output(['rsvg-convert', '-w', str(size), '-h', str(size)], input=qa.light_svg(svg))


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


def read(path):
    limit = 1024*1024
    try:
        with open(path, 'rb', opener=lambda p,flags: os.open(p,flags|os.O_NOFOLLOW|os.O_NONBLOCK)) as stream:
            qa.require(stat.S_ISREG(os.fstat(stream.fileno()).st_mode), f'{path}: not a regular file')
            data = stream.read(limit+1)
    except OSError as error:
        raise ValueError(f'{path}: {error}') from error
    qa.require(len(data) <= limit, f'{path}: too large')
    return data


def build(folder):
    record = REPORT.with_suffix('.json')
    baseline = json.loads(read(record)) if record.exists() else {}
    known = baseline.get('files', {})
    for name in NAMES:
        svg = read(folder/f'{name}.svg')
        path = folder/f'{name}.ico'
        previous = read(path) if path.exists() or path.is_symlink() else None
        if (previous and qa.digest(previous) == known.get(path.name)
                and qa.digest(svg) == known.get(name+'.svg')
                and qa.digest(qa.light_svg(svg)) == baseline.get('resolved', {}).get(name+'.svg')):
            continue
        data = encode([render(svg,n) for n in SIZES])
        if previous != data:
            with tempfile.TemporaryDirectory(dir=folder) as tmp:
                staged = Path(tmp)/path.name
                staged.write_bytes(data)
                staged.replace(path)


def inventory(folder):
    qa.require(sorted(p.name for p in folder.iterdir()) == sorted(FILES), f'{folder}: expected {FILES}')
    return {path:read(folder/path) for path in FILES}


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


def badge_only(svg):
    # Retain inherited styles and root geometry, omit only the painted ribbons.
    start = svg.index(b'<g transform=')
    return svg[:start] + svg[svg.index(BADGE):]


def validate_sources(assets, logo, original):
    prefix = qa.light_svg(logo).removesuffix(b'\n').removesuffix(b'</svg>')
    for name in NAMES:
        path = name+'.svg'
        _, marker, badge = original[path].partition(BADGE)
        qa.require(marker and badge.startswith(name.encode()+b'"') and
                   qa.light_svg(assets[path]) == prefix + marker + badge, f'{path}: logo or pinned badge changed')

        for n in SIZES:
            qa.require(render(badge_only(assets[path]),n) == render(badge_only(original[path]),n),
                       f'{path}/{n}: badge paint changed')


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
                for name in NAMES:
                    (target/(name+'.ico')).unlink()
                build(target)
                qa.verify_files(target, rebuilt, 'repeat')
    return inspect(original, folder/'before' if folder else None)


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
    logo = read(ART.parent/'logo.svg')
    with qa.previews(args.previews) as folder:
        views = inspect(assets, folder)
        if args.render:
            original = {p:qa.pinned(ROOT,BASE,'identity/shortcuts/'+p) for p in FILES}
            validate_sources(assets, logo, original)
            before = replay(assets, original, folder)
        files = {k:qa.digest(v) for k,v in assets.items()}
        resolved = {k:qa.digest(qa.light_svg(v)) for k,v in assets.items() if k.endswith('.svg')}
        if args.check:
            saved = json.loads(read(REPORT.with_suffix('.json')))
            for key, row in views.items():
                qa.require(not row['gaps'], f'{key}: ribbon join')
                recorded = saved['views'].get(key,{})
                if args.render:
                    qa.require(before[key]['gaps'] and recorded.get('original') == before[key], key)
                qa.require(all(recorded.get(k) == v for k,v in row.items()), f'{key}: stale observation')
                qa.require(recorded.get('verdict') == ('limited detail' if key.split('/')[1] in ('16','24')
                           else 'keep') and recorded.get('observation'), f'{key}: verdict')
            qa.require(resolved == saved.get('resolved'), 'stale resolved shortcut')
            qa.require(files == saved['files'] and qa.digest(logo) == saved['logo'], 'stale inventory')
            report = read(REPORT)
            lock = qa.digest(json.dumps(saved['views'],sort_keys=True).encode())
            qa.require(set(saved['views']) == set(views) and lock.encode() in report, 'unreviewed observations')
            qa.require(qa.digest(report) == saved['report'], 'stale report')
        else:
            if args.render:
                for key,row in views.items():
                    row['original'] = before[key]
            print(json.dumps(dict(files=files, resolved=resolved, logo=qa.digest(logo), views=views),indent=2))
        if args.render:
            checkout = subprocess.check_output([sys.executable,ROOT/'tools/os_probe.py','locate'],text=True).strip()
            for path in FILES:
                qa.require(original[path] == qa.pinned(checkout,qa.OS,'resources/brand/shortcuts/'+path),path)
    print(f'{len(views)} views in {time.monotonic()-start:.3f}s',file=sys.stderr)


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError) as error:
        sys.exit(str(error))
