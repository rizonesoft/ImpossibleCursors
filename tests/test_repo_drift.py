"""A planted fault in each place is named, with the repair that it needs."""
import contextlib
from datetime import timedelta
import functools
import http.server
import json
import shutil
import subprocess
import threading
import types

import pytest
import yaml

from tools import repo_drift as drift, repository, showcase

MANIFEST = json.loads((drift.ROOT / 'pack/manifest.json').read_bytes())['assets']
ONE = {kind: next(a for a in MANIFEST if a['kind'] == kind) for kind in ('icon', 'cursor', 'wallpaper', 'identity')}


@pytest.fixture(scope='module')
def website(tmp_path_factory):
    """A fresh website, and a published copy of it behind a server of this computer."""
    folder = tmp_path_factory.mktemp('drift')
    showcase.main(['--out', str(folder / 'fresh')])
    shutil.copytree(folder / 'fresh', folder / 'live')

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *_):
            pass
    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=str(folder / 'live')))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield folder, f'http://127.0.0.1:{server.server_port}/'
    server.shutdown()
    server.server_close()


@pytest.fixture
def live(website, tmp_path, monkeypatch):
    folder, home = website
    (tmp_path / 'design').mkdir()
    (tmp_path / 'design/repository.json').write_text(json.dumps(dict(homepage=home, repository='rizonesoft/ImpossibleBrand')))
    monkeypatch.setattr(drift, 'ROOT', tmp_path)

    def run(command, **_):
        assert command[2:4] == ['tools/showcase.py', '--out']
        shutil.copytree(folder / 'fresh', command[4])
    monkeypatch.setattr(drift, 'subprocess', types.SimpleNamespace(run=run))  # of this tool alone: the asking of repository.py runs a program too
    return folder, home


def test_an_old_copy_of_each_kind_is_named_and_published_again(live, capsys):
    folder, home = live
    paths = ['index.html', *(f"pack/{a['source']}" for a in ONE.values()), f"pack/icons/color/48/{ONE['icon']['name'].removeprefix('app_')}.png"]
    for spoil, said in ((lambda path: path.write_bytes(b'old'), 'holds other bytes than its source'), (lambda path: path.unlink(), 'is missing')):
        for path in paths:
            spoil(folder / 'live' / path)
        assert drift.main(['--live']) == 1
        assert sorted(capsys.readouterr().out.splitlines()) == sorted(f'publish: {home}{path} {said}' for path in paths)
        for path in paths:
            shutil.copyfile(folder / 'fresh' / path, folder / 'live' / path)
    assert drift.main(['--live']) == 0


def test_a_website_on_its_way_is_asked_again_only_for_what_differs(live, monkeypatch):
    folder, home = live
    (folder / 'live/index.html').write_bytes(b'old')
    asked = []
    fetch = drift.published
    monkeypatch.setattr(drift, 'published', lambda address: asked.append(address) or fetch(address))
    monkeypatch.setattr(drift.time, 'sleep', lambda _: shutil.copyfile(folder / 'fresh/index.html', folder / 'live/index.html'))
    assert drift.main(['--live', '--wait', '1']) == 0
    # Once each, the wrong one again, and then every file, as another publication may have come between.
    assert asked.count(home + 'index.html') == 3 and len(asked) == 2 * len(set(asked)) + 1


def test_a_second_publication_during_the_wait_is_found(live, monkeypatch):
    folder, home = live
    (folder / 'live/index.html').write_bytes(b'old')

    def sleep(_):
        shutil.copyfile(folder / 'fresh/index.html', folder / 'live/index.html')
        (folder / 'live/icons.html').write_bytes(b'newer')
        now[0] = 100
    now = [0]
    monkeypatch.setattr(drift, 'time', types.SimpleNamespace(sleep=sleep, monotonic=lambda: now[0]))
    try:
        assert [f.place for f in drift.live(folder / 'fresh', 1)] == [home + 'icons.html']
    finally:
        shutil.copyfile(folder / 'fresh/icons.html', folder / 'live/icons.html')


