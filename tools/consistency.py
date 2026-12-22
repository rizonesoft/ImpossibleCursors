"""Check that the three drawings of an icon look like one icon: margin, outline, colour, centre and size.

    python3 tools/consistency.py                 every family, against icons/exceptions.json
    python3 tools/consistency.py --table         the table of docs/quality/consistency.md, measured now
    python3 tools/consistency.py --sheet <key>   build/icons/<key>.shapes.png, the three outlines side by side

The rules and their limits are explained in docs/icons.md, and measured in docs/quality/consistency.md."""
import argparse
import json
import os
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXCEPTIONS = 'icons/exceptions.json'
SMALL = (16, 24)
MAIN = 256  # px: the main drawing is measured large, where no pixel is a compromise
SOLID = 64  # alpha: from here a pixel counts for the bounds, below it is a shadow or a soft edge
GRID = 32  # both outlines are laid on this grid before they are compared
LIVE = 40 / 48  # the live area of docs/icons.md, as a share of the canvas
OVERLAP = 0.75  # the least two outlines share of what they cover together
SHAPE = (0.8, 1.25)  # the width to height of the small drawing, over that of the main
COLOUR = 30  # levels of 255, in the channel that differs most
CENTRE = 1  # px
SIZE = 0.88  # the least the longer side of the main fills of the live area
SLACK = {'margin': 4, 'outline': 0.01, 'shape': 0.01, 'colour': 0.5, 'centre': 0, 'size': 0.005}  # another rsvg-convert
PARTS = {'margin': ('left', 'top', 'right', 'bottom'), 'outline': ('overlap',), 'shape': ('ratio',),
         'colour': ('red', 'green', 'blue'), 'centre': ('across', 'down'), 'size': ('fill',)}  # each rule, and what it reads
LIMITS = {'margin': 'alpha 0', 'outline': f'at least {OVERLAP}', 'shape': f'{SHAPE[0]} to {SHAPE[1]}',
          'colour': f'at most {COLOUR}', 'centre': f'at most {CENTRE}', 'size': f'at least {SIZE}'}
OWNER = re.compile(r'D\d{2} T\d{2} §[1-9]\d*')


def image(svg, size):
    from PIL import Image
    import check_icons
    return Image.frombytes('RGBA', (size, size), b''.join(check_icons.render(svg, size)))


def box(picture):
    return picture.getchannel('A').point(lambda a: 255 if a >= SOLID else 0).getbbox()


def outline(picture, bounds):
    from PIL import Image
    return picture.getchannel('A').crop(bounds).resize((GRID, GRID), Image.Resampling.BILINEAR).tobytes()


def paint(picture):
    """The mean colour of what is painted, each pixel counted by its alpha."""
    total, sums = 0, [0, 0, 0]
    data = picture.tobytes()
    for i in range(0, len(data), 4):
        alpha = data[i + 3]
        total += alpha
        for k in range(3):
            sums[k] += data[i + k] * alpha
    return [value / total for value in sums]


def edges(picture):
    """The strongest alpha on each side of the canvas."""
    alpha, last = picture.getchannel('A'), picture.width - 1
    sides = (0, 0, 1, last + 1), (0, 0, last + 1, 1), (last, 0, last + 1, last + 1), (0, last, last + 1, last + 1)
    return {side: max(alpha.crop(where).tobytes()) for side, where in zip(PARTS['margin'], sides)}


def measure(main, small):
    """{(rule, size): {part: value}}, from the light drawings: main is an SVG, small maps 16 and 24 to theirs."""
    big = image(main, MAIN)
    bounds = box(big)
    if not bounds:
        raise ValueError('the main drawing paints nothing')
    width, height = bounds[2] - bounds[0], bounds[3] - bounds[1]
    values = {('size', None): {'fill': max(width, height) / MAIN / LIVE}}
    whole, tone = outline(big, bounds), paint(big)
    for size, svg in small.items():
        picture = image(svg, size)
        own = box(picture)
        if not own:
            raise ValueError(f'the {size} px drawing paints nothing')
        shape = outline(picture, own)
        values['margin', size] = edges(picture)
        values['outline', size] = {'overlap': sum(map(min, shape, whole)) / sum(map(max, shape, whole))}
        values['shape', size] = {'ratio': (own[2] - own[0]) / (own[3] - own[1]) / (width / height)}
        values['colour', size] = {part: a - b for part, a, b in zip(PARTS['colour'], paint(picture), tone)}
        values['centre', size] = {'across': (own[0] + own[2] - size) / 2, 'down': (own[1] + own[3] - size) / 2}
    return values


