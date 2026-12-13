"""Scores use current drawings and preserve the last report on operational errors."""
import json
import subprocess

import pytest

from test_validate import BLUE, ENGINE, command, repo, square


def score(root, key='sample', **options):
    return command(root, ENGINE, 'score', key, **options)


def output(root):
    return root / 'build/icons/sample.score.json'


def points(root):
    return json.loads(output(root).read_bytes())['points']


def peer(root, data=None):
    path = root / 'icons/status.json'
    status = json.loads(path.read_bytes())
    status['app_other'] = dict(status['sample'], category='app')
    path.write_text(json.dumps(status))
    for suffix in ('', '.24', '.16'):
        path = root / f'icons/apps/other{suffix}.svg'
        path.write_bytes(data or square('#FF0000'))
    return path


def test_off_palette(repo):
    peer(repo)
    (repo / 'icons/src/sample.16.svg').write_bytes(square('#112233'))
    score(repo, error='palette')
    p = points(repo)
    assert p['palette']['value'] == 1
    assert p['contrast']['measurements']['light/24']['value'] == 324
    for point in (p['contrast']['measurements']['dark/16'], p['distance']):
        assert point['status'] == 'not measured' and point['value'] is None
        assert 'palette' in point['reason']


def test_grid(repo):
    peer(repo)
    (repo / 'icons/src/sample.16.svg').write_bytes(square().replace(b'y="6"', b'y="7"'))
    score(repo, error='grid')
    p = points(repo)
    assert p['grid']['value'] > p['grid']['threshold'] == 0
    assert p['distance']['status'] == p['contrast']['status'] == 'pass'


def test_duplicate(repo):
    peer(repo, square())
    score(repo, error='distance')
    d = points(repo)['distance']
    assert d['value'] == 0 and d['threshold'] == 5
    assert d['measurements']['dark/app_other']['status'] == 'fail'


def test_sources(repo):
    peer(repo)
    palette = repo / 'palette.json'
    roles = json.loads(palette.read_bytes())
    roles['roles'][BLUE.split(':')[1]]['dark'] = '#202020'
    palette.write_text(json.dumps(roles))
    path = repo / 'icons/color/20/sample.png'
    path.parent.mkdir(parents=True)
    path.write_bytes(b'stale')
    for suffix, width in [('.16', 30), ('.24', 24)]:
        (repo / f'icons/src/sample{suffix}.svg').write_bytes(
            square().replace(b'36', str(width).encode()))
    for source in (repo / 'icons/src').glob('sample*.svg'):
        width = {'sample.16': 18, 'sample.24': 24, 'sample': 30}[source.stem]
        overlay = f'<rect x="6" y="6" width="{width}" height="18" fill="palette:logo.blue.dark"/></svg>'
        source.write_bytes(source.read_bytes().replace(b'</svg>', overlay.encode()))
    score(repo)
    c = points(repo)['contrast']['measurements']
    for size, count in zip((16, 20, 24, 32, 48), (100, 121, 144, 576, 1296)):
        assert c[f'light/{size}']['value'] == count
        # At 20 px the overlay covers x=2.5..12.5 and y=2.5..10. Even quarter coverage clears 32.
        assert c[f'dark/{size}']['value'] == {16: 36, 20: 11*8, 24: 108, 32: 240, 48: 540}[size]


def test_repeat_and_evidence(repo):
    peer(repo)
    score(repo)
    first = output(repo).stat()
    report = json.loads(output(repo).read_bytes())
    assert {'icons/status.json', 'icons/apps/other.16.svg', 'icons/src/sample.svg',
            'palette.json', 'contract/os.json'} <= report['inputs'].keys()
    p = points(repo)
    assert {k for k, v in p.items() if v['status'] == 'pending'} == {
        'optical_size', 'light', 'stroke', 'corners', 'legibility', 'recognition', 'cohesion'}
    assert len(p['distance']['measurements']) == 2
    score(repo)
    assert first.st_mtime_ns == output(repo).stat().st_mtime_ns
    assert first.st_ino == output(repo).stat().st_ino