@pytest.mark.parametrize('code', [429, 500, 502, 503, 504])
def test_a_server_that_is_busy_is_asked_again(monkeypatch, code):
    answers, pauses = [ValueError(f'a: HTTP Error {code}: x')] * 2 + [b'right'], []

    def fetch(_):
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer
    monkeypatch.setattr(drift, 'published', fetch)
    now = [0]

    def sleep(seconds):
        pauses.append(seconds)
        now[0] += seconds
    monkeypatch.setattr(drift, 'time', types.SimpleNamespace(sleep=sleep, monotonic=lambda: now[0]))
    assert drift.different('a', drift.digest(b'right'), 'publish', 100) is None and pauses == [5, 20]
    # A server that stays busy ends the look at its time, and the files that were not asked for by then are not asked for.
    answers[:] = [ValueError(f'a: HTTP Error {code}: x')] * 9
    assert drift.different('a', '', 'publish', 100).repair == 'wait' and now[0] <= 100
    now[0], left = 100, len(answers)
    assert drift.different('b', '', 'publish', 100) == drift.Fault('b', 'was not asked: the server is too slow today', 'wait') and len(answers) == left


def test_a_broken_answer_is_asked_for_once_more(monkeypatch):
    answers = [OSError('reset'), [b'ri', b'ght'], OSError('reset'), OSError('gone')]

    def read(*_):
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        yield from answer
    monkeypatch.setattr(repository, 'read', read)
    assert drift.published('a') == b'right'
    with pytest.raises(ValueError, match='a: gone'):
        drift.published('a')
    assert not answers


def test_a_server_that_does_not_answer_is_not_a_wrong_page(live, monkeypatch, capsys):
    folder, _ = live
    box = drift.ROOT / 'design/repository.json'
    box.write_text(json.dumps(dict(homepage='http://127.0.0.1:9/')))
    monkeypatch.setattr(drift.Path, 'rglob', lambda path, _: [path / 'index.html'])
    assert drift.main(['--live']) == 3
    assert capsys.readouterr().out.startswith('wait: http://127.0.0.1:9/index.html does not answer')


@pytest.mark.parametrize('kind', ONE)
def test_a_changed_source_is_named_and_never_repaired(tmp_path, monkeypatch, kind):
    for asset in MANIFEST:
        for part in [asset, *asset.get('variants', {}).values()]:
            target = tmp_path / part['source']
            target.parent.mkdir(parents=True, exist_ok=True)
            target.symlink_to(drift.ROOT / part['source']) if not target.exists() else None
    (tmp_path / 'pack').mkdir(exist_ok=True)
    shutil.copyfile(drift.ROOT / 'pack/manifest.json', tmp_path / 'pack/manifest.json')
    path = tmp_path / ONE[kind]['source']
    path.unlink()
    path.write_bytes(b'changed')
    monkeypatch.setattr(drift, 'ROOT', tmp_path)
    monkeypatch.setattr(drift.subprocess, 'run', lambda *a, **k: drift.subprocess.CompletedProcess(a, 0, '', ''))
    assert list(drift.assets()) == [drift.Fault(ONE[kind]['source'], f"is not the {kind} {ONE[kind]['name']} of pack/manifest.json", 'person')]
    assert path.read_bytes() == b'changed'


def test_a_check_that_was_killed_is_a_fault(monkeypatch):
    monkeypatch.setattr(drift.subprocess, 'run', lambda command, **_: drift.subprocess.CompletedProcess(command, -9, '', ''))
    monkeypatch.setattr(repository, 'take_family', lambda check: [])
    assert [(f.place, f.repair) for f in drift.assets()] == [('tools/check.py', 'person')]
    assert all('exit code -9' in f.text for f in [*drift.assets(), *drift.made()])


