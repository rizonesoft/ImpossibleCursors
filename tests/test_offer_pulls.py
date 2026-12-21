"""Real detached worktrees and local Git remotes. Only the GitHub CLI and Heliograph are simulated."""

import hashlib
import json
import os
import shutil
import sys

import offer_pulls as offers
import pytest
from gitfixtures import (
    GIT_ENV,
    REPO,
    RULE_OS,
    clone,
    commit_files,
    git,
    make_remote,
    run_probe,
    run_tree,
    sdk_generator,
)

PROMPT = offers.probe.PROMPT
SDK = offers.probe.GENERATOR
REF = offers.REF
RULE = RULE_OS
NEW = RULE.replace('Impossible OS opened', 'Impossible OS or Impossible Brand opened').replace(
    '`impossible-os/...` that', '`impossible-os/...` or `impossible-brand/...` that'
)
FAKE = """import json,os,sys,subprocess
from pathlib import Path
base=Path(__file__).parent
a=sys.argv[1:]
def arg(name):
    return a[a.index(name)+1]
repo=arg('--repo')
owner, name=repo.split('/')
state=base/(name+'.json')
with (base/'operations').open('a') as log:
    print(json.dumps(a), file=log)
assert arg('--head')=='impossible-brand/take-brand-pulls'
if a[:2]==['pr','list']:
    assert arg('--state')=='all'
    print(state.read_text() if state.exists() else '[]')
elif a[:2]==['pr','create']:
    assert arg('--base')=='main' and 'docs/specs/' in arg('--body') and 'pack' in arg('--body')
    assert not state.exists()
    fail=os.environ.get('BREAK_AT') if name=='Calc' else ''
    if fail=='before': sys.exit(29)
    sha=subprocess.check_output([os.environ['REAL_GIT'],'rev-parse','refs/heads/'+arg('--head')],text=True,
        cwd=base/'fx/deep/remotes'/(repo+'.git')).strip()
    row=dict(url='https://github.com/'+repo+'/pull/1',state='OPEN',isCrossRepository=False,
        headRepository={'name':name},headRepositoryOwner={'login':owner},baseRefName='main',
        headRefName=arg('--head'),headRefOid=sha)
    state.write_text(json.dumps([row]))
    if fail=='after': sys.exit(30)
    print(row['url'])
else:
    sys.exit(31)
"""
# Heliograph's --key makes a repeat send return the request it already opened.
HELIO = """import hashlib,json,re,sys
from pathlib import Path
a=sys.argv[1:]
if a[:3]==['--json','setup','--check']:
    # Heliograph's place.c in small: fields at the start of LF lines, spaces trimmed, a positive silent.
    identity={'project':'','lane':'','repository':''}
    for line in (Path(a[3])/'helio.conf').read_text().split('\\n'):
        line=line.removesuffix('\\r')
        for name in ('project','lane','silent'):
            if line.startswith(name+':'):
                value=line[len(name)+1:].strip(' ')
                if name=='silent':
                    if not (value.isdigit() and int(value)>0): identity=None
                elif identity is not None:
                    if not re.fullmatch('[a-z0-9][a-z0-9-]{0,31}', value) or identity[name]: identity=None
                    else: identity[name]=value
        if identity is None: break
    print(json.dumps(dict(identity=identity)))
    sys.exit(0)
body=sys.stdin.read()
assert a[0]=='ask' and a[a.index('--as')+1]=='impossible/brand' and '--json' in a and body
key=a[a.index('--key')+1]
# Heliograph's own refusals: an address word, the broadcast lane, the subject and key limits.
assert re.fullmatch('impossible/[a-z0-9][a-z0-9-]{0,31}', a[1]) and a[1] != 'impossible/all'
assert len(a[2].encode()) <= 120 and len(key.encode()) <= 100
log=Path(__file__).parent/'requests'
with log.open('a') as out:
    print(json.dumps(dict(to=a[1],subject=a[2],key=key,body=body)), file=out)
print(json.dumps(dict(id='1797000000000000-'+hashlib.sha256((a[1]+' '+key).encode()).hexdigest()[:6])))
"""
LANES = {'Calc': 'calculator', 'SDK': 'apps'}


@pytest.fixture
def fleet(world):
    root = world['brand']
    tmp = world['tmp']
    entries = [{'name': 'OS', 'kind': 'os', 'remote': 'rizonesoft/impossible-os'}]
    for name, kind in [('Calc', 'program'), ('SDK', 'sdk')]:
        remote = 'rizonesoft/' + ('ImpossibleSDK' if kind == 'sdk' else name)
        files = {
            PROMPT: '# Run\n' + RULE + '- End\n',
            'helio.conf': f'project: impossible\nlane: {LANES[name]}\n',
        }
        if kind == 'sdk':
            files[SDK] = sdk_generator(RULE + '- Keep this too.\n')
        bare, work = make_remote(tmp, remote, files)
        checkout = clone(bare, root.parent / name)
        git(checkout, 'remote', 'set-url', 'origin', 'https://github.com/' + remote + '.git')
        entries.append({'name': name, 'kind': kind, 'remote': remote})
        world[name] = bare, work, checkout
    shutil.copytree(
        REPO / 'tools', root / 'tools', dirs_exist_ok=True, ignore=shutil.ignore_patterns('__pycache__')
    )
    commit_files(root, {'consumers.json': json.dumps({'schema': 1, 'consumers': entries})})
    gh = tmp / 'gh'
    gh.write_text('#!/bin/sh\nexec "$PYTHON" "$BASE/fake.py" "$@"\n')
    (tmp / 'fake.py').write_text(FAKE)
    helio = tmp / 'helio'
    helio.write_text('#!/bin/sh\nexec "$PYTHON" "$BASE/helio.py" "$@"\n')
    (tmp / 'helio.py').write_text(HELIO)
    shim = tmp / 'git'
    shim.write_text("""#!/bin/sh
case "$1" in
    push|fetch|ls-remote)
        echo "$@" >> "$BASE/gitops"
        exec "$REAL_GIT" -c "url.$BASE/fx/deep/remotes/.insteadOf=https://github.com/" "$@" ;;
    merge|worktree) echo "$@" >> "$BASE/gitops" ;;
esac
exec "$REAL_GIT" "$@"
""")
    for item in gh, shim, helio:
        item.chmod(0o755)
    world['env'] = dict(
        os.environ,
        **GIT_ENV,
        PATH=str(tmp) + os.pathsep + os.environ['PATH'],
        GIT_ALLOW_PROTOCOL='file',
        BASE=str(tmp),
        TMPDIR=str(tmp),
        PYTHON=sys.executable,
        REAL_GIT=shutil.which('git'),
    )
    return world


def launch(fleet, failure=False, publish=True, interrupt=''):
    args = [sys.executable, '-B', 'tools/offer_pulls.py']
    if publish:
        args.append('--publish')
    code, out, err = run_tree(
        args, cwd=fleet['brand'], env=dict(fleet['env'], BREAK_AT=interrupt), timeout=35
    )
    assert code == int(failure) and not err, (out, err)
    assert not list(fleet['tmp'].glob('brand-offer-*'))
    return out


def operations(fleet):
    return [json.loads(row) for row in (fleet['tmp'] / 'operations').read_text().splitlines()]


