"""Approved drawings stay published while their evidence is checked."""
import json
import re
import shutil
from pathlib import Path

import gallery
import pytest
import render
import score
from gitfixtures import REPO, git
from test_validate import SPEC


def test_native_approval_and_bytes():
    import approved
    paths = ['icons/apps/notepad' + suffix + '.svg' for suffix in ('', '.16', '.24')]
    data = {p: (REPO / p).read_bytes() for p in paths}
    approved.sources('notepad', paths, data, data)
    for listed in (paths[:-1], [*paths, paths[-1]]):
        with pytest.raises(ValueError, match='notepad.24.svg'):
            approved.sources('notepad', listed, data, data)
    with pytest.raises(ValueError, match='notepad.16.svg'):
        approved.sources('notepad', paths, data, data | {paths[1]: b'changed'})


def test_misrendered_native():
    import approved
    _, families, _ = render.inventory('light')
    main = families['notepad'][0][1]
    wrong = render.convert(shutil.which('rsvg-convert'), main, 16)
    with pytest.raises(ValueError, match='16/notepad.png'):
        approved.export('notepad', 16, families['notepad'], wrong, render.digest(wrong))


def test_unavailable_measurement():
    import approved
    key = 'app_notepad'
    points = json.loads(next(score.batch(SPEC, [key]))[1])['points']
    peer = next(iter(points['distance']['measurements'].values()))
    points['distance']['status'] = 'fail'
    peer['status'] = 'not measured'
    with pytest.raises(ValueError, match='distance'):
        approved.measured(key, points)
    peer.update(status='fail', value=0)
    points['distance']['value'] = 0
    assert approved.measured(key, points) == ['distance']


def test_approved_review(monkeypatch):
    key = 'app_notepad'
    before = (REPO / 'icons/status.json').read_bytes()
    report = json.loads(next(score.batch(SPEC, [key]))[1])
    judged, note = gallery.judgement(key, report, SPEC)
    assert sorted(judged) == sorted(score.JUDGED)
    assert 'Approved' in note
    evidence = json.loads((REPO / 'icons/approved/app_notepad.json').read_bytes())
    evidence['judged']['light'] = {'status': 'fail', 'reason': 'Shadow falls to the left'}
    original = gallery.reconcile.read
    def read(root, path):
        if str(path) == 'icons/approved/app_notepad.json':
            return json.dumps(evidence).encode()
        return original(root, path)
    monkeypatch.setattr(gallery.reconcile, 'read', read)
    judged, note = gallery.judgement(key, report, SPEC)
    verdict, detail = gallery.rubric(report, judged, note, 'hand-authored')
    assert verdict == 'needs-review' and 'Shadow falls to the left' in detail
    evidence['sheet_pixels'] = '0' * 64
    assert not gallery.judgement(key, report, SPEC)[0]
    assert (REPO / 'icons/status.json').read_bytes() == before


def test_missing_approval_in_working_copy(monkeypatch):
    import approved
    original = gallery.read
    missing = 'icons/apps/notepad.24.svg'
    def read(path):
        raw = original(path)
        if path != 'design/apps.json':
            return raw
        data = json.loads(raw)
        data['files'].remove(missing)
        return json.dumps(data).encode()
    monkeypatch.setattr(gallery, 'read', read)
    monkeypatch.setattr(approved, 'committed', lambda ref, path: original(path))
    with pytest.raises(ValueError, match=missing):
        approved.verify('0' * 40, ['notepad'], SPEC)


@pytest.mark.parametrize('change', ['missing', 'set', 'board', 'approved'])
def test_revoked_design(monkeypatch, change):
    key = 'app_notepad'
    original = gallery.reconcile.read
    doc = json.loads(original(REPO, 'design/apps.json'))
    if change == 'missing':
        doc['files'].remove('icons/apps/notepad.24.svg')
    else:
        doc[change] = ''
    def read(root, path):
        if str(path) == 'design/apps.json':
            return json.dumps(doc).encode()
        return original(root, path)
    report = json.loads(next(score.batch(SPEC, [key]))[1])
    before = gallery.inputs()
    monkeypatch.setattr(gallery.reconcile, 'read', read)
    assert not gallery.judgement(key, report, SPEC)[0]
    assert gallery.inputs() != before