def test_a_check_that_stops_hides_no_other_fault(monkeypatch):
    fault = drift.Fault('a', 'b', 'person')

    def broken():
        raise KeyError('name')
        yield
    monkeypatch.setattr(drift, 'assets', broken)
    for name in ('guides', 'made', 'outside', 'borrowed'):
        monkeypatch.setattr(drift, name, lambda: iter([fault]))
    first, *rest = drift.everything()
    assert first.place == drift.SELF and "KeyError('name')" in first.text and rest == [fault] * 4


@pytest.mark.parametrize('error, repair', [(repository.Silent('late'), 'wait'), (ValueError('another form'), 'person')])
def test_a_broken_family_list_is_told_from_a_silent_server(monkeypatch, error, repair):
    def take(check):
        raise error
    monkeypatch.setattr(drift.subprocess, 'run', lambda command, **_: drift.subprocess.CompletedProcess(command, 0, '', ''))
    monkeypatch.setattr(repository, 'take_family', take)
    assert [f.repair for f in drift.made()] == [repair]


def test_a_stale_made_part_names_its_command(monkeypatch):
    def run(command, **_):
        stale = command[2] == 'tools/readme_picture.py'
        return drift.subprocess.CompletedProcess(command, int(stale), '', 'error: stale showcase' if stale else '')
    monkeypatch.setattr(drift.subprocess, 'run', run)
    monkeypatch.setattr(repository, 'take_family', lambda check: [])
    assert list(drift.made()) == [drift.Fault('docs/images', 'error: stale showcase (python3 tools/readme_picture.py)', 'make')]


def test_a_dead_link_and_a_changed_about_box_are_named(monkeypatch):
    wanted = json.loads((drift.ROOT / 'design/repository.json').read_bytes())

    def links():
        raise SystemExit('error: https://a.example/: timed out\nrizonesoft/Chess: a public program is missing')

    def gh(*arguments):
        assert '-X' not in arguments, 'the check wrote'
        return json.dumps(wanted | dict(homepage='https://old.example/'))
    monkeypatch.setattr(repository, 'links', links)
    monkeypatch.setattr(repository, 'gh', gh)
    assert {f.repair for f in drift.outside()} == {'person'} and [(f.place, f.text) for f in drift.outside()] == [
        ('links', 'https://a.example/: timed out'), ('links', 'rizonesoft/Chess: a public program is missing'),
        ('About box', 'homepage reads https://old.example/, not https://brand.impossibleos.co/')]


@pytest.mark.parametrize('field, value', [('description', 'old'), ('homepage', 'https://old.example/'), ('topics', ['old'])])
def test_each_field_of_the_about_box_is_named_with_both_values(monkeypatch, field, value):
    wanted = json.loads((drift.ROOT / 'design/repository.json').read_bytes())

    def gh(*arguments):
        assert '-X' not in arguments, 'the check wrote'
        return json.dumps(wanted | {field: value})
    monkeypatch.setattr(repository, 'links', lambda: None)
    monkeypatch.setattr(repository, 'gh', gh)
    assert list(drift.outside()) == [drift.Fault('About box', f'{field} reads {value}, not {wanted[field]}', 'person')]


def test_a_silent_link_is_told_from_a_dead_one(monkeypatch):
    texts = {'https://a.example/': 'HTTP Error 404: Not Found', 'https://b.example/': 'timed out', 'https://c.example/': 'HTTP Error 503: x'}
    monkeypatch.setattr(repository, 'addresses', lambda: list(texts))
    monkeypatch.setattr(repository.subprocess, 'run', lambda command, **_: subprocess.CompletedProcess(command, repository.AGAIN, b'', texts[command[3]].encode()))
    monkeypatch.setattr(repository, 'family', lambda: ([], []))
    monkeypatch.setattr(repository, 'ROOT', drift.ROOT / 'nowhere')
    monkeypatch.setattr(repository.Path, 'read_bytes', lambda _: b'{"consumers": [], "repository": "a/b"}')
    monkeypatch.setattr(repository.Path, 'read_text', lambda _: '')
    monkeypatch.setattr(repository, 'gh', lambda _, path: '[{"name": "x"}]' if 'tags' in path else '{"license": {"spdx_id": "x"}}')
    monkeypatch.setattr(repository, 'about', lambda check: (_ for _ in ()).throw(repository.NoAnswer('error: gh api: HTTP 502')))
    assert [(f.text.split(':')[1][2:3], f.repair) for f in drift.outside() if f.place == 'links'] == [('a', 'person'), ('b', 'wait'), ('c', 'wait')]
    assert [f.repair for f in drift.outside() if f.place == 'About box'] == ['wait']


