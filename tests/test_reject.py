"""Reject finished families and require each reason on every subsequent attempt."""

import json
import shutil
from datetime import UTC, datetime

import consistency
import limits
import part_new
import pytest
import score
from gitfixtures import PACK_TIMEOUT, REPO, git, run_tree
from test_polish import GUIDE, polish, prepare
from test_polish import draft as sample_draft
from test_promote import PACK, STATUS, promote
from test_sheet import floor
from test_validate import CHECK, ENGINE, command, square
from test_validate import repo as source_repo

repo = source_repo
draft = sample_draft

LEDGER = score.REJECTIONS
KEY = 'folder_closed'
APP = 'app_nibble'


@pytest.fixture
def brand(tmp_path):
    # Materialize the last pre-rejection inventory, even after real rejections land.
    git(tmp_path, 'clone', '-q', '--shared', '--no-checkout', str(REPO), 'Brand')
    root = tmp_path / 'Brand'
    git(root, 'read-tree', 'f8c827dd54f11ffa3b78dfe6faabd552737f2750')
    # Keep the pre-rejection icons but use the cursor catalogue required by today's pack.
    git(root, 'restore', '--staged', '--source=HEAD', '--', 'cursors')
    git(root, 'checkout-index', '--all')
    shutil.copytree(
        REPO / 'tools', root / 'tools', dirs_exist_ok=True, ignore=shutil.ignore_patterns('__pycache__')
    )
    # The tools of today need the parts of today, so the generated drawings are made again from both.
    shutil.copytree(REPO / 'parts', root / 'parts', dirs_exist_ok=True, ignore=shutil.ignore_patterns('__pycache__'))
    command(root, ENGINE, 'build')
    shutil.copy2(REPO / 'design/family.json', root / 'design')  # today's gallery links the family
    command(root, 'tools/pack.py', 'build')
    accept(root)
    return root


def accept(root):
    """Accept the values of drawings that are older than the rules of tools/consistency.py and tools/limits.py."""
    file = json.loads((REPO / limits.FILE).read_bytes())
    for path in (root / 'icons').glob('*/*.[12][64].svg'):
        file['small'] = {name: max(file['small'][name], value) for name, value in limits.drawing(path).items()}
    (root / limits.FILE).write_text(json.dumps(file))
    records = []
    for icon in result(root, STATUS):
        for (rule, size), value in consistency.family(icon, consistency.source(icon, root)).items():
            if beyond := {part: number for part, number in value.items() if consistency.excess(rule, number)[0] > 0}:
                records.append({'icon': icon, 'rule': rule, 'size': size, 'value': beyond, 'owner': 'D06 T02 §1',
                                'reason': 'drawn before the rule'})
    (root / consistency.EXCEPTIONS).write_text(json.dumps(records))


def reject(root, reason, key=KEY, error=None):
    return command(root, ENGINE, 'reject', key, reason, error=error)


def result(root, path):
    return json.loads((root / path).read_bytes())


def targets(root, key=KEY):
    files = (LEDGER, STATUS, GUIDE, PACK, f'build/icons/{key}.score.json', 'build/promotion.json')
    return {p: (root / p).read_bytes() if (root / p).exists() else None for p in files}


def test_refuse(brand):
    floor(brand, 'floor')
    before = targets(brand)
    for key, reason, message in [
        (KEY, ' ', 'reason'),
        (KEY, 'x\ny', 'reason'),
        ('../bad', 'x', 'invalid'),
        ('missing', 'x', 'finished'),
        ('floor', 'x', 'finished'),
    ]:
        specific = targets(brand, key)
        reject(brand, reason, key, message)
        assert targets(brand, key) == specific
        assert targets(brand) == before
    (brand / 'tools/brand-revision').write_text('0' * 40 + '\n')
    reject(brand, 'No contrast', error='Impossible Brand')
    assert targets(brand) == before