def test_combined(repo):
    peer(repo, square())
    (repo / 'icons/src/sample.svg').write_bytes(square('#112233'))
    (repo / 'icons/src/sample.24.svg').write_bytes(square().replace(b'y="6"', b'y="7"'))
    result = score(repo, error='palette')
    assert all(name in result for name in ['distance', 'contrast', 'grid'])
    assert points(repo)['distance']['status'] == 'fail'


def test_unsafe(repo):
    path = peer(repo)
    score(repo, '../sample', error='invalid icon')
    score(repo)
    old = output(repo).read_bytes()
    path.unlink()
    score(repo, error='missing')
    path.symlink_to(repo / 'icons/src/sample.16.svg')
    score(repo, error='unsafe')
    path.unlink()
    path.write_bytes(b'<bad')
    score(repo, error='distance')
    assert old == output(repo).read_bytes()


@pytest.mark.parametrize('failure', ['timeout', 'exchange', 'peer', 'palette', 'membership'])
def test_recovery(repo, monkeypatch, failure):
    import score as scoring
    import render
    import icon_engine
    import reconcile
    path = peer(repo)
    score(repo)
    previous = output(repo).read_bytes()
    (repo / 'icons/src/sample.svg').write_bytes(square().replace(b'36', b'30'))
    monkeypatch.setattr(icon_engine, 'ROOT', repo)
    monkeypatch.setattr(render, 'ROOT', repo)

    def interrupt(*args):
        if failure == 'timeout':
            raise subprocess.TimeoutExpired('rsvg-convert', 60)
        raise OSError('exchange failed')

    measure = scoring.measure

    def edit(*args):
        result = measure(*args)
        source = {'peer': path, 'palette': repo / 'palette.json',
                  'membership': repo / 'icons/status.json'}[failure]
        source.write_bytes(source.read_bytes() + b'\n')
        return result

    with monkeypatch.context() as patch:
        if failure == 'timeout':
            patch.setattr(scoring.check_icons, 'render', interrupt)
        elif failure == 'exchange':
            patch.setattr(reconcile, 'rename_atomic', interrupt)
        else:
            patch.setattr(scoring, 'measure', edit)
        with pytest.raises((OSError, ValueError), match='timed out|exchange failed|inputs changed'):
            scoring.run('sample')
    assert output(repo).read_bytes() == previous
    score(repo)
    assert output(repo).read_bytes() != previous


def test_thresholds():
    from score import different, minimum
    from validate import composite
    background = [(0, 0, 0)] * 16
    image = [composite((255, 0, 0, a), 0) for a in [31]*11 + [32]*5]
    assert different(background, image) == 5
    assert minimum(5, 5)['status'] == 'pass'
    assert minimum(4, 5)['status'] == 'fail'


def test_same_drawing_errors(repo):
    peer(repo)
    (repo / 'icons/src/sample.16.svg').write_bytes(square('palette:absent').replace(b'y="6"', b'y="7"'))
    result = score(repo, error='palette')
    assert 'grid' in result and points(repo)['grid']['value'] > 0


def test_real_family(tmp_path):
    import shutil
    from gitfixtures import REPO
    for directory in ['contract', 'parts', 'tools', 'icons/src', 'icons/apps', 'icons/defs']:
        shutil.copytree(REPO / directory, tmp_path / directory)
    for name in ['palette.json', 'icons/fingerprints.json', 'icons/status.json']:
        shutil.copyfile(REPO / name, tmp_path / name)
    score(tmp_path, 'folder_documents')
    report = json.loads((tmp_path / 'build/icons/folder_documents.score.json').read_bytes())
    d = report['points']['distance']
    assert d['value'] == 5 and d['measurements']['light/folder_desktop']['value'] == 5
    assert len(d['measurements']) == 2 * (len(json.loads((tmp_path / 'icons/status.json').read_bytes())) - 1)
    path = tmp_path / 'icons/src/folder_documents.svg'
    path.write_bytes(path.read_bytes() + b'\n')
    score(tmp_path, 'folder_documents', error='definition')