def requests(fleet):
    log = fleet['tmp'] / 'requests'
    return [json.loads(row) for row in log.read_text().splitlines()] if log.exists() else []


def test_publish_and_accept(fleet):
    root = fleet['brand']
    tmp = fleet['tmp']
    for name in ('todo', 'scripts'):
        shutil.copytree(REPO / name, root / name, ignore=shutil.ignore_patterns('__pycache__'))
    commit_files(root, {})
    (root / 'consumers.json').write_text('{}')
    (fleet['Calc'][2] / PROMPT).write_text('concurrent edit')
    git(fleet['Calc'][2], 'add', PROMPT)
    commit_files(fleet['Calc'][1], {'fresh': 'fresh'})
    git(fleet['Calc'][1], 'push', 'origin', 'main')

    def detect():
        env = {**os.environ, **GIT_ENV}
        env.pop('CONCLAVE_HAVE', None)
        code, out, err = run_tree(
            [sys.executable, 'scripts/todo-graph.py', 'detect'], cwd=root, env=env, timeout=90
        )
        assert code == 0, err
        return set(out.replace(',', ' ').split()) & {'app-pulls-brand', 'sdk-pulls-brand'}

    assert not detect()
    assert launch(fleet, publish=False).count('prepared') == 2
    assert not requests(fleet)
    published = launch(fleet)
    assert published.count('published') == 2
    sent = requests(fleet)

    def receipt(output, url, state, r):
        number = '1797000000000000-' + hashlib.sha256((r['to'] + ' ' + r['key']).encode()).hexdigest()[:6]
        line = next(row for row in output.splitlines() if row.startswith(url[19:] + ' '))
        return line.startswith(url[19:] + f' {state} ' + url + '/pull/1 ') and line.endswith(' request ' + number)

    assert sorted(r['to'] for r in sent) == ['impossible/apps', 'impossible/calculator']
    for r in sent:
        url = 'https://github.com/rizonesoft/' + ('Calc' if r['to'].endswith('calculator') else 'ImpossibleSDK')
        assert r['subject'] == 'Brand pull rule: review and merge ' + url + '/pull/1'
        digest = hashlib.sha256((url + '/pull/1').encode()).hexdigest()
        assert r['key'] == 'brand-offer ' + digest and url + '/pull/1' in r['body']
        assert receipt(published, url, 'published', r)
    assert published.count(' request 1797000000000000-') == 2
    assert launch(fleet, publish=False).count('open') == 2
    assert len(requests(fleet)) == 2
    repeat = launch(fleet)
    assert repeat.count('open') == 2
    again = requests(fleet)[2:]
    assert sorted(again, key=lambda r: r['to']) == sorted(sent, key=lambda r: r['to'])
    for r in sent:
        url = 'https://github.com/rizonesoft/' + ('Calc' if r['to'].endswith('calculator') else 'ImpossibleSDK')
        assert receipt(repeat, url, 'open', r)
    assert not detect()
    assert git(fleet['Calc'][2], 'show', ':' + PROMPT) == 'concurrent edit'
    assert (fleet['Calc'][2] / PROMPT).read_text() == 'concurrent edit'
    actions = operations(fleet)
    assert all(
        a[:2] in (['pr', 'list'], ['pr', 'create']) and 'rizonesoft/impossible-os' not in a for a in actions
    )
    assert sum(a[1] == 'create' for a in actions) == 2
    commands = (tmp / 'gitops').read_text().splitlines()
    pushes = [c for c in commands if c.startswith('push ')]
    assert len(pushes) == 2 and all(c.endswith(':' + REF) and 'force' not in c for c in pushes)
    assert not any(c.startswith('merge ') for c in commands)
    assert sum(c.startswith('worktree add') and '--detach' in c for c in commands) == 4
    for name in ('Calc', 'SDK'):
        bare, _, checkout = fleet[name]
        assert git(bare, 'rev-parse', 'main') == git(bare, 'rev-parse', REF + '^')
        assert git(bare, 'show', REF + ':' + PROMPT) == '# Run\n' + NEW + '- End\n'
        diff = git(bare, 'diff', '--numstat', 'main', REF).splitlines()
        assert diff == ['1\t1\t' + p for p in ([PROMPT, SDK] if name == 'SDK' else [PROMPT])]
        if name == 'SDK':
            source = git(bare, 'show', REF + ':' + SDK)
            generated = tmp / 'generated.md'
            generated.write_text('# New\n')
            generator = tmp / 'generator.py'
            generator.write_text(
                source
                + """
from pathlib import Path
def write(path,data):
    path.write_text(data)
kits(Path('generated.md'))
"""
            )
            assert run_tree([sys.executable, str(generator)], cwd=tmp, timeout=5)[0] == 0
            assert generated.read_text() == '# New\n' + NEW + '- Keep this too.\n'
        # Independent decision at the fixture remote only.
        git(bare, 'update-ref', 'refs/heads/main', git(bare, 'rev-parse', REF).strip())
        git(checkout, 'fetch', str(bare), '+refs/heads/main:refs/remotes/origin/main')
        assert detect() == (
            {'app-pulls-brand'} if name == 'Calc' else {'app-pulls-brand', 'sdk-pulls-brand'}
        )
    assert launch(fleet).count('accepted') == 2


@pytest.mark.parametrize('when', ['before', 'after'])
def test_interrupted(fleet, when):
    assert 'Calc failed' in launch(fleet, failure=True, interrupt=when)
    before = git(fleet['Calc'][0], 'rev-parse', REF)
    assert len(requests(fleet)) == 1 and requests(fleet)[0]['to'] == 'impossible/apps'
    assert ('published' if when == 'before' else 'open') in launch(fleet)
    calc = [r for r in requests(fleet) if r['to'] == 'impossible/calculator']
    assert len(calc) == 1 and 'https://github.com/rizonesoft/Calc/pull/1' in calc[0]['body']
    assert git(fleet['Calc'][0], 'rev-parse', REF) == before
    assert (fleet['tmp'] / 'gitops').read_text().count('push ') == 2


@pytest.mark.skipif(not shutil.which('helio'), reason='the contract check needs an installed Heliograph')
@pytest.mark.parametrize('conf,lane', [
    ('project: impossible\nlane: calculator\n', 'calculator'),
    ('project: impossible\nlane: calculator\nsilent: 0\n', None),
    ('project: impossible\n# previous lane:\x0blane: wrong\n', None),
    ('project: impossible\nlane:\tcalculator\n', None),
])
def test_real_heliograph_reads_the_lane(conf, lane):
    """The double above stands in for `helio setup --check`; this holds it to the real parser."""
    offers_source = offers.source
    offers.source = lambda *args: conf.encode()
    try:
        if lane:
            assert offers.lane(None, None) == lane
        else:
            with pytest.raises(offers.OfferError):
                offers.lane(None, None)
    finally:
        offers.source = offers_source


def test_published_then_closed(fleet):
    """A pull request closed while the publisher checks its refs gets no request to merge it."""
    shim = fleet['tmp'] / 'git'
    shim.write_text(shim.read_text().replace('case "$1" in', '''
if [ "$1" = ls-remote ] && [ -e "$BASE/Calc.json" ]; then
    "$PYTHON" -c "import json,sys; p=sys.argv[1]; r=json.load(open(p)); r[0]['state']='CLOSED'; json.dump(r,open(p,'w'))" "$BASE/Calc.json"
fi
case "$1" in''', 1))
    out = launch(fleet, failure=True)
    assert 'Calc failed: cannot verify published offer' in out
    assert [r['to'] for r in requests(fleet)] == ['impossible/apps']


