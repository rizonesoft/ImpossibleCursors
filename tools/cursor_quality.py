"""Inspect shipped Xcursor pixels at native resolution on both desktop grounds."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import struct
import subprocess
from time import perf_counter

from PIL import Image, ImageChops, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
SIZES = (24, 32, 48, 64, 96)
GROUNDS = ('#F3F3F3', '#202020')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def frames(data, drawing, hotspot):
    count = 12 if drawing in ('wait', 'progress') else 1
    require(struct.unpack_from('<4sIII', data) == (b'Xcur', 16, 65536, 5*count), drawing)
    for group, size in enumerate(SIZES):
        seen = set()
        for i in range(count):
            kind, nominal, offset = struct.unpack_from('<III', data, 16 + 12*(group*count+i))
            require((kind, nominal) == (0xfffd0002, size), f'{drawing} {size} table')
            x, y = ((v*size+16)//32 for v in hotspot)
            delay = 60 if count == 12 else 0
            header = struct.unpack_from('<9I', data, offset)
            require(header == (36, kind, size, 1, size, size, x, y, delay), f'{drawing} {size} frame {i}')
            pixels = data[offset+36:offset+36+size*size*4]
            require(pixels not in seen, f'{drawing} {size} repeated frame {i}')
            seen.add(pixels)
            image = Image.frombytes('RGBa', (size, size), pixels, 'raw', 'BGRa').convert('RGBA')
            yield size, i, x, y, delay, image


def inspect(root, theme, destination):
    base = root / 'cursors'
    names = json.loads((base / 'names.json').read_bytes())
    original = subprocess.check_output(['git', 'show', '7fb01f6:cursors/names.json'], cwd=root)
    require(names == json.loads(original) and len(names) == 59, 'cursor alias map changed')
    folder = base / theme
    hotspots = json.loads((folder / 'src/hotspots.json').read_bytes())['hotspots']
    drawings = {}
    for alias, drawing in sorted(names.items()):
        data = (folder / 'xcursor' / alias).read_bytes()
        require(drawings.setdefault(drawing, data) == data, f'{alias}: alias differs from {drawing}')
    require(set(drawings) == set(hotspots) and len(drawings) == 25, 'incomplete drawing inventory')
    sheets = {size: Image.new('RGB', (12*104, 8*120)) for size in SIZES}
    report = io.StringIO()
    writer = csv.writer(report, lineterminator='\n')
    writer.writerow(('drawing', 'size', 'frame', 'x', 'y', 'ms', 'ground', 'clearance', 'peak_delta',
                     'solid_pixels', 'partial_pixels', 'rgb_sha256', 'result'))
    row = 0
    for drawing, data in sorted(drawings.items()):
        for size, i, x, y, delay, image in frames(data, drawing, hotspots[drawing]):
            alpha = image.getchannel('A')
            left, top, right, bottom = alpha.getbbox()
            clearance = min(left, top, size-right, size-bottom)
            histogram = alpha.histogram()
            for ground in GROUNDS:
                tile = Image.new('RGB', image.size, ground)
                flat = Image.composite(image.convert('RGB'), tile, alpha)
                diff = ImageChops.difference(flat, tile).convert('L')
                peak = diff.getextrema()[1]
                require(peak > 0, f'{drawing} {size} invisible on {ground}')
                writer.writerow((drawing, size, i, x, y, delay, ground, clearance, peak,
                                 histogram[255], sum(histogram[1:255]),
                                 hashlib.sha256(flat.tobytes()).hexdigest(), 'pass'))
                index = row + i
                col = index % 6 + 6 * GROUNDS.index(ground)
                a, b = col * 104, index // 6 * 120
                sheet = sheets[size]
                sheet.paste(ground, (a, b, a+104, b+120))
                sheet.paste(flat, (a+(104-size)//2, b+(96-size)//2))
                ImageDraw.Draw(sheet).text((a+3, b+99), f'{drawing} {i:02}', fill=GROUNDS[1-GROUNDS.index(ground)])
        row += 12 if delay else 1
    require(row == 47, 'expected 47 frames per size')
    if destination:
        destination.mkdir(parents=True, exist_ok=True)
        for size, sheet in sheets.items():
            sheet.save(destination / f'{theme}-{size}.png')
    return report.getvalue()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('theme', choices=['windows-11', 'mac'])
    parser.add_argument('--sheets', type=Path)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    start = perf_counter()
    try:
        evidence = inspect(ROOT, args.theme, args.sheets)
        if args.check:
            directory = ROOT / 'docs/quality'
            require((directory / f'{args.theme}.csv').read_text() == evidence, 'missing or stale frame measurements')
            record = (directory / f'{args.theme}.md').read_text()
            require(hashlib.sha256(evidence.encode()).hexdigest() in record, 'report does not match measurements')
            print(f'{args.theme}: 470 views verified in {perf_counter()-start:.3f}s')
        else:
            print(evidence, end='')
    except (OSError, ValueError, struct.error) as error:
        parser.exit(1, f'cursor quality: {error}\n')