def test_prior_history(monkeypatch):
    key = 'app_notepad'
    report = json.loads(next(score.batch(SPEC, [key]))[1])
    old = {'sheet_sha256': '0' * 64, 'revision': 'Old draft', 'judged': {}, 'round': 1}
    monkeypatch.setattr(gallery.polish, 'history', lambda *_: [old])
    judged, label = gallery.judgement(key, report, SPEC)
    assert len(judged) == 7 and 'Approved' in label


def test_failure_marker():
    import approved
    row = '| Hex Editor | Nibble | app_nibble | icons/apps/nibble.svg | Byte grid with highlighted cells |'
    for wrong in (row, row[:-1] + '[failed: highlight,grid] |', row[:-1] + '[failed: grid] |'):
        with pytest.raises(ValueError, match='light'):
            approved.check_notes(wrong, ['grid', 'light'])
    approved.check_notes(row[:-1] + '[failed: grid,light] |', ['light', 'grid'])


def test_immutable_read(tmp_path, monkeypatch):
    import approved
    from gitfixtures import git
    git(tmp_path, 'init', '-q')
    for data in ('accepted', 'other'):
        (tmp_path / 'file').write_text(data)
        git(tmp_path, 'add', 'file')
        git(tmp_path, '-c', 'user.name=Test', '-c', 'user.email=test@example.org', 'commit', '-qm', data)
    git(tmp_path, 'replace', 'HEAD~1', 'HEAD')
    monkeypatch.setattr(approved, 'ROOT', tmp_path)
    assert approved.committed('HEAD~1', 'file') == b'accepted'


def test_stable_check(capsys):
    import approved
    approved.verify("2eba27688dd70797e40090dc714d06ff02b5bff0", ["notepad"], SPEC)
    assert "app_notepad: hand-authored" in capsys.readouterr().out


def test_unstable_check(monkeypatch, capsys):
    import approved
    before = gallery.inputs
    calls = []
    def inputs():
        calls.append(1)
        return before() | {'icons/apps/notepad.16.svg': len(calls)}
    monkeypatch.setattr(gallery, 'inputs', inputs)
    base = '2eba27688dd70797e40090dc714d06ff02b5bff0'
    with pytest.raises(ValueError, match='changed'):
        approved.verify(base, ['notepad'], SPEC)
    assert 'hand-authored' not in capsys.readouterr().out


def test_shared_drawing_validation(monkeypatch):
    calls = []
    original = gallery.sheet.validate.drawing
    def counted(path, data, *args, **kwargs):
        calls.append((path, data))
        return original(path, data, *args, **kwargs)
    monkeypatch.setattr(gallery.sheet.validate, 'drawing', counted)
    cache = {}
    for key in ('app_notepad', 'app_wordpad'):
        gallery.sheet.sources(REPO, key, SPEC, validated=cache)
    assert len(calls) == len(set(calls)) > 0


@pytest.mark.parametrize('section', ['contrast', 'distance'])
@pytest.mark.parametrize('empty', [False, True])
def test_missing_measurement(section, empty):
    import approved
    key = 'app_notepad'
    points = json.loads(next(score.batch(SPEC, [key]))[1])['points']
    assert approved.measured(key, points) == []
    values = points[section]['measurements']
    if empty:
        values.clear()
    else:
        values.pop(next(iter(values)))
    with pytest.raises(ValueError, match=section):
        approved.measured(key, points)


def test_read_back_card():
    import approved
    key = 'app_notepad'
    page = (REPO / 'site/icons.html').read_text()
    judged = json.loads((REPO / 'icons/approved/app_notepad.json').read_bytes())['judged']
    approved.check_card(approved.cards(page), key, judged, [])
    from html import escape
    for point in judged.values():
        reason = escape(point['reason'])
        damaged = page.replace(reason, '', 1)
        with pytest.raises(ValueError, match=key):
            approved.check_card(approved.cards(damaged), key, judged, [])
    with pytest.raises(ValueError, match=key):
        approved.check_card(approved.cards(page.replace('data-verdict="finished"', 'data-verdict="pending"')), key, judged, [])