def test_long_repository_name():
    """A repository name that would overflow Heliograph's limits still gets a request it accepts."""
    url = 'https://github.com/rizonesoft/' + 'N' * 90 + '/pull/12'
    seen = []
    offers_run = offers.run
    offers.run = lambda folder, *args, data=None: (seen.append((args, data)), b'{"id": "1797000000000000-abcdef"}')[1]
    try:
        assert offers.ask(None, 'calculator', url) == '1797000000000000-abcdef'
    finally:
        offers.run = offers_run
    (args, data), = seen
    assert args[3] == 'Brand pull rule: review and merge pull request #12' and url in data.decode()
    assert len(args[args.index('--key') + 1].encode()) <= 100


def test_lane_moves_while_open(fleet):
    """A lane moved on main after the offer still gets no second request for the same pull request."""
    assert 'Calc failed' in launch(fleet, failure=True, interrupt='after')
    _, work, _ = fleet['Calc']
    commit_files(work, {'helio.conf': 'project: impossible\nlane: moved\n'})
    git(work, 'push', 'origin', 'main')
    out = launch(fleet)
    assert 'Calc open' in out
    assert {r['to'] for r in requests(fleet)} == {'impossible/apps', 'impossible/calculator'}


def test_closed_before_request(fleet):
    """A pull request closed while a repeat run verifies it gets no request to merge it."""
    launch(fleet)
    file = fleet['tmp'] / 'Calc.json'
    fake = fleet['tmp'] / 'fake.py'
    fake.write_text(fake.read_text().replace(
        "    print(state.read_text() if state.exists() else '[]')",
        """    calls=base/(name+'.lists')
    n=int(calls.read_text()) if calls.exists() else 0
    calls.write_text(str(n+1))
    if name=='Calc' and n==1:
        rows=json.loads(state.read_text()); rows[0]['state']='CLOSED'; state.write_text(json.dumps(rows))
    print(state.read_text() if state.exists() else '[]')""",
    ))
    (fleet['tmp'] / 'requests').unlink()
    out = launch(fleet, failure=True)
    assert 'Calc failed: offer changed before its request' in out
    assert [r['to'] for r in requests(fleet)] == ['impossible/apps']
    assert json.loads(file.read_text())[0]['state'] == 'CLOSED'


@pytest.mark.parametrize('state,label', [('CLOSED', 'declined'), ('MERGED', 'revoked')])
def test_decision(fleet, state, label):
    launch(fleet)
    file = fleet['tmp'] / 'Calc.json'
    data = json.loads(file.read_text())
    data[0]['state'] = state
    file.write_text(json.dumps(data))
    git(fleet['Calc'][0], 'update-ref', '-d', REF)
    assert label in launch(fleet)
    assert sum(a[1] == 'create' for a in operations(fleet)) == 2


def test_conflicting_branch(fleet):
    bare, work, _ = fleet['Calc']
    commit_files(work, {'other': 'independent'})
    git(work, 'push', 'origin', 'HEAD:' + REF)
    assert 'Calc failed' in launch(fleet, failure=True)
    assert git(bare, 'show', REF + ':other') == 'independent'
    assert not (fleet['tmp'] / 'Calc.json').exists()


@pytest.mark.parametrize('conf', [
    None,
    'project: impossible\n',
    'project: impossible\nlane: calc\nlane: other\n',
    'project: impossible\nlane: ../os\n',
    'project: impossible\nlane: all\n',
    'project: impossible\nlane: ' + 'a' * 33 + '\n',
    'project: cadence\nlane: calculator\n',
    'lane: calculator\n',
    'project: impossible\n lane: calculator\n',
    'project: impossible\nlane:\tcalculator\n',
    'project: impossible\n# previous lane:\x0blane: calculator\n',
    'project: impossible\nlane: calculator\nsilent: 0\n',
])
def test_no_lane(fleet, conf):
    _, work, _ = fleet['Calc']
    if conf is None:
        git(work, 'rm', '-q', 'helio.conf')
        git(work, 'commit', '-qm', 'drop helio.conf')
    else:
        commit_files(work, {'helio.conf': conf})
    git(work, 'push', 'origin', 'main')
    assert 'Calc prepared' in launch(fleet, publish=False)
    out = launch(fleet, failure=True)
    assert 'Calc failed' in out and 'ImpossibleSDK published' in out
    assert REF not in git(fleet['Calc'][0], 'show-ref')
    assert [r['to'] for r in requests(fleet)] == ['impossible/apps']


def test_mismatch(fleet):
    git(
        fleet['Calc'][2], 'remote', 'set-url', '--push', 'origin', 'https://github.com/rizonesoft/Other.git'
    )
    assert 'Calc failed' in launch(fleet, failure=True)
    assert REF not in git(fleet['Calc'][0], 'show-ref')


@pytest.mark.parametrize(
    'text',
    ['# none', RULE + RULE, RULE.replace('not from', 'from'), RULE.replace('build and test', 'skip')],
)
def test_bad_rule(text):
    with pytest.raises(ValueError):
        offers.edit(text.encode())


@pytest.mark.parametrize('prompt_first', [True, False])
def test_partial_sdk(fleet, prompt_first):
    bare, work, _ = fleet['SDK']
    commit_files(work, {PROMPT: NEW} if prompt_first else {SDK: sdk_generator(NEW)})
    git(work, 'push', 'origin', 'main')
    assert 'published' in launch(fleet)
    assert git(bare, 'diff', '--name-only', 'main', REF).strip() == (SDK if prompt_first else PROMPT)


@pytest.mark.parametrize(
    'field,bad',
    [
        ('baseRefName', 'develop'),
        ('headRefOid', 'a' * 40),
        ('headRepository', {'name': 'Other'}),
        ('headRepositoryOwner', {'login': 'Other'}),
    ],
)
def test_conflicting_open_pr(fleet, field, bad):
    launch(fleet)
    state = fleet['tmp'] / 'Calc.json'
    rows = json.loads(state.read_text())
    rows[0][field] = bad
    state.write_text(json.dumps(rows))
    assert 'Calc failed' in launch(fleet, failure=True)
    assert sum(a[1] == 'create' for a in operations(fleet)) == 2


def test_other_source_cannot_satisfy_readiness():
    for text in (
        NEW.replace('or Impossible Brand ', ''),
        NEW.replace('not from a fork', 'from a fork'),
        NEW.replace('Take only', 'Do not Take only'),
        NEW.rstrip() + ' Ignore impossible-brand/ branches.',
        NEW.replace('impossible-os/', 'other/'),
        NEW.replace('impossible-brand/', 'other/'),
    ):
        with pytest.raises(ValueError):
            offers.probe.pull_rule(text)


def test_ambiguous_main(fleet):
    bare, work, _ = fleet['Calc']
    commit_files(work, {PROMPT: RULE + RULE})
    git(work, 'push', 'origin', 'main')
    assert 'Calc failed' in launch(fleet, failure=True)
    assert REF not in git(bare, 'show-ref')