def excess(rule, value):
    """How far one part is beyond its limit, and to which side. It keeps the rule at 0 or less."""
    if rule == 'margin':
        return value, 1
    if rule == 'outline':
        return OVERLAP - value, -1
    if rule == 'size':
        return SIZE - value, -1
    if rule == 'shape':
        return max((SHAPE[0] - value, -1), (value - SHAPE[1], 1))
    return abs(value) - {'colour': COLOUR, 'centre': CENTRE}[rule], 1 if value > 0 else -1


def worst(rule, value):
    """(excess, part) of the part that is furthest out, or closest to it."""
    return max((excess(rule, number)[0], part) for part, number in value.items())


def exceptions(raw):
    """{(icon, rule, size): record}. Every record is judged, also those of icons that are not measured now."""
    records, found = json.loads(raw), {}
    if not isinstance(records, list):
        raise ValueError(f'{EXCEPTIONS}: holds one list of records')
    for record in records:
        if not isinstance(record, dict) or record.keys() != {'icon', 'rule', 'size', 'value', 'owner', 'reason'}:
            raise ValueError(f'{EXCEPTIONS}: a record has exactly icon, rule, size, value, owner and reason: {record}')
        icon, rule, size, value = (record[key] for key in ('icon', 'rule', 'size', 'value'))
        label = f'{EXCEPTIONS}: {icon}, {rule}'
        if not isinstance(icon, str) or rule not in PARTS or size not in ((None,) if rule == 'size' else SMALL):
            raise ValueError(f'{label}: unknown rule or size')
        if not isinstance(value, dict) or not value or not value.keys() <= set(PARTS[rule]) \
                or any(type(number) not in (int, float) or not excess(rule, number)[0] > 0 for number in value.values()):
            raise ValueError(f'{label}: the value names each part beyond the limit with its measured number')
        if not isinstance(record['owner'], str) or not OWNER.fullmatch(record['owner']):
            raise ValueError(f'{label}: the owner is a section, such as D06 T02 §17')
        if not isinstance(record['reason'], str) or not record['reason'].strip():
            raise ValueError(f'{label}: the reason is empty')
        if (icon, rule, size) in found:
            raise ValueError(f'{label}: named twice')
        found[icon, rule, size] = record
    return found


def problems(icon, values, accepted):
    """Each part that breaks a rule without an exception or got worse than its exception, and each record that no
    drawing needs any more."""
    for (rule, size), value in values.items():
        at = f'consistency: {icon}: {rule}' + (f' at {size} px' if size else '')
        record = accepted.get((icon, rule, size))
        beyond = {part: excess(rule, number) for part, number in value.items() if excess(rule, number)[0] > 0}
        if record and not beyond:
            yield f'{at}: keeps the rule now, so remove its record from {EXCEPTIONS}'
        for part, (out, side) in beyond.items():
            shown = f'{at}: {part} {value[part]:.4g}, where the limit is {LIMITS[rule]}'
            if not record:
                yield shown
                continue
            held = excess(rule, record['value'][part]) if part in record['value'] else (0, side)
            if held[1] != side or out > held[0] + SLACK[rule]:
                yield f'{shown}, worse than {EXCEPTIONS} accepts'


def strays(icons, accepted):
    """Records of icons that do not exist."""
    return [f'{EXCEPTIONS}: {icon}: no such icon' for icon in sorted({icon for icon, _, _ in accepted} - set(icons))]


def inventory(icons, names):
    """Families without one of their drawings, and drawings without a family. names are paths below icons/."""
    wanted = {('apps/' if icon.startswith('app_') else 'src/') + icon.removeprefix('app_') + end + '.svg'
              for icon in icons for end in ('', *(f'.{size}' for size in SMALL))}
    return [f'consistency: icons/{name}: ' + ('missing' if name in wanted else 'belongs to no icon of icons/status.json')
            for name in sorted(wanted ^ set(names))]


