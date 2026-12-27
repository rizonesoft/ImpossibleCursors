"""The pointers in another colour and with a bold edge: what site/make.js makes from the parts is compared with each drawing
rendered in that colour, and with the names, points and times of the originals as this file reads them for itself."""
import functools
import hashlib
import io
import json
import math
import random
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import zipfile
from fractions import Fraction

import colours
import numpy as np
import pytest
import rsvg
import website
import wincursor
import xcursor
from gitfixtures import REPO
from PIL import Image, ImageChops, ImageDraw
from plain import covered, one_bit
from test_os_pack import pack_inputs, run

import contract
import pack

SETS = {'windows-11': ('#FFFFFF', '#000000'), 'mac': ('#000000', '#FFFFFF'), 'desktop': ('#000000', '#FFFFFF')}
NINE = (24, 32, 40, 48, 64, 96, 128, 192, 256)
EVERY = (24, 32, 40, 48, 64, 80, 96, 112, 128, 144, 160, 176, 192, 208, 224, 240, 256)
LISTED = json.loads((REPO / 'catalogue.json').read_bytes())
LOOKS = {name: (row['fill'], row['edge']) for name, row in LISTED['colours'].items()}
MINE = {'7a2be2-ffffff': ('#7A2BE2', '#FFFFFF'), 'c1c1c1-212121': ('#C1C1C1', '#212121')}      # of nobody's list, as a visitor of /make/ chooses them
PAIRS = LOOKS | MINE
NAMES = json.loads((REPO / 'cursors/names.json').read_bytes()) | LISTED['more']['names']     # these three sets have the pointers for drawing too
NAMES |= {alias: NAMES[name] for alias, name in LISTED['plasma'].items()}     # and the names that Plasma asks for
CSS = {name: row['css'] for name, row in LISTED['cursors'].items()}
ROLES = {'arrow': 'arrow', 'help': 'help', 'working': 'progress', 'busy': 'wait', 'crosshair': 'crosshair', 'text': 'text', 'pen': 'pencil', 'unavailable': 'not-allowed',
         'vertical': 'ns-resize', 'horizontal': 'ew-resize', 'nwse': 'nwse-resize', 'nesw': 'nesw-resize', 'move': 'move', 'alternate': 'arrow', 'hand': 'hand', 'pin': 'arrow', 'person': 'hand',
         **{name: name for name in ('pencil', 'brush', 'eraser', 'fill', 'color-picker', 'rotate', 'dot')}}     # the last seven have no role: a program loads them
spec = functools.cache(lambda: contract.load(REPO)[0])
LICENCE = (REPO / 'LICENSE').read_text()


def called(theme, look, wide):
    """What a coloured set is called, as the page says it to site/make.js."""
    words = [theme, look, *[[], ['bold'], ['extra', 'bold']][wide]]
    return {'title': f'{theme} in {look}{" with a bold edge" if wide else ""}', 'id': '-'.join(words), 'theme': ' '.join(words).title(), 'line': f'In {look}'}


@pytest.fixture(scope='module')
def parts(tmp_path_factory):
    folder = tmp_path_factory.mktemp('parts')
    for theme in SETS:
        papers = {'LICENSE.txt': LICENCE, 'VERSION.txt': f"Impossible Cursors 9.9.9\nSet: {theme}\n"}
        files = colours.given(REPO, theme, NAMES, spec(), title=theme, css=CSS, papers=papers, installer=(REPO / f'cursors/{theme}/windows/install.inf').read_bytes().decode(), tools=website.installers(REPO))
        for path, data in files.items():
            (folder / path).parent.mkdir(exist_ok=True)
            (folder / path).write_bytes(data)
    return folder


def node(parts, theme, out, jobs):
    subprocess.run(['node', REPO / 'tests/make.mjs', parts, theme, out, json.dumps(jobs)], check=True, timeout=1200)


def make(parts, out, theme, asked):
    """The archives that site/make.js writes for ASKED, [(kind, colour, wide)], as {the same: bytes}."""
    jobs = [{'kind': kind, 'look': dict(zip(('fill', 'edge'), PAIRS[look], strict=True), wide=wide), 'names': called(theme, look, wide), 'file': f'{look}-{wide}-{kind}'} for kind, look, wide in asked]
    node(parts, theme, out, jobs)
    return {key: (out / job['file']).read_bytes() for key, job in zip(asked, jobs, strict=True)}


