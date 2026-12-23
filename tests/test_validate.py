"""Shared per-family checks, including the index and single-source drafts."""
import json
import os
from pathlib import Path
import shutil
import sys

import pytest

from gitfixtures import PACK_TIMEOUT, REPO, git, run_tree
import palette

ENGINE = 'tools/icon_engine.py'
CHECK = 'tools/check.py'
SPEC = palette.read(REPO / 'contract/os.json')
LOOKUP = palette.theme_lookup()
BLUE = 'palette:logo.blue.mid'


def svg(body):
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">' + body + '</svg>').encode()


def square(color=BLUE):
    return svg(f'<rect x="6" y="6" width="36" height="36" fill="{color}"/>')


def family(root, key='sample'):
    for suffix in ('', '.16', '.24'):
        (root / f'icons/src/{key}{suffix}.svg').write_bytes(square())


@pytest.fixture
def repo(tmp_path):
    for folder in ('tools', 'contract', 'parts'):
        shutil.copytree(REPO / folder, tmp_path / folder, ignore=shutil.ignore_patterns('__pycache__'))
    shutil.copy2(REPO / 'palette.json', tmp_path)
    (tmp_path / 'design').mkdir()
    shutil.copy2(REPO / 'design/family.json', tmp_path / 'design')
    for path in ('src', 'apps', 'defs'):
        (tmp_path / 'icons' / path).mkdir(parents=True)
    family(tmp_path)
    (tmp_path / 'icons/status.json').write_text(json.dumps({
        'sample': dict(status='hand-authored', category='system', requested_by=[])}))
    (tmp_path / 'icons/fingerprints.json').write_text('{}\n')
    return tmp_path


def command(root, *args, error=None, env=None):
    code, out, err = run_tree([sys.executable, '-B', *args], cwd=root, timeout=PACK_TIMEOUT, env=env)
    assert code == int(error is not None) and 'Traceback' not in err, (out, err)
    if error:
        assert error in err, err
    return out + err


def run(root, name='sample', **opts):
    return command(root, ENGINE, 'validate', name, **opts)


def test_selected(repo):
    assert 'sample' in run(repo)
    (repo / 'icons/src/other.svg').write_text('broken')
    run(repo)
    path = repo / 'icons/src/sample.24.svg'
    path.unlink()
    run(repo, error='sample.24.svg')
    path.symlink_to(repo / 'icons/src/sample.svg')
    run(repo, error='unsafe')
    run(repo, '../sample', error='invalid')
    run(repo, 'absent', error='unknown')


@pytest.mark.parametrize('bad,rule', [
    (square().replace(b'48 48', b'32 32'), 'grid'),
    (square().replace(b'x="6"', b'x="1"'), 'space'),
    (square('#FFFFFF'), 'palette'),
    (square().replace(b'<rect', b'<filter/><rect'), 'profile'),
    (square().replace(b'<rect', b'<defs><clipPath id="wrong"/></defs><rect'), 'id:'),
])
def test_rules(repo, bad, rule):
    (repo / 'icons/src/sample.svg').write_bytes(bad)
    for result in (run(repo, error=rule), command(repo, CHECK, error=rule)):
        assert 'sample.svg' in result


@pytest.mark.parametrize('size', [16, 24])
@pytest.mark.parametrize('role,ground', [('paper.white', '#F3F3F3'), ('monitor.screen.dark', '#202020')])
def test_both_grounds(repo, size, role, ground):
    path = repo / f'icons/src/sample.{size}.svg'
    path.write_bytes(square('palette:' + role))
    assert ground in run(repo, error='contrast')
    assert path.name in command(repo, CHECK, error='contrast')


def test_edge(repo):
    (repo / 'icons/src/sample.16.svg').write_bytes(svg(
        '<rect x="6" y="6" width="36" height="36" fill="palette:paper.white"/>'
        '<rect x="12" y="12" width="24" height="24" fill="palette:logo.blue.mid"/>'))
    run(repo, error='light-edge')