def test_long_note():
    import approved
    with pytest.raises(ValueError, match='120'):
        approved.check_notes('| ' + 'x' * 116 + ' [failed: grid] |', ['grid'])


def test_recorded_peers(monkeypatch):
    key = 'app_notepad'
    report = json.loads(next(score.batch(SPEC, [key]))[1])
    raw = json.loads((REPO / 'icons/approved/app_notepad.json').read_bytes())
    original = gallery.reconcile.read
    def read(root, path):
        if str(path) == 'icons/approved/app_notepad.json':
            return json.dumps(raw).encode()
        return original(root, path)
    monkeypatch.setattr(gallery.reconcile, 'read', read)
    assert gallery.judgement(key, report, SPEC)[0]
    raw['closest']['dark'] = key
    assert not gallery.judgement(key, report, SPEC)[0]


def test_long_failure_list():
    import approved
    row = '| Sound Recorder | SoundRecorder | app_soundrecorder | icons/apps/soundrecorder.svg | Microphone with red light |'
    extra = '| + | app_soundrecorder | | | [failed: optical_size,recognition] |'
    failed = ['optical_size', 'recognition']
    approved.check_notes(row, failed, [extra])
    with pytest.raises(ValueError, match='recognition'):
        approved.check_notes(row, failed, [extra.replace('app_soundrecorder', 'app_music')])


def test_invisible_score():
    import approved
    key = 'app_photos'
    article = '<article data-key="app_photos"' + (REPO / 'site/icons.html').read_text().split(
        '<article data-key="app_photos"')[1].split('</article>')[0] + '</article>'
    judged = json.loads((REPO / 'icons/approved/app_photos.json').read_bytes())['judged']
    approved.check_card(approved.cards(article), key, judged, [])
    for start, end in [('<!--', '-->'), ('<template>', '</template>'), ('<div hidden>', '</div>')]:
        hidden = article.replace('<details><summary>Score', start + '<details><summary>Score').replace(
            '</article>', end + '</article>')
        with pytest.raises(ValueError, match=key):
            approved.check_card(approved.cards(hidden), key, judged, [])


@pytest.mark.parametrize('continuation', [True, False])
def test_superseded_catalogue(continuation):
    import promote
    import reject
    key = 'app_soundrecorder'
    source = REPO / 'icons/apps/soundrecorder.svg'
    doc = (REPO / 'docs/icons.md').read_text()
    row, = [line for line in doc.splitlines() if f'| {key} | icons/apps/' in line]
    marker = '[failed: optical_size,recognition]'
    addition = f'| + | {key} | | | {marker} |'
    revised = row + '\n' + addition if continuation else row[:-1] + '[failed: grid] |'
    guide = doc.replace(row, revised).encode()
    rejected = reject.guide_row(guide, key, source, ['Review the grille'])
    assert rejected.count(b'[failed:') == doc.count('[failed:')
    result = {'score': {'points': dict.fromkeys(gallery.polish.POINTS)}, 'round': 1, 'attempt': 2}
    # Also exercise an existing draft with a historical failure marker.
    for draft in (rejected, rejected.replace(row.encode(), revised.encode())):
        promoted = promote.catalogue(draft, key, source, result)
        assert promoted.count(b'[failed:') == doc.count('[failed:')
        assert b'| + | app_soundrecorder | Score 13/13' in promoted