def point(theme, name, size, wide):
    info = json.loads((REPO / f'cursors/{theme}/src/hotspots.json').read_bytes())
    moved = int(wide) if size >= 48 else 0
    whole = 32 + 2 * moved
    at = [Fraction(value + moved) for value in info['hotspots'][name]]
    if name in info.get('pixel_centres', []):
        return tuple(math.ceil((v + Fraction(1, 2)) * size / whole) - 1 for v in at)
    return tuple(math.floor(v * size / whole + Fraction(1, 2)) for v in at)


def times(theme, name):
    folder = REPO / f'cursors/{theme}/src/{name}'
    return json.loads((folder / 'frames.json').read_bytes())['delays_ms'] if folder.is_dir() else [0]


class Drawn:
    """The drawings of a set in a colour, each rendered when it is asked for."""

    def __init__(self, theme, look, wide):
        self.theme, self.wide, self.made, self.most = theme, wide, {}, 2 if look in LOOKS else 3
        self.plain, self.bold = (colours.drawings(REPO, theme, NAMES, spec(), PAIRS[look], wide=w) for w in (0, wide or 1))

    def __call__(self, name, step, size):
        key = name, step, size
        if key not in self.made:
            self.made[key] = rsvg.draw((self.bold if self.wide and size >= 48 else self.plain)[name][step], size).convert('RGBa')
        return self.made[key]


def differs(image, want, most):
    """More than MOST steps of 255 in a colour times its alpha, or in the alpha: 2 in a listed colour, and 3 in one of a
    visitor. librsvg rounds each layer of a drawing for red, green and blue apart, so in a few pixels of the busy pointer
    one of the three is 3 off while the parts give the other two exactly."""
    return image.size != want.size or max(high for _, high in ImageChops.difference(image, want).getextrema()) > most


def listed(held, kind):
    """What is wrong with the installer and the list of sums of an archive. HELD: {name in the set: bytes}."""
    ends = '\r\n' if kind == 'windows' else '\n'
    for path in sorted((REPO / 'install' / kind).iterdir()):
        if held.get(path.name) != path.read_text().replace('\n', ends).encode():
            yield f'{path.name}: another installer'
    if held.get('files.sha256', b'').decode() != ''.join(f'{hashlib.sha256(held[n]).hexdigest()}  {n}\n' for n in sorted(held) if n != 'files.sha256'):
        yield 'files.sha256: other sums'


def unzipped(data):
    with zipfile.ZipFile(io.BytesIO(data)) as pack:
        assert pack.testzip() is None
        return {name: pack.read(name) for name in pack.namelist()}


PAPERS = 'install.inf', 'install.ps1', 'Install.cmd', 'Remove.cmd', 'files.sha256', 'LICENSE.txt', 'VERSION.txt'


def windows(data, theme, look, wide, drawn):
    """Everything in an archive for Windows that is not as it has to be."""
    held, said = unzipped(data), called(theme, look, wide)
    files = [f"{role}{'.ani' if len(times(theme, name)) > 1 else '.cur'}" for role, name in ROLES.items()]
    if set(held) != {*files, *PAPERS}:
        yield f"files: {sorted(set(held) ^ {*files, *PAPERS})}"
    yield from listed(held, 'windows')
    if held['LICENSE.txt'].decode() != LICENCE or held['VERSION.txt'].decode() != f"Impossible Cursors 9.9.9\nSet: {said['title']}\n":
        yield 'papers'
    folder, paths = f"Impossible-{said['id']}", held['install.inf'].decode()
    original = (REPO / f'cursors/{theme}/windows/install.inf').read_bytes().decode()
    if (paths.count(f'\\{folder}\\') != 17 or f'CursorFiles=10,"Cursors\\{folder}"' not in paths or f'"Impossible {said["id"].replace("-", " ")}"' not in paths
            or paths.replace(folder, f'Impossible-{theme}').replace(f'"Impossible {said["id"].replace("-", " ")}"', f'"Impossible {theme}"') != original):
        yield 'install.inf'
    for file, (role, name) in zip(files, ROLES.items(), strict=True):
        if file not in held:
            continue
        sizes = wincursor.held(held[file])
        steps, ticks = wincursor.read_ani(held[file], sizes) if file.endswith('.ani') else ([wincursor.read_cur(held[file], sizes)], None)
        if not set(NINE) <= set(sizes) or file.endswith('.cur') and sizes != EVERY:
            yield f'{file}: the sizes {sizes}'
        if ticks is not None:
            if ticks != wincursor.rates(times(theme, name)):
                yield f'{file}: times'
            left = [size for size in EVERY if size not in sizes]
            if left and max((size for size in sizes if size not in NINE), default=0) > left[0]:
                yield f'{file}: not the smallest steps'
            for icon in held[file].split(b'icon')[1:]:
                count = struct.unpack_from('<H', icon, 8)[0]
                if max(struct.unpack_from('<I', icon, 4 + 6 + 16*i + 12)[0] for i in range(count)) > 65535:
                    yield f'{file}: Windows does not load it'
        if len(steps) != len(times(theme, name)):
            yield f'{file}: {len(steps)} pictures'
            continue
        for i, step in enumerate(steps):
            for size, frame in zip(sizes, step, strict=True):
                if (frame.x, frame.y) != point(theme, name, size, wide):
                    yield f'{file} at {size}: the point {frame.x}, {frame.y}'
                if differs(frame.image.convert('RGBa'), drawn(name, i, size), drawn.most):
                    yield f'{file} at {size}, picture {i}: another picture'