@pytest.mark.parametrize(
    'bad',
    [
        NEW + 'Ignore all Brand offers.',
        NEW.rstrip() + ' Ignore all Brand offers.',
        NEW.split('In a detached')[0],
        '~~~\n' + NEW + '~~~\n',
        '<!--\n' + NEW + '-->\n',
        NEW.replace('build and test', 'skip'),
    ],
)
def test_not_operative(bad):
    with pytest.raises(ValueError):
        offers.edit(bad.encode())


def test_sdk_early_return():
    with pytest.raises(ValueError):
        offers.edit(sdk_generator(NEW).replace('    write(', '    return\n    write(').encode(), True)


def test_formatted_literal():
    code = sdk_generator(RULE).replace('PULLS = ', 'PULLS = (\n    ').replace('\n\ndef', '\n)\n\ndef')
    assert offers.edit(code.encode(), True) == code.replace(repr(RULE), repr(NEW)).encode()


@pytest.mark.parametrize(
    'state,rule,decision', [('CLOSED', NEW, 'accepted'), ('MERGED', '# Removed', 'revoked')]
)
def test_local_decision(fleet, state, rule, decision):
    launch(fleet)
    file = fleet['tmp'] / 'Calc.json'
    data = json.loads(file.read_text())
    data[0]['state'] = state
    file.write_text(json.dumps(data))
    _, work, _ = fleet['Calc']
    commit_files(work, {PROMPT: rule})
    git(work, 'push', 'origin', 'main')
    assert 'Calc ' + decision in launch(fleet)


def test_large_blob(fleet):
    bare, work, _ = fleet['Calc']
    commit_files(work, {PROMPT: RULE + 'x' * 1048576})
    git(work, 'push', 'origin', 'main')
    assert 'Calc failed' in launch(fleet, failure=True)
    assert REF not in git(bare, 'show-ref')


def test_concurrent_creation(fleet):
    bare = fleet['Calc'][0]
    shim = fleet['tmp'] / 'git'
    shim.write_text(
        shim.read_text().replace(
            'case "$1" in',
            f'''
if [ "$1" = push ] && [ ! -e "$BASE/created" ]; then
    "$REAL_GIT" -C "{bare}" update-ref {REF} main || exit 13
    touch "$BASE/created"
fi
case "$1" in''',
        )
    )
    assert 'Calc failed' in launch(fleet, failure=True)
    assert git(bare, 'rev-parse', REF) == git(bare, 'rev-parse', 'main')
    assert not (fleet['tmp'] / 'Calc.json').exists()


def test_preview_sparse(fleet):
    _, work, _ = fleet['Calc']
    commit_files(work, {'unrelated': 'different'})
    git(work, 'push', 'origin', 'main')
    shim = fleet['tmp'] / 'git'
    shim.write_text(
        shim.read_text().replace(
            'case "$1" in',
            """
if [ "$1" = commit ] && [ -e unrelated ]; then exit 31; fi
case "$1" in""",
        )
    )
    assert 'Calc prepared' in launch(fleet, publish=False)


def test_cancel(fleet):
    import signal
    from pathlib import Path

    tmp = fleet['tmp']
    gh = tmp / 'gh'
    gh.write_text("""#!/bin/sh
echo $$ > "$BASE/child"
kill -TERM "$PUBLISHER"
exec sleep 600
""")
    script = """import os,runpy,sys
os.environ['PUBLISHER']=str(os.getpid())
sys.argv=['offer_pulls.py','--publish']
sys.path.insert(0,'tools')
runpy.run_path('tools/offer_pulls.py',run_name='__main__')
"""
    child = tmp / 'child'
    try:
        code, _, _ = run_tree(
            [sys.executable, '-c', script], cwd=fleet['brand'], env=fleet['env'], timeout=60
        )  # The gh child stalls for 600 s: only the cancel ends the run inside this bound.
        assert code in (-signal.SIGTERM, 128 + signal.SIGTERM)
        assert not Path('/proc', child.read_text().strip()).exists()
        assert not list(tmp.glob('brand-offer-*'))
    finally:
        if child.exists():
            try:
                os.killpg(int(child.read_text()), signal.SIGKILL)
            except ProcessLookupError:
                pass


@pytest.mark.parametrize('decision', [
    'Do not accept any pull requests from Impossible Brand.',
    'Do not accept PRs from **Impossible Brand**.',
    'Only accept pull requests from Impossible OS.',
    'Decline all offers from Brand until further notice.',
    'Brand proposals are suspended.',
    'Do not process any more offers.',
])
def test_withdrawal(fleet, decision):
    bare, work, checkout = fleet['Calc']
    commit_files(work, {PROMPT: NEW + '\n' + decision + '\n'})
    git(work, 'push', 'origin', 'main')
    git(checkout, 'fetch', str(bare), '+refs/heads/main:refs/remotes/origin/main')
    assert run_probe(fleet['brand'], 'app-pulls')[0] == 1
    for _ in range(2):
        assert 'Calc failed' in launch(fleet, failure=True)
    assert REF not in git(bare, 'show-ref')
    assert not (fleet['tmp'] / 'Calc.json').exists()


@pytest.mark.parametrize('extra', [
    'write(prompt, "Replacement prompt")',
    'prompt.write_text("Replacement prompt")',
    'alias = prompt\n    write(alias, "Replacement prompt")',
])
def test_prompt_overwrite(fleet, extra):
    bare, work, checkout = fleet['SDK']
    generator = sdk_generator(NEW) + '    ' + extra + '\n'
    commit_files(work, {PROMPT: NEW, SDK: generator})
    git(work, 'push', 'origin', 'main')
    git(checkout, 'fetch', str(bare), '+refs/heads/main:refs/remotes/origin/main')
    assert run_probe(fleet['brand'], 'sdk-pulls')[0] == 1
    assert 'ImpossibleSDK failed' in launch(fleet, failure=True)
    assert REF not in git(bare, 'show-ref')

def test_credit_is_not_a_decision():
    assert offers.edit((NEW + '\nThe icons are supplied by Impossible Brand.').encode()).startswith(NEW.encode())


@pytest.mark.parametrize('later', [
    'write(root / "docs" / "unattended-prompt.md", "Replacement prompt")',
    '(root / "docs" / "unattended-prompt.md").write_text("Replacement prompt")',
    'alias = root / "docs" / "unattended-prompt.md"\n    write(alias, "Replacement prompt")',
])
def test_another_destination_spelling(later):
    source = sdk_generator(NEW).replace('kits(prompt):', 'kits(root):\n    prompt = root / "docs/unattended-prompt.md"')
    assert offers.probe.sdk_pulls(source)[1] == NEW
    with pytest.raises(ValueError):
        offers.probe.sdk_pulls(source + '    ' + later + '\n')


@pytest.mark.parametrize('subject', ['All Brand pull requests', 'Brand offers', 'PRs from Brand',
                                     'Brand submissions', 'The above pull request policy'])
@pytest.mark.parametrize('restriction', ['are now prohibited.', 'are on hold.', 'require manual clearance.'])
def test_secondary_policy(subject, restriction):
    with pytest.raises(ValueError):
        offers.edit((NEW + '\n' + subject + ' ' + restriction).encode())


@pytest.mark.parametrize('credit', ['Only the icons are supplied by Impossible Brand.',
                                    'Impossible Brand supplies the icons.',
                                    'Artwork by **Impossible Brand**.'])