def test_pixel_readings():
    import copy

    import approved
    key = 'app_chess'
    original = json.loads(next(score.batch(SPEC, [key]))[1])['points']
    for name in ('contrast', 'distance'):
        for change in ({'value': True}, {'value': -1}, {'threshold': False}, {'operator': '>'},
                       {'status': 'fail'}, {'value': 0}, {}, {'threshold': 0}):
            points = copy.deepcopy(original)
            reading = next(iter(points[name]['measurements'].values()))
            if change:
                reading.update(change)
            else:
                del reading['value']
            with pytest.raises(ValueError, match=name):
                approved.measured(key, points)
        for field in ('status', 'value', 'threshold'):
            points = copy.deepcopy(original)
            points[name][field] = 'fail' if field == 'status' else 9999
            with pytest.raises(ValueError, match=name):
                approved.measured(key, points)


def test_batch_coverage(monkeypatch):
    import approved
    keys = ['app_chess', 'app_perihelion']
    for returned, problem in [(keys[:1], keys[1]), (keys + keys[:1], keys[0]), (keys + ['app_paint'], 'app_paint')]:
        monkeypatch.setattr(score, 'batch', lambda spec, requested, returned=returned: [(k, json.dumps({'name': k}).encode()) for k in returned])
        with pytest.raises(ValueError, match=problem):
            list(approved.reports(SPEC, keys))


def test_omitted_game(monkeypatch, capsys):
    import approved
    monkeypatch.setattr(score, 'batch', lambda spec, keys: [])
    with pytest.raises(ValueError, match='app_perihelion'):
        approved.verify('ae9b5ad23a6f4cfe22425e097d655f0849102909', ['perihelion'], SPEC)
    assert 'hand-authored' not in capsys.readouterr().out


def test_wrong_score_identity(monkeypatch):
    import approved
    monkeypatch.setattr(score, 'batch', lambda spec, keys: [('app_chess', b'{"name":"app_sudoku"}')])
    with pytest.raises(ValueError, match='app_chess'):
        list(approved.reports(SPEC, ['app_chess']))


def test_continuation_shape():
    import approved
    row = '| Perihelion | Perihelion | app_perihelion | icons/apps/perihelion.svg | Golden planet, orbit and probe |'
    for cells in ('', ' |', ' score | |', ' | | |'):
        with pytest.raises(ValueError, match='app_perihelion'):
            approved.check_notes(row, ['legibility'], [f'| + | app_perihelion |{cells} [failed: legibility] |'])


def test_duplicate_request():
    import approved
    with pytest.raises(ValueError, match='chess'):
        approved.verify('a' * 40, ['chess', 'sudoku', 'chess'], SPEC)


def test_app_table_boundary(monkeypatch):
    import approved
    key = 'app_perihelion'
    lines = (REPO / 'docs/icons.md').read_text().splitlines()
    i = next(i for i, line in enumerate(lines) if '| app_perihelion | icons/apps/' in line)
    moved = lines[i:i+2]
    damaged = '\n'.join(lines[:i] + lines[i+2:] + ['## Other', *moved]).encode()
    read = gallery.read
    monkeypatch.setattr(gallery, 'read', lambda path: damaged if str(path) == 'docs/icons.md' else read(path))
    with pytest.raises(ValueError, match=key):
        approved.verify('ae9b5ad23a6f4cfe22425e097d655f0849102909', ['perihelion'], SPEC)


def test_consistent_score_notes():
    import approved
    row = '| Perihelion | Perihelion | app_perihelion | icons/apps/perihelion.svg | Golden planet, orbit and probe |'
    note = '| + | app_perihelion | | | [failed: legibility] |'
    score_line = '| + | app_perihelion | Score 13/13 in 1 round, attempt 1 | | |'
    approved.check_notes(row, [], [score_line])
    for extra in ([note, score_line], [score_line, note]):
        with pytest.raises(ValueError, match='app_perihelion'):
            approved.check_notes(row, ['legibility'], extra)
    for extra in ([score_line, score_line], [score_line.replace('13/13', 'nonsense')],
                  [score_line.replace('1 round', '6 rounds')]):
        with pytest.raises(ValueError, match='app_perihelion'):
            approved.check_notes(row, [], extra)