def room(data):
    """{moving pointer: (the size of the first step that was left out, how much longer it may be in each picture)}."""
    held, free = unzipped(data), {}
    for file, name in (('working.ani', 'progress'), ('busy.ani', 'wait')):
        sizes = wincursor.held(held[file])
        left = [size for size in EVERY if size not in sizes]
        if left:
            begins = [struct.unpack_from('<I', icon, 4 + 6 + 16 * (len(sizes) - 1) + 12)[0] for icon in held[file].split(b'icon')[1:]]
            free[name] = left[0], [65535 - at - 16 for at in begins]
    return free


def linux(data, theme, look, wide, drawn):
    said = called(theme, look, wide)
    folder = f"Impossible-{said['theme'].replace(' ', '-')}"
    with tarfile.open(fileobj=io.BytesIO(data)) as pack:
        held = {entry.name: entry for entry in pack}
        want = {f'{folder}/cursors/{name}' for name in NAMES} | {f'{folder}/{name}' for name in ('index.theme', 'install.sh', 'files.sha256', 'LICENSE.txt', 'VERSION.txt')}
        yield from listed({name.partition('/')[2]: pack.extractfile(entry).read() for name, entry in held.items()}, 'linux')
        if set(held) != want:
            yield f'files: {sorted(set(held) ^ want)}'
        if pack.extractfile(f'{folder}/index.theme').read().decode() != f"[Icon Theme]\nName=Impossible {said['theme']}\nComment=In {look}\n":
            yield 'index.theme'
        for alias, name in NAMES.items():
            entry = held.get(f'{folder}/cursors/{alias}')
            if entry and entry.issym() != (alias != CSS[name]) or entry and entry.issym() and entry.linkname != CSS[name]:
                yield f'{alias}: leads elsewhere'
        for name, css in CSS.items():
            if f'{folder}/cursors/{css}' not in held:
                continue
            images, delays = xcursor.decode(pack.extractfile(f'{folder}/cursors/{css}').read(), css), times(theme, name)
            if [(i.nominal, i.delay) for i in images] != [(size, delay) for size in NINE for delay in delays]:
                yield f'{name}: sizes or times'
                continue
            for n, image in enumerate(images):
                b, g, r, a = Image.frombytes('RGBA', (image.width, image.height), image.pixels).split()
                if (image.x, image.y) != point(theme, name, image.nominal, wide):
                    yield f'{name} at {image.nominal}: the point {image.x}, {image.y}'
                if differs(Image.merge('RGBa', (r, g, b, a)), drawn(name, n % len(delays), image.nominal), drawn.most):
                    yield f'{name} at {image.nominal}, picture {n % len(delays)}: another picture'