@pytest.mark.parametrize('answer', [b'[{}]', b'<html>', b'[1]'])
def test_another_form_of_the_symbol_list_is_a_fault(monkeypatch, answer):
    monkeypatch.setattr(drift, 'different', lambda *_: None)
    monkeypatch.setattr(repository, 'fetch', lambda _: answer)
    (fault,) = drift.borrowed()
    assert fault.place.endswith('icons/index.json') and fault.repair == 'person'


@pytest.mark.parametrize('changed', [None, 'Screensavers/HEAD/design/frames/drift-38.png', 'ImpossibleSDK/HEAD/icons/accent/Mail.20.svg', 'ImpossibleSDK/HEAD/icons/index.json'])
def test_a_borrowed_picture_that_changed_there_is_named(monkeypatch, changed):
    import re
    guide = (drift.ROOT / 'docs/program-banners.md').read_text()
    points = re.findall(r'^\| (\w+) \| \w+ \| (U\+\w+) \| `', guide, re.M)

    def fetch(address):
        if address.endswith('index.json'):
            return json.dumps([dict(name=n, codepoint='U+0000' if changed and changed.endswith('index.json') and n == 'Mail' else p) for n, p in points]).encode()
        return address.encode()
    listed = dict(re.findall(r'^\| (\w+) \| .*`(\w{64})` \|$', guide, re.M))
    monkeypatch.setattr(repository, 'fetch', fetch)
    monkeypatch.setattr(drift, 'published', fetch)
    monkeypatch.setattr(drift, 'digest', lambda data: 'other' if changed and data.decode().endswith(changed) else listed[re.search(r'/([A-Za-z]+)(?:-38\.png|\.20\.svg)$', data.decode())[1]])
    found = list(drift.borrowed())
    if not changed:
        assert not found
    else:
        (fault,) = found
        assert fault.place == drift.RAW + changed and fault.repair == 'person'


def test_each_fault_keeps_one_issue_of_this_tool(monkeypatch):
    person = dict(title='Drift: links', body='<!-- repo_drift: links -->\nI copied a report', author=dict(login='somebody'))
    bot = dict(login='app/github-actions')
    site = dict(title='Drift: published website', body='<!-- repo_drift: published website -->', author=bot)
    issues, number, lost = {1: person, 9: site}, iter(range(2, 9)), []

    def gh(_, task, *rest):
        if task == 'list':
            assert '--search' not in rest, 'the search knows a new issue late'
            return json.dumps([dict(number=n, **i) for n, i in issues.items()])
        options = dict(zip(rest[0::2], rest[1::2])) if task == 'create' else dict(zip(rest[1::2], rest[2::2]))
        if task == 'create':
            issues[next(number)] = dict(title=options['--title'], body=options['--body'], author=bot)
            if lost:
                raise SystemExit(lost.pop())
        elif task == 'edit':
            issues[int(rest[0])]['body'] = options['--body'].replace('\n', '\r\n')
        else:
            del issues[int(rest[0])]
        return ''
    monkeypatch.setattr(repository, 'gh', gh)
    links, page = drift.Fault('links', 'https://a.example/: timed out', 'person'), drift.Fault('README.md', 'old', 'make')
    lost.append('the reply was lost')
    with pytest.raises(SystemExit, match='lost'):
        drift.report([links, drift.Fault('https://brand/', 'old', 'publish')])
    drift.report([links, page])
    drift.report([links, page])
    assert {n: i['title'] for n, i in issues.items()} == {1: 'Drift: links', 9: 'Drift: published website', 2: 'Drift: links', 3: 'Drift: README.md'}
    drift.report([links, links._replace(text='more')])
    assert '- more' in issues[2]['body'] and 3 not in issues
    drift.report([drift.Fault('x', 'does not answer', 'wait')])
    assert 2 in issues
    drift.report([drift.Fault(drift.SELF, 'the check of links stopped', 'person')])
    assert 2 in issues
    drift.report([])
    assert issues == {1: person, 9: site}
    drift.report([], drift.SITE)
    assert issues == {1: person}


