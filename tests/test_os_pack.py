"""Exercise the OS pack independently of its generator."""
import io
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tarfile

from PIL import Image
import pytest

ROOT = Path(__file__).resolve().parents[1]


def run(root, *args, ok=True, **kwargs):
    result = subprocess.run(args, cwd=root, capture_output=True, **kwargs)
    assert (result.returncode == 0) == ok, (args, result.stdout, result.stderr)
    return result.stdout if ok else result.stderr


def read(path):
    return json.loads(path.read_bytes())


def test_import(tmp_path):
    tree = run(ROOT, 'git', 'write-tree').decode().strip()
    with tarfile.open(fileobj=io.BytesIO(run(ROOT, 'git', 'archive', tree, 'pack', 'cursors', 'wallpapers'))) as archive:
        archive.extractall(tmp_path, filter='data')
    manifest = read(tmp_path / 'pack/manifest.json')
    assert manifest['schema'] == 1
    assert manifest['defaults'] == dict(wallpaper='silk', cursor_theme='windows-11')
    assert [item['name'] for item in manifest['wallpapers']] == read(ROOT / 'design/wallpapers.json')['pairs']
    for pair in manifest['wallpapers']:
        for mode in ('light', 'dark'):
            assert pair[mode] == f"wallpapers/{pair['name']}-{mode}.jpg"
            with Image.open(tmp_path / pair[mode]) as im:
                im.load()
                assert im.size == (2560, 1440)
    names = read(tmp_path / 'cursors/names.json')
    assert len(names) == 59
    assert {'mac', 'windows-11', 'linux'} <= {t['name'] for t in manifest['themes']}
    for theme in manifest['themes']:
        folder = tmp_path / theme['folder']
        if theme['name'] == 'linux':
            assert (tmp_path / theme['licence']).read_bytes() == (ROOT / 'cursors/COPYING').read_bytes()
        seen = {}
        for name, drawing in names.items():
            data = (folder / name).read_bytes()
            assert data[:4] == b'Xcur'
            header, version, count = struct.unpack_from('<III', data, 4)
            assert version == 65536
            if theme['name'] == 'linux':
                assert data == (ROOT / 'cursors' / name).read_bytes()
                continue
            assert seen.setdefault(drawing, data) == data
            if name != next(n for n in names if names[n] == drawing):
                continue
            src = folder.parent / 'src'
            x, y = read(src / 'hotspots.json')['hotspots'][drawing]
            if (src / drawing).is_dir():
                frames = sorted((src / drawing).glob('*.svg'))
                delays = read(src / drawing / 'frames.json')['delays_ms']
            else:
                frames, delays = [src / (drawing + '.svg')], [0]
            assert count == 5 * len(frames)
            for i in range(count):
                kind, size, pos = struct.unpack_from('<III', data, header + 12*i)
                assert kind == 0xfffd0002 and size == (24, 32, 48, 64, 96)[i // len(frames)]
                index = i % len(frames)
                assert struct.unpack_from('<9I', data, pos) == (
                    36, kind, size, 1, size, size, (x*size+16)//32, (y*size+16)//32, delays[index])
                png = run(src, 'rsvg-convert', '-w', str(size), '-h', str(size), frames[index])
                rgba = Image.open(io.BytesIO(png)).convert('RGBA')
                pixels = bytes(v for r, g, b, a in rgba.get_flattened_data()
                               for v in ((b*a+127)//255, (g*a+127)//255, (r*a+127)//255, a))
                assert data[pos+36:pos+36+len(pixels)] == pixels


@pytest.fixture
def small(tmp_path):
    root = tmp_path / 'brand'
    root.mkdir()
    shutil.copytree(ROOT / 'tools', root / 'tools', ignore=shutil.ignore_patterns('__pycache__'))
    for f in ('defaults.json', 'LICENSE', 'cursors/COPYING', 'cursors/arrow'):
        (root / f).parent.mkdir(exist_ok=True)
        shutil.copy(ROOT / f, root / f)
    (root / 'cursors/names.json').write_text('{"arrow":"wait"}')
    (root / 'design').mkdir()
    (root / 'design/wallpapers.json').write_text('{"pairs":["silk"]}')
    (root / 'wallpapers').mkdir()
    for mode in ('light', 'dark'):
        Image.new('RGB', (3, 3)).save(root / f'wallpapers/silk-{mode}.jpg')
    for theme in ('mac', 'windows-11', 'extra'):
        src = root / 'cursors' / theme / 'src'
        (src / 'wait').mkdir(parents=True)
        (src / 'hotspots.json').write_text('{"grid":32,"hotspots":{"wait":[2,2]}}')
        for i in ('00', '01'):
            shutil.copy(ROOT / f'cursors/mac/src/wait/{i}.svg', src / f'wait/{i}.svg')
        (src / 'wait/frames.json').write_text('{"delays_ms":[40,70]}')
    run(root, sys.executable, 'tools/pack.py', 'build')
    return root


def test_recovery(small, monkeypatch):
    import pack
    import xcursor
    path = small / 'cursors/extra/xcursor/arrow'
    data = path.read_bytes()
    assert [struct.unpack_from('<I', data, struct.unpack_from('<I', data, i)[0]+32)[0]
            for i in (24, 36)] == [40, 70]
    broken = bytearray(data)
    struct.pack_into('<I', broken, 24, 524288)
    with pytest.raises(ValueError, match='524288'):
        xcursor.validate_os(broken, path)
    (small / 'defaults.json').write_text('{"wallpaper":"silk","cursor_theme":"extra"}')
    shutil.copy(ROOT / 'cursors/mac/src/wait/02.svg', small / 'cursors/extra/src/wait/00.svg')
    with pytest.raises(ValueError, match='stale'):
        pack.pack(small)
    assert data == path.read_bytes()
    expected = pack.outputs(small)
    replace = os.replace

    def interrupt(source, target):
        if target.name == 'manifest.json':
            raise OSError('interrupted')
        replace(source, target)

    with monkeypatch.context() as m:
        m.setattr(os, 'replace', interrupt)
        with pytest.raises(OSError, match='interrupted'):
            pack.pack(small, True)
    assert path.read_bytes() != data
    run(small, sys.executable, 'tools/pack.py', 'check', ok=False)
    run(small, sys.executable, 'tools/pack.py', 'build')
    assert all(p.read_bytes() == content for p, content in expected.items())
    assert read(small / 'pack/manifest.json')['defaults']['cursor_theme'] == 'extra'
    run(small, sys.executable, 'tools/pack.py', 'check')


@pytest.mark.parametrize('missing', ['cursors/mac', 'cursors/COPYING', 'wallpapers/silk-light.jpg',
                                     'cursors/mac/xcursor/arrow', 'cursors/windows-11/src/wait/01.svg'])
def test_missing(small, missing):
    path = small / missing
    path.rename(small / 'removed')
    run(small, sys.executable, 'tools/pack.py', 'check', ok=False)


@pytest.mark.parametrize('key', ['wallpaper', 'cursor_theme'])
def test_defaults(small, key):
    file = small / 'defaults.json'
    file.write_text(json.dumps({**read(file), key: 'unknown'}))
    assert b'unknown' in run(small, sys.executable, 'tools/pack.py', 'build', ok=False)


def test_release(small, tmp_path, monkeypatch):
    from gitfixtures import git
    remote = tmp_path / 'origin'
    git(tmp_path, 'init', '--bare', '-b', 'main', str(remote))
    git(small, 'init', '-b', 'main')
    git(small, 'remote', 'add', 'origin', str(remote))
    git(small, 'commit', '--allow-empty', '-m', 'before pack')
    git(small, 'tag', 'invalid')
    git(small, 'add', '.')
    git(small, 'commit', '-m', 'pack')
    pin = git(small, 'rev-parse', 'HEAD').strip()
    git(small, 'tag', '-a', 'one', '-m', 'first release')
    git(small, 'tag', 'conflict')
    git(small, 'commit', '--allow-empty', '-m', 'next')
    git(small, 'tag', 'two')
    git(small, 'push', 'origin', 'main', '--tags')
    git(small, 'tag', '-f', 'conflict')
    git(small, 'tag', 'absent')
    git(small, 'commit', '--allow-empty', '-m', 'local')
    git(small, 'tag', 'outside')
    git(small, 'push', 'origin', 'outside')
    fake = tmp_path / 'helio'
    fake.write_text("""#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
log = Path('delivered')
if os.getenv('FAIL') == 'before':
    sys.exit(1)
events = json.loads(log.read_text()) if log.exists() else {}
events.setdefault(sys.argv[sys.argv.index('--key')+1], [sys.argv[1:6], sys.stdin.read()])
log.write_text(json.dumps(events))
sys.exit(int(os.getenv('FAIL') == 'after'))
""")
    fake.chmod(0o755)
    monkeypatch.setenv('PATH', str(tmp_path) + os.pathsep + os.environ['PATH'])
    log = small / 'delivered'

    def release(tag, ok=False, fail=''):
        run(small, sys.executable, 'tools/release.py', tag, 'Cursor themes', ok=ok, env={**os.environ, 'FAIL': fail})

    for tag in ('absent', 'outside', 'conflict', 'invalid'):
        release(tag)
    release('one', fail='before')
    assert not log.exists()
    release('one', fail='after')
    assert list(read(log).values()) == [[['--as', 'impossible/brand', 'tell', 'impossible/main',
                                         'Brand release one: Cursor themes'], f'one {pin}\nCursor themes\n']]
    release('one', True)
    release('two', True)
    assert len(read(log)) == 2
