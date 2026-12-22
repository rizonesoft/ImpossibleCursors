"""Exercise the OS pack independently of its generator."""
import hashlib
import io
import json
import math
import os
import shutil
import struct
import sys
import tarfile
from pathlib import Path

import pytest
from gitfixtures import PACK_TIMEOUT, run_tree
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]


def run(root, *args, ok=True, **kwargs):
    code, out, err = run_tree(args, cwd=root, text=False, timeout=PACK_TIMEOUT, **kwargs)
    assert (code == 0) == ok, (args, out, err)
    return out if ok else err


def read(path):
    return json.loads(path.read_bytes())


def test_wallpaper_release(monkeypatch):
    import pack_inputs
    import release

    # Archived approvals survive changes to the current packer's selection.
    monkeypatch.setitem(pack_inputs.WALLPAPER_STATUS, 'silk', 'hand-authored')
    monkeypatch.setitem(pack_inputs.WALLPAPER_HASHES, 'wallpapers/silk-light.jpg', '0' * 64)
    head = run(ROOT, 'git', 'rev-parse', 'HEAD').decode().strip()
    for commit in ('5ef7760953ff4903ab7ae70bca354af71a6fff7a', head):
        release.verify_archive(commit, head, ('wallpaper', 'silk-dark'))


def test_wallpaper_catalogue(tmp_path, monkeypatch):
    import pack_inputs
    import wallpaper_quality as qa

    catalogue = read(ROOT / 'design/wallpapers.json')
    path = tmp_path / 'design/wallpapers.json'
    path.parent.mkdir()
    path.write_text('{"status": {},' + json.dumps(catalogue)[1:])
    monkeypatch.setattr(qa, 'ROOT', tmp_path)
    with pytest.raises(ValueError, match='duplicate field'):
        qa.inventory({})
    del catalogue['board']
    with pytest.raises(ValueError, match='board'):
        pack_inputs.check_wallpapers(catalogue)


def test_wallpaper_archive(tmp_path):
    approval = json.loads(run(ROOT, 'git', 'show', '642c2137ae0017c2c720efa62729865f2b309e94:design/wallpapers.json'))
    with tarfile.open(fileobj=io.BytesIO(run(ROOT, 'git', 'archive', 'HEAD', 'pack/manifest.json',
                                            'design/wallpapers.json', 'wallpapers'))) as archive:
        archive.extractall(tmp_path, filter='data')
    check_archived_wallpapers(tmp_path, approval)
    light, dark = (tmp_path / f'wallpapers/silk-{mode}.jpg' for mode in ('light', 'dark'))
    original = light.read_bytes()
    light.unlink()
    with pytest.raises(AssertionError, match='silk-light'):
        check_archived_wallpapers(tmp_path, approval)
    light.write_bytes(dark.read_bytes())
    dark.write_bytes(original)
    with pytest.raises(AssertionError, match='silk-'):
        check_archived_wallpapers(tmp_path, approval)


def check_archived_wallpapers(tmp_path, approval):
    manifest = read(tmp_path / 'pack/manifest.json')
    catalogue = read(tmp_path / 'design/wallpapers.json')
    for key in ('set', 'approved', 'board', 'pairs', 'new_pairs', 'status', 'files'):
        assert catalogue[key] == approval[key]
    assert manifest['wallpapers'] == [
        {'name': pair, **{mode: f'wallpapers/{pair}-{mode}.jpg' for mode in ('light', 'dark')}}
        for pair in approval['pairs']]
    assets = [a for a in manifest['assets'] if a['kind'] == 'wallpaper']
    assert sorted(a['source'] for a in assets) == sorted(approval['files'])
    members = {str(p.relative_to(tmp_path)) for p in (tmp_path / 'wallpapers').iterdir()}
    assert members == set(approval['files']), members ^ set(approval['files'])
    for asset in assets:
        path = asset['source']
        original = run(ROOT, 'git', 'show', f'18dadaa23e65152ad03c0df06aace869b6fe8152:{path}')
        assert (tmp_path / path).read_bytes() == original, path
        assert asset['sha256'] == hashlib.sha256(original).hexdigest()
        assert asset['status'] == approval['status'][Path(path).stem.rsplit('-', 1)[0]]


