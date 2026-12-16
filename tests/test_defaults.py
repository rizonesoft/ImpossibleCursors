"""Check the shipped wallpaper selection separately from editable pack defaults."""
import json
import sys

import pytest
from gitfixtures import git
from test_os_pack import ROOT, read, release_inputs, run
from test_os_pack import small as pack_fixture

small = pack_fixture


def test_unknown_defaults(small):
    settings = small / 'defaults.json'
    manifest = small / 'pack/manifest.json'
    original = read(settings)
    for field in ('wallpaper', 'cursor_theme'):
        invalid = {**original, field: 'unknown'}
        settings.write_text(json.dumps(invalid))
        matching = {**read(manifest), 'defaults': invalid}
        manifest.write_text(json.dumps(matching, sort_keys=True, indent=2) + '\n')
        before = manifest.read_bytes()
        for action in ('build', 'check'):
            error = run(small, sys.executable, 'tools/pack.py', action, ok=False)
            assert f'unknown {field}: unknown'.encode() in error
            assert manifest.read_bytes() == before


def test_catalogue_default(small, monkeypatch):
    import wallpaper_quality as qa

    catalogue = small / 'design/wallpapers.json'
    selection = read(catalogue)
    selection.pop('default', None)
    catalogue.write_text(json.dumps(selection))
    monkeypatch.setattr(qa, 'ROOT', small)
    (small / 'README.md').write_bytes((ROOT / 'README.md').read_bytes())
    baseline = read(ROOT / 'docs/quality/wallpapers.json')
    assert len(qa.inventory(baseline)) == 10
    run(small, sys.executable, 'tools/pack.py', 'check')
    settings = small / 'defaults.json'
    saved = settings.read_bytes()
    for invalid in (b'{"wallpaper":"wrong",' + saved[1:], b'{}', b'[]'):
        settings.write_bytes(invalid)
        with pytest.raises(ValueError, match='defaults.json'):
            qa.inventory(baseline)
    settings.write_bytes(saved)
    for value in ('unknown', '', None, []):
        catalogue.write_text(json.dumps({**selection, 'default': value}))
        with pytest.raises(ValueError, match='default'):
            qa.inventory(baseline)
        for action in ('build', 'check'):
            error = run(small, sys.executable, 'tools/pack.py', action, ok=False)
            assert b'design/wallpapers.json' in error and b'default' in error


def test_archive_selection(small, monkeypatch):
    import release

    git(small, 'init', '-b', 'main')
    release_inputs(small)
    monkeypatch.setattr(release, 'ROOT', small)
    settings = small / 'defaults.json'
    catalogue = small / 'design/wallpapers.json'
    selection = read(catalogue)

    def commit(pair, approved):
        settings.write_text(json.dumps({**read(settings), 'wallpaper': pair}))
        catalogue.write_text(json.dumps(approved))
        for action in ('build', 'check'):
            run(small, sys.executable, 'tools/pack.py', action)
        git(small, 'add', '.')
        git(small, 'commit', '-m', f"Ship {pair} against {approved.get('default')}")
        return git(small, 'rev-parse', 'HEAD').strip()

    selection.pop('default', None)
    fallback = commit('silk', selection)
    missing = commit('vesper', selection)
    mismatch = commit('vesper', {**selection, 'default': 'silk'})
    alternate = commit('vesper', {**selection, 'default': 'vesper'})
    for rejected in (missing, mismatch):
        with pytest.raises(ValueError, match='default.*silk'):
            release.verify_archive(rejected, alternate)
    release.verify_archive(fallback, alternate, ('wallpaper', 'silk-dark'))
    release.verify_archive(alternate, alternate, ('wallpaper', 'vesper-dark'))


def test_committed_default():
    import hashlib

    from test_wallpaper_quality import committed_file

    commit = git(ROOT, 'rev-parse', 'HEAD').strip()
    catalogue, defaults, manifest = [
        json.loads(committed_file(commit, path))
        for path in ('design/wallpapers.json', 'defaults.json', 'pack/manifest.json')]
    name = catalogue.get('default', 'silk')
    assert catalogue['pairs'].count(name) == 1
    assert name == defaults['wallpaper'] == manifest['defaults']['wallpaper']
    pair, = [item for item in manifest['wallpapers'] if item['name'] == name]
    path = f'wallpapers/{name}-dark.jpg'
    assert pair['dark'] == path and catalogue['files'].count(path) == 1
    asset, = [item for item in manifest['assets'] if item['source'] == path]
    assert (asset['kind'], asset['name'], asset['sizes']) == ('wallpaper', name + '-dark', [2560, 1440])
    approved = committed_file('18dadaa23e65152ad03c0df06aace869b6fe8152', path)
    assert committed_file(commit, path) == approved
    assert asset['sha256'] == hashlib.sha256(approved).hexdigest()
    assert sum(item['sha256'] == asset['sha256'] for item in manifest['assets']) == 1
