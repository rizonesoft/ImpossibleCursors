"""Inspect shipped Xcursor pixels at native resolution on both desktop grounds."""
import argparse
import csv
import hashlib
import io
import json
import re
import struct
from pathlib import Path
from time import perf_counter

from pack_inputs import CURSOR_ALIASES, REVIEWS, own_names
from PIL import Image, ImageChops, ImageDraw
from xcursor import SIZES, scale

from pack import publish

ROOT = Path(__file__).resolve().parents[1]
LOOP_FRAMES = 24
GROUNDS = ('#F3F3F3', '#202020')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def frames(data, drawing, hotspot, pixel_centre=False):
    count = LOOP_FRAMES if drawing in ('wait', 'progress') else 1
    require(struct.unpack_from('<4sIII', data) == (b'Xcur', 16, 65536, 5*count), drawing)
    for group, size in enumerate(SIZES):
        seen = set()
        for i in range(count):
            kind, nominal, offset = struct.unpack_from('<III', data, 16 + 12*(group*count+i))
            require((kind, nominal) == (0xfffd0002, size), f'{drawing} {size} table')
            x, y = (scale(v, size, pixel_centre) for v in hotspot)
            delay = 30 if count > 1 else 0
            header = struct.unpack_from('<9I', data, offset)
            require(header == (36, kind, size, 1, size, size, x, y, delay), f'{drawing} {size} frame {i}')
            pixels = data[offset+36:offset+36+size*size*4]
            require(pixels not in seen, f'{drawing} {size} repeated frame {i}')
            seen.add(pixels)
            image = Image.frombytes('RGBa', (size, size), pixels, 'raw', 'BGRa').convert('RGBA')
            yield size, i, x, y, delay, image


