"""The CLI records judgement only for the current draft, at most five times."""

import json
import shutil
from hashlib import sha256

import part_new
import pytest
import score
from test_sheet import floor, write_family
from test_validate import ENGINE, command, square
from test_validate import repo as source_tree

repo = source_tree


GUIDE = 'docs/icons.md'
HISTORY = 'icons/polish/sample.json'
BUILD = 'build/icons/sample.'
ROW = '| sample | sample.svg | T1 | 2026-12-14 |'
PART = '| sample | part | T1 | 2026-12-14 |'


@pytest.fixture
def draft(repo):
    write_family(repo, 'sample', 'palette:logo.blue.mid', status='draft')
    write_family(repo, 'other', 'palette:logo.blue.dark')
    (repo / 'docs').mkdir()
    (repo / GUIDE).write_text(part_new.HEADER + ROW + '\n' + PART + '\n\n## End\n')
    return repo


def prepare(root, n=1, fail='light', *, key='sample', mechanical=None):
    command(root, ENGINE, 'score', key, error=mechanical)
    command(root, ENGINE, 'sheet', key)
    prefix = f'build/icons/{key}.'

    def digest(name):
        return sha256((root / (prefix + name)).read_bytes()).hexdigest()

    judged = {
        k: {'status': 'fail' if k == fail else 'pass', 'reason': f'Inspected {k} at native size'}
        for k in score.JUDGED
    }
    doc = {
        'round': n,
        'revision': f'Updated the face at step {n}',
        'judged': judged,
        'score_sha256': digest('score.json'),
        'sheet_sha256': digest('sheet.png'),
    }
    (root / (prefix + 'judgement.json')).write_text(json.dumps(doc))
    return doc


def polish(root, error=None, key='sample', **options):
    return command(root, ENGINE, 'polish', key, error=error, **options)


def test_round(draft):
    doc = prepare(draft)
    assert 'revise' in polish(draft)
    data = (draft / HISTORY).read_bytes()
    assert data == (draft / (BUILD + 'polish.json')).read_bytes()
    (item,) = json.loads(data)['rounds']
    assert item['judged'] == doc['judged'] and item['revision'] == doc['revision']
    assert item['score'] == json.loads((draft / (BUILD + 'score.json')).read_bytes())
    assert item['failed'] == ['light']
    polish(draft, 'round')
    prepare(draft, 2)
    polish(draft, 'unchanged')
    assert data == (draft / HISTORY).read_bytes()


def revise(root, n):
    (root / 'icons/src/sample.svg').write_bytes(square().replace(b'36', str(36 - n).encode()))


def test_cap(draft):
    for n in range(1, 6):
        revise(draft, n)
        prepare(draft, n)
        result = polish(draft)
        assert ('capped' if n == 5 else 'revise') in result
    history = (draft / HISTORY).read_bytes()
    assert len(json.loads(history)['rounds']) == 5
    guide = (draft / GUIDE).read_text()
    assert PART in guide and 'light' in guide
    assert json.loads((draft / 'icons/status.json').read_bytes())['sample']['status'] == 'draft'
    revise(draft, 6)
    prepare(draft, 6)
    polish(draft, 'cap reached')
    shutil.rmtree(draft / 'build')
    polish(draft, 'cap reached')
    assert (draft / HISTORY).read_bytes() == history
    assert (draft / GUIDE).read_text() == guide


def test_pass_and_rejection_attempt(draft):
    prepare(draft, fail=None)
    assert 'pass' in polish(draft)
    polish(draft, 'already passed')
    prior = json.loads((draft / HISTORY).read_bytes())['rounds'][0]
    (draft / 'icons/rejections.json').write_text(json.dumps({'sample': ['Too pale']}))
    revise(draft, 3)
    prepare(draft)
    assert 'round 1' in polish(draft)
    a, b = json.loads((draft / HISTORY).read_bytes())['rounds']
    assert a == prior and b['attempt'] == 2