@pytest.mark.parametrize('count, expected', [(4, 'fail'), (5, 'pass')])
def test_distance_boundary(repo, monkeypatch, count, expected):
    import icon_engine
    import render
    import score as scoring
    peer(repo)
    status = repo / 'icons/status.json'
    data = json.loads(status.read_bytes())
    data['sample']['status'] = 'draft'
    status.write_text(json.dumps(data))
    monkeypatch.setattr(icon_engine, 'ROOT', repo)
    monkeypatch.setattr(render, 'ROOT', repo)

    def raster(svg, size):
        delta = count if '#FF0000' in svg.upper() else 0
        first = bytes((32, 0, 0, 255)) * delta + bytes((0, 0, 0, 255)) * (size - delta)
        return [first] + [bytes((0, 0, 0, 255)) * size] * (size-1)

    monkeypatch.setattr(scoring.check_icons, 'render', raster)
    if expected == 'fail':
        with pytest.raises(ValueError, match='distance'):
            scoring.run('sample')
    else:
        scoring.run('sample')
    d = points(repo)['distance']
    assert (d['value'], d['status']) == (count, expected)


@pytest.mark.parametrize('broken', [b'<bad', b'<svg xmlns="http://www.w3.org/2000/svg">' +
                        b'<g>'*1100 + b'</g>'*1100 + b'</svg>'], ids=['xml', 'depth'])
def test_profile_blocks_checks(repo, broken):
    peer(repo)
    (repo / 'icons/src/sample.16.svg').write_bytes(broken)
    score(repo, error='profile')
    p = points(repo)
    assert p['profile']['status'] == 'fail'
    if broken == b'<bad':
        assert p['palette']['status'] == 'not measured' and p['palette']['reason']
    else:
        assert (p['palette']['status'], p['palette']['value']) == ('pass', 0)
        assert 'nesting deeper' in str(p['profile']['errors'])
    for name in ('native', 'grid', 'distance'):
        assert p[name]['status'] == 'not measured' and p[name]['reason']
    assert p['contrast']['measurements']['light/24']['value'] == 324


def test_id_and_paint(repo):
    peer(repo)
    (repo / 'icons/src/sample.16.svg').write_bytes(square('#112233').replace(b'<rect', b'<rect id="wrong"'))
    score(repo, error='palette')
    assert any('wrong' in error for error in points(repo)['profile']['errors'])


@pytest.mark.parametrize('suffix,size', [('.24', 20), ('', 32)])
def test_missing_subject(repo, suffix, size):
    peer(repo)
    (repo / f'icons/src/sample{suffix}.svg').unlink()
    score(repo, error='profile')
    p = points(repo)
    assert p['distance']['status'] == 'pass'
    assert p['contrast']['measurements'][f'dark/{size}']['status'] == 'not measured'
    assert p['contrast']['measurements']['light/16']['value'] == 144


def test_rerun_and_peer_count(repo, monkeypatch):
    import icon_engine
    import render
    import score as scoring
    peer(repo)
    score(repo)
    monkeypatch.setattr(icon_engine, 'ROOT', repo)
    monkeypatch.setattr(render, 'ROOT', repo)
    original = scoring.validate.drawing
    calls = []

    def observe(path, *args):
        if path.name == 'other.16.svg':
            calls.append(path)
            output(repo).unlink(missing_ok=True)
        yield from original(path, *args)

    monkeypatch.setattr(scoring.validate, 'drawing', observe)
    with pytest.raises(ValueError, match='changed'):
        scoring.run('sample')
    assert len(calls) == 1


def test_profile_attribute_preserves_palette(repo):
    peer(repo)
    (repo / 'icons/src/sample.16.svg').write_bytes(square().replace(b'<rect', b'<rect bogus="1"'))
    score(repo, error='profile')
    p = points(repo)
    assert p['profile']['status'] == 'fail'
    assert (p['palette']['status'], p['palette']['value']) == ('pass', 0)
