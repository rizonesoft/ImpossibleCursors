"""Inspect the selected loose Adwaita Xcursor files without rewriting them."""
import argparse
import csv
import hashlib
import io
import json
import os
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import NamedTuple

from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parents[1]
OS = '35688c5f15258083c4db3c31109294e7f51b884b'
SIZES = (24, 32, 48, 64, 96)
GUEST = ('default', 'pointer', 'text', 'fleur', 'sb_v_double_arrow', 'sb_h_double_arrow',
         'bd_double_arrow', 'fd_double_arrow', 'progress', 'crosshair', 'not-allowed')
NOTICE = '51f83b2b4e9ed2beebc9b8eed2ecad29314a58ed8c5184b22ad8f9df703d3ce5'
FILES = '40d278a55b4404c7e4221ec84c1fcfe7c092803327e8e3cd0034a3d229ca96dc'
IMAGE = 0xfffd0002


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def attribution(root):
    notice = (root / 'cursors/COPYING').read_bytes()
    require(sha(notice) == NOTICE, 'cursors/COPYING')
    credits = (root / 'CREDITS.md').read_text()
    credit = [line for line in credits.splitlines(keepends=True) if line.startswith('| Adwaita cursor theme |')]
    require(len(credit) == 1 and sha(credit[0].encode()) ==
            '1d2482bbff951120cc51dd64eec2cb9f87fa0da0c32ca45212184c20cb5215c8', 'CREDITS.md: Adwaita attribution')
    return notice


def inventory(root):
    base = root / 'cursors'
    manifest = json.loads((root / 'pack/manifest.json').read_bytes())
    themes = [t for t in manifest['themes'] if t['name'] == 'linux']
    require(themes == [{'name': 'linux', 'licence': 'cursors/COPYING', 'folder': 'cursors', 'status': 'hand-authored'}],
            'linux theme or licence')
    names = set(json.loads((base / 'names.json').read_bytes()))
    registered = {row['name'] for row in json.loads((base / 'themes.json').read_bytes())['themes']}
    files = {p.name for p in base.iterdir() if p.name not in {'names.json', 'themes.json'}
             and not (p.is_dir() and not p.is_symlink() and p.name in registered)}
    require(files == names | {'COPYING'}, f'cursors: {sorted(files ^ (names | {"COPYING"}))}')
    attribution(root)
    entries = [a for a in manifest['assets'] if Path(a['source']).parent == Path('cursors')]
    require(sorted(a['name'] for a in entries) == sorted(names), 'Adwaita manifest inventory')
    digests = {}
    groups = {}
    for item in sorted(entries, key=lambda a: a['name']):
        name = item['name']
        file = base / name
        require(file.is_file() and not file.is_symlink(), f'cursors/{name}')
        data = file.read_bytes()
        digest = sha(data)
        require(item == {'kind': 'cursor', 'name': name, 'source': f'cursors/{name}', 'sha256': digest,
                             'status': 'hand-authored', 'theme': 'linux', 'sizes': list(SIZES), 'requested_by': []},
                f'cursors/{name}: changed bytes or manifest')
        digests[name] = digest
        groups.setdefault(digest, ([], data))[0].append(name)
    require(sha(json.dumps(digests, sort_keys=True).encode()) == FILES, 'approved Adwaita mapping changed')
    return list(groups.values())


class Frame(NamedTuple):
    size: int
    index: int
    x: int
    y: int
    delay: int
    image: Image.Image