def test_single_source(draft):
    floor(draft, 'first_tile')
    (draft / GUIDE).write_text(part_new.HEADER + '| first_tile | first_tile.svg | T2 | 2026-12-14 |\n')
    prepare(draft, key='first_tile')
    assert 'revise' in polish(draft, key='first_tile')
    report = json.loads((draft / 'build/icons/first_tile.score.json').read_bytes())
    assert len(report['points']['contrast']['measurements']) == 10
    assert 'light/sample' in report['points']['distance']['measurements']


def test_mechanical_failure_counts(draft):
    (draft / 'icons/src/sample.16.svg').write_bytes(square('palette:logo.blue.dark'))
    prepare(draft, fail=None, mechanical='distance')
    assert 'revise distance' in polish(draft)
    write_family(draft, 'other', 'palette:accent.amber')
    prepare(draft, 2)
    polish(draft, 'unchanged subject')


def test_finished(draft):
    polish(draft, 'requires a draft', key='other')
    polish(draft, 'invalid icon', key='../sample')


def test_stale_and_bad_inputs(draft):
    doc = prepare(draft)
    prefix = draft / 'build/icons'
    path = prefix / 'sample.judgement.json'
    raw = path.read_bytes()
    path.write_bytes(b'{"round":2,' + raw[1:])
    polish(draft, 'duplicate')
    for name, value in [('round', True), ('revision', ' '), ('sheet_sha256', '0' * 64)]:
        path.write_text(json.dumps(dict(doc, **{name: value})))
        polish(draft, 'sheet' if name == 'sheet_sha256' else name)
    path.write_bytes(raw)
    for name in ('score.json', 'sheet.png'):
        evidence = draft / (BUILD + name)
        contents = evidence.read_bytes()
        evidence.write_bytes(contents + b'x')
        polish(draft, 'stale')
        assert evidence.read_bytes() == contents + b'x'
        evidence.write_bytes(contents)
    for change in [{'status': 'pending'}, {'reason': ''}, {'extra': True}]:
        judged = dict(doc['judged'], light=dict(doc['judged']['light'], **change))
        path.write_text(json.dumps(dict(doc, judged=judged)))
        polish(draft, 'unknown' if 'extra' in change else 'light')
    path.write_bytes(raw)
    revise(draft, 2)
    before = {p: p.read_bytes() for p in prefix.iterdir()}
    polish(draft, 'stale')
    assert before == {p: p.read_bytes() for p in prefix.iterdir()}
    assert not (draft / HISTORY).exists()


def test_table_and_history(draft):
    prepare(draft)
    file = draft / GUIDE
    original = file.read_text()
    file.write_text(original.replace(ROW, ROW + '\n' + ROW))
    polish(draft, 'duplicate draft')
    file.write_text(original.replace(ROW + '\n', ''))
    polish(draft, 'missing draft')
    file.write_text(original)
    polish(draft)
    target = draft / HISTORY
    target.write_bytes(target.read_bytes().replace(b'"round": 1', b'"round": 2'))
    polish(draft, 'invalid polish history')


def test_failed_replace_and_annotation(draft, monkeypatch):
    import icon_engine
    import polish as recorder
    import render

    monkeypatch.setattr(icon_engine, 'ROOT', draft)
    monkeypatch.setattr(render, 'ROOT', draft)
    import reconcile

    exchange = reconcile.rename_atomic

    def interrupted(first, target, flags):
        if target.samefile(draft / stop):
            assert first.read_bytes() and first.read_bytes() != old
            raise OSError('write failed')
        return exchange(first, target, flags)

    monkeypatch.setattr(reconcile, 'rename_atomic', interrupted)
    for n in range(1, 6):
        revise(draft, n)
        prepare(draft, n)
        if n in (2, 5):
            stop = HISTORY if n == 2 else GUIDE
            old = (draft / stop).read_bytes()
            with pytest.raises(OSError, match='write failed'):
                recorder.run('sample')
            assert (draft / stop).read_bytes() == old
        polish(draft, 'cap reached' if n == 5 else None)
        assert len(json.loads((draft / HISTORY).read_bytes())['rounds']) == n
    assert 'light' in (draft / GUIDE).read_text()


