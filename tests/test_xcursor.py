"""Check the Xcursor codec against independent pixel values and shipped themes."""
import hashlib
import io
import json
import shutil
import struct
import subprocess
import sys

import adwaita_quality
import pytest
import rsvg
import xcursor
from gitfixtures import REPO
from PIL import Image
from plain import plain
from test_os_pack import pack_inputs, run
from test_os_pack import small as pack_fixture

small = pack_fixture
SIZES = (24, 32, 48, 64, 96)
BASE = REPO / 'cursors'
NAMES = json.loads((BASE / 'names.json').read_bytes())
MORE = json.loads((REPO / 'catalogue.json').read_bytes())['more']['names']


def test_the_library_draws_what_the_program_draws():
    """The tests elsewhere compare with rsvg-convert, so both have to give the same pixels, with gradients and at odd sizes too."""
    for name in ('mac/src/wait/07.svg', 'windows-11/src/progress/03.svg', 'mac/src/nesw-resize.svg'):
        folder = BASE / name.split('/')[0] / 'src'
        source = plain((BASE / name).read_text(), folder).encode()
        for size in (24, 40, 96, 176, 256):
            with Image.open(io.BytesIO(subprocess.check_output(['rsvg-convert', '-w', str(size), '-h', str(size)], input=source))) as image:
                assert rsvg.draw(source, size).tobytes() == image.convert('RGBA').tobytes(), (name, size)
    for broken in (b'', b'<svg', b'<svg xmlns="http://www.w3.org/2000/svg"><path></svg>'):
        with pytest.raises(ValueError, match='librsvg'):
            rsvg.draw(broken, 32)
    with pytest.raises(ValueError, match='cairo'):
        rsvg.draw(b'<svg xmlns="http://www.w3.org/2000/svg" width="1" height="1"/>', 40000)