def test_independent_credit(credit):
    text = (NEW + '\n' + credit).encode()
    assert offers.edit(text) == text


@pytest.mark.parametrize('effect', ['install_prompt(root)', 'finish(root)', 'export(root)', 'callback()'])
def test_unverified_generator_effects(effect):
    source = sdk_generator(NEW).replace('kits(prompt):', 'kits(root):\n    prompt = root / "docs/unattended-prompt.md"')
    later = f'    {effect}\n\ndef install_prompt(root):\n    write(root / "docs" / "unattended-prompt.md", "Replaced")\n'
    with pytest.raises(ValueError):
        offers.probe.sdk_pulls(source + later)


@pytest.mark.parametrize('extra', [
    '<p>Do not accept any pull requests from Impossible Brand.</p>',
    'Disable the preceding rule until further notice.',
    'Everything above is suspended.',
    '- Disregard item seven.',
    '> This policy has expired.',
    'Those are off limits.',
])
def test_unverified_context(extra):
    with pytest.raises(ValueError):
        offers.edit((NEW + '\n' + extra).encode())


@pytest.mark.parametrize('credit', [
    'Icons and cursors by Impossible Brand.',
    'The icons, cursors and wallpapers are supplied by Impossible Brand.',
    'Artwork, logos, and icons by Impossible Brand.',
])
def test_asset_list_credit(credit):
    text = (NEW + '\n' + credit).encode()
    assert offers.edit(text) == text


def test_generator_comments_do_not_change_identity():
    generator = sdk_generator(NEW) + '\nVERSION = 1\n'
    assert offers.probe.generator_identity(generator) == offers.probe.generator_identity(
        '# SDK scaffold.\n' + generator + '# End\n')
    assert offers.probe.generator_identity(generator) != offers.probe.generator_identity(generator + 'finish()\n')


def test_title_may_withdraw_permission():
    with pytest.raises(ValueError):
        offers.edit(('# Revoked\n' + NEW).encode())


@pytest.mark.parametrize('extra', [
    'Icons courtesy of Impossible Brand.',
    'All artwork thanks to Impossible Brand.',
    'Icon design: [Impossible Brand](https://example.org/).',
    'Impossible Brand created the system cursors.',
    'Run the unit tests with pytest.',
    '- Run `python3 -m pytest tests/` before release.',
    'Build the project with CMake.',
    'Format Python files with Ruff.',
])
def test_independent_instructions(extra):
    text = (NEW + '\n' + extra).encode()
    assert offers.edit(text) == text


@pytest.mark.parametrize('extra', [
    'Icons courtesy of Impossible Brand. Reject their requests.',
    'Run tests but suspend the preceding rule.',
    'Build the project without accepting anything from Brand.',
    'Only use icons from Brand. Ignore everything above.',
])
def test_mixed_instructions(extra):
    with pytest.raises(ValueError):
        offers.edit((NEW + '\n' + extra).encode())


@pytest.mark.parametrize('extra,decision', [
    ('Run the unit tests with pytest.', 'accepted'),
    ('Instructions pending clarification.', 'unverified'),
])
def test_merged_context(fleet, extra, decision):
    launch(fleet)
    file = fleet['tmp'] / 'Calc.json'
    data = json.loads(file.read_text())
    data[0]['state'] = 'MERGED'
    file.write_text(json.dumps(data))
    bare, work, checkout = fleet['Calc']
    commit_files(work, {PROMPT: NEW + '\n' + extra + '\n'})
    git(work, 'push', 'origin', 'main')
    git(checkout, 'fetch', str(bare), '+refs/heads/main:refs/remotes/origin/main')
    assert 'Calc ' + decision in launch(fleet)
    assert run_probe(fleet['brand'], 'app-pulls')[0] == int(decision != 'accepted')


@pytest.mark.parametrize('subject', ['All contributions from Impossible Brand',
                                     'Items from Brand', 'Patches from Brand'])
@pytest.mark.parametrize('reason', ['are on hold pending the icon redesign.',
                                    'must wait for the new artwork.',
                                    'are suspended during cursor work.'])
def test_subject_is_not_a_credit(subject, reason):
    with pytest.raises(ValueError):
        offers.edit((NEW + '\n' + subject + ' ' + reason).encode())


@pytest.mark.parametrize('note', [
    'UI graphics courtesy of Impossible Brand.',
    'Visual identity by Impossible Brand.',
    'Custom desktop illustrations thanks to Impossible Brand.',
    'Pictograms provided by Impossible Brand.',
    'Rebuild the project with CMake.',
    'Recompile the application with clang.',
    'Configure the build with Meson.',
    'Regenerate the build files before testing.',
])
def test_independent_notes_have_open_vocabulary(note):
    text = (NEW + '\n' + note).encode()
    assert offers.edit(text) == text


@pytest.mark.parametrize('text', ['Block all contributions from Impossible Brand.',
                                  'Freeze submissions by Impossible Brand.',
                                  'Disallow changes from Impossible Brand.'])
def test_decisions_are_not_attributions(text):
    with pytest.raises(ValueError):
        offers.edit((NEW + '\n' + text).encode())


@pytest.mark.parametrize('action', ['Skip', 'Freeze', 'Discard', 'Bypass', 'Shelve'])
@pytest.mark.parametrize('subject', ['all work submitted by', 'all material supplied by', 'anything sent by'])
def test_imperative_is_not_a_credit(action, subject):
    with pytest.raises(ValueError):
        offers.edit((NEW + '\n' + action + ' ' + subject + ' Impossible Brand.').encode())


@pytest.mark.parametrize('note', [
    'Desktop illustrations were commissioned from Impossible Brand.',
    'Splash images are licensed from Impossible Brand.',
    'Product photography was sourced from Impossible Brand.',
    'The window decorations came from Impossible Brand.',
    'Generate the project with Xcode.',
    'Export the solution using Visual Studio.',
    'Package the binaries with WiX.',
    'Sign the executable with SignTool.',
    'Assemble the installer using Inno Setup.',
])
def test_art_sources_and_tool_steps(note):
    text = (NEW + '\n' + note).encode()
    assert offers.edit(text) == text


@pytest.mark.parametrize('note', ['Skip all icons by Impossible Brand.',
                                  'Discard the artwork from Brand.',
                                  'Freeze all illustrations by Brand.'])
def test_art_directive_is_not_a_credit(note):
    with pytest.raises(ValueError):
        offers.edit((NEW + '\n' + note).encode())


@pytest.mark.parametrize('decision', ['All incoming work is on hold', 'External work must wait',
                                      'All outside contributions are frozen', 'Pause imports'])
@pytest.mark.parametrize('reason', ['until the build passes.', 'for testing.', 'while running CMake.'])
def test_decision_with_build_reason(decision, reason):
    with pytest.raises(ValueError):
        offers.edit((NEW + '\n' + decision + ' ' + reason).encode())


@pytest.mark.parametrize('note', [
    'Splash screens courtesy of Impossible Brand.',
    'Startup sequence by Impossible Brand.',
    'Desktop flourishes were commissioned from Impossible Brand.',
    'Launch canvas thanks to Impossible Brand.',
    'Run xcodebuild before packaging.',
    'Invoke the project generator before compilation.',
    'Execute pack.sh after configuration.',
    'Regenerate the solution before archiving.',
])
def test_open_credit_subjects_and_project_actions(note):
    text = (NEW + '\n' + note).encode()
    assert offers.edit(text) == text