def test_wallpaper_rebuilt_manifest(small):
    catalogue = small / 'design/wallpapers.json'
    manifest = small / 'pack/manifest.json'
    light = small / 'wallpapers/silk-light.jpg'
    dark = small / 'wallpapers/silk-dark.jpg'
    saved = {p: p.read_bytes() for p in (catalogue, manifest, light, dark)}
    for fault in ('new_pairs', 'status', 'pairs', 'files', 'missing', 'swap', 'approved', 'board', 'oversize', 'extra'):
        data, pack = read(catalogue), read(manifest)
        expected = fault
        if fault == 'status':
            data['status']['silk'] = 'hand-authored'
            for asset in pack['assets']:
                if asset['source'] in data['files'][:2]:
                    asset['status'] = 'hand-authored'
        elif fault == 'missing':
            light.unlink()
            expected = light.name
        elif fault == 'swap':
            light.write_bytes(saved[dark])
            dark.write_bytes(saved[light])
            for asset in pack['assets']:
                if asset['kind'] == 'wallpaper':
                    asset['sha256'] = hashlib.sha256((small / asset['source']).read_bytes()).hexdigest()
            expected = light.name
        elif fault == 'oversize':
            with light.open('ab') as stream:
                stream.truncate(32 * 1024 * 1024 + 1)
            expected = '32 MiB'
        elif fault in ('approved', 'board'):
            del data[fault]
        elif fault == 'extra':
            (small / 'wallpapers/extra.jpg').write_bytes(saved[light])
            expected = 'extra.jpg'
        else:
            data[fault].pop()
        catalogue.write_text(json.dumps(data))
        manifest.write_text(json.dumps(pack, sort_keys=True, indent=2) + '\n')
        before = manifest.read_bytes()
        for command in ('build', 'check'):
            error = run(small, sys.executable, 'tools/pack.py', command, ok=False)
            assert expected.encode() in error, error
            assert manifest.read_bytes() == before
        for path, content in saved.items():
            path.write_bytes(content)