def test_error_counts():
    import approved
    key = 'app_chess'
    points = json.loads(next(score.batch(SPEC, [key]))[1])['points']
    for name in ('grid', 'palette', 'profile', 'native'):
        original = points[name]
        for changes in ({'value': 1, 'errors': ['problem']}, {'value': False}, {'status': 'fail'},
                        {'threshold': False}, {'errors': ['problem']}, {'operator': '>='}):
            points[name] = original | changes
            with pytest.raises(ValueError, match=name):
                approved.measured(key, points)
        points[name] = original | {'value': 1, 'errors': ['problem'], 'status': 'fail'}
        assert approved.measured(key, points) == [name]
        points[name] = original


def test_streaming_reports(monkeypatch):
    import approved
    def batch(spec, keys):
        yield keys[0], json.dumps({'name': keys[0]}).encode()
        pytest.fail('second report read before first was consumed')
    monkeypatch.setattr(score, 'batch', batch)
    assert next(iter(approved.reports(SPEC, ['app_chess', 'app_sudoku'])))[0] == 'app_chess'


def test_changed_closest_native(monkeypatch):
    key = 'app_browser'
    report = json.loads(next(score.batch(SPEC, [key]))[1])
    assert gallery.judgement(key, report, SPEC)[0]
    read = gallery.reconcile.read
    peer = json.loads(read(REPO, 'icons/approved/app_browser.json'))['closest']['light']
    _, paths = gallery.inventory()
    target = paths[peer].with_suffix('.24.svg')
    def changed(root, path):
        if str(path) == str(target):
            return read(root, path).replace(b'<path ', b'<path opacity=".5" ', 1)
        return read(root, path)
    monkeypatch.setattr(gallery.reconcile, 'read', changed)
    judged, note = gallery.judgement(key, report, SPEC)
    assert not judged and 'changed' in note
    assert gallery.rubric(report, judged, note, 'hand-authored')[0] == 'pending'


def test_only_local_export(monkeypatch):
    import approved
    bad = 'icons/color/24/notepad.png'
    original = approved.committed
    def committed(ref, path):
        if path == bad:
            return gallery.read('icons/color/24/photos.png')
        return original(ref, path)
    monkeypatch.setattr(approved, 'committed', committed)
    with pytest.raises(ValueError, match=bad):
        approved.verify('2eba27688dd70797e40090dc714d06ff02b5bff0', ['notepad'], SPEC)


def test_continuation_placement():
    import approved
    row = '| Chat | Chat | app_chat | icons/apps/chat.svg | Blue and white speech bubbles |'
    note = '| + | app_chat | | | [failed: stroke,legibility] |'
    with pytest.raises(ValueError, match='inline'):
        approved.check_notes(row, ['stroke', 'legibility'], [note])
    with pytest.raises(ValueError, match='app_chat'):
        approved.check_notes(row, [], [note.replace('app_chat', 'app_calendar')])


def test_only_compared_peers_at_24(monkeypatch):
    key = 'app_imprint'
    report = json.loads(next(score.batch(SPEC, [key]))[1])
    _, paths = gallery.inventory()
    _, _, _, _, neighbours = gallery.sheet.sources(REPO, key, SPEC)
    peers = json.loads(gallery.read('icons/approved/app_imprint.json'))['closest']
    expected = {str(paths[name].with_suffix('.24.svg')) for name in [key, *neighbours, *peers.values()]}
    read = gallery.reconcile.read
    seen = []
    def track(root, path):
        if str(path).endswith('.24.svg'):
            seen.append(str(path))
        return read(root, path)
    monkeypatch.setattr(gallery.reconcile, 'read', track)
    assert gallery.judgement(key, report, SPEC)[0]
    assert sorted(seen) == sorted(expected)