def test_cycles(brand):
    original = result(brand, STATUS)[KEY]
    assert not (brand / f'icons/polish/{KEY}.json').exists()
    reasons = ['Top edge too bright', 'Unreadable | `small` <img> ' + 'long ' * 30]
    report = f'build/icons/{KEY}.score.json'
    history = f'icons/polish/{KEY}.json'
    for n, reason in enumerate(reasons, 1):
        previous = result(brand, history)['rounds'] if n > 1 else []
        when = datetime.now(UTC).date().isoformat()
        reject(brand, reason)
        assert result(brand, LEDGER)[KEY] == reasons[:n]
        assert result(brand, STATUS)[KEY] == {**original, 'status': 'draft'}
        guide = (brand / GUIDE).read_bytes()
        _, rows, ids, _ = part_new.draft_rows(guide)
        row = rows[ids[KEY, False]]
        assert len(row.rstrip()) <= 120 and f'R{n}' in row and when in row
        assert f'| + | {KEY} | Score' not in guide.decode()
        if n == 1:
            assert reason in row
        fresh = result(brand, report)
        command(brand, ENGINE, 'score', KEY)
        assert result(brand, report) == fresh
        for i, text in enumerate(reasons[:n], 1):
            assert fresh['points'][f'rejection_{i}'] == {'status': 'pending', 'reason': text}
        before = targets(brand)
        reject(brand, reason, error='finished')
        promote(brand, KEY, f'rejection_{n}')
        assert targets(brand) == before
        command(brand, 'tools/gallery.py')
        command(brand, CHECK)
        doc = prepare(brand, key=KEY, fail=None)
        judgement = brand / f'build/icons/{KEY}.judgement.json'
        plain = {name: doc['judged'][name] for name in score.JUDGED}
        judgement.write_text(json.dumps({**doc, 'judged': plain}))
        polish(brand, 'rejection_1', KEY)
        judgement.write_text(json.dumps(doc))
        assert 'pass' in polish(brand, key=KEY)
        rounds = result(brand, history)['rounds']
        assert rounds[:-1] == previous and rounds[-1]['round'] == 1
        promote(brand, KEY)
        guide = (brand / GUIDE).read_bytes()
        assert (KEY, False) not in part_new.draft_rows(guide)[2]
        assert f'| + | {KEY} | Score {13 + n}/{13 + n}' in guide.decode()
        assert result(brand, STATUS)[KEY] == original


def test_reason_submission(draft):
    root = draft
    (root / LEDGER).write_text(json.dumps({'sample': ['Too pale', 'Too pale']}))
    doc = prepare(root, fail='rejection_2')
    assert set(doc['judged']) == {*score.JUDGED, 'rejection_1', 'rejection_2'}
    assert 'revise rejection_2' in polish(root)
    promote(root, error='rejection_2')
    (root / 'icons/src/sample.svg').write_bytes(square().replace(b'36', b'33'))
    prepare(root, 2, fail=None)
    (root / LEDGER).write_text(json.dumps({'sample': ['Too pale']}))
    polish(root, 'rejection history changed')


