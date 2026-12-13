"""The complete schema 1 pack, read independently from the staged archive."""
import hashlib
import io
import json
import sys
import tarfile

import pytest
from gitfixtures import git
from PIL import Image
from test_os_pack import ROOT, read, run
from test_os_pack import small as pack_fixture

small = pack_fixture

MANIFEST = 'pack/manifest.json'


def archive(root, dest):
    tree = git(root, 'write-tree').strip()
    data = run(root, 'git', 'archive', tree, MANIFEST, 'icons', 'identity', 'contract', 'defaults.json')
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        tar.extractall(dest, filter='data')
    return read(dest / MANIFEST)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_inventory(tmp_path):
    m = archive(ROOT, tmp_path)
    assert m['contract'] == read(tmp_path / 'contract/source.json')['commit']
    assert (tmp_path / MANIFEST).read_bytes() == (json.dumps(m, indent=2, sort_keys=True) + '\n').encode()
    assets = m['assets']
    assert assets == sorted(assets, key=lambda a: (a['kind'], a['name'], a['source']))
    assert {a['kind'] for a in assets} == {'icon', 'cursor', 'wallpaper', 'identity'}
    assert len({a['source'] for a in assets}) == len(assets)
    status = read(tmp_path / 'icons/status.json')
    remaining = {p for d in ('apps', 'src') for p in (tmp_path / 'icons' / d).glob('*.svg')}
    identity = {p for p in (tmp_path / 'identity').rglob('*') if p.is_file()}
    for a in assets:
        path = tmp_path / a['source']
        assert isinstance(a['requested_by'], list)
        if a['kind'] != 'icon':
            assert a['requested_by'] == []
        if a['kind'] == 'identity':
            identity.remove(path)
            assert a['name'] == path.relative_to(tmp_path / 'identity').as_posix()
            assert digest(path) == a['sha256']
            generated = path.suffix in ('.png', '.ico') and path.name != 'desktop-preview.png'
            assert a['status'] == ('generated' if generated else 'hand-authored')
            sizes = []
            if path.suffix in ('.png', '.ico'):
                with Image.open(path) as image:
                    sizes = sorted(w for w, h in image.ico.sizes()) if path.suffix == '.ico' else list(image.size)
            assert a['sizes'] == sizes
        if a['kind'] != 'icon':
            continue
        remaining.remove(path)
        assert a['name'] == ('app_' if path.parent.name == 'apps' else '') + path.stem
        meta = status.pop(a['name'])
        assert a['status'] == meta['status']
        assert a['requested_by'] == meta['requested_by']
        assert digest(path) == a['sha256']
        assert set(a['variants']) == {'16', '24'}
        for key, drawing in a['variants'].items():
            variant = path.with_suffix(f'.{key}.svg')
            remaining.remove(variant)
            assert tmp_path / drawing['source'] == variant
            assert digest(variant) == drawing['sha256']
        assert a['sizes'] == read(tmp_path / 'contract/os.json')['sizes']
        for size in a['sizes']:
            with Image.open(tmp_path / f'icons/color/{size}/{path.stem}.png') as png:
                assert png.format == 'PNG' and png.size == (size, size)
                png.load()
    assert not remaining and not identity and not status
    assert any(a['name'] == 'app_notepad' and a['source'] == 'icons/apps/notepad.svg' for a in assets)


def command(root, action, ok=True):
    return run(root, sys.executable, 'tools/pack.py', action, ok=ok)


def test_metadata(small, tmp_path):
    path = small / 'icons/status.json'
    before = (small / MANIFEST).read_bytes()
    command(small, 'build')
    assert before == (small / MANIFEST).read_bytes()
    for key, value in [('status', 'draft'), ('requested_by', ['impossible/main', 'impossible/apps'])]:
        data = read(path)
        data['app_notepad'][key] = value
        path.write_text(json.dumps(data))
        command(small, 'check', False)
        command(small, 'build')
        assert next(a[key] for a in read(small / MANIFEST)['assets'] if a['kind'] == 'icon') == value
    git(small, 'init', '-b', 'main')
    for key, value in [('wallpaper', 'other'), ('cursor_theme', 'mac')]:
        defaults = read(small / 'defaults.json')
        if key == 'wallpaper':
            cat = small / 'design/wallpapers.json'
            cat.write_text('{"pairs":["silk","other"],"status":{"silk":"generated","other":"draft"}}')
            for mode in ('dark', 'light'):
                (small / f'wallpapers/other-{mode}.jpg').write_bytes((small / f'wallpapers/silk-{mode}.jpg').read_bytes())
            command(small, 'build')
        defaults[key] = value
        (small / 'defaults.json').write_text(json.dumps(defaults))
        command(small, 'check', False)
        command(small, 'build')
        git(small, 'add', '.')
        assert archive(small, tmp_path / key)['defaults'] == defaults


@pytest.mark.parametrize('key,value', [('missing', None), ('orphan', None), ('status', 'finished'),
                                       ('requested_by', 'one'), ('requested_by', [''])])
def test_status_refusal(small, key, value):
    file = small / 'icons/status.json'
    data = read(file)
    if key == 'missing':
        data.clear()
    elif key == 'orphan':
        data['orphan'] = data['app_notepad']
    else:
        data['app_notepad'][key] = value
    file.write_text(json.dumps(data))
    assert (b'orphan' if key == 'orphan' else b'app_notepad') in command(small, 'build', False)


@pytest.mark.parametrize('source', ['icons/apps/notepad.svg', 'icons/apps/notepad.16.svg',
                                    'icons/apps/notepad.24.svg', 'identity/logo.svg'])
def test_source(small, source):
    path = small / source
    path.write_bytes(path.read_bytes() + b' ')
    command(small, 'check', False)
    path.unlink()
    command(small, 'check', False)


def test_pin(small):
    file = small / 'contract/source.json'
    data = read(file)
    data['commit'] = 'a' * 40
    file.write_text(json.dumps(data))
    command(small, 'check', False)
    command(small, 'build')
    assert read(small / MANIFEST)['contract'] == data['commit']
    data['pulled'] = '2026-10-01T00:00:00Z'
    file.write_text(json.dumps(data))
    command(small, 'check')
    before = (small / MANIFEST).read_bytes()
    os_file = small / 'contract/os.json'
    os_file.write_bytes(os_file.read_bytes() + b' ')
    for _ in range(2):
        command(small, 'build', False)
        assert (small / MANIFEST).read_bytes() == before
        os_file.unlink(missing_ok=True)


def test_subset_release():
    import release
    release.verify_archive('5ef7760953ff4903ab7ae70bca354af71a6fff7a', git(ROOT, 'rev-parse', 'HEAD').strip())


@pytest.mark.parametrize('entry', ['unexpected.txt', 'subfolder'])
def test_stray_source(small, entry):
    path = small / 'icons/apps' / entry
    if path.suffix:
        path.touch()
    else:
        path.mkdir()
    assert entry.encode() in command(small, 'check', False)


def test_invalid_commit(small):
    file = small / 'contract/source.json'
    data = read(file)
    data['commit'] = 'main'
    file.write_text(json.dumps(data))
    assert b'commit' in command(small, 'build', False)
