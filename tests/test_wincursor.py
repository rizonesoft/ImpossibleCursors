"""Verify Windows files against the source art and the native cursor loader."""
import base64
import errno
import io
import json
import os
import shutil
import struct
import sys
from pathlib import Path

import pytest
import wincursor as win
import xcursor
from gitfixtures import PACK_TIMEOUT, REPO, run_tree
from plain import plain
from PIL import Image
from test_os_pack import pack_inputs, real_names

import cursors

SIZES = (24, 32, 48, 64, 96)
NINE = (24, 32, 40, 48, 64, 96, 128, 192, 256)
HAS = {'linux': SIZES, 'mac': NINE, 'windows-11': NINE, 'desktop': NINE}     # in the words of this file, not of catalogue.json


def test_cur():
    images = []
    for n in SIZES:
        image = Image.new('RGBA', (n, n))
        image.putpixel((0, 0), (252, 35, 8, 128))
        image.putpixel((n-1, n-1), (8, 99, 200, 255))
        images.append(win.ImageFrame(n//4, n//2, image))
    data = win.cur(images)
    assert struct.unpack_from('<3H', data) == (0, 2, 8)
    for i, (n, frame) in enumerate(zip(SIZES, win.read_cur(data), strict=True)):
        w, h, _, _, x, y, length, pos = struct.unpack_from('<4B2H2I', data, 6 + 16*i)
        assert (w, h, x, y) == (n, n, n//4, n//2)
        assert frame == images[i]
        raw = data[pos:pos+length]
        if n >= 48:
            fallback = struct.unpack_from('<4B2H2I', data, 6 + 16*(i+3))
            assert fallback[:6] == (n, n, 0, 0, x, y)
            length, pos = fallback[6:]
            assert length == 40 + n*(4*n + 4*((n+31)//32))
            assert data[pos+40:pos+40+n*n*4] == frame.image.tobytes('raw', 'BGRA', 0, -1)
            damaged = bytearray(data)
            damaged[pos+40] ^= 1
            with pytest.raises(ValueError):
                win.read_cur(damaged)
            with Image.open(io.BytesIO(raw)) as png:
                assert png.format == 'PNG' and png.mode == 'RGBA' and png.tobytes() == images[i].image.tobytes()
        else:
            assert struct.unpack_from('<IiiHH', raw) == (40, n, 2*n, 1, 32)
            assert raw[40+4*(n-1):40+4*n] == bytes((200, 99, 8, 255))
            assert raw[40+4*n*(n-1):44+4*n*(n-1)] == bytes((8, 35, 252, 128))
            mask = raw[40+4*n*n:]
            assert len(mask) == n*4
            assert mask[:4] == (b'\xff\xff\xfe\0' if n == 24 else b'\xff\xff\xff\xfe')
            assert mask[-4] == 127


def test_cur_of_every_size():
    images = [win.ImageFrame(n//4, n//2, Image.effect_noise((n, n), 90).convert('RGBA')) for n in NINE]
    data = win.cur(images)
    assert [data[6 + 16*i] for i in range(9)] == [24, 32, 40, 48, 64, 96, 128, 192, 0]
    assert win.read_cur(data, NINE) == images
    # Pillow is another reader. It knows an ICO, which is a CUR but for one byte.
    with Image.open(io.BytesIO(b'\0\0\1\0' + data[4:])) as other:
        assert other.info['sizes'] == {(n, n) for n in NINE}
        for n, image in zip(NINE, images, strict=True):
            assert other.ico.getimage((n, n)).convert('RGBA').tobytes() == image.image.tobytes()
    for wrong in (images[1:], images[:-1], [*images, images[-1]], images[::-1]):
        with pytest.raises(ValueError):
            win.read_cur(win.cur(wrong), NINE)
    with pytest.raises(ValueError, match='CUR header'):
        win.read_cur(data)


def shown(path):
    """The pictures of a cursor file, whatever sizes it holds."""
    data = path.read_bytes()
    return win.read_ani(data, win.held(data))[0] if path.suffix == '.ani' else [win.read_cur(data, win.held(data))]


def test_a_set_has_the_sizes_that_it_names(tmp_path):
    assert {theme: xcursor.sizes(REPO, theme) for theme in HAS} == HAS
    for named in (None, [], [32, 48], [*SIZES, 257], [*SIZES, 96], [32, 24, 48, 64, 96], [*SIZES, 128.0], [True, *SIZES]):
        (tmp_path / 'catalogue.json').write_text(json.dumps({'sets': {'mac': {'sizes': named}}}))
        with pytest.raises(ValueError, match='sizes of mac'):
            xcursor.sizes(tmp_path, 'mac')


def test_one_wrong_picture_or_point_is_a_fault(built):
    root = built.parent
    names, registry = cursors.pack.cursor_catalogue(root)
    files = cursors.exports(root, 'mac', registry['mac'], names, cursors.contract.load(root)[0])
    cursors.verify_files(root, 'mac', dict(files))
    arrow, moving = built / 'mac/windows/arrow.cur', built / 'mac/windows/wait.ani'
    frames, (steps, ticks) = shown(arrow)[0], (shown(moving), win.read_ani(moving.read_bytes(), win.held(moving.read_bytes()))[1])
    soft = frames[5].image.resize((256, 256))
    late = [*steps[:7], [f._replace(image=steps[8][i].image) if i == 2 else f for i, f in enumerate(steps[7])], *steps[8:]]
    for path, data in ((arrow, win.cur([*frames[:-1], frames[-1]._replace(image=soft)])), (arrow, win.cur([frames[0]._replace(x=2), *frames[1:]])),
                       (moving, win.ani([win.cur(step) for step in late], [30]*24))):
        good = path.read_bytes()
        assert data != good
        path.write_bytes(data)
        with pytest.raises(ValueError, match=path.name):
            cursors.verify_files(root, 'mac', dict(files))
        path.write_bytes(good)


def test_rates():
    assert sum(win.rates([30]*24)) == 43
    assert win.rates([16]*60) == [1]*60
    assert win.rates([40, 70, 35]) == [2, 5, 2]


def command(root, *args, error=None):
    code, out, err = run_tree([sys.executable, 'tools/cursors.py', 'build', *args], cwd=root, timeout=PACK_TIMEOUT)
    if error:
        assert code and error in err and 'Traceback' not in err, (code, out, err)
    else:
        assert code == 0, err
    return out.strip()


def example(tmp_path):
    root = pack_inputs(tmp_path / 'brand', shipped=False)
    (root / 'cursors').rename(tmp_path / 'synthetic')
    for theme in ('windows-11', 'mac', 'desktop'):
        shutil.copy(REPO / f'design/cursors-{theme}.json', root / 'design')
    shutil.copytree(REPO / 'cursors', root / 'cursors', ignore=shutil.ignore_patterns('windows', 'xcursor', 'linux'))
    real_names(root)
    return root


@pytest.fixture(scope='module')
def built(tmp_path_factory):
    root = example(tmp_path_factory.mktemp('real'))
    command(root, 'dummy', error='unrecognized')
    command(root, '--theme', '../mac', error='unknown')
    command(root, '--theme', 'unknown', error='unknown')
    command(root, '--theme', 'mac')
    assert not (root / 'cursors/windows-11/windows').exists()
    assert not (root / 'cursors/windows-11/xcursor').exists()
    command(root)
    files = [p for p in (root / 'cursors').rglob('*') if p.is_file()]
    before = {p: p.stat() for p in files}
    assert command(root) == '0 cursor files written'
    assert all(os.path.samestat(p.stat(), st) and p.stat().st_mtime_ns == st.st_mtime_ns for p, st in before.items())
    return root / 'cursors'


DRAW = ['pencil', 'brush', 'eraser', 'fill', 'color-picker', 'rotate', 'dot']      # no role of Windows: a program loads the file


def expected_roles(theme):
    roles = ['arrow', 'help', 'working', 'busy', 'crosshair', 'text', 'pen', 'unavailable', 'vertical', 'horizontal', 'nwse', 'nesw', 'move', 'alternate', 'hand', 'pin', 'person']
    aliases = ['arrow', 'help', 'progress', 'wait', 'crosshair', 'text', 'crosshair' if theme == 'linux' else 'pencil', 'not-allowed', 'ns-resize', 'ew-resize', 'nwse-resize', 'nesw-resize', 'move', 'arrow', 'pointer', 'arrow', 'pointer']
    expected = [stem + ('.ani' if alias in ('wait', 'progress') else '.cur')
                for stem, alias in zip(roles, aliases, strict=True)]
    return expected, aliases


@pytest.mark.parametrize('theme', ['linux', 'mac', 'windows-11', 'desktop'])
def test_installer_and_aliases(built, theme):
    dest = built / theme / 'windows'
    expected, aliases = expected_roles(theme)
    folder = 'Cursors\\Impossible-' + theme
    lines = (dest / 'install.inf').read_bytes().decode('ascii').splitlines()
    assert lines[:11] == ['[Version]', 'Signature="$Windows NT$"', '', '[DefaultInstall]', 'CopyFiles=CursorFiles',
                          'AddReg=CursorScheme', '', '[DestinationDirs]', f'CursorFiles=10,"{folder}"', '', '[CursorFiles]']
    copies = expected + (['COPYING', 'AUTHORS.txt'] if theme == 'linux' else [f'{name}.cur' for name in DRAW])
    end = 11 + len(copies)
    assert lines[11:end] == copies
    if theme == 'linux':
        documents = {name: (dest / name).read_bytes() for name in lines[11:end]}
        assert documents['COPYING'] == (REPO / 'cursors/COPYING').read_bytes()
        assert b'GNOME Project' in documents['AUTHORS.txt'] and b'adwaita-icon-theme' in documents['AUTHORS.txt']
    paths = ','.join(f'%%SystemRoot%%\\{folder}\\{name}' for name in expected)
    assert lines[end:end+5] == ['', '[SourceDisksNames]', '1="Impossible cursors",,,', '', '[SourceDisksFiles]']
    assert lines[end+5:end+5+len(copies)] == [name + '=1' for name in copies]
    flags = '0x00020002' if theme == 'mac' else '0x00020000'
    assert lines[end+5+len(copies):] == ['', '[CursorScheme]',
                          f'HKCU,"Control Panel\\Cursors\\Schemes","Impossible {theme}",{flags},"{paths}"']
    for name, alias in zip(expected, aliases, strict=True):
        assert (dest / name).read_bytes() == (dest / (alias + Path(name).suffix)).read_bytes()
    sources = REPO / 'cursors'
    names = json.loads((sources / 'names.json').read_bytes())
    if theme != 'linux':
        names |= json.loads((REPO / 'catalogue.json').read_bytes())['more']['names']
        sources = sources / theme / 'xcursor'
    for name in names:
        data = (sources / name).read_bytes()
        if theme != 'linux':
            assert (built / theme / 'xcursor' / name).read_bytes() == data
        images = xcursor.decode(data, name)
        count = len(images)//5
        if count > 1:
            raw = (dest / (name + '.ani')).read_bytes()
            frames, ticks = win.read_ani(raw, win.held(raw))
            assert len(frames) == count
            assert ticks == ([1]*60 if theme == 'linux' else [2, 2, 1, 2, 2]*4 + [2, 2, 1, 2])
        else:
            raw = (dest / (name + '.cur')).read_bytes()
            frames = [win.read_cur(raw, win.held(raw))]
        for i, image in enumerate(images):
            actual = frames[i % count][win.held(raw).index(SIZES[i // count])]
            assert (actual.x, actual.y) == (image.x, image.y)
            assert actual.image.size == (image.width, image.height)
            # Verify straight alpha independently by reconstructing the source channels.
            expected = Image.frombytes('RGBA', actual.image.size, image.pixels, 'raw', 'BGRA')
            for channel, original in zip(actual.image.split()[:3], expected.split()[:3], strict=True):
                from PIL import ImageChops
                restored = ImageChops.multiply(channel, actual.image.getchannel('A'))
                assert max(ImageChops.difference(restored, original).getextrema()) <= 1
            assert actual.image.getchannel('A') == expected.getchannel('A')


@pytest.mark.parametrize('theme', ['mac', 'linux', 'windows-11', 'desktop'])
def test_windows_loader(built, theme, tmp_path):
    shell = shutil.which('pwsh.exe') or shutil.which('powershell.exe')
    if not shell:
        pytest.skip('Windows PowerShell unavailable')

    def native(path):
        if os.name == 'nt':
            name = str(path)
        else:
            code, name, err = run_tree(['wslpath', '-w', str(path)])
            assert not code, err
        return "'" + name.strip().replace("'", "''") + "'"

    folder = (REPO / 'cursors' if theme != 'linux' else built) / theme / 'windows'
    destination = tmp_path / 'Cursors' / ('Impossible-' + theme)
    destination.mkdir(parents=True)
    names, _ = expected_roles(theme)
    names.extend(['COPYING', 'AUTHORS.txt'] if theme == 'linux' else [f'{name}.cur' for name in DRAW])
    sources = ','.join("'" + name + "'" for name in names)
    probes = ['arrow', 'copy', 'no-drop'] if theme == 'linux' else ['arrow']
    # Extra Adwaita aliases ship beside the scheme but have no Windows role.
    paths = [((destination if key + '.cur' in names else folder) / (key + '.cur')) for key in probes]
    script = (f"$ErrorActionPreference='Stop'; Add-Type -Path {native(REPO / 'tests/CursorProbe.cs')}; "
              f"[CursorProbe]::CheckSources({native(folder / 'install.inf')},@({sources}),{native(destination)}); "
              f"[CursorProbe]::Check({native(destination / 'arrow.cur')},$false); "
              f"[CursorProbe]::Check({native(destination / 'busy.ani')},$true); "
              + '; '.join(f"foreach ($n in {','.join(map(str, SIZES))}) {{ [CursorProbe]::Check({native(path)},$false,$n) }}"
                          for path in paths))
    if theme == 'mac':
        for name in ('busy.ani', 'working.ani'):
            script += f"; [CursorProbe]::Frames({native(destination / name)})"
    status, out, err = run_tree([shell, '-NoProfile', '-NonInteractive', '-Command', script])
    assert status == 0, err
    assert {p.name: p.read_bytes() for p in destination.iterdir()} == {name: (folder / name).read_bytes() for name in names}
    lines = out.splitlines()
    if theme == 'mac':
        steps = lines[2+len(SIZES):]
        lines = lines[:2+len(SIZES)]
        assert len(steps) == 48
        for start, alias in [(0, 'wait'), (24, 'progress')]:
            data = (REPO / 'cursors/mac/xcursor' / alias).read_bytes()
            frames = [frame for frame in xcursor.decode(data, alias) if frame.nominal == 32]
            rates = [2, 2, 1, 2, 2]*4 + [2, 2, 1, 2]
            for index, (frame, rate) in enumerate(zip(frames, rates, strict=True)):
                ticks, width, x, y, pixels = steps[start+index].split()
                assert (int(ticks), int(width), int(x), int(y)) == (rate, 32, frame.x, frame.y)
                drawn = base64.b64decode(pixels, validate=True)
                # Windows and librsvg can round premultiplied channels differently.
                assert max(abs(a-b) for a, b in zip(drawn, frame.pixels, strict=True)) <= 1, (alias, index)
    assert [int(line.split()[0]) for line in lines[2:]] == list(SIZES)*len(probes)
    for name, line in zip(('arrow', 'wait', *(key for key in probes for _ in SIZES)), lines, strict=True):
        size, x, y = map(int, line.split())
        source = REPO / ('cursors' if theme == 'linux' else f'cursors/{theme}/xcursor') / name
        first = next(i for i in xcursor.decode(source.read_bytes(), name) if i.nominal == size)
        assert (x, y) == (first.x, first.y)
    print('LoadCursorFromFileW and DrawIconEx passed', lines)


@pytest.mark.parametrize('theme', ['mac', 'linux', 'windows-11', 'desktop'])
def test_windows_shows_each_size_as_it_is_drawn(theme):
    if not (shutil.which('pwsh.exe') or shutil.which('powershell.exe')):
        pytest.skip('Windows PowerShell unavailable')
    import windows_sizes
    assert list(windows_sizes.faults(theme)) == []


def test_each_role_has_the_steps_of_the_slider(built, tmp_path):
    import windows_sizes
    for theme in HAS:
        assert windows_sizes.incomplete(theme, built / theme / 'windows') == []
    folder = tmp_path / 'windows'
    shutil.copytree(built / 'desktop/windows', folder)
    for name, change, said in (('hand.cur', lambda f, t: win.cur([i for i in f[0] if i.image.width != 112]), 'the sizes'),
                               ('busy.ani', lambda f, t: win.ani([win.cur(step) for step in f[:-1]], [30]*23), '23 pictures'),
                               ('busy.ani', lambda f, t: win.ani([win.cur(step) for step in (*f, f[0])], [30]*25), '25 pictures')):
        good = (folder / name).read_bytes()
        frames, ticks = win.read_ani(good, win.held(good)) if name.endswith('.ani') else ([win.read_cur(good, win.held(good))], None)
        (folder / name).write_bytes(change(frames, ticks))
        found = windows_sizes.incomplete('desktop', folder)
        assert found and all(name in fault and said in fault for fault in found)
        (folder / name).write_bytes(good)


def test_an_animation_leaves_out_the_largest_steps_that_do_not_fit():
    noise = Image.effect_noise((256, 256), 90).convert('RGBA')

    def steps(dots):
        made = []
        for n in sorted({*NINE, *xcursor.SLIDER}):
            image = Image.new('RGBA', (n, n), 'black')
            image.paste(noise.crop((0, 0, min(n, dots), min(n, dots))))
            made.append(win.ImageFrame(1, 2, image))
        return [made, made]
    every = sorted({*NINE, *xcursor.SLIDER})
    assert [f.image.width for f in win.fit(steps(8))[0]] == every       # all fit
    kept = [f.image.width for f in win.fit(steps(40))[1]]
    left = [n for n in xcursor.SLIDER if n not in kept]
    assert left and left == list(xcursor.SLIDER)[-len(left):] and set(NINE) <= set(kept)
    last = lambda sizes: struct.unpack_from('<I', win.cur([f for f in steps(40)[0] if f.image.width in sizes]), 6 + 16*len(sizes) - 4)[0]
    assert last(kept) <= 65535 < last(sorted([*kept, left[0]]))
    whole = win.cur(steps(40)[0])
    with pytest.raises(ValueError, match='before its last picture'):
        win.ani([whole, whole], [30, 30])
    with pytest.raises(ValueError, match='sizes'):
        win.fitting(NINE[1:], (*NINE, *xcursor.SLIDER))


def test_partial_build(tmp_path, monkeypatch):
    root = example(tmp_path)
    dest = root / 'cursors/mac/windows'
    dest.mkdir()
    unrelated = dest / 'notes'
    unrelated.write_bytes(b'keep')
    arrow = dest / 'arrow.cur'
    arrow.write_bytes(b'my cursor')
    command(root, '--theme', 'mac', error='unowned')
    assert arrow.read_bytes() == b'my cursor'
    arrow.rename(dest / 'saved')
    command(root, '--theme', 'mac')
    hot = root / 'cursors/mac/src/hotspots.json'
    data = json.loads(hot.read_bytes())
    data['hotspots']['arrow'] = [2, 2]
    hot.write_text(json.dumps(data))
    clean = tmp_path / 'clean'
    shutil.copytree(root, clean, ignore=shutil.ignore_patterns('windows', 'xcursor', 'build'))
    command(clean, '--theme', 'mac')
    publish = cursors.publish_change
    previous = arrow.read_bytes()

    def fail(root, target, before, payload):
        if target.name == 'default.cur':
            raise OSError('simulated full disk')
        publish(root, target, before, payload)

    with monkeypatch.context() as patch:
        patch.setattr(cursors, 'publish_change', fail)
        with pytest.raises(OSError, match='full disk'):
            cursors.build(root, 'mac')
    assert arrow.read_bytes() != previous
    assert json.loads((dest / 'outputs.json').read_bytes())['pending']
    command(root, '--theme', 'mac')
    assert not json.loads((dest / 'outputs.json').read_bytes())['pending']
    assert shown(arrow)[0][1].x == 2
    assert (dest / 'default.cur').read_bytes() == arrow.read_bytes()
    assert unrelated.read_bytes() == b'keep' and (dest / 'saved').read_bytes() == b'my cursor'
    assert not (root / 'cursors/windows-11/windows').exists()
    def outputs(base):
        folder = base / 'cursors/mac'
        return {p.relative_to(folder): p.read_bytes() for kind in ('windows', 'xcursor')
                for p in (folder / kind).rglob('*') if p.is_file()}

    recovered = outputs(root)
    del recovered[Path('windows/notes')], recovered[Path('windows/saved')]
    assert recovered == outputs(clean)
    assert command(root, '--theme', 'mac') == '0 cursor files written'


def test_straight_alpha(built):
    info = json.loads((REPO / 'cursors/mac/src/hotspots.json').read_bytes())
    for name, drawing, frames in (('arrow', 'arrow.svg', shown(built / 'mac/windows/arrow.cur')[0]), ('wait', 'wait/07.svg', shown(built / 'mac/windows/wait.ani')[7])):
        assert name not in info.get('pixel_centres', [])
        assert set(NINE) <= {frame.image.width for frame in frames}
        for frame in frames:
            size = frame.image.width
            source = plain((REPO / 'cursors/mac/src' / drawing).read_text(), REPO / 'cursors/mac/src').encode()
            code, png, err = run_tree(['rsvg-convert', '-w', str(size), '-h', str(size)], text=False, input_data=source)
            assert not code, err
            with Image.open(io.BytesIO(png)) as image:
                assert frame.image.tobytes() == image.convert('RGBA').tobytes()
            assert (frame.x, frame.y) == tuple((n*size + 16)//32 for n in info['hotspots'][name])


@pytest.mark.parametrize('offset', [2, 6, 10, 18, 86, 134, 176 + 24*24*4])
def test_malformed_cur(offset):
    data = bytearray(win.cur([win.ImageFrame(1, 2, Image.new('RGBA', (size, size))) for size in SIZES]))
    data[offset] ^= 255
    with pytest.raises(ValueError):
        win.read_cur(data)


def test_animation():
    frames = [win.cur([win.ImageFrame(1, 2, Image.new('RGBA', (n, n), shade)) for n in SIZES])
              for shade in ('red', 'green', 'blue')]
    data = win.ani(frames, [40, 70, 35])
    images, ticks = win.read_ani(data)
    assert [win.cur(frame) for frame in images] == frames
    assert ticks == [2, 5, 2]
    for offset in (0, 4, 8, 12, 16, 24, 28, 52, 56, 64, 76, 84, 96, 104, 108, 112):
        broken = bytearray(data)
        broken[offset] ^= 255
        with pytest.raises(ValueError):
            win.read_ani(broken)


@pytest.mark.parametrize('theme', ['desktop'])
def test_a_set_whose_build_stopped_is_refused_until_the_same_command_ends_it(theme, tmp_path, monkeypatch):
    """Killed, on a full disk and with a file that a program holds: no archive is made from it, and nothing else is touched."""
    root = pack_inputs(tmp_path / 'brand', shipped=False)
    shutil.copy(REPO / f'design/cursors-{theme}.json', root / 'design')
    listed = json.loads((root / 'catalogue.json').read_bytes())
    listed['more'] = {'sets': [theme], 'names': json.loads((REPO / 'catalogue.json').read_bytes())['more']['names']}
    (root / 'catalogue.json').write_text(json.dumps(listed))
    shutil.rmtree(root / 'cursors' / theme)
    shutil.copytree(REPO / 'cursors' / theme, root / 'cursors' / theme)
    dest = root / 'cursors' / theme / 'windows'
    whole = {p: p.read_bytes() for p in dest.iterdir()}
    cursors.finished(root, theme)
    publish = cursors.publish_change

    for stop in (KeyboardInterrupt('killed'), OSError(errno.ENOSPC, 'disk full'), PermissionError(errno.EACCES, 'held open')):
        for name in ('arrow.cur', 'text.cur', 'wait.ani'):      # what an older build has written
            (dest / name).unlink()
        record = json.loads((dest / 'outputs.json').read_bytes())
        for name in ('arrow.cur', 'text.cur', 'wait.ani'):
            del record['files']['windows/' + name]
        (dest / 'outputs.json').write_bytes(cursors.inventory(theme, record['files']))
        (dest.parent / 'mine.txt').write_bytes(b'keep')

        def fail(root, target, before, data, stop=stop):
            if target.name == 'text.cur':
                raise stop
            publish(root, target, before, data)

        with monkeypatch.context() as patch:
            patch.setattr(cursors, 'publish_change', fail)
            with pytest.raises(type(stop)):
                cursors.build(root, theme)
        with pytest.raises(ValueError, match=f'cursors/{theme}: its build has not ended, run'):
            cursors.finished(root, theme)
        cursors.build(root, theme)
        cursors.finished(root, theme)
        assert {p: p.read_bytes() for p in dest.iterdir()} == whole
        assert (dest.parent / 'mine.txt').read_bytes() == b'keep'
    (dest / 'text.cur').write_bytes(b'edited')
    with pytest.raises(ValueError, match='text.cur: not as its build left it'):
        cursors.finished(root, theme)


def test_concurrent_change_before_completion(tmp_path, monkeypatch):
    root = pack_inputs(tmp_path / 'brand', shipped=False)
    dest = root / 'cursors/mac/windows'
    publish = cursors.publish_change

    def concurrent_change(root, target, before, data):
        publish(root, target, before, data)
        if target.name == 'install.inf':
            (dest / 'arrow.cur').write_bytes(b'keep this edit')

    monkeypatch.setattr(cursors, 'publish_change', concurrent_change)
    with pytest.raises(ValueError, match='changed'):
        cursors.build(root, 'mac')
    assert (dest / 'arrow.cur').read_bytes() == b'keep this edit'
    assert json.loads((dest / 'outputs.json').read_bytes())['pending']


def test_warm_render_count(tmp_path, monkeypatch):
    root = pack_inputs(tmp_path / 'brand', shipped=False)
    cursors.build(root, 'mac')
    calls = []
    monkeypatch.setattr(xcursor.rsvg, 'draw', lambda *asked: calls.append(asked))
    assert cursors.build(root, 'mac') == 0 and not calls


def test_bad_windows_output(tmp_path, monkeypatch):
    root = example(tmp_path)
    monkeypatch.setattr(win, 'cur', lambda frames: b'broken')
    with pytest.raises(ValueError, match='CUR'):
        cursors.build(root, 'linux')
    assert not (root / 'cursors/linux').exists()


def test_empty_linux(tmp_path):
    root = example(tmp_path)
    (root / 'cursors/linux').mkdir()
    cursors.build(root, 'linux')
    assert (root / 'cursors/linux/windows/install.inf').is_file()


def test_linked_license(tmp_path):
    root = pack_inputs(tmp_path / 'brand', shipped=False)
    license_file = root / 'LICENSE'
    license_file.rename(tmp_path / 'original')
    license_file.symlink_to(tmp_path / 'original')
    with pytest.raises(ValueError, match='LICENSE'):
        cursors.build(root, 'mac')


def test_case_collision(tmp_path):
    root = pack_inputs(tmp_path / 'brand', shipped=False)
    registry = root / 'cursors/themes.json'
    doc = json.loads(registry.read_bytes())
    doc['themes'].append(cursors.pack.cursor_entry('Mac'))
    registry.write_text(json.dumps(doc))
    (root / 'cursors/Mac').mkdir()
    with pytest.raises(ValueError, match='collision'):
        cursors.build(root, 'mac')


def test_png_end():
    data = win.bitmap(Image.new('RGBA', (48, 48)))
    for damaged in [data[:-12] + b'\0\0\0\1' + data[-8:], data + b'junk' + data[-8:]]:
        with pytest.raises(ValueError, match='PNG'):
            win.read_bitmap(damaged, 48)


@pytest.mark.parametrize('stop', [True, False])
def test_save_during_exchange(tmp_path, stop):
    root = pack_inputs(tmp_path / 'brand', shipped=False)
    folder = root / 'cursors/mac/xcursor'
    folder.mkdir()
    path = folder / 'arrow'
    path.write_bytes(b'old')
    script = """import os, sys, cursors, safe_files
from pathlib import Path
root = Path.cwd()
path = root / 'cursors/mac/xcursor/arrow'
def interrupt(event, args):
    if event == 'os.rename' and str(args[1]).endswith('/arrow'):
        edit()
def edit():
    if sys.argv[1] == 'True':
        os._exit(77)
    path.write_bytes(b'edit')
rename = safe_files.rename_atomic
def move(first, second, flags):
    if second.name == 'arrow':
        edit()
    rename(first, second, flags)
sys.addaudithook(interrupt)
safe_files.rename_atomic = move
try:
    cursors.publish_change(root, path, b'old', b'new')
except ValueError:
    sys.exit(78)
"""
    code, _, err = run_tree([sys.executable, '-c', script, str(stop)], cwd=root,
                            env={**os.environ, 'PYTHONPATH': str(root / 'tools')})
    assert code == (77 if stop else 78), err
    assert path.read_bytes() == (b'old' if stop else b'edit')
    assert list(folder.iterdir()) == [path]
    if stop:
        cursors.publish_change(root, path, b'old', b'new')
        assert path.read_bytes() == b'new'


def test_matching_unowned_cursor(tmp_path):
    target = tmp_path / 'cursors/mac/windows/arrow.cur'
    target.parent.mkdir(parents=True)
    target.write_bytes(b'personal copy')
    with pytest.raises(ValueError, match='unowned'):
        cursors.prepare(tmp_path, 'mac', {target: target.read_bytes()}, {})
    assert target.read_bytes() == b'personal copy'
    assert not (target.parent / 'outputs.json').exists()


def test_linux_publication(tmp_path, monkeypatch):
    import pack

    root = example(tmp_path)
    dest = root / 'cursors/linux/windows'
    publish = cursors.publish_change

    def fail(root, path, old, new):
        if path.name == 'COPYING':
            assert (dest / 'install.inf').is_file()
            raise OSError('disk full')
        publish(root, path, old, new)

    with monkeypatch.context() as patch:
        patch.setattr(cursors, 'publish_change', fail)
        with pytest.raises(OSError, match='disk full'):
            cursors.build(root, 'linux')
    with pytest.raises(ValueError, match='linux/windows'):
        pack.pack(root)
    command(root, '--theme', 'linux')
    shipped = REPO / 'cursors/linux/windows'
    assert {p.name: p.read_bytes() for p in dest.iterdir()} == {p.name: p.read_bytes() for p in shipped.iterdir()}
    before = {p: p.stat() for p in dest.iterdir()}
    assert command(root, '--theme', 'linux') == '0 cursor files written'
    for path in ['cursors/COPYING', 'CREDITS.md']:
        file = root / path
        original = file.read_bytes()
        file.write_text('substitute')
        command(root, '--theme', 'linux', error=path)
        file.write_bytes(original)
    assert all(os.path.samestat(p.stat(), st) and p.stat().st_mtime_ns == st.st_mtime_ns for p, st in before.items())


def test_linux_archive(tmp_path, monkeypatch):
    import release
    from gitfixtures import git

    import pack

    root = pack_inputs(tmp_path / 'pack')
    dest = root / 'cursors/linux/windows'
    pack.pack(root, build=True)
    record = dest / 'outputs.json'
    for name in ['COPYING', 'arrow.cur', 'outputs.json', 'AUTHORS.txt']:
        path = dest / name
        original = path.read_bytes()
        path.unlink()
        with pytest.raises(ValueError, match='linux/windows'):
            pack.pack(root)
        path.write_bytes(original)
        state = json.loads(record.read_bytes())
        if path == record:
            state['pending'] = True
        else:
            path.write_bytes(b'wrong')
            state['files']['windows/' + name] = [cursors.digest(b'wrong')]
        record.write_text(json.dumps(state, indent=2, sort_keys=True) + '\n')
        with pytest.raises(ValueError, match='linux/windows'):
            pack.pack(root)
        path.write_bytes(original)
        record.write_bytes((REPO / 'cursors/linux/windows/outputs.json').read_bytes())
    pack.pack(root)
    dest.rename(tmp_path / 'removed')
    with pytest.raises(ValueError, match='linux/windows'):
        pack.pack(root)
    # Borrow the actual objects, and put the damaged descendant in a disposable repository.
    repo = tmp_path / 'history'
    git(tmp_path, 'clone', '--shared', '--no-checkout', str(REPO), str(repo))
    good = git(repo, 'rev-parse', 'HEAD').strip()
    git(repo, 'read-tree', good)
    git(repo, 'rm', '-r', '--cached', 'cursors/linux')
    damaged = git(repo, 'commit-tree', git(repo, 'write-tree').strip(), '-p', good, '-m', 'missing export').strip()
    monkeypatch.setattr(release, 'ROOT', repo)
    checked = []
    verify = cursors.verify_linux

    def observe(*args):
        verify(*args)
        checked.append(True)

    monkeypatch.setattr(cursors, 'verify_linux', observe)
    release.verify_archive(good)
    assert checked == [True]
    with pytest.raises(ValueError, match='linux/windows'):
        release.verify_archive(damaged)


def test_checker_dependencies():
    script = "import sys; sys.modules['markdown_it'] = None; import pack; from cursors import verify_linux"
    code, _, error = run_tree([sys.executable, '-B', '-c', script], cwd=REPO / 'tools')
    assert not code, error


def test_oversized_export(tmp_path, monkeypatch):
    root = pack_inputs(tmp_path / 'brand')
    dest = root / 'cursors/linux/windows/arrow.cur'
    with dest.open('wb') as stream:
        stream.truncate(1 << 24)
    opened = Path.open
    limit = (REPO / 'cursors/linux/windows/arrow.cur').stat().st_size + 1

    class Oversized(io.BytesIO):
        def read(self, size=-1):
            assert 0 <= size <= limit, 'unbounded read of oversized file'
            return super().read(size)

    def bounded(path, *args, **kwargs):
        if path == dest:
            return Oversized(bytes(limit))
        return opened(path, *args, **kwargs)

    monkeypatch.setattr(Path, 'open', bounded)
    names, registry = cursors.pack.cursor_catalogue(root)
    with pytest.raises(ValueError, match='arrow.cur'):
        cursors.verify_linux(root, names, registry)


def test_fresh_inputs(tmp_path):
    example(tmp_path)
    assert not list(tmp_path.rglob('outputs.json'))


@pytest.mark.parametrize('theme', ['windows-11', 'mac', 'desktop'])
def test_drawn_export(theme, built):
    shipped = REPO / 'cursors' / theme / 'windows'
    fresh = built / theme / 'windows'
    assert {p.name for p in shipped.iterdir()} == {p.name for p in fresh.iterdir()}
    for path in fresh.iterdir():
        assert (shipped / path.name).read_bytes() == path.read_bytes()


@pytest.mark.parametrize('theme', ['windows-11', 'mac', 'desktop'])
def test_drawn_checks(theme, tmp_path):
    import pack

    root = pack_inputs(tmp_path / 'pack')
    dest = root / 'cursors' / theme / 'windows'
    pack.pack(root, build=True)
    pack.pack(root)
    for name in ['install.inf', 'default.cur', 'outputs.json']:
        path = dest / name
        raw = path.read_bytes()
        path.unlink()
        with pytest.raises(ValueError, match=f'{theme}/windows'):
            pack.pack(root)
        path.write_bytes(raw)
    inventory = dest / 'outputs.json'
    original = inventory.read_bytes()
    state = json.loads(original)
    state['pending'] = True
    inventory.write_text(json.dumps(state))
    with pytest.raises(ValueError, match='outputs.json'):
        pack.pack(root)
    path = dest / 'default.cur'
    raw = path.read_bytes()
    path.write_bytes(b'bad')
    state['files']['windows/default.cur'] = [cursors.digest(b'bad')]
    inventory.write_bytes(cursors.inventory(theme, state['files']))
    with pytest.raises(ValueError, match='default.cur'):
        pack.pack(root)
    path.write_bytes(raw)
    inventory.write_bytes(original)
    dest.rename(tmp_path / 'omitted')
    with pytest.raises(ValueError, match=f'{theme}/windows'):
        pack.pack(root)


@pytest.mark.parametrize('theme', ['windows-11', 'mac', 'desktop'])
def test_drawn_archive(theme, tmp_path, monkeypatch):
    import release
    from gitfixtures import git

    repo = tmp_path / 'history'
    git(tmp_path, 'clone', '--shared', '--no-checkout', str(REPO), str(repo))
    good = git(repo, 'rev-parse', 'HEAD').strip()
    git(repo, 'read-tree', good)
    git(repo, 'rm', '-r', '--cached', f'cursors/{theme}/windows')
    tree = git(repo, 'write-tree').strip()
    missing = git(repo, 'commit-tree', tree, '-p', good, '-m', 'missing Windows export').strip()
    monkeypatch.setattr(release, 'ROOT', repo)
    release.verify_archive(good)
    with pytest.raises(ValueError, match=f'{theme}/windows'):
        release.verify_archive(missing)


def test_the_form_of_an_older_scheme_is_right_only_in_its_archive(tmp_path):
    """Before 1.4.4 install.inf named the folder of Windows in full."""
    base = tmp_path / 'cursors/mac/windows'
    base.mkdir(parents=True)
    now = (REPO / 'cursors/mac/windows/install.inf').read_bytes()
    old = win.former(now)
    assert b'%10%\\Cursors' in old and b',0x00000002,' in old and b'SystemRoot' not in old and win.former(old) == old
    for held, archived in ((now, False), (now, True), (old, True), (old, False)):
        (base / 'install.inf').write_bytes(held)
        (base / 'outputs.json').write_bytes(cursors.inventory('mac', {'windows/install.inf': [cursors.digest(held)]}))
        if held == old and not archived:
            with pytest.raises(ValueError, match='install.inf: missing or stale'):
                cursors.verify_files(tmp_path, 'mac', {base / 'install.inf': now}, archived)
        else:
            cursors.verify_files(tmp_path, 'mac', {base / 'install.inf': now}, archived)


def test_an_older_release_is_judged_by_the_sets_it_had(tmp_path, monkeypatch):
    """1.1.0 came before Desktop. A set that was there once is asked for in every later commit, also when all of it is gone."""
    import release
    from gitfixtures import git

    release.verify_asset('cursor', 'default', '079a56772399fa1ae690a72c9c1463f80b48c17e')
    repo = tmp_path / 'history'
    git(tmp_path, 'clone', '--shared', '--no-checkout', str(REPO), str(repo))
    head = git(repo, 'rev-parse', 'HEAD').strip()
    git(repo, 'read-tree', head)
    git(repo, 'rm', '-r', '--cached', 'cursors/desktop')
    themes = json.loads((REPO / 'cursors/themes.json').read_bytes())
    themes['themes'] = [row for row in themes['themes'] if row['name'] != 'desktop']
    (tmp_path / 'themes.json').write_text(json.dumps(themes))
    blob = git(repo, 'hash-object', '-w', str(tmp_path / 'themes.json')).strip()
    git(repo, 'update-index', '--cacheinfo', f'100644,{blob},cursors/themes.json')
    gone = git(repo, 'commit-tree', git(repo, 'write-tree').strip(), '-p', head, '-m', 'no Desktop').strip()
    monkeypatch.setattr(release, 'ROOT', repo)
    with pytest.raises(ValueError, match="missing or unregistered cursor themes: .'desktop'"):
        release.verify_archive(gone)


@pytest.mark.parametrize('omission', ['wait/01.svg', 'wait/frames.json', 'hotspots.json', 'names.json'])
@pytest.mark.parametrize('theme', ['windows-11', 'mac', 'desktop'])
def test_approval_inputs(theme, tmp_path, omission):
    root = example(tmp_path)
    approval = root / f'design/cursors-{theme}.json'
    data = json.loads(approval.read_bytes())
    omitted = next(item for item in data['files'] if item.endswith('/' + omission))
    assert (root / omitted).is_file()
    data['files'].remove(omitted)
    approval.write_text(json.dumps(data))
    with pytest.raises(ValueError, match=omitted):
        cursors.build(root, theme)
    assert not (root / f'cursors/{theme}/windows').exists()


@pytest.mark.parametrize('theme', ['windows-11', 'mac', 'desktop'])
def test_theme_status(theme, tmp_path):
    import copy

    import pack

    manifest = pack.read(REPO / 'pack/manifest.json')
    names = {*pack.read(REPO / 'cursors/names.json'), *json.loads((REPO / 'catalogue.json').read_bytes())['more']['names']}

    configured = pack.read(REPO / 'defaults.json')

    def check(data, defaults=configured):
        assert data['defaults']['cursor_theme'] == defaults['cursor_theme']
        assert [row['status'] for row in data['themes'] if row['name'] == theme] == ['hand-authored']
        aliases = [item for item in data['assets'] if item.get('theme') == theme and item['kind'] == 'cursor']
        assert len(aliases) == len(names) == 68 and {item['name'] for item in aliases} == names
        assert all(item['status'] == 'hand-authored' for item in aliases)

    check(manifest)
    alternate = copy.deepcopy(manifest)
    alternate['defaults']['cursor_theme'] = 'mac'
    check(alternate, {'cursor_theme': 'mac'})
    with pytest.raises(AssertionError):
        check(alternate, {'cursor_theme': 'linux'})
    root = pack_inputs(tmp_path / 'pack')
    pack.pack(root, build=True)
    path = root / 'pack/manifest.json'
    original = pack.read(path)
    for group, field in [('themes', 'name'), ('assets', 'theme')]:
        changed = copy.deepcopy(manifest)
        next(row for row in changed[group] if row.get(field) == theme)['status'] = 'generated'
        with pytest.raises(AssertionError):
            check(changed)
        invalid = copy.deepcopy(original)
        next(row for row in invalid[group] if row.get(field) == theme)['status'] = 'generated'
        path.write_text(json.dumps(invalid, sort_keys=True, indent=2) + '\n')
        with pytest.raises(ValueError, match='pack/manifest.json: missing or stale'):
            pack.pack(root)


def test_incomplete_history(tmp_path, monkeypatch):
    import release
    from gitfixtures import git

    full = tmp_path / 'full'
    git(tmp_path, 'init', '-b', 'main', str(full))
    for message in ('first', 'second'):
        git(full, 'commit', '--allow-empty', '-m', message)
    shallow = tmp_path / 'shallow'
    git(tmp_path, 'clone', '--depth', '1', f'file://{full}', str(shallow))
    monkeypatch.setattr(release, 'ROOT', shallow)
    with pytest.raises(ValueError, match='full Cursors history'):
        release.verify_archive('HEAD')


def test_digest_reuse(tmp_path, monkeypatch):
    base = tmp_path / 'cursors/windows-11'
    folder = base / 'windows'
    folder.mkdir(parents=True)
    files = {folder / name: b'same' for name in ('arrow.cur', 'default.cur')}
    hashes = {}
    for path, data in files.items():
        path.write_bytes(data)
        hashes[path.relative_to(base).as_posix()] = [cursors.digest(data)]
    (folder / 'outputs.json').write_bytes(cursors.inventory('windows-11', hashes))
    seen = []
    digest = cursors.digest

    def count(data):
        seen.append(data)
        return digest(data)

    monkeypatch.setattr(cursors, 'digest', count)
    cursors.verify_files(tmp_path, 'windows-11', files.copy())
    assert seen == [b'same']
    (folder / 'default.cur').write_bytes(b'bad')
    with pytest.raises(ValueError, match='default.cur'):
        cursors.verify_files(tmp_path, 'windows-11', files.copy())


def test_loader_sources(tmp_path, monkeypatch):
    folder = tmp_path / 'cursors/windows-11/windows'
    folder.mkdir(parents=True)
    (folder / 'install.inf').write_text("\n" * 11 + "unlisted.cur\n")
    monkeypatch.setattr(sys.modules[__name__], 'REPO', tmp_path)
    monkeypatch.setattr(shutil, 'which', lambda name: name)
    commands = []

    def capture(args):
        if args[0] == 'wslpath':
            return 0, args[-1], ''
        commands.append(args[-1])
        return 1, '', 'probe captured'

    monkeypatch.setattr(sys.modules[__name__], 'run_tree', capture)
    with pytest.raises(AssertionError, match='probe captured'):
        test_windows_loader(None, 'windows-11', tmp_path)
    assert 'unlisted.cur' not in commands[0]
    assert 'person.cur' in commands[0]


@pytest.mark.parametrize('theme', ['windows-11', 'mac', 'desktop'])
def test_failed_visual_archive(tmp_path, monkeypatch, theme):
    import cursor_quality
    import release
    from gitfixtures import git

    repo = tmp_path / 'history'
    git(tmp_path, 'clone', '--shared', '--no-checkout', str(REPO), str(repo))
    good = git(repo, 'rev-parse', 'HEAD').strip()
    git(repo, 'read-tree', good)
    record = f'docs/quality/{theme}.md'
    path = repo / record
    path.parent.mkdir(parents=True)
    path.write_text(git(repo, 'show', f'{good}:{record}').replace('| arrow | Pass |', '| arrow | Fail |'))
    git(repo, 'add', record)
    bad = git(repo, 'commit-tree', git(repo, 'write-tree').strip(), '-p', good, '-m', 'failure').strip()
    monkeypatch.setattr(release, 'ROOT', repo)
    with pytest.raises(ValueError, match='visual.*arrow'):
        release.verify_archive(bad)
    section = cursor_quality.REVIEWS[theme]
    decision = ('## Approved cursor exception for arrow\n\n```cursor-approval\n'
                f'Rule=outline\nRevision={good}\nImpact=soft tail at 24 px\n'
                'Decision=Owner approved retaining the tail\n```')
    path.write_text(decision + '\n\n' + path.read_text().replace('| arrow | Fail |', '| arrow | Owner-approved exception |'))
    git(repo, 'add', record)
    absent = git(repo, 'commit-tree', git(repo, 'write-tree').strip(), '-p', good, '-m', 'no decision').strip()
    with pytest.raises(ValueError, match='section'):
        release.verify_archive(absent)
    (repo / section).parent.mkdir(parents=True)
    (repo / section).write_text(decision + '\n\n' + git(repo, 'show', f'{good}:{section}'))
    git(repo, 'add', section)
    accepted = git(repo, 'commit-tree', git(repo, 'write-tree').strip(), '-p', absent, '-m', 'decision').strip()
    release.verify_archive(accepted)
