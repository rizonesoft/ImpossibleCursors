"""Shipped alias contract and cursor catalogue."""
import json
import shutil
import struct
from pathlib import Path

import check
import cursor_quality
import pytest

import pack

ROOT = Path(__file__).resolve().parents[1]
SPEC = pack.read(ROOT / 'contract/os.json')


def test_approved_map():
    names = check.cursor_names(ROOT, SPEC)
    assert len(names) == 59 and len(set(names.values())) == 25
    for theme in ('mac', 'windows-11'):
        base = ROOT / 'cursors' / theme
        assert set(names.values()) == pack.read(base / 'src/hotspots.json')['hotspots'].keys()
        assert names.keys() == {p.name for p in (base / 'xcursor').iterdir()}


def test_contract_name():
    files = SPEC['cursors']['files'] + [{'name': 'new_shape'}]
    with pytest.raises(ValueError, match=r'cursors/names\.json: missing contract cursor names .*new_shape'):
        check.cursor_names(ROOT, {'cursors': {'files': files}})


@pytest.mark.parametrize('change', ['remove', 'swap'])
def test_wrong_alias(tmp_path, change):
    path = tmp_path / 'cursors/names.json'
    path.parent.mkdir()
    names = pack.read(ROOT / 'cursors/names.json')
    if change == 'remove':
        del names['default']
    else:
        a, b = 'bd_double_arrow', 'fd_double_arrow'
        names[a], names[b] = names[b], names[a]
        assert len(names) == 59 and len(set(names.values())) == 25
    path.write_text(json.dumps(names, sort_keys=True, indent=2) + '\n')
    with pytest.raises(ValueError, match='default' if change == 'remove' else 'alias map'):
        check.cursor_names(tmp_path, SPEC)


@pytest.mark.parametrize('theme', ['windows-11', 'mac'])
@pytest.mark.parametrize('drawing', ['arrow', 'crosshair'])
def test_target(theme, drawing):
    base = ROOT / 'cursors' / theme
    info = pack.read(base / 'src/hotspots.json')
    xy = info['hotspots'][drawing]
    centre = drawing in info['pixel_centres']
    assert centre == (drawing == 'crosshair')
    data = bytearray((base / 'xcursor' / drawing).read_bytes())
    for size, _, x, y, _, _ in cursor_quality.frames(bytes(data), drawing, xy, centre):
        assert [x, y] == [int(((v + .5) * size - .5) // 32) if centre else int(v * size / 32 + .5) for v in xy]
    offset = struct.unpack_from('<I', data, 24)[0]
    data[offset + 24] += 1
    with pytest.raises(ValueError, match='24 frame 0'):
        list(cursor_quality.frames(bytes(data), drawing, xy, centre))


@pytest.mark.parametrize('problem', ['folder', 'licence', 'missing', 'duplicate', 'unregistered', 'absent'])
def test_catalogue(tmp_path, problem):
    shutil.copytree(ROOT / 'cursors', tmp_path / 'cursors')
    shutil.copy(ROOT / 'LICENSE', tmp_path)
    path = tmp_path / 'cursors/themes.json'
    registry = pack.read(path)
    rows = registry['themes']
    if problem == 'folder':
        next(t for t in rows if t['name'] == 'mac')['folder'] = 'cursors'
    elif problem == 'licence':
        next(t for t in rows if t['name'] == 'linux')['licence'] = 'LICENSE'
    elif problem == 'missing':
        rows[:] = [t for t in rows if t['name'] != 'windows-11']
    elif problem == 'duplicate':
        rows.append(rows[-1])
    elif problem == 'unregistered':
        (tmp_path / 'cursors/extra').mkdir()
    else:
        shutil.rmtree(tmp_path / 'cursors/mac')
    path.write_text(json.dumps(registry))
    with pytest.raises(ValueError, match='theme'):
        pack.cursor_catalogue(tmp_path)


def test_production_check_refuses_relabelled_diagonals(tmp_path):
    import hashlib
    import sys

    from gitfixtures import run_tree

    for folder in ('tools', 'parts', 'design', 'identity', 'icons', 'wallpapers', 'contract', 'pack', 'cursors'):
        shutil.copytree(ROOT / folder, tmp_path / folder, ignore=shutil.ignore_patterns('__pycache__'))
    for file in ('LICENSE', 'defaults.json', 'palette.json'):
        shutil.copyfile(ROOT / file, tmp_path / file)
    path = tmp_path / 'cursors/names.json'
    names = pack.read(path)
    a, b = 'bd_double_arrow', 'fd_double_arrow'
    names[a], names[b] = names[b], names[a]
    path.write_text(json.dumps(names, sort_keys=True, indent=2) + '\n')
    catalogue = tmp_path / 'cursors/themes.json'
    registry = pack.read(catalogue)
    registry['names_sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
    catalogue.write_text(json.dumps(registry))
    code, out, err = run_tree([sys.executable, 'tools/check.py'], cwd=tmp_path, timeout=90)
    assert code == 1 and 'cursors/names.json: cursor alias map changed' in err and 'Traceback' not in out + err, (out, err)