def test_only_the_workflow_reports(monkeypatch, capsys):
    monkeypatch.delenv('GITHUB_ACTIONS', raising=False)
    with pytest.raises(SystemExit):
        drift.main(['--check', '--report'])
    assert 'in the workflow only' in capsys.readouterr().err


def test_the_repair_waits_for_the_website_that_it_publishes(live, monkeypatch):
    """The real comparison before and after: the new files stand there only some time after the start."""
    folder, home = live
    (folder / 'live/index.html').write_bytes(b'old')
    started, made, run = [], [], drift.subprocess.run

    def gh(*arguments):
        if arguments[0] == 'workflow':
            started.append(arguments)
        return json.dumps(dict(sha='head'))

    def sleep(_):
        assert started, 'it waited before it started a publication'
        shutil.copyfile(folder / 'fresh/index.html', folder / 'live/index.html')
    monkeypatch.setattr(drift, 'subprocess', types.SimpleNamespace(run=lambda *a, **k: made.append(a) or run(*a, **k), check_output=lambda *_, **__: 'head\n'))
    monkeypatch.setattr(repository, 'gh', gh)
    monkeypatch.setattr(drift.time, 'sleep', sleep)
    assert drift.main(['--repair']) == 0
    assert started == [('workflow', 'run', 'pages.yml', '--repo', 'rizonesoft/ImpossibleBrand', '--ref', 'main')] and len(made) == 1


@pytest.fixture
def publication(monkeypatch):
    """The answers that repair() gets: what differs before and after, and whether main moved on."""
    def go(before, after=(), moved=(), refused=False):
        looks, heads, asked, told = [list(before), list(after)], list(moved), [], []
        head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=drift.ROOT, text=True).strip()

        def gh(*arguments):
            asked.append(arguments[0])
            if arguments[0] == 'workflow' and refused:
                raise repository.NoAnswer('error: gh workflow run: refused')
            return json.dumps(dict(sha='0' * 40 if arguments[0] == 'api' and heads and heads.pop(0) else head))
        monkeypatch.setattr(drift, 'website', contextlib.nullcontext)
        monkeypatch.setattr(drift, 'live', lambda folder, minutes=0: looks.pop(0))
        monkeypatch.setattr(drift, 'report', lambda faults, only: told.append(([f.repair for f in faults], only)))
        monkeypatch.setenv('GITHUB_ACTIONS', 'true')
        go.told = told
        monkeypatch.setattr(repository, 'gh', gh)
        return drift.main(['--repair', '--report']), asked.count('workflow')
    return go


OLD, SILENT = drift.Fault('https://brand/', 'old', 'publish'), drift.Fault('https://brand/', 'does not answer', 'wait')


@pytest.mark.parametrize('answers, wanted', [
    (dict(before=[]), (0, 0)), (dict(before=[SILENT]), (3, 0)), (dict(before=[OLD]), (0, 1)), (dict(before=[OLD, SILENT]), (0, 1)),
    (dict(before=[OLD], moved=[True]), (0, 0)), (dict(before=[OLD], after=[OLD]), (1, 1)), (dict(before=[OLD], after=[SILENT]), (3, 1)), (dict(before=[OLD], after=[OLD], moved=[False, True]), (0, 1)),
    # A file that did not answer: main that moves on, before or during the wait, does not make the run a good one.
    (dict(before=[OLD, SILENT], moved=[True]), (3, 0)), (dict(before=[OLD], after=[SILENT], moved=[False, True]), (3, 1)), (dict(before=[OLD], after=[OLD, SILENT], moved=[False, True]), (3, 1))])