def test_stroke(repo):
    path = repo / 'icons/src/sample.16.svg'
    raw = svg('<rect x="6" y="6" width="36" height="36" fill="palette:logo.blue.mid"/>'
              '<g stroke="palette:paper.white" stroke-width="1.6" fill="none">'
              '<path d="M12 12L33 33" stroke-linecap="round"/></g>')
    path.write_bytes(raw)
    run(repo)
    path.write_bytes(raw.replace(b'1.6', b'1.59'))
    run(repo, error='stroke')
    path.write_bytes(raw.replace(b'1.6', b'1.2').replace(b'<g ', b'<g opacity=".4" '))
    run(repo)


@pytest.mark.parametrize('size', [16, 24])
def test_glyph(repo, size):
    name = 'folder_documents'
    for path in (REPO / 'icons/src').glob(name + '*.svg'):
        shutil.copyfile(path, repo / 'icons/src' / path.name)
    (repo / 'icons/status.json').write_text(json.dumps({name: dict(status='hand-authored', category='system', requested_by=[])}))
    run(repo, name)
    target = repo / f'icons/src/{name}.{size}.svg'
    source = target.read_bytes()
    base = source[:source.index(b'\n<path', source.index(b'palette:accent.amber'))]
    unit = 48 // size
    for extra in (b'', f'<rect x="18" y="24" width="{3*unit}" height="12" fill="palette:blue.700"/>'.encode()):
        target.write_bytes(base + extra + b'</svg>')
        run(repo, name, error='glyph')
    target.write_bytes(source.replace(b'</svg>', b'<rect x="6" y="18" width="36" height="24" fill="palette:accent.amber"/></svg>'))
    run(repo, name, error='glyph')


def test_real():
    for name in ('computer', 'app_browser', 'folder_closed', 'folder_documents', 'start', 'recycle_bin_full'):
        run(REPO, name)


def test_generation(repo):
    for source in (REPO / 'icons/src').glob('computer*.svg'):
        shutil.copy2(source, repo / 'icons/src')
    for path in ('icons/defs/computer.json', 'icons/status.json', 'icons/fingerprints.json'):
        shutil.copyfile(REPO / path, repo / path)
    run(repo, 'computer')
    definition = repo / 'icons/defs/computer.json'
    definition.write_bytes(definition.read_bytes() + b' ')
    run(repo, 'computer', error='stale generation')
    main = repo / 'icons/src/computer.svg'
    main.write_bytes(main.read_bytes() + b' ')
    run(repo, 'computer', error='move this change into the definition')


@pytest.mark.parametrize('kind', ['document', 'tile'])
def test_draft(kind):
    import validate
    from parts import Part, compose
    params = {'strong_edge': True} if kind == 'document' else {}
    if kind == 'document':
        pale = compose('sample', Part(kind)).encode()
        assert 'contrast' in str(list(validate.draft('sample', pale, dict(
            status='draft', parts=[dict(name=kind)]), SPEC, LOOKUP)))
    raw = compose('sample', Part(kind, **params)).encode()
    spec = dict(status='draft', parts=[dict(name=kind, params=params)])
    assert not list(validate.draft('sample', raw, spec, SPEC, LOOKUP))
    altered = raw.replace(b'</svg>', b'<path d="M6 6L20 20"/></svg>')
    assert 'definition' in str(list(validate.draft('sample', altered, spec, SPEC, LOOKUP)))
    spec['parts'][0]['path'] = 'M6 6L20 20'
    assert 'path' in str(list(validate.draft('sample', raw, spec, SPEC, LOOKUP)))


@pytest.mark.parametrize('missing', ['Pillow', 'rsvg-convert'])
def test_missing_dependency(repo, missing):
    env = os.environ.copy()
    if missing == 'Pillow':
        (repo / 'tools/PIL.py').write_text('raise ImportError("missing")')
    else:
        env['PATH'] = str(repo)
    before = {p: p.read_bytes() for p in (repo / 'icons').rglob('*') if p.is_file()}
    run(repo, error=missing, env=env)
    command(repo, CHECK, error=missing, env=env)
    assert before == {p: p.read_bytes() for p in (repo / 'icons').rglob('*') if p.is_file()}