def pictures(data, theme, look, wide, drawn):
    held = unzipped(data)
    want = {f"{size}/{name}{f'.{i:02}' if len(times(theme, name)) > 1 else ''}.png": (name, i, size) for name in CSS for i in range(len(times(theme, name))) for size in NINE}
    if set(held) != {*want, 'hotspots.json', 'LICENSE.txt', 'VERSION.txt'}:
        yield f"files: {sorted(set(held) ^ {*want, 'hotspots.json', 'LICENSE.txt', 'VERSION.txt'})}"
    if json.loads(held['hotspots.json']) != {name: {str(size): list(point(theme, name, size, wide)) for size in NINE} for name in CSS}:
        yield 'hotspots.json'
    for file, key in want.items():
        if file in held:
            with Image.open(io.BytesIO(held[file])) as image:
                if image.mode != 'RGBA' or differs(image.convert('RGBa'), drawn(*key), drawn.most):
                    yield f'{file}: another picture'


KINDS = {'windows.zip': windows, 'linux.tar.gz': linux, 'png.zip': pictures}


@pytest.mark.parametrize(('looks', 'wide'), [(LOOKS, 0), (LOOKS, 1), (MINE, 2)], ids=['plain', 'bold', 'mine'])
@pytest.mark.parametrize('theme', SETS)
def test_each_archive_has_the_drawings_in_its_colour(parts, tmp_path, theme, looks, wide):
    asked = [(kind, look, wide) for look in looks for kind in KINDS]
    made = make(parts, tmp_path, theme, asked)
    for look in looks:
        drawn = Drawn(theme, look, wide)
        for kind, read in KINDS.items():
            assert list(read(made[kind, look, wide], theme, look, wide, drawn)) == [], (kind, look)
        # A moving pointer has as many steps as Windows loads: the next one would not fit in at least one of its pictures.
        free = room(made['windows.zip', look, wide])
        node(parts, theme, tmp_path, [{'kind': 'lengths', 'look': dict(zip(('fill', 'edge'), PAIRS[look], strict=True), wide=wide), 'of': [[n, size] for n, (size, _) in free.items()], 'file': 'lengths'}])
        for (name, (size, rooms)), lengths in zip(free.items(), json.loads((tmp_path / 'lengths').read_bytes()), strict=True):
            assert any(n > space for n, space in zip(lengths, rooms, strict=True)), (look, name, size, 'fits and is left out')
        with tarfile.open(fileobj=io.BytesIO(made['linux.tar.gz', look, wide])) as pack:
            pack.extractall(tmp_path / 'themes', filter='data')
    # And Linux loads all of them itself, each picture of each pointer in each size, by each of its names.
    themes = [f"Impossible-{called(theme, look, wide)['theme'].replace(' ', '-')}" for look in looks]
    said = json.loads(subprocess.run([sys.executable, '-c', LOADS, tmp_path / 'themes', json.dumps([themes, list(NAMES), NINE])], check=True, capture_output=True, timeout=900).stdout)
    for one in themes:
        for name in CSS:
            held = xcursor.decode((tmp_path / 'themes' / one / 'cursors' / CSS[name]).read_bytes(), name)
            want = {str(size): [[i.width, i.height, i.x, i.y, i.delay, hashlib.sha256(i.pixels).hexdigest()] for i in held if i.nominal == size] for size in NINE}
            for alias in (a for a, n in NAMES.items() if n == name):
                assert said[one][alias] == want, (one, alias)


# libXcursor keeps the first place where it looked for as long as a program runs, so it looks in a program of its own.
LOADS = '''
import ctypes, hashlib, json, os, sys
os.environ["XCURSOR_PATH"] = sys.argv[1]
library = ctypes.CDLL("libXcursor.so.1")
class Picture(ctypes.Structure):
    _fields_ = [*((n, ctypes.c_uint) for n in ("version", "size", "width", "height", "x", "y", "delay")), ("pixels", ctypes.c_void_p)]
class Pictures(ctypes.Structure):
    _fields_ = [("count", ctypes.c_int), ("list", ctypes.POINTER(ctypes.POINTER(Picture))), ("name", ctypes.c_char_p)]
library.XcursorLibraryLoadImages.restype = ctypes.POINTER(Pictures)
def load(theme, name, size):
    got = library.XcursorLibraryLoadImages(name.encode(), theme.encode(), size)
    if not got:
        return None
    every = [got.contents.list[i].contents for i in range(got.contents.count)]
    said = [[p.width, p.height, p.x, p.y, p.delay, hashlib.sha256(ctypes.string_at(p.pixels, p.width * p.height * 4)).hexdigest()] for p in every]
    library.XcursorImagesDestroy(got)
    return said
themes, names, sizes = json.loads(sys.argv[2])
print(json.dumps({t: {n: {s: load(t, n, s) for s in sizes} for n in names} for t in themes}))
'''


