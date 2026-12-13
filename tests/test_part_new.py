"""Create and polish a part in an isolated Brand checkout."""
from datetime import datetime, timezone
import json
from pathlib import Path
import runpy
import shutil
import sys
import tarfile
import xml.etree.ElementTree as ET

import pytest

from gitfixtures import REPO, commit_files, git, run_tree
from test_engine_build import fixture, invoke, load, save, snapshot
import check_icons
import palette
import render

TABLE = 'docs/icons.md'
REGISTRY = 'parts/registry.json'
PART = 'parts/printer.py'
ENGINE = 'tools/icon_engine.py'


@pytest.fixture
def brand(tmp_path):
    git(tmp_path, 'clone', '-q', '--shared', '--no-checkout', str(REPO), 'Brand')
    repo = fixture(tmp_path / 'Brand')
    # This fixture exercises the first creation even after the real library gains a printer.
    (repo / PART).unlink(missing_ok=True)
    save(repo / REGISTRY, ['badge', 'drive', 'monitor', 'tile'])
    for filename in (TABLE, 'pack/manifest.json', '.gitattributes'):
        (repo / filename).parent.mkdir(exist_ok=True)
        shutil.copyfile(REPO / filename, repo / filename)
    guide = (repo / TABLE).read_text()
    header = '| --- | --- | --- | --- |'
    (repo / TABLE).write_text(guide.split('### Drafts awaiting polish')[0] +
        '### Drafts awaiting polish\n\n| Icon | File | Needed by | Drafted |\n' + header + '\n\n## App icons\n')
    commit_files(repo, {'README.md': 'test'})
    return repo


def new(root, name='printer', *options, cwd=None, error=None, cmd=ENGINE):
    code, out, err = run_tree([sys.executable, '-B', str(root / cmd), 'part', 'new', name, *options],
                              cwd=cwd or root)
    assert 'Traceback' not in err, err
    if error:
        assert code and error in err, (out, err)
    else:
        assert code == 0, err
    return out


def files(root):
    return {p.relative_to(root): p.read_bytes() for p in root.rglob('*')
            if p.is_file() and '.git' not in p.parts}


def inspect(root, reference='null', *, start=None, day=None):
    assert load(root / REGISTRY).count('printer') == 1
    rows = (root / TABLE).read_text().split('### Drafts awaiting polish\n')[1].split('\n## ')[0].splitlines()
    row, = [line for line in rows if line.startswith('| printer | part |')]
    assert len(row) <= 120
    fields = [value.strip() for value in row.split('|')[1:-1]]
    assert fields[:3] == ['printer', 'part', reference] and len(fields) == 4
    if day is not None:
        assert fields[3] == day
    else:
        assert start <= fields[3] <= datetime.now(timezone.utc).date().isoformat()
    return row


