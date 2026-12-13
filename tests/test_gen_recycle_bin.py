"""Full bin generation against the approved post-join Brand drawing."""
import json
import os
from pathlib import Path
import shutil
import sys
import xml.etree.ElementTree as ET

import pytest

from gitfixtures import REPO, git, run_tree
import palette
import render

GEN = Path('tools/generators/recycle_bin_full.py')
PAPER = Path('parts/paper.json')
SVG = Path('icons/src/recycle_bin_full.svg')
SEED = '6e8068658b3fda60971b01e24a6411813047fcdb'
UV = ['uv', 'run', '--no-project', '--with', 'scipy==1.18.1']


@pytest.fixture(autouse=True)
def isolated_git(monkeypatch):
    # Hooks can pass absolute repository and index overrides to pytest.
    for key in list(os.environ):
        if key.startswith('GIT_'):
            monkeypatch.delenv(key)


def setup_tree(root):
    shutil.copytree(REPO / 'tools', root / 'tools', ignore=shutil.ignore_patterns('__pycache__'))
    shutil.copytree(REPO / 'parts', root / 'parts', ignore=shutil.ignore_patterns('__pycache__', 'paper.json'))
    shutil.copy2(REPO / 'palette.json', root)
    (root / SVG.parent).mkdir(parents=True)
    return root / SVG


def generate(root, *args):
    return run_tree([*UV, 'python', *args, root / GEN], cwd=root.parent, timeout=180)


def test_generate(tmp_path):
    script = (REPO / GEN).read_text()
    assert 'GPL-3.0-only' in script and '75c468c32' in script
    for name in ('first', 'second'):
        root = tmp_path / name
        target = setup_tree(root)
        code, out, err = generate(root)
        assert code == 0, (out, err)
        assert (root / PAPER).read_bytes() == (REPO / PAPER).read_bytes()
        assert not target.exists()
        shutil.copytree(REPO / 'contract', root / 'contract')
        (root / 'icons/apps').mkdir()
        (root / 'icons/defs').mkdir()
        definition = 'icons/defs/recycle_bin_full.json'
        shutil.copy2(REPO / definition, root / definition)
        for path in (REPO / SVG.parent).glob('recycle_bin_full.*.svg'):
            shutil.copy2(path, target.parent)
        (root / 'icons/status.json').write_text(json.dumps({
            SVG.stem: {'status': 'generated', 'category': 'system', 'requested_by': []}}))
        code, out, err = run_tree([sys.executable, 'tools/icon_engine.py', 'build'], cwd=root)
        assert code == 0, (out, err)
        data = target.read_bytes()
        assert data == (REPO / SVG).read_bytes()
        assert str(GEN).encode() in data.splitlines()[1]
        for node in ET.fromstring(data).iter():
            for attr in palette.PAINT.intersection(node.attrib):
                value = node.get(attr)
                assert value == 'none' or value.startswith(('url(#', 'palette:')), value
        code, light, err = run_tree([sys.executable, root / 'tools/palette.py', 'resolve',
                                     '--theme', 'light', target], text=False)
        assert code == 0, err
        assert light == git(REPO, 'show', f'{SEED}:{SVG}').encode()


def test_failed_publish_then_retry(tmp_path):
    root = tmp_path / 'brand'
    setup_tree(root)
    target = root / PAPER
    target.write_bytes(b'prior drawing')
    files = set(target.parent.iterdir())
    fault = """import os, runpy, sys
def fail(*args):
    raise OSError('replace failed')
os.replace = fail
runpy.run_path(sys.argv[1], run_name='__main__')
"""
    code, out, err = generate(root, '-c', fault)
    assert code and 'replace failed' in err
    assert target.read_bytes() == b'prior drawing'
    assert set(target.parent.iterdir()) == files
    code, out, err = generate(root)
    assert code == 0, (out, err)
    assert target.read_bytes() == (REPO / PAPER).read_bytes()


def test_missing_scipy(tmp_path):
    root = tmp_path / 'brand'
    target = setup_tree(root)
    code, _, err = run_tree([sys.executable, '-S', root / GEN], cwd=tmp_path)
    assert code and ' '.join([*UV, str(GEN)]) in err
    assert not target.exists() and not (root / PAPER).exists()


def prepare_family(tmp_path, monkeypatch):
    target = setup_tree(tmp_path)
    shutil.copytree(REPO / 'contract', tmp_path / 'contract')
    (tmp_path / 'icons/apps').mkdir()
    (tmp_path / 'build').mkdir()
    (tmp_path / 'build/contract.lock').touch()
    for path in (REPO / SVG.parent).glob('recycle_bin_full*.svg'):
        shutil.copy2(path, target.parent)
    monkeypatch.setattr(render, 'ROOT', tmp_path)
    monkeypatch.setattr(render, 'CANONICAL', tmp_path / 'icons/color')
    monkeypatch.setattr(render, 'CACHE', tmp_path / 'build/render-cache')
    return target