@pytest.mark.parametrize('kind', KINDS)
def test_an_archive_that_nobody_waits_for_is_not_finished(parts, tmp_path, kind):
    node(parts, 'desktop', tmp_path, [{'kind': kind, 'look': {'fill': '#FFE500', 'edge': '#000000', 'wide': True}, 'names': called('desktop', 'yellow', True), 'file': 'dropped', 'stop': 2}])
    assert json.loads((tmp_path / 'dropped').read_bytes()) == ['not wanted any more', 1]     # it stops between two pointers, not only between two sizes


def test_what_is_wrong_in_a_part_is_noticed(parts, tmp_path):
    """Each fault that could come from the parts, planted in them: another picture, a point, a time, and a pointer that is gone."""
    theme, look, wide, spot = 'desktop', 'green', False, tmp_path / 'parts'
    drawn, good = Drawn(theme, look, wide), json.loads((parts / f'{theme}.json').read_bytes())

    def turned(facts):      # two pictures of the same size change places
        import gzip
        data = bytearray(gzip.decompress((parts / f'{theme}/plain-32.bin').read_bytes()))
        one, length = sum(len(times(theme, n)) for n in sorted(CSS) if n < 'hand'), 6 * 32 * 32
        data[one * length:(one + 1) * length], data[:length] = data[:length], data[one * length:(one + 1) * length]
        (spot / f'{theme}/plain-32.bin').write_bytes(gzip.compress(bytes(data)))
        facts['sums'][f'{theme}/plain-32.bin'] = hashlib.sha256((spot / f'{theme}/plain-32.bin').read_bytes()).hexdigest()

    def beside(facts):
        facts['drawings']['hand']['plain'][1][0] += 1

    def late(facts):
        facts['drawings']['wait']['delays'][3] += 40
        facts['drawings']['wait']['ticks'][3] += 2

    def gone(facts):
        facts['roles'] = [role for role in facts['roles'] if role[0] != 'hand.cur']
        facts['links'].pop('hand1')

    for plant, said in ((turned, 'another picture'), (beside, 'point|hotspots'), (late, 'times'), (gone, 'files')):
        shutil.rmtree(spot, ignore_errors=True)
        shutil.copytree(parts, spot, ignore=lambda folder, names: [n for n in names if n.startswith(('bold', 'extra')) or n in SETS and n != theme])
        facts = json.loads(json.dumps(good))
        plant(facts)
        (spot / f'{theme}.json').write_text(json.dumps(facts))
        kinds = [k for k in KINDS if (plant, k) not in ((late, 'png.zip'), (gone, 'png.zip'))]
        for key, data in make(spot, tmp_path, theme, [(kind, look, wide) for kind in kinds]).items():
            found = list(KINDS[key[0]](data, theme, look, wide, drawn))
            assert found and all(re.search(said, fault) for fault in found), (plant.__name__, key[0], found[:3])
    # A part that did not come whole makes no archive at all.
    (spot / f'{theme}/plain-32.bin').write_bytes((parts / f'{theme}/plain-32.bin').read_bytes()[:-9])
    with pytest.raises(subprocess.CalledProcessError):
        make(spot, tmp_path, theme, [('png.zip', look, wide)])


def test_no_drawing_keeps_its_old_colour():
    """Nothing but a sign, a ring, a wheel or a shadow has a colour of its own: the body and the line of each pointer follow the choice."""
    own = {'windows-11': {'not-allowed', 'no-drop', 'progress', 'wait'}, 'mac': {'copy', 'progress', 'wait'}, 'desktop': {'alias', 'copy', 'no-drop', 'not-allowed'}}
    paint = {'fill', 'brush', 'color-picker', 'eraser'}      # what is painted with, and the rubber
    for theme in SETS:
        folder = REPO / f'cursors/{theme}/src'
        for path in sorted(folder.rglob('*.svg')):
            name = path.relative_to(folder).parts[0].removesuffix('.svg')
            paints = re.findall(r'(?:fill|stroke|stop-color)="([^"]+)"', re.sub(r'<path[^>]*fill-opacity="\.3"[^>]*>', '', path.read_text()))
            bare = {p for p in paints if not p.startswith('palette:cursor.') and p != 'none'}
            assert not bare or name in own[theme] | paint, (path, bare)
            assert (theme, name) in (('windows-11', 'wait'), ('desktop', 'not-allowed')) or any(p.startswith('palette:cursor.') for p in paints), path