def test_the_repair_publishes_once_and_only_for_a_difference(publication, answers, wanted):
    assert publication(**answers) == wanted
    # An issue only for what stays after a new publication, and its end only after a whole comparison without a fault.
    looks = [answers['before'], *([answers.get('after', [])] if wanted[1] else [])]
    said = [] if any(answers.get('moved', ())) or looks[-1] == [SILENT] and len(looks) == 2 else [(['person'] if wanted[0] == 1 else [f.repair for f in looks[-1]], drift.SITE)]
    assert publication.told == said


def test_a_refused_publication_fails(publication):
    with pytest.raises(SystemExit, match='refused'):
        publication([OLD], refused=True)
    assert publication.told == [(['person'], drift.SITE)]


def test_the_schedule_repairs_and_then_reports_whatever_was_found():
    flow = yaml.safe_load((drift.ROOT / '.github/workflows/site-live.yml').read_text())
    assert flow[True]['schedule'] == [{'cron': '41 */6 * * *'}]
    assert flow['permissions'] == dict(contents='read', actions='write', issues='write')
    steps = flow['jobs']['compare']['steps']
    install, wait, checkout, repair, report = steps
    assert {'gh', 'git', 'imagemagick', 'librsvg2-bin', 'python3'} <= set(install['run'].split())  # tools/check.py draws comparison sheets
    assert all(f'{name}==' in install['run'] for name in ('markdown-it-py', 'numpy', 'pillow')) and '@sha256:' in flow['jobs']['compare']['container']['image']
    assert 'pages.yml' in wait['run'] and checkout['with']['ref'] == 'main'
    assert repair['run'] == 'python3 tools/repo_drift.py --repair --report' and report['run'] == 'python3 tools/repo_drift.py --check --report' and report['if'] == 'always()'
    assert repair['timeout-minutes'] + 45 <= flow['jobs']['compare']['timeout-minutes']


def test_the_family_list_is_compared_each_day_and_changes_nothing_here():
    flow = yaml.safe_load((drift.ROOT / '.github/workflows/family.yml').read_text())
    assert len(flow[True]['schedule']) == 1 and flow['permissions'] == dict(contents='read')
    (job,) = flow['jobs'].values()
    assert job['uses'] == 'rizonesoft/ImpossibleSDK/.github/workflows/program-repair.yml@main'
    assert 'with' not in job  # with a proof it would commit to main past scripts/prove.py


@pytest.fixture
def guide(tmp_path, monkeypatch):
    """A small repository with one guide and its source."""
    subprocess.run(['git', 'init', '-q', tmp_path], check=True)
    for path, text in {'tools/a.py': "add('--fast')", 'docs/guide.md': '<!-- page: sources=tools/a.py reviewed=0 seen=0 -->\n# A\n\n[a](../tools/a.py) `python3 tools/a.py --fast` build/out.png\n'}.items():
        (tmp_path / path).parent.mkdir(exist_ok=True)
        (tmp_path / path).write_text(text)
    subprocess.run(['git', '-C', tmp_path, 'add', '.'], check=True)
    monkeypatch.setattr(drift, 'ROOT', tmp_path)
    monkeypatch.setattr(drift, 'GUIDES', ('docs/guide.md',))
    drift.main(['--reviewed', 'docs/guide.md'])
    assert not list(drift.guides())
    return tmp_path