def test_import(tmp_path):
    tree = run(ROOT, 'git', 'write-tree').decode().strip()
    with tarfile.open(fileobj=io.BytesIO(run(ROOT, 'git', 'archive', tree, 'pack', 'cursors', 'wallpapers', 'LICENSE',
                                         'defaults.json', 'icons', 'identity', 'contract'))) as archive:
        archive.extractall(tmp_path, filter='data')
    manifest = read(tmp_path / 'pack/manifest.json')
    assert manifest['schema'] == 1
    assert manifest['defaults'] == read(tmp_path / 'defaults.json')
    assert {'silk', 'vesper', 'strata', 'tideglass', 'faultline'} <= {p['name'] for p in manifest['wallpapers']}
    sources = set()
    for pair in manifest['wallpapers']:
        for mode in ('light', 'dark'):
            assert pair[mode] == f"wallpapers/{pair['name']}-{mode}.jpg"
            sources.add(pair[mode])
            with Image.open(tmp_path / pair[mode]) as im:
                im.load()
                assert im.size == (2560, 1440)
    names = read(tmp_path / 'cursors/names.json')
    assert len(names) == 59
    registry = read(tmp_path / 'cursors/themes.json')['themes']
    assert manifest['defaults']['cursor_theme'] in {row['name'] for row in registry}
    assert {'mac', 'windows-11', 'linux'} <= {t['name'] for t in registry}
    assert manifest['themes'] == sorted([
        {key: row[key] for key in ('name', 'folder', 'licence')} | {'status': 'hand-authored'}
        for row in registry], key=lambda row: row['name'])
    for theme in manifest['themes']:
        folder = tmp_path / theme['folder']
        assert theme['status'] == 'hand-authored'
        assert theme['licence'] == ('cursors/COPYING' if theme['name'] == 'linux' else 'LICENSE')
        assert (tmp_path / theme['licence']).read_bytes() == (ROOT / theme['licence']).read_bytes()
        seen = {}
        for name, drawing in names.items():
            sources.add((folder / name).relative_to(tmp_path).as_posix())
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
            info = read(src / 'hotspots.json')
            x, y = info['hotspots'][drawing]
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
                if drawing in info.get('pixel_centres', []):
                    expected = [math.ceil((v + 0.5) * size / 32) - 1 for v in (x, y)]
                else:
                    expected = [(v*size+16)//32 for v in (x, y)]
                assert struct.unpack_from('<9I', data, pos) == (
                    36, kind, size, 1, size, size, *expected, delays[index])
                png = run(src, 'rsvg-convert', '-w', str(size), '-h', str(size), frames[index])
                rgba = Image.open(io.BytesIO(png)).convert('RGBA')
                pixels = bytes(v for r, g, b, a in rgba.get_flattened_data()
                               for v in ((b*a+127)//255, (g*a+127)//255, (r*a+127)//255, a))
                assert data[pos+36:pos+36+len(pixels)] == pixels

    subset = [a for a in manifest['assets'] if a['kind'] in ('cursor', 'wallpaper')]
    assert len(subset) == len(sources)
    for asset in subset:
        if asset['kind'] == 'cursor':
            theme = next(t for t in manifest['themes'] if t['name'] == asset['theme'])
            assert asset['source'] == theme['folder'] + '/' + asset['name']
            raw = (tmp_path / asset['source']).read_bytes()
            start, _, count = struct.unpack_from('<III', raw, 4)
            table = struct.iter_unpack('<III', raw[start:start+12*count])
            assert asset['sizes'] == sorted({n for k, n, _ in table if k == 0xfffd0002})
        else:
            assert asset['sizes'] == list(Image.open(tmp_path / asset['source']).size)
        sources.remove(asset['source'])
        path = tmp_path / asset['source']
        assert asset['name'] == path.stem
        assert asset['kind'] == ('wallpaper' if path.suffix == '.jpg' else 'cursor')
        assert asset['sha256'] == hashlib.sha256(path.read_bytes()).hexdigest()
        if path.name in ('silk-light.jpg', 'silk-dark.jpg'):
            assert asset['status'] == 'generated'
        assert asset['status'] in ('hand-authored', 'generated', 'draft')


def pack_inputs(root, *, shipped=True):
    root.mkdir()
    shutil.copytree(ROOT / 'tools', root / 'tools', ignore=shutil.ignore_patterns('__pycache__'))
    shutil.copytree(ROOT / 'contract', root / 'contract')
    (root / 'identity').mkdir()
    for file in ('logo.svg', 'desktop-preview.png'):
        shutil.copy(ROOT / 'identity' / file, root / 'identity')
    (root / 'pack').mkdir()
    (root / 'pack/identity.json').write_text('{"logo.svg":"hand-authored","desktop-preview.png":"hand-authored"}')
    for f in ROOT.glob('icons/apps/notepad*.svg'):
        (root / 'icons/apps').mkdir(exist_ok=True, parents=True)
        shutil.copy(f, root / 'icons/apps')
    (root / 'icons/status.json').write_text('{"app_notepad":{"status":"hand-authored","category":"app","requested_by":[]}}')
    for size in read(root / 'contract/os.json')['sizes']:
        folder = root / f'icons/color/{size}'
        folder.mkdir(parents=True)
        shutil.copy(ROOT / f'icons/color/{size}/notepad.png', folder)
    hashes = (ROOT / 'icons/color/SOURCES.sha256').read_text().splitlines(keepends=True)
    (root / 'icons/color/SOURCES.sha256').write_text(''.join(line for line in hashes if '/notepad.' in line))
    if shipped:
        shutil.copytree(ROOT / 'cursors/linux', root / 'cursors/linux')
    for f in ('CREDITS.md', 'defaults.json', 'palette.json', 'LICENSE', 'cursors/COPYING', 'cursors/arrow'):
        (root / f).parent.mkdir(exist_ok=True)
        shutil.copy(ROOT / f, root / f)
    shutil.copy(ROOT / 'cursors/names.json', root / 'cursors')
    names = read(root / 'cursors/names.json')
    for alias in names:
        shutil.copy(ROOT / 'cursors' / alias, root / 'cursors')
    registry = read(ROOT / 'cursors/themes.json')
    registry['themes'].append({'name': 'extra', 'source': 'hand-authored', 'folder': 'cursors/extra/xcursor', 'licence': 'LICENSE'})
    (root / 'cursors/themes.json').write_text(json.dumps(registry))
    (root / 'design').mkdir()
    approved = ['icons/apps/notepad.svg', 'icons/apps/notepad.16.svg', 'icons/apps/notepad.24.svg']
    (root / 'design/apps.json').write_text(json.dumps({'files': approved}))
    (root / 'design/system-icons.json').write_text('{"files": []}')
    shutil.copy(ROOT / 'design/wallpapers.json', root / 'design')
    shutil.copytree(ROOT / 'wallpapers', root / 'wallpapers')
    for theme in ('mac', 'windows-11', 'extra'):
        src = root / 'cursors' / theme / 'src'
        (src / 'wait').mkdir(parents=True)
        hotspots = {key: [2, 2] for key in set(names.values())}
        (src / 'hotspots.json').write_text(json.dumps({'grid': 32, 'hotspots': hotspots}))
        for key in hotspots.keys() - {'wait'}:
            shutil.copy(ROOT / 'cursors/mac/src/arrow.svg', src / f'{key}.svg')
        for i in ('00', '01'):
            shutil.copy(ROOT / f'cursors/mac/src/wait/{i}.svg', src / f'wait/{i}.svg')
        (src / 'wait/frames.json').write_text('{"delays_ms":[40,70]}')
    for theme in ('windows-11', 'mac'):
        approval = read(ROOT / f'design/cursors-{theme}.json')
        src = root / 'cursors' / theme / 'src'
        approval['files'] = ['cursors/names.json', *sorted(p.relative_to(root).as_posix() for p in src.rglob('*') if p.is_file())]
        (root / f'design/cursors-{theme}.json').write_text(json.dumps(approval))
        if shipped:
            run(root, sys.executable, 'tools/cursors.py', 'build', '--theme', theme)
    return root


@pytest.fixture
def small(tmp_path):
    root = pack_inputs(tmp_path / 'brand')
    run(root, sys.executable, 'tools/pack.py', 'build')
    return root


def test_recovery(small, monkeypatch):
    import xcursor

    import pack
    path = small / 'cursors/extra/xcursor/wait'
    data = path.read_bytes()
    assert [struct.unpack_from('<I', data, struct.unpack_from('<I', data, i)[0]+32)[0]
            for i in (24, 36)] == [40, 70]
    broken = bytearray(data)
    first = struct.unpack_from('<I', data, 24)[0]
    broken.extend(bytes(524288 - len(data)))
    broken.extend(data[first:first+36+24*24*4])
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
    manifest = read(small / 'pack/manifest.json')
    assert manifest['defaults']['cursor_theme'] == 'extra'
    assert {'name': 'extra', 'folder': 'cursors/extra/xcursor', 'licence': 'LICENSE', 'status': 'hand-authored'} in manifest['themes']
    assert sorted(a['source'] for a in manifest['assets'] if a.get('theme') == 'extra') == sorted(
        f'cursors/extra/xcursor/{key}' for key in read(small / 'cursors/names.json'))
    run(small, sys.executable, 'tools/pack.py', 'check')


@pytest.mark.parametrize('missing', ['LICENSE', 'cursors/mac', 'cursors/COPYING', 'wallpapers/silk-light.jpg',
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
    assert b'unknown' in run(small, sys.executable, 'tools/pack.py', 'check', ok=False)


def test_truncated_linux(small):
    path = small / 'cursors/arrow'
    path.write_bytes(path.read_bytes()[:32220])
    assert b'arrow' in run(small, sys.executable, 'tools/pack.py', 'build', ok=False)


def test_linked_output(small, tmp_path):
    folder = small / 'cursors/mac/xcursor'
    external = tmp_path / 'external'
    folder.rename(external)
    (external / 'arrow').write_bytes(b'untouched')
    folder.symlink_to(external)
    run(small, sys.executable, 'tools/pack.py', 'build', ok=False)
    assert (external / 'arrow').read_bytes() == b'untouched'


def release_inputs(small):
    import cursor_quality
    from gitfixtures import git

    # Make real release boundaries available without copying Brand history.
    objects = git(ROOT, 'rev-parse', '--path-format=absolute', '--git-path', 'objects')
    (small / '.git/objects/info/alternates').write_text(objects)
    # Release checks replay the native measurements of the reviewed artwork.
    for theme in ('windows-11', 'mac'):
        (small / f'cursors/{theme}').rename(small.parent / theme)
        shutil.copytree(ROOT / f'cursors/{theme}', small / f'cursors/{theme}')
        shutil.copy(ROOT / f'design/cursors-{theme}.json', small / 'design')
        review = Path(cursor_quality.REVIEWS[theme])
        (small / review).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / review, small / review)
        (small / 'docs/quality').mkdir(parents=True, exist_ok=True)
        for suffix in ['md', 'csv']:
            shutil.copy(ROOT / f'docs/quality/{theme}.{suffix}', small / 'docs/quality')
    run(small, sys.executable, 'tools/pack.py', 'build')


def test_release(small, tmp_path, monkeypatch):
    from gitfixtures import git
    remote = tmp_path / 'origin'
    git(tmp_path, 'init', '--bare', '-b', 'main', str(remote))
    git(small, 'init', '-b', 'main')
    release_inputs(small)
    git(small, 'remote', 'add', 'origin', str(remote))
    git(small, 'commit', '--allow-empty', '-m', 'before pack')
    git(small, 'tag', 'invalid')
    git(small, 'add', '.')
    git(small, 'commit', '-m', 'pack')
    pin = git(small, 'rev-parse', 'HEAD').strip()
    git(small, 'tag', '-a', 'one', '-m', 'first release')
    git(small, 'tag', 'conflict')
    original = (small / 'pack/manifest.json').read_bytes()
    damaged = json.loads(original)
    del damaged['contract']
    (small / 'pack/manifest.json').write_text(json.dumps(damaged, sort_keys=True, indent=2) + '\n')
    git(small, 'commit', '-am', 'missing pin')
    git(small, 'tag', 'missing-pin')
    (small / 'pack/manifest.json').write_bytes(original)
    variant = small / 'icons/apps/notepad.16.svg'
    data = variant.read_bytes()
    variant.unlink()
    git(small, 'commit', '-am', 'missing drawing')
    git(small, 'tag', 'missing-drawing')
    variant.write_bytes(data)
    git(small, 'add', '.')
    git(small, 'commit', '-m', 'next')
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

    run(small, sys.executable, 'tools/release.py', 'one', 'Fork', ok=False)
    assert not log.exists()
    # Isolate the production origin policy while exercising the same Git and delivery code.
    entry = ("import sys; sys.path.insert(0, 'tools'); import release; "
             "import re; release.ORIGIN = re.compile(re.escape(" + repr(str(remote)) + ")); "
             "release.announce(*sys.argv[1:])")

    def release(tag, ok=False, fail=''):
        run(small, sys.executable, '-c', entry, tag, 'Cursor themes', ok=ok, env={**os.environ, 'FAIL': fail})

    for tag in ('absent', 'outside', 'conflict', 'invalid'):
        release(tag)
    release('missing-pin')
    release('missing-drawing')
    assert not log.exists()
    release('one', fail='before')
    assert not log.exists()
    release('one', fail='after')
    assert list(read(log).values()) == [[['--as', 'impossible/brand', 'tell', 'impossible/main',
                                         'Brand release one: Cursor themes'], f'one {pin}\nCursor themes\n']]
    release('one', True)
    release('two', True)
    assert len(read(log)) == 2
    long_tag = 'v' * 80
    git(small, 'tag', long_tag, pin)
    git(small, 'push', 'origin', long_tag)
    run(small, sys.executable, '-c', entry, long_tag, 'é' * 100, ok=True)
    events = read(log)
    assert len(events) == 3
    assert all(len(k.encode()) <= 100 and len(v[0][-1].encode()) <= 120 for k, v in events.items())
    assert 'é' * 100 in list(events.values())[-1][1]


def test_rebuild_only_renders_changed_frames(small, monkeypatch):
    import xcursor

    import pack
    render = xcursor.subprocess.check_output
    calls = []

    def record(argv, **kwargs):
        if argv[0] == 'rsvg-convert' and '--version' not in argv:
            calls.append(argv)
        return render(argv, **kwargs)

    monkeypatch.setattr(xcursor.subprocess, 'check_output', record)
    pack.pack(small, True)
    assert not calls
    shutil.copy(ROOT / 'cursors/mac/src/wait/02.svg', small / 'cursors/mac/src/wait/00.svg')
    import cursors
    cursors.build(small, 'mac')
    pack.pack(small, True)
    assert len(calls) == 5
    calls.clear()
    pack.pack(small)
    assert len(calls) == 3 * (24 + 2) * 5  # Each theme has 24 static drawings and two wait frames.


def test_windows_pixel_centres():
    for name, centre in [('zoom-in', 37), ('zoom-out', 37), ('crosshair', 49),
                         ('text', 49), ('vertical-text', 49), ('cell', 49)]:
        data = (ROOT / 'cursors/windows-11/xcursor' / name).read_bytes()
        offset = struct.unpack_from('<I', data, 24 + 4*12)[0]
        assert struct.unpack_from('<II', data, offset+24) == (centre, centre)


def test_render_uses_hashed_snapshot(tmp_path, monkeypatch):
    import xcursor

    import pack
    src = tmp_path / 'image.svg'
    src.write_bytes((ROOT / 'cursors/windows-11/src/arrow.svg').read_bytes())
    reference = xcursor.render(src, 32, None)
    cache = xcursor.FrameCache(tmp_path, pack.publish)
    convert = xcursor.subprocess.check_output

    def replace_between_reads(*args, **kwargs):
        src.write_bytes((ROOT / 'cursors/windows-11/src/cell.svg').read_bytes())
        return convert(*args, **kwargs)

    monkeypatch.setattr(xcursor.subprocess, 'check_output', replace_between_reads)
    assert xcursor.render(src, 32, cache) == reference


def test_review_without_history_and_linked_sheet(tmp_path, monkeypatch):
    from cursor_quality import inspect
    monkeypatch.setenv('GIT_DIR', os.devnull)
    for theme in ('windows-11', 'mac'):
        assert len(inspect(ROOT, theme, None).splitlines()) == 1 + (23 + 2*24)*5*2
    other = tmp_path / 'outside'
    other.mkdir()
    (tmp_path / 'linked').symlink_to(other)
    with pytest.raises(ValueError, match='linked'):
        inspect(ROOT, 'windows-11', tmp_path / 'linked')
    assert not list(other.iterdir())


@pytest.mark.parametrize('name', ['zoom-in', 'zoom-out', 'cell', 'crosshair', 'text', 'vertical-text'])
def test_mac_target_centres(name):
    # Independent centre of the translated lens (12.5) or shaft intersection (16.5).
    expected = (9, 12, 18, 24, 37) if name.startswith('zoom') else (12, 16, 24, 32, 49)
    data = (ROOT / 'cursors/mac/xcursor' / name).read_bytes()
    # Approved crops around the intended click pixels in 4538b39, independent of mutable SVGs and metadata.
    approved = {
        'zoom-in': '758360e9bab50daa0b7b1917ef9434f275363f4701796cd91ef5fcf0d09b813a',
        'zoom-out': '68721d907b9b2205fddad8504ac97f0dfb8873d2584ff737b19b3e9e66b84895',
        'cell': '174e71deabebe3c803936a3cbf3a9e4cb90a4214b3b61454af3f0384537846ee',
        'crosshair': '79195c3ef6f8186d1846d187223f03769a4c70cb6e37f22ce6ddb490d9531b1e',
        'text': '23f9384ee282e9757ca34933398e25a74905d3624f4361e64e28ec75b64a0955',
        'vertical-text': '74d0a3c55ac8423cc3ca27a47d2c226cff7d2e2ab19fb46bc13d10b5ee5648e3',
    }
    crop = hashlib.sha256()
    for i, centre in enumerate(expected):
        offset = struct.unpack_from('<I', data, 24 + 12*i)[0]
        assert struct.unpack_from('<II', data, offset+24) == (centre, centre)
        size = (24, 32, 48, 64, 96)[i]
        radius = size // 8
        for line in range(centre-radius, centre+radius+1):
            start = offset + 36 + 4*(line*size + centre-radius)
            crop.update(data[start:start+4*(2*radius+1)])
    assert crop.hexdigest() == approved[name]


@pytest.mark.parametrize('name', ['ew-resize', 'row-resize', 'nesw-resize', 'nwse-resize'])
def test_mac_shadow_below_rotated_shape(name):
    import xml.etree.ElementTree as ET
    source = ET.parse(ROOT / f'cursors/mac/src/{name}.svg')
    strokes = [p for p in source.iter() if p.get('stroke') == '#FFFFFF']
    shadows = [p for p in source.iter() if p.get('fill-opacity') == '.3']
    assert shadows and [s.get('d') for s in shadows] == [s.get('d') for s in strokes]
    # The four foreground silhouettes are symmetric. The translucent black shadow adds ink below.
    data = (ROOT / 'cursors/mac/xcursor' / name).read_bytes()
    for i, size in enumerate((24, 32, 48, 64, 96)):
        offset = struct.unpack_from('<I', data, 24 + 12*i)[0]
        pixels = data[offset+36:offset+36+4*size*size]
        shadow = [alpha if b == g == r == 0 and alpha <= 90 else 0
                  for b, g, r, alpha in struct.iter_unpack('4B', pixels)]
        middle = size*size//2
        assert sum(shadow[middle:]) > sum(shadow[:middle]), (name, size)
    parents = {child: parent for parent in source.iter() for child in parent}

    def transforms(path):
        chain = []
        while path in parents:
            if path.get('transform'):
                chain.append(path.get('transform'))
            path = parents[path]
        return chain[::-1]

    for shadow, stroke in zip(shadows, strokes):
        foreground = transforms(stroke)
        assert foreground[0] == 'translate(.5 .5)' and foreground[1].startswith('rotate(')
        assert transforms(shadow) == [foreground[0], 'translate(0 1.5)', *foreground[1:]]


def test_mac_report_requires_visual_results():
    from cursor_quality import verify_record
    evidence = (ROOT / 'docs/quality/mac.csv').read_text()
    with pytest.raises(ValueError, match='visual'):
        verify_record('mac', evidence, hashlib.sha256(evidence.encode()).hexdigest())


def test_hidden_mac_results():
    from cursor_quality import verify_record
    evidence = (ROOT / 'docs/quality/mac.csv').read_text()
    report = (ROOT / 'docs/quality/mac.md').read_text()
    hidden = report.replace('| Drawing |', '<!--\n| Drawing |').replace('The least peak', '-->\nThe least peak')
    with pytest.raises(ValueError, match='visual'):
        verify_record('mac', evidence, hidden)


@pytest.mark.parametrize('theme', ['windows-11', 'mac'])
def test_loop_order_and_canvas(theme):
    check_loop_art(ROOT / 'cursors' / theme)


def check_loop_art(folder):
    src = folder / 'src'
    progress = (folder / 'xcursor' / 'progress').read_bytes()
    info = read(src / 'hotspots.json')
    for drawing, anchor in [('wait', [16, 16]), ('progress', [1, 1])]:
        assert info['hotspots'][drawing] == anchor
        start = (src / drawing / '00.svg').read_text()
        assert start.count('rotate(0)') == 1
        if drawing == 'wait':
            assert 'translate(16 16)' in start
        for i in range(25):
            # A single moving group advances one turn, including the wrap to frame zero.
            actual = (src / drawing / f'{i % 24:02}.svg').read_text()
            assert actual == start.replace('rotate(0)', f'rotate({i * 15 % 360})')
    for svg in sorted(src.rglob('*.svg')):
        data = svg.read_bytes()
        assert data.count(b'viewBox="0 0 32 32"') == 1
        padded = data.replace(b'viewBox="0 0 32 32"', b'viewBox="-4 -4 40 40"')
        for size in (24, 32, 48, 64, 96):
            margin = size // 8
            code, png, err = run_tree(['rsvg-convert', '-w', str(size + 2 * margin)],
                                      cwd=src, text=False, input_data=padded)
            assert code == 0, err
            alpha = Image.open(io.BytesIO(png)).convert('RGBA').getchannel('A')
            if svg.parent.name == 'progress':
                index = (24, 32, 48, 64, 96).index(size) * 24 + int(svg.stem)
                offset = struct.unpack_from('<I', progress, 24 + 12 * index)[0]
                x, y = struct.unpack_from('<II', progress, offset + 24)
                assert alpha.getpixel((margin + x, margin + y)) >= 128, ('progress tip', svg, size)
                assert progress[offset + 36 + 4 * (size * y + x) + 3] >= 128, ('exported progress tip', svg, size)
            bounds = alpha.getbbox()
            assert bounds and min(bounds[:2]) >= margin and max(bounds[2:]) <= size + margin, (svg, size, bounds)


def test_displaced_progress_loop(tmp_path):
    theme = 'windows-11'
    folder = Path('cursors') / theme / 'src'
    shutil.copytree(ROOT / folder, tmp_path / folder)
    for svg in (tmp_path / folder / 'progress').glob('*.svg'):
        data = svg.read_bytes()
        assert b'translate(.5 .5)' in data
        svg.write_bytes(data.replace(b'translate(.5 .5)', b'translate(5.5 5.5)'))
    shutil.copytree(ROOT / folder.parent / 'xcursor', tmp_path / folder.parent / 'xcursor')
    with pytest.raises(AssertionError, match='progress tip'):
        check_loop_art(tmp_path / folder.parent)


def test_cursor_destination_collision(small):
    path = small / 'cursors/themes.json'
    registry = read(path)
    next(t for t in registry['themes'] if t['name'] == 'mac')['folder'] = 'cursors'
    path.write_text(json.dumps(registry))

    def snapshot():
        return {p.relative_to(small): p.read_bytes() for folder in ('cursors', 'pack')
                for p in (small / folder).rglob('*') if p.is_file()}

    before = snapshot()
    assert b'mac' in run(small, sys.executable, 'tools/pack.py', 'build', ok=False)
    assert before == snapshot()


def test_two_cursor_approvals(small, monkeypatch):
    import pack_inputs
    import release
    from gitfixtures import git

    monkeypatch.setattr(release, 'ROOT', small)
    git(small, 'init', '-b', 'main')
    release_inputs(small)
    names = small / 'cursors/names.json'
    registry = small / 'cursors/themes.json'

    def save(reason):
        git(small, 'add', 'tools/pack_inputs.py', 'docs', 'contract', 'design', 'icons', 'cursors', 'pack', 'identity',
            'CREDITS.md', 'LICENSE', 'wallpapers', 'defaults.json', 'palette.json')
        git(small, 'commit', '-m', reason)
        return git(small, 'rev-parse', 'HEAD').strip()

    def remap(mapping):
        names.write_text(json.dumps(mapping, sort_keys=True, indent=2) + '\n')
        digest = hashlib.sha256(names.read_bytes()).hexdigest()
        registry.write_text(json.dumps({**read(registry), 'names_sha256': digest}))
        return digest

    old = save('First approval')
    approved = read(names)
    pins = small / 'tools/pack_inputs.py'
    for index in (1, 2):
        if index == 2:
            # A second approval with different bytes, preserving the same OS directions.
            approved['all-scroll'] = 'grab'
            original = pack_inputs.CURSOR_ALIASES
            digest = remap(approved)
            pins.write_text(pins.read_text().replace(original, digest))
            monkeypatch.setattr(pack_inputs, 'CURSOR_ALIASES', digest)
            for theme in ('windows-11', 'mac'):
                run(small, sys.executable, 'tools/cursors.py', 'build', '--theme', theme)
            run(small, sys.executable, 'tools/pack.py', 'build')
            second = save('Second approval')
            release.verify_archive(old, second)
            release.verify_archive(second, second)
        swapped = dict(approved, bd_double_arrow='nesw-resize', fd_double_arrow='nwse-resize')
        remap(swapped)
        bad = save(f'Wrong diagonals {index}')
        with pytest.raises(ValueError, match='alias map'):
            release.verify_archive(bad, bad)


@pytest.mark.parametrize('raw', [
    '{"wallpaper":"silk","cursor_theme":"mac","cursor_theme":"windows-11"}',
    '{"wallpaper":"silk","cursor_theme":"windows-11","cursor":"mac"}',
    '{"wallpaper":"silk"}',
])
def test_default_fields(small, raw):
    manifest = small / 'pack/manifest.json'
    original = manifest.read_bytes()
    (small / 'defaults.json').write_text(raw)
    for action in ('check', 'build'):
        err = run(small, sys.executable, 'tools/pack.py', action, ok=False)
        assert b'defaults.json' in err
        assert manifest.read_bytes() == original