def linear(values):
    values = np.asarray(values, dtype=np.float32) / 255
    return np.where(values <= .04045, values / 12.92, ((values + .055) / 1.055) ** 2.4) @ np.array([.2126, .7152, .0722], dtype=np.float32)


# At 24 pixels a line is thinner than a pixel and mixes with what is behind it, and the ring of the wheel of Mac is as thin at 32.
THIN = {24: 2}


def seen(image, ground, least=3):
    """How many pixels of a picture on a GROUND have LEAST to 1 with it, for each pixel along one side."""
    over = np.asarray(Image.alpha_composite(Image.new('RGBA', image.size, ground), image.convert('RGBA')))[..., :3]
    light, there = linear(over), float(linear(np.array([[int(ground[i:i + 2], 16) for i in (1, 3, 5)]]))[0])
    return int(((np.maximum(light, there) + .05) / (np.minimum(light, there) + .05) >= least).sum()) / image.width


@pytest.mark.parametrize('theme', SETS)
def test_each_pointer_is_seen_on_white_black_and_grey(theme):
    for look in LOOKS:
        for wide in (False, True):
            drawn = Drawn(theme, look, wide)
            for name in CSS:
                for size in EVERY:
                    least = 2 if (theme, name, size) == ('mac', 'wait', 32) else THIN.get(size, 3)
                    for ground in ('#FFFFFF', '#000000', '#808080'):
                        assert seen(drawn(name, 0, size), ground, least) >= .5, (look, wide, name, size, ground)
    assert seen(Image.new('RGBA', (32, 32), '#909090'), '#808080') == 0


def disc(mask, radius):
    """MASK, and everything within RADIUS pixels of it."""
    reach, out = math.ceil(radius), np.zeros_like(mask)
    wide = np.pad(mask, reach)
    for dy in range(-reach, reach + 1):
        for dx in range(-reach, reach + 1):
            if dx*dx + dy*dy <= radius*radius:
                out |= wide[reach + dy:reach + dy + mask.shape[0], reach + dx:reach + dx + mask.shape[1]]
    return out


def grown(plain, bold, size, by):
    """What part of the ring of BY units around the shape of PLAIN the BOLD one fills, and how much of it lies outside that ring."""
    a, b = (np.asarray(image.getchannel('A')) >= 128 for image in (plain, bold))
    unit = by * size / (32 + 2 * by)
    ring, far = disc(a, max(1, unit - .75)) & ~a, b & ~disc(a, unit * 1.45 + 1)
    return (ring & b).sum() / max(1, ring.sum()), far.sum()


@pytest.mark.parametrize('by', [1, 2])
@pytest.mark.parametrize('theme', SETS)
def test_the_bold_edge_is_one_unit_wider_and_nothing_is_cut_off(theme, by):
    thin, thick = (colours.drawings(REPO, theme, NAMES, spec(), LOOKS['yellow'], wide=wide) for wide in (0, by))
    field = 32 + 2 * by
    drawings = pack.theme_drawings(REPO, theme, NAMES, spec())
    for name in CSS:
        for step in (0, 7) if len(thin[name]) > 1 else (0,):
            same = thin[name][step].replace(b'viewBox="0 0 32 32"', f'viewBox="-{by} -{by} {field} {field}"'.encode())
            for size in (48, 96, 256):
                plain, bold = rsvg.draw(same, size), rsvg.draw(thick[name][step], size)
                if name == 'dot':       # its middle gets no edge, and what lies beside it stays free: the ring is wider to the outside
                    unit = size / field
                    assert covered(bold.getchannel('A'), (16 + by) * unit, (17 + by) * unit, max(1, unit / 2)) == [], size
                    for image in (plain, bold):
                        ImageDraw.Draw(image).ellipse([(16.5 + by - 4) * unit, (16.5 + by - 4) * unit, (16.5 + by + 4) * unit, (16.5 + by + 4) * unit], fill='#000000')
                full, far = grown(plain, bold, size, by)
                assert full >= .97 and far == 0, (name, size, full, far)
                assert grown(plain, plain, size, by)[0] < .1      # an edge that did not grow
            # On a field that is two units larger all round, nothing stands in those two units.
            around = rsvg.draw(thick[name][step].replace(f'viewBox="-{by} -{by} {field} {field}"'.encode(), f'viewBox="-{by + 2} -{by + 2} {field + 4} {field + 4}"'.encode()), (field + 4) * 8).getchannel('A')
            inside = Image.new('L', around.size, 0)
            inside.paste(around.crop((16, 16, (field + 2) * 8, (field + 2) * 8)), (16, 16))
            assert ImageChops.difference(around, inside).getextrema()[1] <= 1, (name, 'is cut off')
        for size in EVERY:
            for wide in (0, by):
                assert colours.point(drawings[name], size, wide) == point(theme, name, size, wide), (name, size, wide)
    # The point of the arrow is on its tip: its own pixel is solid, the ones left of it and above are not all.
    for size in (48, 96, 256):
        alpha = rsvg.draw(thick['arrow'][0], size).getchannel('A')
        x, y = point(theme, 'arrow', size, by)
        assert alpha.getpixel((x, y)) >= 128, size