def test_staged_rule(repo):
    git(repo, 'init', '-q')
    shutil.copy2(REPO / 'icons/apps/browser.svg', repo / 'icons/apps')
    git(repo, 'add', '.')
    git(repo, 'commit', '-qm', 'fixture')
    path = repo / 'tools/validate.py'
    original = path.read_text()
    path.write_text(original.replace('MIN_DELTA = 32', 'MIN_DELTA = 256'))
    git(repo, 'add', 'tools/validate.py')
    path.write_text(original)
    run(repo)
    assert 'sample.16.svg' in command(repo, CHECK, '--staged', error='contrast')


def test_round_rect_bounds():
    import check_icons
    import xml.etree.ElementTree as ET
    rect = ET.fromstring('<rect x="1" y="10" width="32" height="16" rx="8"/>')
    points = check_icons.shape_points(rect, check_icons.outline(rect))
    assert min(x for x, _ in points) == 1
    assert max(x for x, _ in points) == 33


@pytest.mark.parametrize('size,minimum', [(16, 26), (24, 58)])
@pytest.mark.parametrize('ground', [32, 243])
def test_coverage_boundary(size, minimum, ground):
    from validate import visibility
    def passes(n, delta):
        shade = ground + delta if ground == 32 else ground - delta
        data = bytes([shade]*3 + [255])*n + bytes(4*(size*size-n))
        rows = [data[i:i+4*size] for i in range(0, len(data), 4*size)]
        return not any('contrast' in error and f'#{ground:02X}' in error for error in visibility(rows, size))
    assert passes(minimum, 32)
    assert not passes(minimum-1, 32)
    assert not passes(minimum, 31)