def frames(name, data):
    count = 60 if name in ('wait', 'watch', 'progress') else 1
    require(data[:16] == struct.pack('<4sIII', b'Xcur', 16, 65536, count * 5), name)
    end = 16 + count * 60
    for i in range(count * 5):
        size = SIZES[i // count]
        label = f'cursors/{name} {size} frame {i % count}'
        kind, nominal, pos = struct.unpack_from('<3I', data, 16 + i * 12)
        end_pos = pos + 36 + 4 * size * size
        require((kind, nominal, pos) == (IMAGE, size, end) and end_pos <= len(data), label)
        header = struct.unpack_from('<9I', data, pos)
        x, y, delay = header[-3:]
        require(header[:6] == (36, IMAGE, size, 1, size, size) and x < size and y < size
                and delay == (16 if count == 60 else 50), label)
        image = Image.frombytes('RGBA', (size, size), data[pos+36:end_pos], 'raw', 'BGRA')
        r, g, b, alpha = image.split()
        peak = ImageChops.lighter(ImageChops.lighter(r, g), b)
        require(alpha.getbbox() and not ImageChops.subtract(peak, alpha).getbbox(), label)
        yield Frame(size, i % count, x, y, delay, image)
        end = end_pos
    require(end == len(data), f'{name}: trailing bytes')


def blend(image, ground, guest):
    channels = image.split()
    alpha = channels[3]
    if guest:
        # The pinned driver treats stored channels as straight values.
        pixels = bytes((c*a + ground*(255-a)) // 255
                       for r, g, b, a in struct.iter_unpack('4B', image.tobytes()) for c in (r, g, b))
        return Image.frombytes('RGB', image.size, pixels)
    background = alpha.point([ground*(255-a)//255 for a in range(256)])
    return Image.merge('RGB', tuple(ImageChops.add(c, background) for c in channels[:3]))


FALLBACK = dict(zip(GUEST, (
    (12, 19, 0, 0, 'fb_arrow'), (12, 17, 5, 1, 'fb_hand'), (7, 15, 3, 7, 'fb_text'),
    (15, 15, 7, 7, 'fb_move'), (9, 16, 4, 8, 'fb_resize_ns'), (16, 9, 8, 4, 'fb_resize_ew'),
    (12, 12, 6, 6, 'fb_resize_nwse'), (12, 12, 6, 6, 'fb_resize_nesw'), (11, 16, 5, 8, 'fb_wait'),
    (15, 15, 7, 7, 'fb_crosshair'), (13, 13, 6, 6, 'fb_forbidden')), strict=True))


def selected(folder):
    result = {}
    for name in GUEST:
        try:
            with (folder / name).open('rb') as stream:
                data = stream.read(512 * 1024)
            magic, start, _, count = struct.unpack_from('<4sIII', data)
            require(magic == b'Xcur' and start + 12*count <= len(data), name)
            toc = struct.iter_unpack('<3I', data[start:start+12*count])
            _, _, pos = min((t for t in toc if t[0] == IMAGE), key=lambda t: abs(t[1]-24))
            _, kind, _, _, w, h, x, y, _ = struct.unpack_from('<9I', data, pos)
            end = pos + 36 + 4*w*h
            require(kind == IMAGE and x < w <= 48 and y < h <= 48 and end <= len(data), name)
            result[name] = w, h, x, y, sha(data[pos+36:end])
        except (OSError, ValueError, struct.error):
            result[name] = FALLBACK[name]
    return result


def make_env():
    return {'PATH': os.environ['PATH'], 'LC_ALL': 'C'}


def compile_driver(root, tree, checkout):
    for source in ('include/cursor.h', 'src/kernel/drivers/cursor.c'):
        (tree/Path(source).name).write_bytes(subprocess.check_output(
            ['git', '-C', checkout, 'show', f'{OS}:{source}']))
    for name in ('kernel/types.h', 'gfx.h', 'kernel/fs/vfs.h', 'kernel/mm/pmm.h', 'kernel/mm/heap.h',
                 'kernel/klog.h', 'kernel/drivers/framebuffer.h'):
        header = tree/name
        header.parent.mkdir(parents=True, exist_ok=True)
        header.touch()
    executable = tree/'host'
    subprocess.run(['cc', '-I', tree, root/'tools/adwaita_host.c', '-o', executable],
                   cwd=tree, env=make_env(), check=True)
    return executable


def compare_driver(executable, folder):
    output = io.BytesIO(subprocess.check_output([executable], cwd=folder))
    model = selected(folder)
    for name in GUEST:
        w, h, x, y, fallback = struct.unpack('<5I', output.read(20))
        raw = output.read(w*h*4)
        identity = FALLBACK[name][-1] if fallback else sha(raw)
        require(model[name] == (w, h, x, y, identity), f'{name}: OS selection differs')
        image = Image.frombytes('RGBA', (w, h), raw, 'raw', 'BGRA')
        for ground in (243, 32):
            actual = Image.frombytes('RGB', (w, h), output.read(w*h*4), 'raw', 'BGRX')
            require(actual.tobytes() == blend(image, ground, True).tobytes(), f'{name}: OS blend differs')
    require(not output.read(), 'extra guest shape')
    return model


def guest_check(root):
    checkout = subprocess.check_output([sys.executable, root/'tools/os_probe.py', 'locate'], text=True).strip()
    with tempfile.TemporaryDirectory() as tmp:
        tree = Path(tmp)
        names = [*json.loads((root/'cursors/names.json').read_bytes()), 'COPYING']
        for path in ['Makefile', *[f'resources/cursors/{n}' for n in names]]:
            file = tree / path
            file.parent.mkdir(exist_ok=True, parents=True)
            data = subprocess.check_output(['git', '-C', checkout, 'show', f'{OS}:{path}'])
            if path != 'Makefile':
                expected = bytearray(data)
                # Only the vertical hotspot differs from the pinned OS import.
                if file.name in ('copy', 'no-drop'):
                    for i, frame in enumerate(frames(file.name, data)):
                        pos = struct.unpack_from('<I', data, 24 + 12*i)[0]
                        alpha = frame.image.getchannel('A')
                        tip = next(y for y in range(frame.size) if alpha.getpixel((frame.x, y)) >= 128)
                        struct.pack_into('<I', expected, pos + 28, tip)
                require(expected == (root/'cursors'/file.name).read_bytes(), path)
            file.write_bytes(data)
        subprocess.run(['make', 'sysroot-cursors'], cwd=tree, env=make_env(), check=True)
        folder = tree/'build/sysroot/Impossible/System/Cursors'
        require({f.name for f in folder.iterdir()} - {'.stamp', 'COPYING'} == set(GUEST), 'guest inventory')
        for name in GUEST:
            require((folder/name).read_bytes() == (root/'cursors'/name).read_bytes(), f'guest {name}')
        notice = folder/'COPYING'
        if notice.exists():
            require(sha(notice.read_bytes()) == NOTICE, 'guest COPYING differs')
        else:
            print('OS issue 1797116345912989-447b6a: guest COPYING missing')
        executable = compile_driver(root, tree, checkout)
        good = compare_driver(executable, folder)
        for name in GUEST:
            frame = next(frames(name, (root/'cursors'/name).read_bytes()))
            require(good[name] == (24, 24, frame.x, frame.y, sha(frame.image.tobytes('raw', 'BGRA'))), name)
        with (folder/'progress').open('r+b') as stream:
            stream.truncate(100)
        require(compare_driver(executable, folder) == {**good, 'progress': FALLBACK['progress']}, 'guest fallback')
        empty = tree/'empty'
        empty.mkdir()
        require(compare_driver(executable, empty) == FALLBACK, 'missing shape fallbacks')
        print('11 installed selections matched, damaged progress selects fb_wait (5,8)')


def geometry(frame):
    a = frame.image.getchannel('A')
    s = frame.size
    border = max(a.crop(box).getextrema()[1] for box in (
        (0, 0, s, 1), (0, 0, 1, s), (s-1, 0, s, s), (0, s-1, s, s)))
    distance = min(max(abs(j % s - frame.x), abs(j // s - frame.y))
                   for j, coverage in enumerate(a.tobytes()) if coverage >= 128)
    return distance, border


def inspect(root, destination=None):
    groups = inventory(root)
    rows = io.StringIO()
    writer = csv.writer(rows, lineterminator='\n')
    writer.writerow(['names', 'size', 'frame', 'x', 'y', 'ms', 'ground', 'bbox', 'solid', 'partial', 'hot_alpha', 'distance', 'border', 'peak', 'visible', 'edge_delta', 'rgb_sha256'])
    if destination:
        require(destination.resolve() == destination.absolute(), 'linked sheet directory')
        destination.mkdir(parents=True, exist_ok=False)
    sheets = {}
    counters = {}
    for aliases, binary in groups:
        name = aliases[0]
        for frame in frames(name, binary):
            size, index, x, y, delay, image = frame
            distance, border = geometry(frame)
            alpha = image.getchannel('A')
            hist = alpha.histogram()
            bounds = ':'.join(map(str, alpha.getbbox()))
            for ground in (243, 32):
                flat = blend(image, ground, False)
                diff = ImageChops.difference(flat, Image.new('RGB', flat.size, (ground,)*3)).convert('L')
                peak = diff.getextrema()[1]
                visible = sum(diff.histogram()[32:])
                require(peak and visible, f'{name} {size} {index} invisible')
                error = ''
                if set(aliases).intersection(GUEST) and size == 24 and not index:
                    actual = blend(image, ground, True)
                    error = max(pair[1] for pair in ImageChops.difference(flat, actual).getextrema())
                writer.writerow((';'.join(aliases), size, index, x, y, delay, ground, bounds,
                                 hist[255], sum(hist[1:255]), alpha.getpixel((x, y)), distance, border, peak, visible, error,
                                 sha(flat.tobytes())))
                key = (size, 'still' if delay == 50 else name)
                cell = size + 4
                if key not in sheets:
                    sheets[key] = Image.new('RGB', (16*cell, (4 if delay == 50 else 8)*cell))
                    counters[key] = 0
                slot = counters[key]
                pos = ((slot % 16)*cell, (slot // 16)*cell)
                sheet = sheets[key]
                sheet.paste((ground,)*3, (*pos, pos[0]+cell, pos[1]+cell))
                sheet.paste(flat, (pos[0]+2, pos[1]+2))
                counters[key] += 1
    evidence = rows.getvalue()
    for (size, category), sheet in sheets.items():
        png = io.BytesIO()
        sheet.save(png, format='PNG')
        png.seek(0)
        if destination:
            path = destination/f'{category}-{size}.png'
            with path.open('xb') as file:
                file.write(png.getvalue())
        with Image.open(path if destination else png) as saved:
            verify_sheet(saved, size, category, evidence)
    require(len(sheets) == 15, 'missing native sheet')
    return evidence


def verify_sheet(sheet, size, category, data):
    cell = size + 4
    height = 4 if category == 'still' else 8
    require(sheet.size == (16*cell, height*cell), f'{category} {size}: canvas')
    rows = [r for r in csv.DictReader(io.StringIO(data)) if int(r['size']) == size and
            ('still' if r['ms'] == '50' else r['names'].split(';')[0]) == category]
    require(len(rows) == (64 if category == 'still' else 120), f'{category} {size}: count')
    for i, row in enumerate(rows):
        x, y = (i % 16)*cell, (i // 16)*cell
        tile = sheet.crop((x+2, y+2, x+2+size, y+2+size))
        require(sha(tile.tobytes()) == row['rgb_sha256'] and
                sheet.getpixel((x, y)) == (int(row['ground']),)*3,
                f"{row['names']} {size} {row['frame']} {row['ground']}: sheet mismatch")


def check_rows(stored, measured):
    from collections import Counter
    if stored == measured:
        return
    old, new = stored.splitlines(True), measured.splitlines(True)
    require(old[:1] == new[:1], 'linux.csv: missing or unexpected header')
    # Compare multiplicities before order so one insertion cannot shift every later diagnostic.
    actual, expected = Counter(old[1:]), Counter(new[1:])
    def location(line):
        fields = next(csv.reader([line]))
        if len(fields) < 7:
            return 'malformed row'
        paths = ', '.join(f'cursors/{name}' for name in fields[0].split(';'))
        return f'{paths} {fields[1]} frame {fields[2]} ground {fields[6]}'

    issues = []
    for label, diff in [('extra', actual - expected), ('missing', expected - actual)]:
        if diff:
            issues.append(f'{label} {location(next(iter(diff)))}')
    if not issues:
        found, wanted = next((a, b) for a, b in zip(old, new) if a != b)
        issues.append(f'out of order {location(found)}, expected {location(wanted)}')
    raise ValueError('linux.csv: ' + ', '.join(issues))


def verify(report, data):
    require(report.count(sha(data.encode())) == 1, 'linux.csv: stale evidence')
    states = {}
    for row in csv.DictReader(io.StringIO(data)):
        name = row['names'].split(';')[0]
        state = 'Upstream' if row['hot_alpha'] == '0' else 'OS' if int(row['edge_delta'] or 0) else 'Reviewed'
        if state != 'Reviewed' or name not in states:
            states[name] = state
    from markdown_it import MarkdownIt
    seen = set()
    cells = None
    for token in MarkdownIt('commonmark').enable('table').parse(report):
        if token.type == 'tr_open':
            cells = []
        elif token.type == 'inline' and cells is not None:
            cells.append(token.content.strip())
        elif token.type == 'tr_close':
            if cells != ['Drawing', 'State', 'Click geometry and native detail']:
                name = cells[0]
                require(len(cells) == 3 and name not in seen and name in states and
                        cells[1] == states[name] and cells[2], f'{name}: contradictory visual decision')
                seen.add(name)
            cells = None
    require(seen == set(states), f'linux.md: missing visual decisions {sorted(set(states)-seen)}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sheets', type=Path)
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--verify-os', action='store_true')
    args = parser.parse_args()
    start = time.monotonic()
    try:
        data = inspect(ROOT, args.sheets)
        if args.check:
            directory = ROOT/'docs/quality'
            check_rows((directory/'linux.csv').read_text(), data)
            verify((directory/'linux.md').read_text(), data)
            print(f'59 paths, 34 drawings, {len(data.splitlines())-1} views in {time.monotonic()-start:.3f}s')
        else:
            print(data, end='')
        if args.verify_os:
            guest_check(ROOT)
    except (ValueError, OSError, struct.error) as error:
        sys.exit(str(error))