def test_system_reviews():
    import approved
    import promote

    guide = (REPO / 'docs/icons.md').read_text().splitlines()
    baseline = 'a3d4b88832128ceeed49244a602f9a8b6a078079'
    paths = json.loads(approved.committed(baseline, 'design/system-icons.json'))['files']
    live = json.loads((REPO / 'design/system-icons.json').read_bytes())['files']
    assert all(live.count(path) == 1 for path in paths)
    assert not git(REPO, 'diff', '--name-only', baseline, '--', *paths)
    assert all((REPO / path).is_file() for path in paths)
    keys = sorted(Path(path).stem for path in paths if path.count('.') == 1)
    assert len(keys) == 88
    cards = approved.cards((REPO / 'site/icons.html').read_text())
    cache = {}
    for key, report in approved.reports(SPEC, keys):
        failed = approved.measured(key, report['points'])
        judged, _ = gallery.approved_review(key, report, SPEC, cache)
        assert set(judged) == set(score.JUDGED), key
        failed.extend(k for k, v in judged.items() if v['status'] == 'fail')
        index = promote.catalogue_position(guide, key, Path(f'icons/src/{key}.svg'))
        row = guide[index - 1]
        measurements = report['points']['contrast']['measurements']
        sizes = [str(n) for n in (16, 20, 24, 32, 48) if measurements[f'light/{n}']['status'] == 'fail']
        assert all(v['status'] == 'pass' for k, v in measurements.items() if k.startswith('dark/'))
        marker = re.search(r'\[failed: ([a-z_,]+)\]', row)
        recorded = marker[1].split(',') if marker else []
        assert sorted(failed) == sorted(recorded + (['contrast'] if sizes else [])), key
        note = 'Light contrast fails at ' + ' and '.join(sizes) + ' px'
        assert ('contrast fails' in row) == bool(sizes) and (not sizes or note in row), key
        approved.check_card(cards, key, judged, failed)


def test_system_rerun(tmp_path, monkeypatch):
    from test_brand_hooks import make_repo

    root = make_repo(tmp_path, REPO)
    for module in (gallery, gallery.engine, render):
        monkeypatch.setattr(module, 'ROOT', root)
    key = 'camera'
    score.run(key)
    gallery.sheet.run(key)
    evidence = [root / 'build/icons' / f'{key}.{suffix}' for suffix in ('score.json', 'sheet.png')]
    evidence.extend([root / 'site/icons.html', root / f'icons/approved/{key}.json'])
    before = {path: path.read_bytes() for path in evidence}
    assert all(before.values())

    def fail_first_system(operation):
        def rerun(subject, *args, **kwargs):
            if subject == key:
                raise ValueError('converter timed out')
            return operation(subject, *args, **kwargs)
        return rerun

    for module, name in ((gallery.sheet, 'layout'), (score, 'compute')):
        with monkeypatch.context() as patch:
            patch.setattr(module, name, fail_first_system(getattr(module, name)))
            with pytest.raises(ValueError, match='converter timed out'):
                gallery.verify(SPEC, {})
        assert all(path.read_bytes() == data for path, data in before.items())


@pytest.mark.parametrize('key', ['registry_editor', 'file_font'])
def test_clear_system_failures(key):
    import promote
    import reject

    guide = (REPO / 'docs/icons.md').read_bytes()
    source = Path('icons/src') / (key + '.svg')
    rejected = reject.guide_row(guide, key, source, ['Revise the drawing'])
    result = {'score': {'points': dict.fromkeys(gallery.polish.POINTS)}, 'round': 1, 'attempt': 2}
    promoted = promote.catalogue(rejected, key, source, result)
    for data in (rejected, promoted):
        row = next(line for line in data.decode().splitlines() if f'| `{source.name}` |' in line)
        assert 'failed:' not in row and 'contrast fails' not in row


def test_first_system_sheet(monkeypatch):
    import icon_engine
    from PIL import Image

    key = 'computer'
    read = gallery.reconcile.read
    expected = json.loads(read(REPO, 'icons/approved/computer.json'))
    def first(root, path):
        return None if str(path) == 'icons/approved/computer.json' else read(root, path)
    monkeypatch.setattr(gallery.reconcile, 'read', first)
    def verify(path, previous, data):
        import io
        with Image.open(io.BytesIO(data)) as image:
            assert render.digest(image.convert('RGB').tobytes()) == expected['sheet_pixels']
    monkeypatch.setattr(icon_engine, 'publish', verify)
    gallery.sheet.run(key)