def test_create(brand):
    (brand / 'parts/experiment.py').write_text('raise RuntimeError("unregistered")')
    guide = brand / TABLE
    icon = '| printer | `printer.svg` | T1 | 2026-10-10 |'
    guide.write_text(guide.read_text().replace('\n## App icons', icon + '\n\n## App icons'))
    start = datetime.now(timezone.utc).date().isoformat()
    new(brand, 'printer', '--needed-by', 'T2')
    row = inspect(brand, 'T2', start=start)
    assert icon in guide.read_text()
    previous = files(brand)
    new(brand, error='already')
    assert previous == files(brand)
    guide.write_text(guide.read_text().replace(row + '\n', ''))
    assert icon in guide.read_text()
    api = runpy.run_path(str(brand / 'tools/parts.py'))
    Part = api['Part']
    assert 'printer' in api['available']()
    for bad in [dict(width=11.99), dict(stroke=1.59)]:
        with pytest.raises(ValueError):
            Part('printer', **bad)
    for options in [{}, dict(width=12, stroke=1.6)]:
        svg = api['compose']('demo', Part('printer', **options))
        assert 'palette:' in svg
        text = palette.resolve(svg.encode()).decode()
        root = ET.fromstring(text)
        gradient = root.find('.//{*}linearGradient')
        assert gradient.get('x1') == gradient.get('x2') and float(gradient.get('y1')) < float(gradient.get('y2'))
        mark = root.find('{*}path')
        root.remove(mark)
        for size in (16, 24):
            full = check_icons.render(text, size)
            tile = check_icons.render(ET.tostring(root, encoding='unicode'), size)
            assert len({x for a, b in zip(full, tile) for x in range(size)
                        if max(abs(a[x*4+c]-b[x*4+c]) for c in range(3)) >= 32}) >= 4
    assert 'demo-p1-' in api['compose']('demo', Part('printer'), Part('printer'))
    script = """import validate, palette, parts, contract
raw = parts.compose('sample', parts.Part('printer')).encode()
spec = dict(status='draft', parts=[dict(name='printer')])
assert not list(validate.draft('sample', raw, spec, contract.load()[0], palette.theme_lookup()))
"""
    code, _, err = run_tree([sys.executable, '-B', '-c', script], cwd=brand / 'tools')
    assert code == 0, err


def test_boundaries(brand, tmp_path):
    consumer = tmp_path / 'consumer'
    consumer.mkdir()
    git(consumer, 'init', '-q')
    before = files(tmp_path)
    new(brand, cwd=consumer, error='parts are drawn in Impossible Brand')
    assert before == files(tmp_path)
    git(brand, 'archive', '-o', str(tmp_path / 'brand.tar'), 'HEAD')
    archive = tmp_path / 'archive'
    with tarfile.open(tmp_path / 'brand.tar') as tar:
        tar.extractall(archive, filter='data')
    before = files(tmp_path)
    new(archive, error='parts are drawn in Impossible Brand')
    assert before == files(tmp_path)
    (brand / 'pack/manifest.json').unlink()
    new(brand, error='parts are drawn in Impossible Brand')


@pytest.mark.parametrize('name,ref', [('../oops', 'T1'), ('printer', 'a|b'), ('printer', 'a\nb'),
                                      ('printer', 'a'*110), ('monitor', 'T2')])
def test_invalid(brand, name, ref):
    before = files(brand)
    new(brand, name, '--needed-by', ref, error='already' if name == 'monitor' else 'invalid')
    assert before == files(brand)


@pytest.mark.parametrize('filename', [PART, TABLE, REGISTRY, 'pack/manifest.json'])
def test_link(brand, filename):
    target = brand / filename
    external = brand.parent / 'external'
    if target.exists():
        target.rename(external)
    else:
        external.write_text('original')
    target.symlink_to(external)
    before = files(brand.parent)
    new(brand, error='unsafe')
    assert target.is_symlink() and before == files(brand.parent)


@pytest.mark.parametrize('filename', [TABLE, REGISTRY])
def test_bad_inputs(brand, filename):
    (brand / filename).write_text('invalid')
    before = files(brand)
    new(brand, error=filename)
    assert before == files(brand)


def test_polish(brand):
    invoke(brand)
    start = datetime.now(timezone.utc).date().isoformat()
    new(brand)
    inspect(brand, start=start)
    assert 'generated: \n' in invoke(brand)
    for name in ['computer', 'network']:
        save(brand / f'icons/defs/{name}.json', dict(status='generated', parts=[dict(name='printer')]))
    invoke(brand)
    before = snapshot(brand)
    module = brand / PART
    module.write_text(module.read_text().replace('logo.blue.mid', 'accent.green.dark'))
    out = invoke(brand)
    assert 'generated: computer, network\n' in out and '18 PNGs rendered' in out
    after = snapshot(brand)
    changed = {p for p in before if before[p][0] != after[p][0]}
    expected = {Path('icons/fingerprints.json'), Path('icons/color/SOURCES.sha256')}
    for name in ('computer', 'network'):
        expected.add(Path(f'icons/src/{name}.svg'))
        expected.update(Path(f'icons/color/{size}/{name}.png') for size in render.SIZES if size not in (16, 24))
    assert changed == expected
    assert before.keys() == after.keys()
    assert '0 PNGs rendered' in invoke(brand)
    assert after == snapshot(brand)