@pytest.mark.parametrize('category', ['system', 'media', 'files', 'tools'])
def test_floor_glyph(category):
    from parts import Part, compose
    import check_icons
    import validate
    raw = compose('sample', Part('tile', category=category)).encode()
    record = dict(status='draft', parts=[dict(name='tile', params=dict(category=category))])
    assert not list(validate.draft('sample', raw, record, SPEC, LOOKUP))
    svg = palette.transform(raw, LOOKUP, token_theme='light').decode()
    for size in (16, 24):
        row = check_icons.render(svg, size)[size//2]
        def brightness(x):
            return sum(row[4*x:4*x+3]) / 3
        assert abs(brightness(size//2) - brightness(size//4)) >= 32


def test_snapshot(monkeypatch):
    import icon_engine
    seen = []
    read = icon_engine.reconcile.read

    def changing(root, name):
        data = read(root, name)
        if name.endswith('src/computer.svg'):
            seen.append(data)
            if len(seen) > 1:
                return square()
        return data

    monkeypatch.setattr(icon_engine.reconcile, 'read', changing)
    icon_engine.validate_one('computer')
    assert len(seen) == 1


def test_draft_timeout(monkeypatch):
    import subprocess
    import validate
    from parts import Part, compose
    render = validate.check_icons.render

    def timeout(svg, size):
        if size == 16:
            raise subprocess.TimeoutExpired('rsvg-convert', 60)
        return render(svg, size)

    monkeypatch.setattr(validate.check_icons, 'render', timeout)
    errors = list(validate.draft('sample', compose('sample', Part('tile')).encode(),
                                 dict(status='draft', parts=[dict(name='tile')]), SPEC, LOOKUP))
    assert any('sample' in e and '16' in e and 'timed out' in e for e in errors)


@pytest.mark.parametrize('name', ['user_folder', 'windows_tools', 'network_share', 'obbrowse', 'file_explorer'])
def test_special_folder(name):
    import validate
    files = {p.name: p.read_bytes() for p in (REPO / 'icons/src').glob(name + '*.svg')}
    assert not list(validate.family('src', name, files, SPEC, LOOKUP))
    plain = (REPO / 'icons/src/folder_closed.16.svg').read_bytes()
    files[name + '.16.svg'] = plain.replace(b'folder_closed', name.encode())
    assert 'glyph:' in str(list(validate.family('src', name, files, SPEC, LOOKUP)))


def test_draft_paper():
    import validate
    record = json.loads((REPO / 'icons/defs/recycle_bin_full.json').read_bytes())
    record['status'] = 'draft'
    raw = (REPO / 'icons/src/recycle_bin_full.svg').read_bytes()
    assert not list(validate.draft('recycle_bin_full', raw, record, SPEC, LOOKUP))


def test_staged_contract(repo):
    git(repo, 'init', '-q')
    git(repo, 'add', '.')
    git(repo, 'commit', '-qm', 'fixture')
    path = repo / 'tools/contract.py'
    original = path.read_text()
    path.write_text(original + '\ndef _load(root): raise ContractError("pin invalid")\n')
    git(repo, 'add', 'tools/contract.py')
    path.write_text(original)
    command(repo, CHECK, '--staged', error='pin invalid')


def test_outside_face():
    import validate
    name = 'folder_documents'
    files = {p.name: p.read_bytes() for p in (REPO / 'icons/src').glob(name + '*.svg')}
    source = files[name + '.16.svg']
    base = source[:source.index(b'\n<path', source.index(b'palette:accent.amber'))]
    files[name + '.16.svg'] = base + b'<rect x="18" y="42" width="12" height="6" fill="palette:blue.700"/></svg>'
    assert 'glyph:' in str(list(validate.family('src', name, files, SPEC, LOOKUP)))


def test_folder_draft():
    import validate
    from parts import Part, compose
    name = 'folder_documents'
    record = dict(status='draft', parts=[dict(name='folder')])
    raw = compose(name, Part('folder')).encode()
    assert 'glyph:' in str(list(validate.draft(name, raw, record, SPEC, LOOKUP)))
    record['overlays'] = [dict(name='glyph')]
    raw = compose(name, Part('folder'), Part('glyph')).encode()
    assert not list(validate.draft(name, raw, record, SPEC, LOOKUP))


def test_rotated_circle(repo):
    (repo / 'icons/src/sample.svg').write_bytes(svg(
        '<rect x="7" y="7" width="34" height="34" rx="17" transform="rotate(45 24 24)" fill="palette:blue.700"/>'))
    run(repo)


@pytest.mark.parametrize('alpha,passes', [(128, True), (125, False)])
def test_alpha_channel(alpha, passes):
    import validate
    rows = [bytes([179, 243, 243, alpha])*16]*16
    assert (not any('contrast' in e and '#F3F3F3' in e for e in validate.visibility(rows, 16))) == passes


def test_palette_snapshot(repo, monkeypatch):
    import icon_engine
    for path in (REPO / 'icons/src').glob('computer*.svg'):
        shutil.copy2(path, repo / 'icons/src')
    for path in ('icons/defs/computer.json', 'icons/status.json', 'icons/fingerprints.json'):
        shutil.copyfile(REPO / path, repo / path)
    monkeypatch.setattr(icon_engine, 'ROOT', repo)
    original = icon_engine.verify
    captured = []
    lookup = icon_engine.palette.theme_lookup

    def save(*args, **kwargs):
        result = original(*args, **kwargs)
        data = palette.read(repo / 'palette.json')
        data['roles']['logo.blue.mid']['light'] = '#FAFAFA'
        (repo / 'palette.json').write_text(json.dumps(data))
        return result

    def record(*args, **kwargs):
        table = lookup(*args, **kwargs)
        captured.append(table[BLUE])
        return table

    monkeypatch.setattr(icon_engine, 'verify', save)
    monkeypatch.setattr(icon_engine.palette, 'theme_lookup', record)
    icon_engine.validate_one('computer')
    assert captured == [LOOKUP[BLUE]]
    with pytest.raises(ValueError, match='stale generation'):
        icon_engine.validate_one('computer')


def test_draft_pillow(monkeypatch):
    from parts import Part, compose
    import validate
    raw = compose('sample', Part('tile')).encode()
    record = dict(status='draft', parts=[dict(name='tile')])
    monkeypatch.setitem(sys.modules, 'PIL', None)
    errors = list(validate.draft('sample', raw, record, SPEC, LOOKUP))
    assert any('sample' in e and 'Install Pillow' in e for e in errors)
    assert raw == compose('sample', Part('tile')).encode()