def inspect(root, theme, destination, *, extremes=False, aliases=CURSOR_ALIASES):
    base = root / 'cursors'
    names = json.loads((base / 'names.json').read_bytes())
    # Fingerprint of the reviewed mapping at 435dd72, also usable from a source archive.
    mapping = hashlib.sha256((base / 'names.json').read_bytes()).hexdigest()
    require(mapping == aliases,
            'cursor alias map changed')
    names = own_names(root, theme, names)
    folder = base / theme
    info = json.loads((folder / 'src/hotspots.json').read_bytes())
    hotspots = info['hotspots']
    drawings = {}
    for alias, drawing in sorted(names.items()):
        data = (folder / 'xcursor' / alias).read_bytes()
        require(drawings.setdefault(drawing, data) == data, f'{alias}: alias differs from {drawing}')
    require(set(drawings) == set(hotspots) == set(names.values()), 'incomplete drawing inventory')
    count = len(drawings) + 2*(LOOP_FRAMES - 1)     # two of them move
    rows = (count + 5) // 6
    sheets = {size: Image.new('RGB', (12*104, rows*120)) for size in SIZES} if destination else {}
    report = io.StringIO()
    writer = csv.writer(report, lineterminator='\n')
    writer.writerow(('drawing', 'size', 'frame', 'x', 'y', 'ms', 'ground', 'clearance', 'peak_delta',
                     'solid_pixels', 'partial_pixels', 'rgb_sha256', 'result'))
    row = 0
    for drawing, data in sorted(drawings.items()):
        for size, i, x, y, delay, image in frames(
                data, drawing, hotspots[drawing], drawing in info.get('pixel_centres', [])):
            alpha = image.getchannel('A')
            bounds = alpha.getbbox()
            require(bounds, f'{drawing} {size} frame {i} blank on both grounds')
            left, top, right, bottom = bounds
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
                if not destination:
                    continue
                index = row + i
                side = GROUNDS.index(ground)
                col = index % 6 + 6 * side
                grounds = ('#FFFFFF', '#000000') if extremes else GROUNDS
                if extremes:
                    tile = Image.new('RGB', image.size, grounds[side])
                    flat = Image.composite(image.convert('RGB'), tile, alpha)
                a, b = col * 104, index // 6 * 120
                sheet = sheets[size]
                sheet.paste(grounds[side], (a, b, a+104, b+120))
                sheet.paste(flat, (a+(104-size)//2, b+(96-size)//2))
                ImageDraw.Draw(sheet).text((a+3, b+99), f'{drawing} {i:02}', fill=grounds[1-side])
        row += i + 1
    require(row == count, f'expected {count} frames per size')
    if destination:
        destination = destination.absolute()
        require(destination.resolve() == destination, 'linked sheet directory')
        for size, sheet in sheets.items():
            path = destination / f'{theme}-{size}.png'
            require(not path.is_symlink(), f'linked sheet {path}')
            png = io.BytesIO()
            sheet.save(png, format='PNG')
            publish(path, png.getvalue())
    return report.getvalue()


def verify_record(theme, evidence, record, *, section=""):
    require(hashlib.sha256(evidence.encode()).hexdigest() in record, 'report does not match measurements')
    if theme in REVIEWS:
        names = {row['drawing'] for row in csv.DictReader(io.StringIO(evidence))}
        from markdown_it import MarkdownIt
        label = 'Mac' if theme == 'mac' else theme
        reviewed = []
        verdict_table = False
        cells = None
        parser = MarkdownIt('commonmark').enable('table')
        tokens = parser.parse(record)
        if theme != 'windows-11':
            scope = 'Verdicts cover #FFFFFF, #000000, #F3F3F3 and #202020.'
            require(any(token.type == 'inline' and token.level == 1 and token.content == scope
                        and tokens[i-1].type == 'paragraph_open' for i, token in enumerate(tokens)),
                    f'missing {label} visual verdict backgrounds')

        def decisions(document):
            # Only the initial contiguous records are authoritative. Review prose can
            # contain examples, quoted proposals and HTML enclosing Markdown.
            prefix = '## Approved cursor exception for '
            result = {}
            document = document.rstrip('\n') + '\n'
            while document.startswith(prefix):
                entry, end, document = document.partition('\n```\n')
                name, _, content = entry[len(prefix):].partition('\n')
                before, start, fields = content.lstrip('\n').partition('```cursor-approval\n')
                require(end and start and not before and name in names and name not in result,
                        'invalid or duplicate section exception')
                result[name] = fields
                document = document.lstrip('\n')
            return result

        approved = decisions(record)
        exceptions = {}
        for token in tokens:
            if token.type == 'table_open':
                verdict_table = False
            elif token.type == 'tr_open':
                cells = []
            elif token.type == 'inline' and cells is not None:
                cells.append(token.content.strip())
            elif token.type == 'tr_close':
                if verdict_table:
                    require(len(cells) == 3 and cells[1] in ('Pass', 'Fixed', 'Owner-approved exception')
                            and cells[2], f'unresolved {label} visual result for {cells[0]}')
                    if cells[0] in ('wait', 'progress'):
                        require('23 to 00' in cells[2], f'missing visual seam result for {cells[0]}')
                    if cells[1] == 'Owner-approved exception':
                        note = approved.get(cells[0], "")
                        match = re.fullmatch(
                            r'Rule=(\S.*)\nRevision=([0-9a-f]{40})\nImpact=(\S.*)\nDecision=Owner approved (\S.*)', note)
                        require(match, f'missing or incomplete owner exception for {cells[0]}')
                        require(decisions(section) == approved,
                                f'missing or conflicting section decision for {cells[0]}')
                        exceptions[cells[0]] = match[2]
                    reviewed.append(cells[0])
                elif cells[:2] == ['Drawing', 'Verdict']:
                    verdict_table = True
                cells = None
        require(sorted(reviewed) == sorted(names), f'missing or duplicate {label} visual results')
        require(approved.keys() == exceptions.keys(), "unused exception record")
        return exceptions


def verify(root, theme, evidence):
    directory = root / 'docs/quality'
    require((directory / f'{theme}.csv').read_text() == evidence, 'missing or stale frame measurements')
    review = root / REVIEWS[theme]
    section = review.read_text() if review.is_file() else ''
    return verify_record(theme, evidence, (directory / f'{theme}.md').read_text(), section=section)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('theme', choices=list(REVIEWS))
    parser.add_argument('--sheets', type=Path)
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--extremes', action='store_true', help='show white and black in the sheets')
    args = parser.parse_args()
    if args.extremes and not args.sheets:
        parser.error('--extremes requires --sheets')
    start = perf_counter()
    try:
        evidence = inspect(ROOT, args.theme, args.sheets, extremes=args.extremes)
        if args.check:
            import cursors     # it reads this file's neighbours, and only this command needs it
            cursors.finished(ROOT, args.theme)
            verify(ROOT, args.theme, evidence)
            print(f'{args.theme}: {len(evidence.splitlines()) - 1} views verified in {perf_counter()-start:.3f}s')
        else:
            print(evidence, end='')
    except (OSError, ValueError, struct.error) as error:
        parser.exit(1, f'cursor quality: {error}\n')