@pytest.mark.parametrize('theme', ['light', 'dark', 'contrast'])
def test_theme_parity(tmp_path, monkeypatch, theme):
    # Reconstruct the previous literal-to-theme mapping from the pinned drawing.
    seed = git(REPO, 'show', f'{SEED}:{SVG}').encode()
    roles = palette.read()['roles']
    expected = palette.transform(seed, {v['light']: v[theme] for v in roles.values()})
    prepare_family(tmp_path, monkeypatch)
    actual = render.inventory(theme)[1][SVG.stem][0][1]
    assert actual == expected
    converter = shutil.which('rsvg-convert')
    out = tmp_path / 'preview'
    render.render(out, theme, converter)
    assert (out / '48/recycle_bin_full.png').read_bytes() == render.convert(converter, expected, 48)


@pytest.mark.parametrize('entry', ['resolve', 'render', 'staged'])
def test_literal_refused(tmp_path, monkeypatch, entry):
    target = prepare_family(tmp_path, monkeypatch)
    target.write_text(git(REPO, 'show', f'{SEED}:{SVG}'))
    if entry == 'render':
        with pytest.raises(ValueError, match='recycle_bin_full.svg.*paint'):
            render.inventory('light')
        return
    if entry == 'staged':
        git(tmp_path, 'init', '-q')
        git(tmp_path, 'add', 'icons', 'palette.json')
        command = ['tools/check_icons.py', '--staged']
    else:
        command = ['tools/palette.py', 'resolve', '--theme', 'light', str(SVG)]
    code, out, err = run_tree([sys.executable, *command], cwd=tmp_path)
    assert code and 'paint' in out + err and 'Traceback' not in err
    if entry == 'resolve':
        with pytest.raises(ValueError, match='recycle_bin_full.svg.*paint'):
            palette.resolve(target.read_bytes(), source=REPO / SVG)
        assert err.count(str(SVG)) == 1


def test_new_seed_unmapped_facet(tmp_path):
    root = tmp_path / 'brand'
    target = setup_tree(root)
    target.write_bytes(b'prior drawing')
    (root / PAPER).write_bytes(b'previous paper')
    script = root / GEN
    script.write_text(script.read_text().replace('6.4, 11)', '6.4, 55)', 1))
    code, _, err = generate(root)
    assert code and 'no palette role for facet' in err and 'Traceback' not in err
    assert target.read_bytes() == b'prior drawing'
    assert (root / PAPER).read_bytes() == b'previous paper'


@pytest.mark.parametrize('problem', ['symlink', 'missing', 'malformed', 'removed'])
def test_bad_input_preserves_previous_drawing(tmp_path, problem):
    root = tmp_path / 'brand'
    setup_tree(root)
    target = root / PAPER
    role = 'glass.interior.dark'
    if problem == 'symlink':
        original = tmp_path / 'original.svg'
        shutil.copy2(REPO / SVG, original)
        target.symlink_to(original)
        diagnostic = 'regular output'
    else:
        target.write_bytes(b'prior drawing')
        path = root / 'palette.json'
        record = palette.read(path)
        roles = record['roles']
        if problem == 'removed':
            del roles[role]
        elif problem == 'missing':
            del roles[role]['light']
        else:
            roles[role]['light'] = '#GGGGGG'
        path.write_text(json.dumps(record))
        diagnostic = role
    before = target.read_bytes()
    code, _, err = generate(root)
    assert code and diagnostic in err and 'Traceback' not in err
    assert target.read_bytes() == before


def test_command_respects_edited_main(tmp_path):
    target = setup_tree(tmp_path)
    original = (REPO / SVG).read_bytes() + b' '
    target.write_bytes(original)
    shutil.copyfile(REPO / 'icons/fingerprints.json', tmp_path / 'icons/fingerprints.json')
    code, _, error = generate(tmp_path)
    assert code and 'move this change into the definition' in error
    assert target.read_bytes() == original


def test_pending_main(tmp_path):
    target = setup_tree(tmp_path)
    shutil.copy2(REPO / SVG, target)
    record = palette.read(REPO / 'icons/fingerprints.json')[SVG.stem]
    (tmp_path / 'icons/fingerprints.json').write_text(json.dumps({
        SVG.stem: {'output': None, 'pending': record['output']}}))
    code, _, err = generate(tmp_path)
    assert code == 0, err
    assert (tmp_path / PAPER).read_bytes() == (REPO / PAPER).read_bytes()