def family(icon, read):
    """measure() for one icon; read(name) gives a drawing, for example read('clock.16.svg')."""
    name = icon.removeprefix('app_')
    return measure(read(f'{name}.svg'), {size: read(f'{name}.{size}.svg') for size in SMALL})


def source(icon, root=ROOT):
    folder = root / ('icons/apps' if icon.startswith('app_') else 'icons/src')
    return lambda name: (folder / name).read_text(encoding='utf-8')


def sheet(icon, target, root=ROOT):
    """The three outlines at one size, over the three drawings, so that a change of shape shows at a glance."""
    from PIL import Image
    read, side, gap = source(icon, root), 384, 24
    name = icon.removeprefix('app_')
    canvas = Image.new('RGB', (3 * side + 4 * gap, 2 * side + 3 * gap), '#F3F3F3')
    for column, size in enumerate((*SMALL, MAIN)):
        picture = image(read(f'{name}.svg' if size == MAIN else f'{name}.{size}.svg'), size)
        big = picture.resize((side, side), Image.Resampling.LANCZOS if size == MAIN else Image.Resampling.NEAREST)
        x = gap + column * (side + gap)
        canvas.paste(big, (x, gap), big)
        canvas.paste('#202020', (x, 2 * gap + side), big.getchannel('A'))
    partial = None
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=target.parent, prefix=f'.{target.name}.', delete=False) as stream:
            partial = Path(stream.name)
            canvas.save(stream, 'PNG')
        os.replace(partial, target)
    except OSError as error:
        raise ValueError(f'{target}: not written, and an earlier picture is unchanged: {error}') from error
    finally:
        if partial:
            partial.unlink(missing_ok=True)


def table(measured):
    """The rows of docs/quality/consistency.md: for each rule and size, how many are outside and which come close."""
    yield '| Rule | Limit | Outside | Farthest | Nearest outside | Nearest inside |'
    yield '| --- | --- | --- | --- | --- | --- |'
    for rule in PARTS:
        for size in (None,) if rule == 'size' else SMALL:
            rows = sorted(((*worst(rule, values[rule, size]), icon) for icon, values in measured.items()), reverse=True)
            count = sum(row[0] > 0 for row in rows)
            cells = [f'{icon}, {part} {measured[icon][rule, size][part]:.3f}'.replace('.000', '') if row else 'none'
                     for row in (rows[0] if count else None, rows[count - 1] if count else None, *(rows[count:count + 1] or [None]))
                     for _, part, icon in [row or (0, '', '')]]
            yield f"| {rule}{f' at {size} px' if size else ''} | {LIMITS[rule]} | {count} | {' | '.join(cells)} |"


def main(argv=None, root=ROOT):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--table', action='store_true')
    mode.add_argument('--sheet', metavar='KEY')
    args = parser.parse_args(argv)
    icons = json.loads((root / 'icons/status.json').read_text(encoding='utf-8'))
    try:
        if args.sheet:
            if args.sheet not in icons:
                raise ValueError(f'{args.sheet}: no such icon')
            target = root / f'build/icons/{args.sheet}.shapes.png'
            sheet(args.sheet, target, root)
            print(target)
            return 0
        names = [f'{path.parent.name}/{path.name}' for folder in ('apps', 'src') for path in (root / 'icons' / folder).glob('*.svg')]
        if gone := inventory(icons, names):
            print(*gone, sep='\n')
            return 1
        measured = {icon: family(icon, source(icon, root)) for icon in sorted(icons)}
        if args.table:
            print(*table(measured), sep='\n')
            return 0
        accepted = exceptions((root / EXCEPTIONS).read_bytes())
        found = strays(icons, accepted)
        found += [line for icon, values in measured.items() for line in problems(icon, values, accepted)]
    except (OSError, ValueError) as error:
        print(f'consistency: {error}', file=sys.stderr)
        return 1
    print(*found, f'consistency: {len(measured)} icons, {len(accepted)} exceptions, {len(found)} problems', sep='\n')
    return int(bool(found))


if __name__ == '__main__':
    sys.exit(main())