def test_only_a_review_quiets_a_guide_whose_source_changed(guide):
    (guide / 'tools/a.py').write_text("add('--fast') # changed on the same day")
    page = guide / 'docs/guide.md'
    page.write_text(page.read_text() + 'Another word.\n')
    (fault,) = drift.guides()
    assert fault.place == 'docs/guide.md' and 'not read again after its sources changed' in fault.text and '--reviewed docs/guide.md' in fault.text
    drift.main(['--reviewed', 'docs/guide.md'])
    assert not list(drift.guides()) and page.read_text().endswith('Another word.\n')


@pytest.mark.parametrize('old, new, said', [
    ('<!-- page: ', '<!-- pages: ', 'names no sources'), ('sources=tools/a.py', 'sources=tools/b.py', 'source tools/b.py, which is not there'),
    ('(../tools/a.py)', '(../tools/c.py)', 'links to ../tools/c.py'), ('python3 tools/a.py', 'python3 tools/d.py', 'names tools/d.py'),
    ('--fast', '--slow', 'option --slow'), ('reviewed=2', 'reviewed=9', 'reviewed in the future'), ('reviewed=2', 'reviewed=x', 'no day of review')])
def test_each_wrong_word_of_a_guide_is_named(guide, old, new, said):
    page = guide / 'docs/guide.md'
    assert page.read_text().count(old) == 1
    page.write_text(page.read_text().replace(old, new))
    (fault,) = drift.guides()
    assert said in fault.text


def test_an_option_belongs_to_its_command(guide):
    (guide / 'tools/a.py').write_text("""import argparse
root = argparse.ArgumentParser(); two = root.add_subparsers(); two.add_parser('refresh'); two.add_parser('behind').add_argument('--ask', action='store_true'); root.parse_args()
""")
    page = guide / 'docs/guide.md'
    page.write_text(page.read_text().replace('--fast', 'behind --ask'))
    drift.main(['--reviewed', 'docs/guide.md'])
    assert not list(drift.guides())
    for wrong in ('behnd --ask', 'behnd'):
        right = page.read_text()
        page.write_text(right.replace('behind --ask', wrong))
        assert [f.text for f in drift.guides()] == ['gives tools/a.py the command behnd, which it does not take']
        page.write_text(right)
    for wrong in ('behind typo --ask', 'behind typo', 'behind --ask typo', 'behind --ask  typo  # why'):  # the help of behind would come all the same
        right = page.read_text()
        page.write_text(right.replace('behind --ask', wrong))
        (fault,) = drift.guides()
        assert 'gives tools/a.py the word typo in behind' in fault.text and fault.text.endswith(', which it does not take')
        page.write_text(right)
    page.write_text(page.read_text().replace('behind --ask', 'refresh --ask'))
    assert [f.text for f in drift.guides()] == ['gives tools/a.py the option --ask, which it does not have with refresh']


def test_a_tool_that_does_not_start_has_refused_no_command(guide):
    (guide / 'tools/a.py').write_text('import argparse, no_such_module\n')
    drift.known.cache_clear()
    drift.main(['--reviewed', 'docs/guide.md'])
    (fault,) = drift.guides()
    assert fault.text == "names tools/a.py, which does not start here: ModuleNotFoundError: No module named 'no_such_module'"


def test_the_guides_are_read_without_a_browser(tmp_path, monkeypatch):
    # The workflow of the live website installs no Playwright.
    (tmp_path / 'playwright.py').write_text("raise ModuleNotFoundError('no browser here')")
    monkeypatch.setenv('PYTHONPATH', str(tmp_path))
    drift.known.cache_clear()
    assert not [fault for fault in drift.guides() if 'does not start' in fault.text or 'does not take' in fault.text]


def test_tomorrow_is_no_day_of_a_review(guide):
    page = guide / 'docs/guide.md'
    today = drift.datetime.now(drift.UTC).date()
    assert f'reviewed={today} ' in page.read_text()
    page.write_text(page.read_text().replace(str(today), str(today + timedelta(days=1))))
    (fault,) = drift.guides()
    assert 'reviewed in the future' in fault.text


def test_the_guides_of_this_repository_are_current():
    assert not list(drift.guides())