def test_interrupt_application(brand):
    original = result(brand, STATUS)[APP]
    record = dict(original, requested_by=['editor T1', 'shell T2'])
    status = result(brand, STATUS)
    status[APP] = record
    (brand / STATUS).write_text(json.dumps(status))
    command(brand, 'tools/pack.py', 'build')
    script = brand / 'tools/interrupt.py'
    script.write_text("""import icon_engine
import reject
publish = icon_engine.publish
def crash(path, old, data):
    publish(path, old, data)
    if path == reject.REJECTIONS:
        raise SystemExit('interrupted ledger')
icon_engine.publish = crash
reject.run('app_nibble', 'Small numbers')
""")
    before = targets(brand, APP)
    assert before[LEDGER] is None
    command(brand, 'tools/interrupt.py', error='interrupted ledger')
    partial = targets(brand, APP)
    assert {k for k in partial if partial[k] != before[k]} == {LEDGER, 'build/promotion.json'}
    parser_exit(brand, [APP, '--'], 2, 'reason', key=APP)
    command(brand, ENGINE, 'score', APP, error='interrupted')
    assert targets(brand, APP) == partial
    reject(brand, 'Different', APP, 'interrupted')
    assert targets(brand, APP) == partial
    reject(brand, 'Small numbers', APP)
    assert result(brand, LEDGER) == {APP: ['Small numbers']}
    assert result(brand, STATUS)[APP] == {**record, 'status': 'draft'}
    assert '| app_nibble | `nibble.svg` | Rejected R1 Small numbers |' in (brand / GUIDE).read_text()
    assert not (brand / 'build/promotion.json').exists()
    command(brand, 'tools/gallery.py')
    command(brand, CHECK)
    prepare(brand, key=APP, fail=None)
    polish(brand, key=APP)
    promote(brand, APP)
    assert result(brand, STATUS)[APP] == record
    assert '| + | app_nibble | Score 14/14' in (brand / GUIDE).read_text()


def test_cap_many_reasons(draft):
    values = [f'Too pale {n}' for n in range(50)]
    (draft / LEDGER).write_text(json.dumps({'sample': values}))
    for n in range(1, 6):
        (draft / 'icons/src/sample.svg').write_bytes(square().replace(b'36', str(36 - n).encode()))
        doc = prepare(draft, n, fail=None)
        for name, point in doc['judged'].items():
            if name.startswith('rejection_'):
                point['status'] = 'fail'
        (draft / 'build/icons/sample.judgement.json').write_text(json.dumps(doc))
        polish(draft)
    assert 'see polish history' in (draft / GUIDE).read_text()
    polish(draft, 'cap reached')
    promote(draft, error='rejection_50')


def test_legacy_round(draft):
    import icon_engine
    import polish as recorder
    import render

    (draft / LEDGER).write_text(json.dumps({'sample': ['Too pale']}))
    prepare(draft, fail=None)
    polish(draft)
    path = draft / 'icons/polish/sample.json'
    (old,) = result(draft, path)['rounds']
    del old['score']['points']['rejection_1']
    del old['judged']['rejection_1']
    old['score_sha256'] = render.digest(icon_engine.encode(old['score']))
    path.write_bytes(recorder.encode('sample', [old]))
    (draft / 'build/icons/sample.polish.json').unlink()
    promote(draft, error='rejection_1')
    polish(draft)
    prior, updated = result(draft, path)['rounds']
    assert prior == old and updated['judged']['rejection_1']['status'] == 'pass'


def test_lost_ledger(draft):
    import promote as publisher

    guide = draft / GUIDE
    guide.write_text(guide.read_text().replace('sample.svg | T1', 'sample.svg | Rejected R1 Too pale'))
    with pytest.raises(ValueError, match='missing rejection'):
        publisher.check_table(draft)


def test_invalid_owner(brand):
    status = result(brand, STATUS)
    status[KEY] = None
    (brand / STATUS).write_text(json.dumps(status))
    before = targets(brand)
    reject(brand, 'Unreadable', error='invalid status')
    assert targets(brand) == before


def test_imported_copy(brand):
    (brand / 'tools/brand-revision').write_text('0' * 40 + '\n')
    (brand / 'tools/call.py').write_text("""import reject
try:
    reject.run('folder_closed', 'Unreadable')
except ValueError as error:
    raise SystemExit(str(error))
""")
    before = targets(brand)
    command(brand, 'tools/call.py', error='Impossible Brand')
    assert targets(brand) == before