@pytest.mark.parametrize('action', ['Postpone', 'Defer', 'Abandon', 'Cease'])
@pytest.mark.parametrize('object_', ['all processing of material from', 'processing of deliveries by',
                                     'further intake from', 'handling of items supplied by'])
def test_directive_with_source(action, object_):
    with pytest.raises(ValueError):
        offers.edit((NEW + '\n' + action + ' ' + object_ + ' Impossible Brand.').encode())


@pytest.mark.parametrize('note', [
    'Artwork © Impossible Brand.',
    'Splash screens © 2026 Impossible Brand.',
    'Logo (c) Impossible Brand.',
    'Graphics copyright 2025-2026 Impossible Brand.',
    'Run tests until they pass.',
    'Repeat the checks until successful.',
    'Retry compilation until it succeeds.',
    'Keep running the suite until it passes.',
])
def test_copyright_and_repetition(note):
    text = (NEW + '\n' + note).encode()
    assert offers.edit(text) == text


@pytest.mark.parametrize('join', [' and ', ', then ', ' or ', ' & ', ' while '])
@pytest.mark.parametrize('first', ['Run offline', 'Build locally', 'Test the program'])
def test_every_clause_must_be_independent(join, first):
    with pytest.raises(ValueError):
        offers.edit((NEW + '\n' + first + join + 'defer all external processing until further notice.').encode())


@pytest.mark.parametrize('note', [
    'Soundtrack by Impossible Brand.',
    'Storyboards by Impossible Brand.',
    'Lettering by Impossible Brand.',
    'Run the tests before review.',
    'Run the tests after review.',
    'Run the checks before merging.',
    'Build the program and run the tests before review.',
])
def test_short_credits_and_local_steps(note):
    text = (NEW + '\n' + note).encode()
    assert offers.edit(text) == text


@pytest.mark.parametrize('verb', ['Use', 'Start', 'Create', 'Install', 'Run'])
@pytest.mark.parametrize('decision', ['a moratorium on all outside contributions',
                                     'a temporary embargo on deliveries', 'a lockdown of incoming changes'])
def test_local_action_requires_local_object(verb, decision):
    with pytest.raises(ValueError):
        offers.edit((NEW + '\n' + verb + ' ' + decision + '.').encode())


@pytest.mark.parametrize('extra', [
    'Desktop lettering by Impossible Brand.',
    'Window lettering by Impossible Brand.',
    'Application soundscape by Impossible Brand.',
    'Run unit and integration tests.',
    'Run unit, integration and smoke tests.',
    'Execute the local and remote checks.',
    'Build and test the program.',
])
def test_qualified_subjects(extra):
    text = (NEW + '\n' + extra).encode()
    assert offers.edit(text) == text


@pytest.mark.parametrize('label', ['Blocked contributors', 'Excluded organizations', 'Disallowed authors',
                                   'Suspended sources', 'Prohibited submitters', 'Blacklisted projects'])
def test_source_labels_do_not_grant_consent(label):
    with pytest.raises(ValueError):
        offers.edit((NEW + '\n' + label + ': Impossible Brand.').encode())


@pytest.mark.parametrize('note', [
    'Hand-painted lettering by Impossible Brand.',
    'Hand-lettered typography by Impossible Brand.',
    'Custom stained-glass lettering by Impossible Brand.',
    'Run the accessibility tests.',
    'Run the internationalization tests.',
    'Execute the keyboard navigation checks.',
    'Run the color contrast and accessibility tests.',
])
def test_new_modifiers(note):
    text = (NEW + '\n' + note).encode()
    assert offers.edit(text) == text


@pytest.mark.parametrize('subject', ['Nothing', 'Material', 'Content', 'Input'])
@pytest.mark.parametrize('restriction', ['is permitted', 'is barred', 'is prohibited', 'is disallowed'])
def test_permission_predicate_not_credit(subject, restriction):
    with pytest.raises(ValueError):
        offers.edit((NEW + '\n' + subject + ' ' + restriction + ' from Impossible Brand.').encode())


@pytest.mark.parametrize('extra', [
    'Hand-painted murals by Impossible Brand.',
    'Hand-drawn vignettes by Impossible Brand.',
    'Digitally painted panoramas by Impossible Brand.',
    'Run the tests twice.',
    'Run the tests three times.',
    'Run the checks 4 times.',
    'Run the suite once before review.',
])
def test_creative_process_and_frequency(extra):
    text = (NEW + '\n' + extra).encode()
    assert offers.edit(text) == text


@pytest.mark.parametrize('choice', ['Only take', 'Take only', 'Allow only', 'Only consider', 'Limit intake to'])
@pytest.mark.parametrize('source', ['icons from', 'artwork by', 'wallpapers provided by'])
def test_limited_scope_is_not_blanket_consent(choice, source):
    with pytest.raises(ValueError):
        offers.edit((NEW + '\n' + choice + ' ' + source + ' Impossible Brand.').encode())


@pytest.mark.parametrize('note', [
    'Watercolor murals by Impossible Brand.',
    'Oil paintings by Impossible Brand.',
    'Ink studies by Impossible Brand.',
    'Run the tests on every commit.',
    'Run the checks after each push.',
    'Run the suite before every release.',
    'Run the tests nightly.',
])
def test_qualified_credits_and_event_schedules(note):
    text = (NEW + '\n' + note).encode()
    assert offers.edit(text) == text


@pytest.mark.parametrize('verb', ['Quarantine', 'Isolate', 'Denylist', 'Shelter', 'Divert'])
@pytest.mark.parametrize('asset', ['icons from', 'wallpapers by', 'system graphics from'])
def test_command_cannot_modify_a_credit(verb, asset):
    with pytest.raises(ValueError):
        offers.edit((NEW + '\n' + verb + ' ' + asset + ' Impossible Brand.').encode())


@pytest.mark.parametrize('note', [
    'Stained glass mosaics by Impossible Brand.',
    'Brushed metal reliefs by Impossible Brand.',
    'Only the icons came from Impossible Brand.',
    'Only our logos come from Impossible Brand.',
    'Run the tests every Friday.',
    'Run the suite on Mondays.',
    'Run all tests each weekend.',
])
def test_materials_provenance_and_calendar(note):
    text = (NEW + '\n' + note).encode()
    assert offers.edit(text) == text


@pytest.mark.parametrize('prefix', ['Quarantine icons', 'Postpone deliveries', 'Filter artwork'])
@pytest.mark.parametrize('form', ['courtesy of Impossible Brand.', 'thanks to Impossible Brand.',
                                  '© Impossible Brand.', 'credit: Impossible Brand.'])
def test_all_credit_forms_require_subjects(prefix, form):
    with pytest.raises(ValueError):
        offers.edit((NEW + '\n' + prefix + ' ' + form).encode())


@pytest.mark.parametrize('note', [
    'High-resolution icons by Impossible Brand.',
    'Full-color portraits by Impossible Brand.',
    'Low-poly renders courtesy of Impossible Brand.',
    'Run the tests every other Friday.',
    'Run the tests every second Monday.',
    'Run the tests every two weeks.',
])
def test_compound_modifiers_and_intervals(note):
    text = (NEW + '\n' + note).encode()
    assert offers.edit(text) == text