@pytest.mark.parametrize('filename', [PART, TABLE, REGISTRY])
@pytest.mark.parametrize('edit', [True, False])
def test_retry(brand, filename, edit):
    script = brand / 'tools/stop.py'
    script.write_text(f"""import reconcile, os, runpy
original = reconcile.publish
exchange = reconcile.rename_atomic
def stop(path, *args, **kwargs):
    original(path, *args, **kwargs)
    if path.name == '{Path(filename).name}':
        os._exit(73)
def swap(first, second, flags):
    exchange(first, second, flags)
    if second.name == '{Path(filename).name}':
        os._exit(73)
reconcile.publish = stop
reconcile.rename_atomic = swap
runpy.run_path('tools/icon_engine.py', run_name='__main__')
""")
    code, _, err = run_tree([sys.executable, '-B', str(script), 'part', 'new', 'printer'], cwd=brand)
    assert code == 73, err
    if edit:
        (brand / PART).write_text('# local edit')
        new(brand, error='conflict')
        assert (brand / PART).read_text() == '# local edit'
    else:
        day = load(brand / 'build/part-new.json')['day']
        new(brand)
        inspect(brand, day=day)
        assert runpy.run_path(str(brand / 'tools/parts.py'))['Part']('printer')


def test_registry_save(brand):
    before = snapshot(brand)
    script = brand / 'tools/save.py'
    script.write_text("""import icon_engine, json
original = icon_engine.plan
def edit(*args, **kwargs):
    result = original(*args, **kwargs)
    path = icon_engine.ROOT / 'parts/registry.json'
    path.write_text(json.dumps([n for n in json.loads(path.read_bytes()) if n != 'monitor']))
    return result
icon_engine.plan = edit
icon_engine.build()
""")
    code, _, err = run_tree([sys.executable, '-B', str(script)], cwd=brand, timeout=90)
    assert code and 'parts/registry.json changed during build' in err
    assert snapshot(brand) == before


@pytest.mark.parametrize('names', [['monitor', 'monitor'], ['../outside'], [], ['absent']])
def test_registry_shape(brand, names):
    save(brand / REGISTRY, names)
    before = files(brand)
    new(brand, error='registry')
    assert before == files(brand)


def test_preexisting(brand):
    (brand / PART).write_text('raise RuntimeError("unregistered")')
    before = files(brand)
    new(brand, error='already')
    assert before == files(brand)


def test_missing_dependency(brand):
    (brand / 'tools/PIL.py').write_text('raise ImportError("missing")')
    before = files(brand)
    new(brand, error='Pillow')
    assert before == files(brand)


def test_invalid_palette(brand):
    path = brand / 'palette.json'
    data = load(path)
    del data['roles']['logo.blue.mid']
    save(path, data)
    before = files(brand)
    new(brand, error='logo.blue.mid')
    assert before == files(brand)


def test_initialized_archive(brand, tmp_path):
    git(brand, 'archive', '-o', str(tmp_path / 'brand.tar'), 'HEAD')
    archive = tmp_path / 'archive'
    with tarfile.open(tmp_path / 'brand.tar') as tar:
        tar.extractall(archive, filter='data')
    git(archive, 'init', '-q')
    before = files(archive)
    new(archive, error='parts are drawn in Impossible Brand')
    assert before == files(archive)


def test_linked_loader(brand):
    loader = brand / 'tools/parts.py'
    other = brand.parent / 'parts.py'
    loader.rename(other)
    other.write_text("open('loaded', 'w').close()\n" + other.read_text())
    loader.symlink_to(other)
    new(brand, error='unsafe')
    assert not (brand / 'loaded').exists()