def test_roundtrip(tmp_path):
    frames = []
    for index, colour in enumerate(('red', 'blue')):
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="32" height="32">'
               f'<rect width="32" height="32" fill="{colour}" opacity=".5"/></svg>')
        frames.append(xcursor.Frame(tmp_path / f'{index}.svg', svg.encode(), 37 + index))
    drawing = xcursor.Drawing((8, 16), False, tuple(frames))
    data = xcursor.encode(drawing)
    assert data == xcursor.encode(drawing)
    assert struct.unpack_from('<4sIII', data) == (b'Xcur', 16, 65536, 10)
    images = xcursor.decode(data, 'probe')
    assert len(images) == 10
    for i, image in enumerate(images):
        size = SIZES[i // 2]
        kind, nominal, pos = struct.unpack_from('<III', data, 16 + 12*i)
        assert (kind, nominal) == (0xfffd0002, size)
        assert struct.unpack_from('<9I', data, pos) == (
            36, kind, size, 1, size, size, size//4, size//2, 37+i%2)
        pixel = (bytes((0, 0, 128, 128)), bytes((128, 0, 0, 128)))[i % 2]
        expected = pixel * (size * size)
        assert data[pos+36:pos+36+len(expected)] == expected
        assert image == (size, size, size, size//4, size//2, 37+i%2, expected)


@pytest.mark.parametrize('name', sorted(NAMES))
def test_adwaita(name):
    data = (BASE / name).read_bytes()
    images = xcursor.decode(data, name)
    assert xcursor.validate_os(data, name) == list(SIZES)
    if name in ('wait', 'watch', 'progress'):
        assert len(data) > 524288 and len(images) == 300
    for image, reference in zip(images, adwaita_quality.frames(name, data), strict=True):
        size = reference.size
        if name in ('copy', 'no-drop'):
            alpha = reference.image.getchannel('A')
            assert image.y == next(y for y in range(size) if alpha.getpixel((image.x, y)) >= 128)
        assert image == (size, size, size, reference.x, reference.y, reference.delay,
                         reference.image.tobytes('raw', 'BGRA'))


@pytest.mark.parametrize('offset,value', [
    (0, 0), (4, 12), (8, 0), (12, 0xffffffff), (16, 0), (20, 42), (24, 16),
    (36, 76), (76, 32), (80, 0), (84, 8), (88, 0), (92, 0), (96, 0),
    (100, 24), (104, 24), (None, None)])
def test_bad_image(offset, value):
    # The five-entry arrow table ends at byte 76, where its first image begins.
    data = bytearray((BASE / 'arrow').read_bytes())
    if offset is None:
        data.pop()
    else:
        struct.pack_into('<I', data, offset, value)
    with pytest.raises(ValueError, match='bad.cursor'):
        xcursor.decode(bytes(data), 'bad.cursor')


# The names that every set has, so these stay when a set gets more: SHA-256 over sorted name, NUL and file digest, last approved with the one resize arrow (D06 T03 §10), and for desktop with its first drawings (D01 T01 §5).
APPROVED = {
    'desktop': '6fa59fffa5fcc75820673ff827137fec10c58bb0a8a52fb6b6ac09e63f398cef',
    'mac': 'a6ec9aa09971e3b0d5c6b507b7f5aef4aea01a2cb722d4bbda16b723787d92bb',
    'windows-11': 'eac48eb2f5a4a5fa66b3762edcc1bf40aa12e5600a84cfb9f90b46b9a3460d58',
}


def test_cold_and_warm_publication(tmp_path):
    small = pack_inputs(tmp_path / 'inputs')
    assert len(NAMES) == 59
    for index in range(2):
        root = tmp_path / f'cold{index}'
        shutil.copytree(small, root, ignore=shutil.ignore_patterns('build', 'cursors'))
        base = root / 'cursors'
        for theme in APPROVED:
            approval = f'design/cursors-{theme}.json'
            shutil.copyfile(REPO / approval, root / approval)
        shutil.copyfile(REPO / 'catalogue.json', root / 'catalogue.json')
        shutil.copytree(BASE, base, ignore=shutil.ignore_patterns('xcursor'))
        run(root, sys.executable, 'tools/pack.py', 'build')
        files = []
        for theme, fingerprint in APPROVED.items():
            digest = hashlib.sha256()
            folder = base / theme / 'xcursor'
            approved = BASE / theme / 'xcursor'
            assert {p.name for p in folder.iterdir()} == NAMES.keys() | MORE.keys()
            representatives = {drawing: next(k for k, v in NAMES.items() if v == drawing)
                               for drawing in set(NAMES.values())}
            for name, drawing in sorted(NAMES.items()):
                p = folder / name
                assert p.is_file() and not p.is_symlink() and p.stat().st_nlink == 1
                assert p.read_bytes() == (approved / name).read_bytes() == (
                    approved / representatives[drawing]).read_bytes()
                digest.update(name.encode() + b'\0' + hashlib.sha256(p.read_bytes()).digest())
                files.append(p)
            assert digest.hexdigest() == fingerprint, theme
        assert len({p.stat().st_ino for p in files}) == len(files)
        before = [(p.stat().st_ino, p.stat().st_mtime_ns, p.read_bytes()) for p in files]
        run(root, sys.executable, 'tools/pack.py', 'build')
        assert before == [(p.stat().st_ino, p.stat().st_mtime_ns, p.read_bytes()) for p in files]
        for name in [*NAMES, 'COPYING']:
            assert (base / name).read_bytes() == (BASE / name).read_bytes()


@pytest.mark.parametrize('case', ['hardlink', 'extra'])
def test_invalid_warm_destination(small, case):
    folder = small / 'cursors/mac/xcursor'
    if case == 'hardlink':
        target = folder / 'default'
        target.unlink()
        target.hardlink_to(folder / 'arrow')
    else:
        target = folder / 'old-arrow'
        target.write_bytes(b'unlisted')
    before = target.read_bytes()
    for command in ('build', 'check'):
        error = run(small, sys.executable, 'tools/pack.py', command, ok=False)
        assert b'xcursor' in error and case.encode() in error
        assert target.read_bytes() == before


def test_overlapping_images():
    data = bytearray((BASE / 'arrow').read_bytes())
    data[28:40] = data[16:28]
    with pytest.raises(ValueError, match='overlapping'):
        xcursor.decode(data, 'duplicate')


@pytest.mark.parametrize('problem', ['trailing', 'premultiplied'])
def test_invalid_payload(problem):
    data = bytearray((BASE / 'arrow').read_bytes())
    if problem == 'trailing':
        data.append(0)
    else:
        data[112:116] = bytes((255, 0, 0, 1))
    with pytest.raises(ValueError, match=problem):
        xcursor.decode(data, 'payload')