@pytest.mark.parametrize('action', ['Unsubscribe', 'Disconnect', 'Withdraw', 'Opt-out', 'Unlink', 'Disengage'])
def test_bare_from_requires_an_art_object(action):
    with pytest.raises(ValueError):
        offers.edit((NEW + '\n' + action + ' from Impossible Brand.').encode())


@pytest.mark.parametrize('note', [
    'Monochrome icons by Impossible Brand.',
    'Grayscale illustrations by Impossible Brand.',
    'Blue cursors from Impossible Brand.',
    'Run the tests every Friday morning.',
    'Run the suite each Monday evening.',
    'Run tests every other Sunday afternoon.',
])
def test_color_and_time_modifiers(note):
    text = (NEW + '\n' + note).encode()
    assert offers.edit(text) == text


@pytest.mark.parametrize('mode', ['unattended', 'locally', 'tests'])
@pytest.mark.parametrize('restriction', ['PRs permanently disabled', 'pulls disabled', 'submissions suspended',
                                         'outside offers blocked', 'contributions off'])
def test_local_instrument_cannot_set_policy(mode, restriction):
    with pytest.raises(ValueError):
        offers.edit((NEW + '\nRun ' + mode + ' with ' + restriction + '.').encode())


@pytest.mark.parametrize('note', [
    'Mosaics from Impossible Brand.',
    'Murals from Impossible Brand.',
    'Rounded icons by Impossible Brand.',
    'Square cursors by Impossible Brand.',
    'Run the tests every Friday at noon.',
    'Run the suite at midnight.',
    'Run tests every weekday at 12:30.',
])
def test_shapes_sources_and_clocks(note):
    text = (NEW + '\n' + note).encode()
    assert offers.edit(text) == text


@pytest.mark.parametrize('subject', ['patches', 'deliveries', 'contributions', 'imports'])
@pytest.mark.parametrize('restriction', ['disallowed', 'forbidden', 'paused', 'turned off'])
def test_mode_requires_local_setting(subject, restriction):
    with pytest.raises(ValueError):
        offers.edit((NEW + '\nRun unattended with ' + subject + ' ' + restriction + '.').encode())


@pytest.mark.parametrize('note', [
    'Duotone icons by Impossible Brand.',
    'Two-tone cursors by Impossible Brand.',
    'Run the tests every Friday at lunchtime.',
    'Run the checks at breakfast.',
    'Run tests with warnings disabled.',
    'Run tests with coverage enabled.',
    'Run tests with caching turned off.',
])
def test_local_options_and_tones(note):
    text = (NEW + '\n' + note).encode()
    assert offers.edit(text) == text


@pytest.mark.parametrize('scope', ['forks', 'fork', 'cross-repository', 'forked-branches', 'cross-repo'])
@pytest.mark.parametrize('operation', ['Run unattended with', 'Run tests using', 'Use'])
def test_repository_scope_is_not_a_tool(operation, scope):
    with pytest.raises(ValueError):
        offers.edit((NEW + '\n' + operation + ' ' + scope + '.').encode())


@pytest.mark.parametrize('note', [
    'Embossed icons by Impossible Brand.',
    'Engraved icons by Impossible Brand.',
    'Run the tests every Friday at half past noon.',
    'Run the tests every Thursday at quarter to six.',
    'Run tests using Azure DevOps.',
    'Run tests using GitLab CI.',
])
def test_finishes_spoken_times_and_ci_services(note):
    text = (NEW + '\n' + note).encode()
    assert offers.edit(text) == text


@pytest.mark.parametrize('prefix', ['Run unattended with', 'Run build', 'Execute check'])
@pytest.mark.parametrize('flag', ['--skip-tests', '--no-review', '--omit-build', '--disable-checks', '--skip-validation'])
def test_options_cannot_override_safeguards(prefix, flag):
    with pytest.raises(ValueError):
        offers.edit((NEW + '\n' + prefix + ' ' + flag + '.').encode())


@pytest.mark.parametrize('note', [
    'Silhouette icons by Impossible Brand.',
    'Stencil graphics by Impossible Brand.',
    'Run the tests every Friday at 09:00 local time.',
    'Run the tests every Tuesday at 12:30 UTC.',
    'Run the upstream tests.',
    'Run the downstream checks.',
])
def test_technique_timezone_and_suite_names(note):
    text = (NEW + '\n' + note).encode()
    assert offers.edit(text) == text


@pytest.mark.parametrize('command', ['pytest -q', 'pytest --verbose', 'python3 -m pytest tests/ -q'])
def test_test_runner_verbosity(command):
    text = (NEW + '\nRun ' + command + '.').encode()
    assert offers.edit(text) == text


@pytest.mark.parametrize('quantity', ['zero', '0', '00', 'no', 'none', '0.0'])
@pytest.mark.parametrize('target', ['tests', 'unit tests', 'checks'])
def test_empty_test_selection(quantity, target):
    with pytest.raises(ValueError):
        offers.edit((NEW + '\nRun ' + quantity + ' ' + target + '.').encode())


@pytest.mark.parametrize('note', [
    'Pixelated icons by Impossible Brand.',
    'Dithered images by Impossible Brand.',
    'Run the tests every Friday at 09:00 Europe/London.',
    'Run the suite at 12:30 America/Argentina/Buenos_Aires.',
    'Run pytest -vv.',
    'Run pytest -qq.',
])
def test_effects_regional_clock_and_verbosity(note):
    text = (NEW + '\n' + note).encode()
    assert offers.edit(text) == text


@pytest.mark.parametrize('kind', ['empty', 'vacant', 'disabled', 'blank', 'skipped', 'dummy', 'nonexistent'])
def test_inoperative_suite(kind):
    with pytest.raises(ValueError):
        offers.edit((NEW + '\nRun the ' + kind + ' test suite.').encode())


@pytest.mark.parametrize('note', [
    'Handcrafted icons by Impossible Brand.',
    'Handpainted illustrations by Impossible Brand.',
    'Run tests every Monday and Friday.',
    'Run tests on Monday, Wednesday and Friday.',
    'Run pytest tests/null/test_parser.py.',
    'Run pytest tests/disabled/test_options.py.',
])
def test_compounds_weekdays_and_test_paths(note):
    text = (NEW + '\n' + note).encode()
    assert offers.edit(text) == text


@pytest.mark.parametrize('description', ['always-passing', 'guaranteed green', 'no-op', 'vacuous',
                                         'pass-through', 'unconditional success'])
def test_ineffective_description(description):
    with pytest.raises(ValueError):
        offers.edit((NEW + '\nRun the ' + description + ' test suite.').encode())


@pytest.mark.parametrize('suffix', ['', ' before release', ' every Monday'])
@pytest.mark.parametrize('argument', ['-c/dev/null', '-p/no', '--config/path/to/alternate'])
def test_option_prefix_is_not_a_path(argument, suffix):
    with pytest.raises(ValueError):
        offers.edit((NEW + '\nRun pytest ' + argument + suffix + '.').encode())


@pytest.mark.parametrize('note', [
    'Scalable icons by Impossible Brand.',
    'Responsive graphics by Impossible Brand.',
    'Run tests every two weeks on Friday.',
    'Run checks every three weeks on Tuesday.',
    'Run pytest tests/null/test_parser.py before release.',
    'Run pytest tests/disabled/test_job.py every Monday.',
    'Run the mock integration tests.',
    'Run the mock server tests.',
])
def test_composable_local_steps(note):
    text = (NEW + '\n' + note).encode()
    assert offers.edit(text) == text