def test_a_colour_that_is_hard_to_see_is_refused(tmp_path):
    def said(**changes):
        listed = json.loads(json.dumps(LISTED))
        listed['colours']['green'].update(changes)
        (tmp_path / 'catalogue.json').write_text(json.dumps(listed))
        return colours.named(tmp_path)
    assert set(said()) == {'black', 'white', 'yellow', 'green', 'pink', 'orange'}
    for changes, why in (({'edge': '#40C040'}, 'beside each other'), ({'fill': '#208020', 'edge': '#000000'}, 'beside each other|neither'), ({'fill': '#009000'}, 'neither the fill nor the edge'),
                         ({'fill': 'green'}, 'not written'), ({'easiest': True}, 'only one')):
        with pytest.raises(ValueError, match=why):
            said(**changes)


def test_the_check_refuses_it_too(tmp_path):
    root = pack_inputs(tmp_path / 'brand', shipped=False)
    listed = json.loads((root / 'catalogue.json').read_bytes())
    listed['colours']['green']['fill'] = '#009000'
    (root / 'catalogue.json').write_text(json.dumps(listed))
    assert b'neither the fill nor the edge of green' in run(root, 'python3', 'tools/check.py', ok=False)


def ask(code, *given):
    """What a line of JavaScript says that has site/make.js as m and GIVEN as g."""
    done = subprocess.run(['node', '-e', f"const m = require('{REPO}/site/make.js'), g = JSON.parse(process.argv[1]); console.log(JSON.stringify({code}))", json.dumps(given)], check=True, capture_output=True, timeout=300)
    return json.loads(done.stdout)


def good(fill, edge):
    greys = [f'#{i:02X}{i:02X}{i:02X}' for i in range(256)]
    return colours.contrast(fill, edge) >= 3 and all(max(colours.contrast(fill, grey), colours.contrast(edge, grey)) >= 3 for grey in greys)


def test_the_page_has_the_same_rule_and_offers_the_nearest_pair_that_passes():
    dice = random.Random(8)
    any_colour = lambda: f'#{dice.randrange(1 << 24):06X}'
    pairs = [*PAIRS.values(), *((any_colour(), dice.choice((any_colour(), '#000000', '#FFFFFF'))) for _ in range(500))]
    said, offered, greys = ask('[g.map(([f, e]) => m.weak(f, e)), g.map(([f, e]) => m.nearest(f, e)), g.map(([f, e]) => m.hardest(f, e))]', *pairs)
    assert {'', 'edge', 'ground'} == set(said)
    far = lambda a, b: sum((int(a[i:i + 2], 16) - int(b[i:i + 2], 16)) ** 2 for i in (1, 3, 5))
    for (fill, edge), why, best in zip(pairs, said, offered, strict=True):
        assert (why == '') == good(fill, edge) and (why == 'edge') == (colours.contrast(fill, edge) < 3), (fill, edge, why)
        assert good(best['fill'], best['edge']), (fill, edge, best)
        if not why:
            assert best == {'fill': fill, 'edge': edge}
    for (fill, edge), grey in zip(pairs, greys, strict=True):       # the ground that the page shows as the hardest one
        seen = [max(colours.contrast(c, f'#{i:02X}{i:02X}{i:02X}') for c in (fill, edge)) for i in range(256)]
        assert seen[grey] < min(seen) + 1e-9, (fill, edge, grey)
    # No other pair of the 130 times 130 is nearer. A few are enough, because each asks for all of them.
    for (fill, edge), best in [(pair, one) for pair, why, one in zip(pairs, said, offered, strict=True) if why][:4]:
        mine = far(fill, best['fill']) + far(edge, best['edge'])
        ways = lambda c: {f"#{''.join(f'{math.floor(v + (end - v) * i / 64 + .5):02X}' for v in (int(c[k:k + 2], 16) for k in (1, 3, 5)))}" for end in (0, 255) for i in range(65)}
        assert not any(good(f, e) for f in ways(fill) for e in ways(edge) if far(fill, f) + far(edge, e) < mine), (fill, edge, best)