def test_no_split_table(brand):
    guide = brand / TABLE
    guide.write_text(guide.read_text().replace('\n## App icons', '\n| lost | part | T1 | 2026-10-10 |\n\n## App icons'))
    before = files(brand)
    new(brand, error='docs/icons.md')
    assert before == files(brand)


def test_transient_template(brand):
    script = brand / 'tools/transient.py'
    script.write_text("""import runpy, part_new
load = runpy.run_path
def replace(path, *args, **kwargs):
    if str(path).endswith('part_template.py'):
        target = part_new.ROOT / part_new.TEMPLATE
        before = target.read_bytes()
        target.write_text("open('wrong', 'w').close()\\n" + before.decode())
        try:
            return load(path, *args, **kwargs)
        finally:
            target.write_bytes(before)
    return load(path, *args, **kwargs)
runpy.run_path = replace
part_new.create('printer', None)
""")
    code, _, err = run_tree([sys.executable, '-B', str(script)], cwd=brand)
    assert code == 0 and not (brand / 'wrong').exists(), err
    assert (brand / PART).read_bytes() == (brand / 'tools/part_template.py').read_bytes()


def test_hidden_glyph(brand):
    path = brand / 'palette.json'
    data = load(path)
    for role in ('paper.white', 'logo.blue.dark'):
        data['roles'][role]['light'] = data['roles']['logo.blue.mid']['light']
    save(path, data)
    new(brand, error='glyph')
    assert not (brand / PART).exists()


def test_manifest(brand):
    save(brand / 'pack/manifest.json', {'schema': True, 'assets': [None]})
    new(brand, error='parts are drawn in Impossible Brand')


def test_vendor(brand, tmp_path):
    consumer = tmp_path / 'vendor'
    shutil.copytree(brand, consumer, ignore=shutil.ignore_patterns('.git'))
    git(consumer, 'init', '-q')
    commit_files(consumer, {'README.md': 'Program'})
    new(consumer, error='parts are drawn in Impossible Brand')


def test_outside_no_renderer(brand, tmp_path):
    import os
    code, _, err = run_tree([sys.executable, '-B', str(brand / ENGINE), 'part', 'new', 'printer'],
                             cwd=tmp_path, env=dict(os.environ, PATH=str(tmp_path)))
    assert code and 'parts are drawn in Impossible Brand' in err


@pytest.mark.parametrize('invalid', ['duplicate', 'date', 'end'])
def test_existing_row(brand, invalid):
    path = brand / TABLE
    row = '| scanner | part | T1 | 2026-12-10 |'
    before = path.read_text().split('\n## App icons')[0].rstrip() + '\n'
    path.write_text(before + {'duplicate': row + '\n' + row, 'date': row.replace('2026-12-10', 'later'),
                              'end': row}[invalid])
    if invalid == 'end':
        start = datetime.now(timezone.utc).date().isoformat()
        new(brand)
        inspect(brand, start=start)
        assert row in path.read_text().splitlines()
    else:
        before = files(brand)
        new(brand, error=TABLE)
        assert before == files(brand)


@pytest.mark.parametrize('change', [dict(name=True, source=42), dict(name=True), dict(source=42),
                                    dict(source='../outside.svg'), dict(kind='unknown')])
def test_asset_record(brand, change):
    path = brand / 'pack/manifest.json'
    pack = load(path)
    pack['assets'][0].update(change)
    save(path, pack)
    before = files(brand)
    new(brand, error='pack/manifest.json: assets[0]')
    assert files(brand) == before


def test_oversize_existing(brand):
    path = brand / TABLE
    line = '| scanner | part | ' + 'x'*130 + ' | 2026-12-10 |'
    path.write_text(path.read_text().replace('\n## App icons', line + '\n\n## App icons'))
    before = files(brand)
    new(brand, error='docs/icons.md: draft row 1')
    assert files(brand) == before