def test_full_width():
    import polish as recorder

    row = ROW.replace('T1', 'a' * (122 - len(ROW)))
    assert len(row) == 120
    guide = (part_new.HEADER + row + '\n' + PART + '\n').encode()
    result = recorder.annotated(guide, 'sample', ['contrast', 'light', 'stroke'])
    _, rows, idx, _ = part_new.draft_rows(result)
    assert rows[idx['sample', False]].rstrip() == row
    assert rows[idx['sample', True]].rstrip() == PART
    assert 'contrast,light,stroke' in rows[idx['+sample', False]]
    assert recorder.annotated(result, 'sample', ['contrast', 'light', 'stroke']) == result


def test_shared_part(draft):
    from parts import Part, compose

    status = draft / 'icons/status.json'
    records = json.loads(status.read_bytes())
    records['other']['status'] = 'generated'
    status.write_text(json.dumps(records))
    (draft / 'icons/src/other.svg').unlink()
    (draft / 'icons/defs/other.json').write_text(
        json.dumps({'status': 'generated', 'parts': [{'name': 'tile'}]})
    )
    command(draft, ENGINE, 'build')

    def finished():
        return {p: p.read_bytes() for p in (draft / 'icons').rglob('other*') if p.suffix in ('.png', '.svg')}

    approved = finished()
    assert len(approved) == 12
    (draft / GUIDE).write_text(part_new.HEADER + '| first_tile | first_tile.svg | T2 | 2026-12-14 |\n')
    floor(draft, 'first_tile')
    prepare(draft, key='first_tile')
    polish(draft, key='first_tile')
    definition = draft / 'icons/drafts/first_tile.json'
    data = json.loads(definition.read_bytes())
    data['definition']['parts'][0]['params'] = {'category': 'files'}
    definition.write_text(json.dumps(data))
    definition.with_suffix('.svg').write_text(compose('first_tile', Part('tile', category='files')))
    command(draft, ENGINE, 'build')
    assert finished() == approved
    prepare(draft, 2, key='first_tile')
    assert 'round 2' in polish(draft, key='first_tile')


def test_operational_refusal(draft, monkeypatch):
    import subprocess

    import icon_engine
    import polish as recorder
    import render

    prepare(draft)
    monkeypatch.setattr(icon_engine, 'ROOT', draft)
    monkeypatch.setattr(render, 'ROOT', draft)

    def timeout(*args):
        raise subprocess.TimeoutExpired('magick', 15)

    before = {p: p.read_bytes() for p in (draft / 'build/icons').iterdir()}
    monkeypatch.setattr(recorder.sheet, 'encode', timeout)
    with pytest.raises(ValueError, match='timed out'):
        recorder.run('sample')
    assert before == {p: p.read_bytes() for p in (draft / 'build/icons').iterdir()}
    assert not (draft / HISTORY).exists()


def test_full_width_all_points():
    import polish as recorder

    row = ROW.replace('T1', 'a' * (122 - len(ROW)))
    guide = (part_new.HEADER + row + '\n' + PART + '\n').encode()
    points = sorted(recorder.POINTS)
    result = recorder.annotated(guide, 'sample', points)
    assert recorder.annotated(result, 'sample', points) == result
    assert max(map(len, result.splitlines())) <= 120
    _, rows, idx, _ = part_new.draft_rows(result)
    codes = rows[idx['+sample', False]].split('[5: ')[1].split(']')[0]
    assert sorted(recorder.POINTS[ord(c) - 65] for c in codes) == points
    assert part_new.table(result, 'new', 'T2', '2026-12-14').startswith(result)


def test_fifth_pass_is_terminal(draft):
    for n in range(1, 6):
        revise(draft, n)
        prepare(draft, n, fail='light' if n < 5 else None)
        result = polish(draft)
    assert 'pass' in result
    polish(draft, 'cap reached')
    assert ROW in (draft / GUIDE).read_text()
    (draft / 'icons/src/sample.svg').unlink()
    polish(draft, 'cap reached')


def test_replay_after_rejection(draft):
    prepare(draft, fail=None)
    polish(draft)
    prior = (draft / HISTORY).read_bytes()
    (draft / 'icons/rejections.json').write_text(json.dumps({'sample': ['Too pale']}))
    polish(draft, 'stale')
    assert (draft / HISTORY).read_bytes() == prior