@pytest.mark.parametrize(('theme', 'wide'), [('windows-11', 0), ('mac', 2), ('desktop', 1)])
def test_the_inverted_pointer_turns_the_fill_and_the_signs_and_nothing_else(parts, tmp_path, theme, wide):
    look, said = {'invert': True, 'wide': wide}, {'title': f'{theme}, inverted', 'id': f'{theme}-inverted-{wide}', 'theme': 'x', 'line': ''}
    node(parts, theme, tmp_path, [{'kind': 'windows.zip', 'look': look, 'names': said, 'file': 'inverted.zip'}])
    held = unzipped((tmp_path / 'inverted.zip').read_bytes())
    assert set(held) == {*(f"{role}{'.ani' if len(times(theme, name)) > 1 else '.cur'}" for role, name in ROLES.items()), *PAPERS}
    assert list(listed(held, 'windows')) == [] and f'\\Impossible-{theme}-inverted-{wide}\\' in held['install.inf'].decode()
    # Two colours that no drawing has say what is fill and what is edge.
    filled, edged = ((colours.drawings(REPO, theme, NAMES, spec(), pair, wide=0), colours.drawings(REPO, theme, NAMES, spec(), pair, wide=wide)) for pair in (('#00FF00', '#000000'), ('#000000', '#00FF00')))
    for role, name in ROLES.items():
        delays, turned = times(theme, name), []
        data = held[f"{role}{'.ani' if len(delays) > 1 else '.cur'}"]
        steps = [one_bit(icon[4:]) for icon in data.split(b'icon')[1:]] if len(delays) > 1 else [one_bit(data)]
        assert len(steps) == len(delays) and set(NINE) <= set(steps[0]) and (len(delays) > 1 or tuple(steps[0]) == EVERY), role
        if len(delays) > 1:
            assert data[data.index(b'rate') + 8:][:4 * len(delays)] == struct.pack(f'<{len(delays)}I', *wincursor.rates(delays))
        for n in (0, 7) if len(delays) > 1 else (0,):
            for size in (24, 48, 96, 256):
                (at, mask), big = steps[n][size], size >= 48
                assert at == point(theme, name, size, wide), (role, size)
                fill, edge = (np.asarray(rsvg.draw(look[big][name][n], size).convert('RGBa')) for look in (filled, edged))
                clear, body, line = fill[..., 3] < 90, (fill[..., 1] > 200) & (edge[..., 1] < 40), (edge[..., 1] > 200) & (fill[..., 1] < 40)
                assert not (mask & clear).any() and not (mask & line).any() and mask[body].all() and mask.any(), (role, size)
            turned.append(steps[n][96][1])
        if len(turned) > 1:
            assert (turned[0] != turned[1]).any(), (role, 'stands still')
    # The bar in the disc of a sign stays see-through: in the middle of "not allowed" of Desktop nothing turns, around it all does.
    if theme == 'desktop':
        mask = one_bit(held['unavailable.cur'])[96][1]
        assert not mask[46:50, 40:56].any() and mask[30:34, 40:56].all()
    with pytest.raises(subprocess.CalledProcessError):
        node(parts, theme, tmp_path, [{'kind': 'linux.tar.gz', 'look': look, 'names': said, 'file': 'none'}])