def test_long_names():
    from pathlib import Path

    import reject as rejection

    for key in ('settings_privacy_security', 'settings_personalization'):
        data = rejection.guide_row(
            (REPO / GUIDE).read_bytes(),
            key,
            Path(f'icons/src/{key}.svg'),
            ['The | separates two indistinguishable panels'],
        )
        _, rows, ids, _ = part_new.draft_rows(data)
        row = rows[ids[key, False]]
        assert 'Rejected R1 ' in row and len(row.rstrip()) <= 120
        assert 'The' in row or 'reason]' in row


def test_old_reference(brand):
    from test_promote import unpack

    unpack(brand, KEY, KEY)
    (brand / LEDGER).write_text(json.dumps({KEY: ['Too pale']}))
    prepare(brand, key=KEY, fail=None)
    polish(brand, key=KEY)
    promote(brand, KEY)
    assert result(brand, STATUS)[KEY]['status'] == 'generated'


def parser_exit(root, args, expected, text, *, key=KEY, env=None):
    import sys

    before = targets(root, key)
    code, out, err = run_tree([sys.executable, '-B', ENGINE, 'reject', *args], cwd=root, env=env)
    assert code == expected and 'Traceback' not in err, (code, out, err)
    message = err if expected else out
    assert text in message and 'usage:' in message and 'reject' in message, message
    assert targets(root, key) == before


def test_parser_before_dependencies(brand):
    import os

    env = dict(os.environ, PATH='')
    parser_exit(brand, ['--help'], 0, 'reason', env=env)
    parser_exit(brand, [KEY], 2, 'reason', env=env)
    parser_exit(brand, [KEY, '--', 'a', 'b'], 2, 'unrecognized arguments', env=env)
    before = targets(brand)
    path = brand / 'bin'
    path.mkdir()
    (path / 'git').symlink_to(shutil.which('git'))
    env['PATH'] = str(path)
    parser_exit(brand, ['--help'], 0, 'reason', env=env)
    parser_exit(brand, [KEY], 2, 'required: reason', env=env)
    command(brand, ENGINE, 'reject', KEY, '--', '-blurry', error='rsvg-convert', env=env)
    (brand / 'tools/PIL.py').write_text('raise ImportError("missing")')
    parser_exit(brand, ['-h'], 0, 'reason')
    parser_exit(brand, [KEY], 2, 'required: reason')
    command(brand, ENGINE, 'reject', KEY, '--', '-blurry', error='Pillow')
    (brand / 'tools/brand-revision').write_text('0' * 40 + '\n')
    parser_exit(brand, ['--help'], 0, 'reason')
    parser_exit(brand, [KEY], 2, 'required: reason')
    command(brand, ENGINE, 'reject', KEY, '--', '-blurry', error='Impossible Brand')
    assert targets(brand) == before


def guide_command(guide, literal):
    import shlex

    from markdown_it import MarkdownIt

    section = guide.split('### How do I return a finished icon to draft?', 1)[1].split('\n##', 1)[0]
    expected = ['python3', ENGINE, 'reject', KEY, '--', literal]
    for token in MarkdownIt().parse(section):
        for span in token.children or ():
            if span.type == 'code_inline' and span.content.startswith('python3 '):
                args = shlex.split(span.content)
                if args == expected:
                    return args
    pytest.fail(f'missing literal rejection example for {literal}')


@pytest.mark.parametrize('literal', ['-blurry', '--help'])
def test_literal(brand, literal):
    parser_exit(brand, [KEY, '-blurry'], 2, 'required: reason')
    parser_exit(brand, [KEY, '--help'], 0, 'reason')
    args = guide_command((REPO / GUIDE).read_text(), literal)
    code, out, err = run_tree(args, cwd=brand, timeout=PACK_TIMEOUT)
    assert code == 0 and 'rejection_1 pending' in out, (out, err)
    assert result(brand, LEDGER)[KEY] == [literal]
    assert result(brand, f'build/icons/{KEY}.score.json')['points']['rejection_1'] == {
        'status': 'pending',
        'reason': literal,
    }
    assert not (brand / 'build/promotion.json').exists()