def test_preexisting_rejection(draft):
    (draft / 'icons/rejections.json').write_text(json.dumps({'sample': ['Too pale']}))
    prepare(draft)
    assert 'round 1' in polish(draft)
    revise(draft, 2)
    prepare(draft, 2)
    assert 'round 2' in polish(draft)


def test_measurable_document(draft):
    from parts import Part, compose

    key = 'plain_page'
    (draft / GUIDE).write_text(part_new.HEADER + '| plain_page | plain_page.svg | T1 | 2026-12-14 |\n')
    source = draft / 'icons/drafts/plain_page.svg'
    source.parent.mkdir()
    source.write_text(compose(key, Part('document')))
    source.with_suffix('.json').write_text(
        json.dumps({'category': 'file', 'definition': {'status': 'draft', 'parts': [{'name': 'document'}]}})
    )
    prepare(draft, key=key, mechanical='contrast', fail=None)
    assert 'contrast' in polish(draft, key=key)
    (entry,) = json.loads((draft / 'icons/polish/plain_page.json').read_bytes())['rounds']
    assert entry['score']['points']['contrast']['measurements']['light/16']['value'] == 0
    assert 'contrast' in entry['failed']


def test_wrong_digest_never_renders(draft, monkeypatch):
    import icon_engine
    import polish as recorder
    import render

    doc = prepare(draft)
    doc['sheet_sha256'] = '0' * 64
    (draft / (BUILD + 'judgement.json')).write_text(json.dumps(doc))
    monkeypatch.setattr(icon_engine, 'ROOT', draft)
    monkeypatch.setattr(render, 'ROOT', draft)
    monkeypatch.setattr(render, 'supervised', lambda *a: pytest.fail('unnecessary converter launch'))
    with pytest.raises(ValueError, match='stale sheet'):
        recorder.run('sample')


def test_wrong_drawing_refused(draft):
    guide = draft / GUIDE
    correct = guide.read_text()
    for n in (1, 2):
        revise(draft, n)
        prepare(draft, n)
        guide.write_text(correct.replace('sample.svg', 'other.svg'))

        def saved():
            return {
                p: p.read_bytes()
                for p in (draft / HISTORY, draft / (BUILD + 'polish.json'), guide)
                if p.exists()
            }

        before = saved()
        result = polish(draft, 'other.svg')
        assert 'sample' in result and saved() == before
        guide.write_text(correct)
        assert 'revise' in polish(draft)
    assert PART in guide.read_text()


def test_app_filename(draft):
    for suffix in ('', '.16', '.24'):
        (draft / f'icons/src/sample{suffix}.svg').rename(draft / f'icons/apps/browser{suffix}.svg')
    path = draft / 'icons/status.json'
    records = json.loads(path.read_bytes())
    records['app_browser'] = dict(records.pop('sample'), category='app')
    path.write_text(json.dumps(records))
    (draft / GUIDE).write_text(part_new.HEADER + '| app_browser | `browser.svg` | T1 | 2026-12-14 |\n')
    prepare(draft, key='app_browser')
    assert 'revise' in polish(draft, key='app_browser')
    main = draft / 'icons/apps/browser.svg'
    guide = (draft / GUIDE).read_bytes()
    for n in range(2, 6):
        main.write_bytes(square().replace(b'36', str(36 - n).encode()))
        prepare(draft, n, key='app_browser')
        polish(draft, key='app_browser')
    capped = (draft / GUIDE).read_bytes()
    history = draft / 'icons/polish/app_browser.json'
    prior = history.read_bytes()
    main.rename(draft / 'browser.svg')
    (draft / GUIDE).write_bytes(guide)
    shutil.rmtree(draft / 'build')
    polish(draft, 'cap reached', key='app_browser')
    assert (draft / GUIDE).read_bytes() == capped
    assert (draft / 'build/icons/app_browser.polish.json').read_bytes() == history.read_bytes() == prior
    polish(draft, 'cap reached', key='app_browser')