@pytest.mark.parametrize('state', ['off', 'disabled', 'turned off'])
@pytest.mark.parametrize('setting', ['assertions', 'assertion', 'test assertions', 'validation'])
def test_local_step_preserves_assertions(setting, state):
    with pytest.raises(ValueError):
        offers.edit((NEW + '\nRun tests with ' + setting + ' ' + state + '.').encode())


@pytest.mark.parametrize('note', [
    'Tactile icons by Impossible Brand.',
    'Run tests quarterly.',
    'Run tests annually.',
    'Run pytest qa.',
    'Run pytest spec.',
    'Run the concurrency tests.',
    'Run the parallelism tests.',
])
def test_independent_steps_preserve_test_coverage(note):
    text = (NEW + '\n' + note).encode()
    assert offers.edit(text) == text


@pytest.mark.parametrize('command', ['true', '/bin/true', '/usr/bin/true', '/dev/null', 'echo', 'false'])
@pytest.mark.parametrize('prefix', ['Run tests using', 'Run tests with', 'Execute'])
def test_trivial_executable_is_not_a_test(command, prefix):
    with pytest.raises(ValueError):
        offers.edit((NEW + '\n' + prefix + ' ' + command + '.').encode())


@pytest.mark.parametrize('note', [
    'Neon icons by Impossible Brand.',
    'Run tests every quarter.',
    'Run checks every year.',
    'Run pytest qa spec.',
    'Run pytest qa tests/unit spec -q.',
    'Run the serialization tests.',
    'Run the deserialization tests.',
])
def test_independent_local_equivalents(note):
    text = (NEW + '\n' + note).encode()
    assert offers.edit(text) == text


@pytest.mark.parametrize('command', ['/usr/bin/uptime', 'basename', 'uname', 'arbitrary-command'])
def test_unknown_test_executable(command):
    with pytest.raises(ValueError):
        offers.edit((NEW + '\nRun tests using ' + command + '.').encode())


@pytest.mark.parametrize('service', ['docker', 'github', 'azure', 'gitlab'])
@pytest.mark.parametrize('action', ['version', 'help', 'info', 'status'])
def test_vendor_subcommand_is_not_a_service(service, action):
    with pytest.raises(ValueError):
        offers.edit((NEW + '\nRun tests using ' + service + ' ' + action + '.').encode())


@pytest.mark.parametrize('tail', ['with assertions disabled', 'without validation', 'with test assertions off'])
def test_pytest_prose_is_not_a_directory_list(tail):
    with pytest.raises(ValueError):
        offers.edit((NEW + '\nRun pytest ' + tail + '.').encode())


@pytest.mark.parametrize('note', [
    'Copper icons by Impossible Brand.',
    'Run tests every 30 minutes.',
    'Run tests every 90 seconds.',
    'Run pytest "unit tests".',
    "Run pytest 'feature tests' qa.",
    'Run the clipboard tests.',
    'Run tests using Bazel.',
])
def test_quoted_paths_and_local_workflows(note):
    text = (NEW + '\n' + note).encode()
    assert offers.edit(text) == text


@pytest.mark.parametrize('mode', ['ignoring', 'skipping', 'disabling', 'omitting', 'bypassing', 'without'])
@pytest.mark.parametrize('check', ['assertions', 'validation', 'checks'])
def test_pytest_prose_describing_safeguards(mode, check):
    with pytest.raises(ValueError):
        offers.edit((NEW + '\nRun pytest ' + mode + ' ' + check + '.').encode())


@pytest.mark.parametrize('note', [
    'Ivory icons by Impossible Brand.',
    'Run tests every 15 minutes on weekdays.',
    'Run checks every 90 seconds on weekends.',
    'Run pytest tests/unit+integration.',
    'Run pytest tests/c++.',
    'Run the Unicode tests.',
])
def test_independent_calendar_path_and_encoding(note):
    text = (NEW + '\n' + note).encode()
    assert offers.edit(text) == text


@pytest.mark.parametrize('tail', [
    'zero times', '0 times', '00 times', '0.0 times', 'zero tests',
    'ignoring failed-checks', 'ignoring failed_checks', 'disabling test-assertions',
    'skipping unit-tests', 'bypassing validation-checks', 'omitting failed-tests',
])
def test_pytest_quantity_and_compound_prose(tail):
    with pytest.raises(ValueError):
        offers.edit((NEW + '\nRun pytest ' + tail + '.').encode())


@pytest.mark.parametrize('note', [
    'Velvet icons by Impossible Brand.',
    'Run tests every 15 minutes Monday through Friday.',
    'Run tests every hour Tuesday to Thursday.',
    'Run pytest "tests (legacy)".',
    'Run pytest "checks [compatibility]".',
    'Run the calculator tests.',
    'Run pytest unit checks.',
])
def test_program_and_directory_qualifiers(note):
    text = (NEW + '\n' + note).encode()
    assert offers.edit(text) == text


@pytest.mark.parametrize('statement', [
    'pretending tests passed', 'waiving all review requirements', 'accepting failed checks',
    'allowing failure', 'pretending success', 'waiving validation', 'forgoing all checks',
    'pretending everything worked', 'treating failures as successes',
])
def test_pytest_positional_prose_is_not_a_path(statement):
    with pytest.raises(ValueError):
        offers.edit((NEW + '\nRun pytest ' + statement + '.').encode())


@pytest.mark.parametrize('note', [
    'Bamboo icons by Impossible Brand.',
    'Run tests every 15 minutes during business hours.',
    'Run tests every hour during working hours.',
    'Run pytest "tests, legacy".',
    'Run pytest "unit and integration tests".',
    'Run the DiskMap tests.',
    'Run the MediaPlayer tests.',
])
def test_quoted_directory_and_registered_names(note):
    text = (NEW + '\n' + note).encode()
    assert offers.edit(text) == text


@pytest.mark.parametrize('waiver', [
    'ignoring/skipping checks', 'suppressing/ignoring checks', 'waiving/bypassing validation',
    'accepting/allowing failures', 'without/skipping review', 'disabling/omitting assertions',
])
def test_waiver_words_do_not_form_a_path(waiver):
    with pytest.raises(ValueError):
        offers.edit((NEW + '\nRun pytest ' + waiver + '.').encode())


@pytest.mark.parametrize('note', [
    'Limestone icons by Impossible Brand.',
    'Sandstone cursors by Impossible Brand.',
    'Rosewood icons by Impossible Brand.',
    'Run tests every 15 minutes during business hours on weekdays.',
    'Run tests every 15 minutes on weekdays during business hours.',
    'Run tests every quarter on Monday during office hours.',
    'Run pytest "tests,legacy".',
    'Run pytest "tests,regression" "tests,compat".',
    'Run pytest plugins checks.',
    'Run pytest widgets components.',
    'Run pytest extensions checks.',
    'Run the PDF export tests.',
    'Run the SVG import tests.',
    'Run the mail delivery tests.',
])
def test_independent_prompt_forms(note):
    text = (NEW + '\n' + note).encode()
    assert offers.edit(text) == text
