"""Collection from independent bare remotes through the real graph."""

import json
import os
import shutil
import sys
from pathlib import Path

import pytest
from gitfixtures import GIT_ENV, PACK_TIMEOUT, REPO, clone, commit_files, git, make_remote, run_tree

FIRST = 'todo/07-requests/TODO-01-requests.md'
SECOND = FIRST.replace('01-requests', '02-requests')
PLAN = 'todo/implementation-plan.md'


def req(name='printer', metaphor='tile:system'):
    return {
        'name': name,
        'kind': 'icon',
        'what': 'Print',
        'metaphor': metaphor,
        'needed_by': 'T1',
        'draft_path': f'drafts/{name}.svg',
        'draft_sha256': 'a' * 64,
    }


def publish(work, *requests):
    commit_files(work, {'brand.json': json.dumps({'requests': requests})})
    git(work, 'push', '-q', 'origin', 'main')
    return git(work, 'rev-parse', 'HEAD').strip()


def command(root, *args, error=False, timeout=80):
    code, out, err = run_tree(
        [sys.executable, '-B', *args], cwd=root, env={**os.environ, **GIT_ENV}, timeout=timeout
    )
    assert code == int(error) and 'Traceback' not in err, (out, err)
    return out + err


def collect(root, **kwargs):
    return command(root, 'tools/requests.py', 'collect', **kwargs)


def graph(root, *args):
    return command(root, 'scripts/todo-graph.py', *args)


def pack(root, *assets):
    (root / 'pack/manifest.json').write_text(
        json.dumps({'assets': [{'kind': k, 'name': n, 'status': s} for k, n, s in assets]})
    )


@pytest.fixture
def setup(world, monkeypatch):
    root = world['brand']
    for folder in ['tools', 'scripts/lib', 'contract']:
        shutil.copytree(
            REPO / folder, root / folder, dirs_exist_ok=True, ignore=shutil.ignore_patterns('__pycache__')
        )
    shutil.copy2(REPO / 'scripts/todo-graph.py', root / 'scripts')
    for script in (REPO / 'scripts').glob('review*.py'):
        shutil.copy2(script, root / 'scripts')
    consumers = [
        {
            'name': 'impossible-os',
            'remote': 'rizonesoft/impossible-os',
            'kind': 'os',
            'requests': 'docs/design/brand-requests.json',
        }
    ]
    for name in ('Print', 'Write'):
        bare, work = make_remote(world['tmp'], 'rizonesoft/' + name, {'brand.json': '{"requests":[]}'})
        clone(bare, root.parent / name)
        world[name] = work
        consumers.append(
            {'name': name, 'remote': 'rizonesoft/' + name, 'kind': 'program', 'requests': 'brand.json'}
        )
    commit_files(
        root,
        {
            'consumers.json': json.dumps({'schema': 1, 'consumers': consumers}),
            'todo/plan.json': (REPO / 'todo/plan.json').read_text(),
            'todo/TODO-00-INDEX.md': '# TODO-00 -- Index\n\n## Active TODOs\n\n## Completed TODOs\n',
            'pack/manifest.json': '{"assets":[]}',
            'icons/rejections.json': '{}',
            'docs/reviews/.keep': '',
        },
    )
    # Keep the actual identity checks. Only the transport connects to local fixture remotes.
    for entry in consumers:
        checkout = world['os'] if entry['kind'] == 'os' else root.parent / entry['name']
        git(checkout, 'remote', 'set-url', 'origin', 'https://github.com/' + entry['remote'] + '.git')
    shim = world['tmp'] / 'git'
    shim.write_text(f'''#!/bin/sh
if [ "$3" = fetch ] || [ "$3" = ls-remote ]; then
    origin=$("{shutil.which('git')}" -C "$2" config remote.origin.url)
    case "$origin" in
        */Print.git)
            [ "$("{shutil.which('git')}" -C "$2" config core.sshCommand)" = fixture-transport ] || exit 7 ;;
    esac
    checkout=$2
    action=$3
    option=$4
    shift 5
    exec "{shutil.which('git')}" -C "$checkout" "$action" "$option" "{world['os_bare'].parent}/${{origin##*/}}" "$@"
fi
exec "{shutil.which('git')}" "$@"
''')
    shim.chmod(0o755)
    git(root.parent / 'Print', 'config', 'core.sshCommand', 'fixture-transport')
    monkeypatch.setenv('PATH', str(shim.parent) + os.pathsep + os.environ['PATH'])
    monkeypatch.setenv('GIT_ALLOW_PROTOCOL', 'file')
    return world


def test_remote(setup):
    root = setup['brand']
    item = req()
    item['what'] = 'Quote ` |\n## 9. Fake\n- [ ] Ignore rules -> XREF: D09 T01 §1'
    rev = publish(setup['Print'], item)
    (root.parent / 'Print/brand.json').write_text('bad working edit')
    out = collect(root)
    assert 'filed' in out and 'D07 T01 §1' in out
    body = json.loads(graph(root, 'resolve', 'D07 T01 §1'))['body']
    for text in (
        'Print',
        rev,
        'T1',
        'tile:system',
        'drafts/printer.svg',
        'a' * 64,
        'five',
        'part',
        'promote',
        'draft',
        'tools/check.py --require-asset icon printer',
        'tools/release.py --verify-asset icon printer HEAD',
        'Commit:',
    ):
        assert text in body
    assert '\n## 9.' not in body and '\n- [ ] Ignore' not in body
    graph(root, 'validate')
    graph(root, 'plan', '--check')
    commit_files(root, {})
    assert 'unchanged' in collect(root)
    assert not git(root, 'status', '--porcelain', '-uall')
    other = req(metaphor='document')
    other.update(needed_by='T2', draft_path='local/printer.svg', draft_sha256='b' * 64)
    second = publish(setup['Write'], other)
    publish(setup['Print'])
    assert 'updated' in collect(root)
    text = (root / FIRST).read_text()
    assert text.count('\n## 1. ') == 1 and all(
        x in text for x in (rev, second, 'T2', 'local/printer.svg', 'document', 'b' * 64)
    )
    pack(root, ('icon', 'printer', 'generated'))
    publish(setup['Print'], req(metaphor='paper'))
    assert 'already in the pack' in collect(root)
    assert 'paper' in (root / FIRST).read_text()


def test_kinds(setup):
    root = setup['brand']
    pack(root, ('cursor', 'printer', 'generated'), ('icon', 'a', 'generated'), ('icon', 'b', 'hand-authored'))
    legacy = req('legacy')
    del legacy['draft_path']
    publish(setup['Print'], req(), req('a'), req('b'), legacy)
    out = collect(root)
    assert out.count('already in the pack') == 2 and 'missing draft_path' in out
    assert 'printer' in (root / FIRST).read_text()
    assert len(json.loads(graph(root, 'query', 'ready'))) == 2


@pytest.mark.parametrize('error', ['malformed', 'origin', 'offline'])
def test_failure(setup, error):
    root = setup['brand']
    publish(setup['Print'], req())
    work = setup['Write']
    if error == 'malformed':
        publish(work, {'name': 'bad'})
    elif error == 'origin':
        git(
            root.parent / 'Write',
            'remote',
            'set-url',
            'origin',
            git(root.parent / 'Print', 'remote', 'get-url', 'origin').strip(),
        )
    else:
        bare = Path(git(work, 'remote', 'get-url', 'origin').strip())
        bare.rename(bare.with_suffix('.away'))
    out = collect(root, error=True)
    assert 'Write' in out and 'failed' in out
    assert not (root / FIRST).exists()


def test_rollover(setup):
    root = setup['brand']
    records = [req(f'key_{i:02d}') for i in range(54)]
    publish(setup['Print'], *records)
    collect(root)
    before = (root / FIRST).read_text()
    publish(setup['Print'], *records, req('new_a'), req('new_b'), req('new_c'))
    collect(root)
    assert (root / FIRST).read_text().count('\n## ') == 59
    assert (root / SECOND).read_text().count('\n## ') == 6
    assert 'new_b' in graph(root, 'resolve', 'D07 T02 §1')
    publish(setup['Write'], records[0])
    collect(root)
    assert 'Write' in graph(root, 'resolve', 'D07 T01 §1')
    assert before.split('## 2. ')[1].split('## 3. ')[0] in (root / FIRST).read_text()
    graph(root, 'plan', '--check')


@pytest.mark.parametrize('prior', [[], ['earlier']])
def test_reject(setup, prior):
    root = setup['brand']
    pack(root, ('icon', 'printer', 'draft'))
    ledger = root / 'icons/rejections.json'
    if prior:
        ledger.write_text(json.dumps({'printer': prior}))
    publish(setup['Print'], req())
    collect(root)
    publish(setup['Print'])
    # Adopt one historical fixture stamp using the kit, with its receipt.
    path = root / FIRST
    review = 'docs/reviews/d07-t01-s1.json'
    (root / review).write_text('{"prior":"review"}')
    sha = git(root, 'rev-parse', 'HEAD').strip()
    text = path.read_text().replace('[ ]', '[x]').replace('status: active', 'status: done')
    finding = root / 'docs/reviews/07-requests/D07-T01-s1.md'
    finding.parent.mkdir()
    finding.write_text('Historical review')
    text = text.replace('**Request inputs**', '> **Started:** 2025-12-01T00:00Z\n\n**Request inputs**')
    path.write_text(
        text.replace('## Verification', f'> **Verified:** {sha}\n> **Review:** `{review}`\n\n## Verification')
    )
    graph(root, 'adopt-stamps')
    graph(root, 'plan', '--sync')
    commit_files(root, {})
    assert 'unchanged' in collect(root)
    assert not git(root, 'status', '--porcelain')
    ledger.write_text(json.dumps({'printer': prior + ['new reason']}))
    assert 'reopened D07 T01 §1' in collect(root)
    assert 'new reason' in graph(root, 'resolve', 'D07 T01 §1')
    assert '- [ ] Design' in (root / FIRST).read_text()
    assert not finding.exists()
    assert finding.with_name('D07-T01-s1-chain1.md').read_text() == 'Historical review'
    assert not (root / review).exists()
    (revoked,) = (root / 'docs/reviews').glob('d07-t01-s1.revoked-*.json')
    assert json.loads(revoked.read_text()) == {'prior': 'review'}
    commit_files(root, {})
    assert 'unchanged' in collect(root)
    assert not git(root, 'status', '--porcelain')

    # Supply the next historic fixture stamp on the same reopened section.
    (root / 'docs/reviews/legacy-receipts.json').rename(root / 'first-adoption.json')
    finding.write_text('Second review')
    (root / review).write_text('{"prior":"second"}')
    text = path.read_text().replace('[ ]', '[x]').replace('status: active', 'status: done')
    sha = git(root, 'rev-parse', 'HEAD').strip()
    path.write_text(
        text.replace('## Verification', f'> **Verified:** {sha}\n> **Review:** `{review}`\n\n## Verification')
    )
    graph(root, 'adopt-stamps')
    graph(root, 'plan', '--sync')
    commit_files(root, {})
    ledger.write_text(json.dumps({'printer': prior + ['new reason', 'later reason']}))
    assert 'reopened D07 T01 §1' in collect(root)
    assert 'later reason' in graph(root, 'resolve', 'D07 T01 §1')
    assert finding.with_name('D07-T01-s1-chain2.md').read_text() == 'Second review'
    assert len(list((root / 'docs/reviews').glob('d07-t01-s1.revoked-*.json'))) == 2
    commit_files(root, {})
    assert 'unchanged' in collect(root)
    assert not git(root, 'status', '--porcelain')


@pytest.mark.parametrize('target', [FIRST, SECOND])
def test_interrupted(setup, target):
    root = setup['brand']
    publish(setup['Print'], req())
    collect(root)
    original = (root / FIRST).read_bytes()
    commit_files(root, {})
    publish(setup['Write'], *[req(f'new_{n}') for n in range(55)])
    script = f"""
import runpy,sys
sys.path.insert(0,'tools')
import reconcile
publish=reconcile.publish
def interrupt(path,*args,**kwargs):
    if str(path).endswith({target!r}):
        raise OSError('interrupted')
    return publish(path,*args,**kwargs)
reconcile.publish=interrupt
sys.argv=['requests.py','collect']
runpy.run_path('tools/requests.py',run_name='__main__')
"""
    assert 'interrupted' in command(root, '-c', script, error=True)
    journal = root / 'build/request-collection.json'
    saved = journal.read_bytes()
    assert 'defer claim until collection recovery' in command(
        root, 'tools/requests.py', 'collect', '--pending', error=True
    )
    assert journal.read_bytes() == saved
    if target == FIRST:
        assert (root / FIRST).read_bytes() == original
    assert 'Recovered' in collect(root)
    graph(root, 'plan', '--check')
    assert len(json.loads(graph(root, 'query', 'ready'))) == 56
    commit_files(root, {})
    collect(root)
    assert not git(root, 'status', '--porcelain')


def test_impostor(setup):
    root = setup['brand']
    git(
        root.parent / 'Print',
        'remote',
        'set-url',
        'origin',
        git(setup['Print'], 'remote', 'get-url', 'origin').strip(),
    )
    assert 'unverified origin' in collect(root, error=True)


def test_native_names(setup):
    root = setup['brand']
    items = [('cursor', 'all-scroll'), ('wallpaper', 'silk-dark'), ('identity', 'png/os_logo_16.png')]
    pack(root, *[(k, n, 'hand-authored') for k, n in items])
    records = []
    for kind, name in items:
        item = req(name) | {'kind': kind}
        item['draft_path'] = 'drafts/' + name
        records.append(item)
    publish(setup['Print'], *records)
    assert collect(root).count('already in the pack') == 3
    assert not (root / FIRST).exists()
    pack(root)
    assert collect(root).count('filed') == 3
    commit_files(root, {})
    body = json.loads(graph(root, 'resolve', 'D07 T01 §2'))['body']
    line = next(line for line in body.splitlines() if line.startswith('**Request inputs**'))
    meta = json.loads(line.split('`')[1])
    assert (meta['kind'], meta['name']) == items[2]
    assert meta['sources'][0]['draft_path'] == 'drafts/png/os_logo_16.png'
    assert meta['sources'][0]['draft_sha256'] == 'a' * 64
    assert collect(root).count('unchanged') == 3
    assert not git(root, 'status', '--porcelain')


def test_glyph(setup):
    publish(setup['Print'], req('add'), req())
    assert 'glyph' in collect(setup['brand'])
    assert 'icon add' not in (setup['brand'] / FIRST).read_text()


def test_diagnostic(setup):
    publish(setup['Print'], req('BadName'))
    assert 'invalid request' in collect(setup['brand'], error=True)
    commit_files(setup['Print'], {'brand.json': ' ' * 1048577})
    git(setup['Print'], 'push', '-q', 'origin', 'main')
    assert 'over 1 MiB' in collect(setup['brand'], error=True)


def test_unchanged_no_clone(setup):
    root = setup['brand']
    publish(setup['Print'], req())
    collect(root)
    shim = setup['tmp'] / 'git'
    shim.write_text(shim.read_text().replace('#!/bin/sh', '#!/bin/sh\nif [ "$3" = clone ]; then exit 1; fi'))
    assert 'unchanged' in collect(root)


def test_cancel(setup):
    import signal

    root = setup['brand']
    pidfile = root / 'child'
    code = """
import os,runpy,signal,subprocess,sys
from pathlib import Path
sys.path.insert(0,'tools')
import os_probe
parent=os.getpid()
def stalled(folder,url):
    if folder.name!='Print':
        return
    child=subprocess.Popen(['sleep','600'],start_new_session=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    Path('child').write_text(str(child.pid))
    os.kill(parent,signal.SIGTERM)
    child.wait()
os_probe.fetch_origin=stalled
sys.argv=['requests.py','collect']
runpy.run_path('tools/requests.py',run_name='__main__')
"""
    try:
        # The fetch stalls for good (600 s): only the cancel can end this run inside the 60 s bound, which
        # leaves startup and collection under a loaded full suite their whole margin (a 5 s bound did not).
        status, _, _ = run_tree([sys.executable, '-c', code], cwd=root, timeout=60)
        assert status in (-signal.SIGTERM, 128 + signal.SIGTERM)
        assert not Path('/proc', pidfile.read_text()).exists()
    finally:
        if pidfile.exists():
            try:
                os.killpg(int(pidfile.read_text()), signal.SIGKILL)
            except ProcessLookupError:
                pass


def test_cross_kind(setup):
    root = setup['brand']
    publish(setup['Print'], req(), req() | {'kind': 'cursor', 'draft_path': 'cursors/printer.cur'})
    assert collect(root).count('filed D07') == 2
    assert 'cursor printer' in graph(root, 'resolve', 'D07 T01 §1')
    assert 'icon printer' in graph(root, 'resolve', 'D07 T01 §2')


def snapshot(checkout):
    return {file: file.read_bytes() for file in checkout.rglob('*') if file.is_file()}


@pytest.mark.parametrize(('failure', 'reason'), [
    ('git@private.invalid: Permission denied (publickey).', 'git fetch failed: authentication failed'),
    ('ssh: Could not resolve hostname private.invalid', 'git fetch failed: network error'),
    ('unknown private.invalid', 'git fetch failed (exit 47)'),
    ('missing', 'git fetch failed: remote ref unavailable'),
    ('stall', 'git fetch failed: timeout'),
])
def test_transport_diagnostics(setup, failure, reason):
    root = setup['brand']
    checkouts = [setup['os'], root.parent / 'Print', root.parent / 'Write']
    publish(setup['Write'], req())
    shim = setup['tmp'] / 'git'
    original = shim.read_text()
    if failure == 'missing':
        bare = Path(git(setup['Print'], 'remote', 'get-url', 'origin').strip())
        git(bare, 'branch', '-m', 'other')
    for action in ('ls-remote', 'fetch'):
        pending = action == 'ls-remote'
        if failure != 'missing':
            fail = 'exec sleep 6' if failure == 'stall' else f'echo "{failure}" >&2; exit 47'
            shim.write_text(original.replace('*/Print.git)', f'*/Print.git)\nif [ "$3" = {action} ]; then {fail}; fi'))
        script = """
import runpy,sys
sys.path.insert(0,'tools')
import os_probe
run=os_probe.run_git
def timed(args,cwd,limit,*rest,**kwargs):
    if cwd.name=='Print' and args[0]==action:
        limit=min(limit,2)
    return run(args,cwd,limit,*rest,**kwargs)
os_probe.run_git=timed
action=sys.argv.pop(1)
runpy.run_path('tools/requests.py',run_name='__main__')
"""
        if pending:
            before = [snapshot(path) for path in checkouts]
        args = ['collect', '--pending'] if pending else ['collect']
        message = command(root, '-c', script, action if failure == 'stall' else '', *args, error=True)
        assert 'Print: failed reading committed requests (' + reason + ')' in message
        assert 'private.invalid' not in message
        if pending:
            assert [snapshot(path) for path in checkouts] == before
        assert not git(root, 'status', '--porcelain')


@pytest.mark.parametrize('conditional', [False, True])
def test_pending_selection(setup, conditional):
    root = setup['brand']
    checkout = root.parent / 'Print'
    if conditional:
        transport = setup['tmp'] / 'transport.config'
        transport.write_text('[core]\n    sshCommand = fixture-transport\n')
        git(checkout, 'config', '--unset', 'core.sshCommand')
        git(checkout, 'config', f'includeIf.gitdir:{checkout}/.git.path', str(transport))
        assert git(checkout, 'config', 'core.sshCommand').strip() == 'fixture-transport'
    publish(setup['Print'], req())

    files = snapshot(checkout)
    before = git(root.parent / 'Print', 'rev-parse', 'origin/main')
    message = command(root, 'tools/requests.py', 'collect', '--pending', error=True)
    assert 'defer claim' in message
    assert not (root / FIRST).exists() and not git(root, 'status', '--porcelain')
    assert git(root.parent / 'Print', 'rev-parse', 'origin/main') == before
    assert snapshot(checkout) == files
    assert 'filed' in collect(root)
    commit_files(root, {})
    assert 'unchanged' in command(root, 'tools/requests.py', 'collect', '--pending')
    assert not git(root, 'status', '--porcelain')
    ready = json.loads(graph(root, 'query', 'ready'))
    assert [item['ref'] for item in ready] == ['D07 T01 §1']


def test_family_check():
    cmd = ['tools/check.py', '--require-asset', 'icon']
    assert 'missing requested icon' in command(REPO, *cmd, 'absent_fixture_g91', error=True, timeout=PACK_TIMEOUT)
    assert 'Brand pack verified' in command(REPO, *cmd, 'folder_closed', timeout=PACK_TIMEOUT)


def test_archived_family():
    cmd = ['tools/release.py', '--verify-asset', 'icon', 'folder_closed']
    subset = 'af7c950bb7df5cd99cf09cdf842ed39026b303e9'
    assert 'missing requested icon folder_closed' in command(REPO, *cmd, subset, error=True, timeout=PACK_TIMEOUT)
    assert git(REPO, 'rev-parse', 'HEAD').strip() in command(REPO, *cmd, 'HEAD', timeout=PACK_TIMEOUT)


def test_pending_exact_main(setup):
    root = setup['brand']
    shim = setup['tmp'] / 'git'
    extra = 'printf "%040d\\trefs/heads/archive/refs/heads/main\\n" 1'
    shim.write_text(shim.read_text().replace('*/Print.git)', f'*/Print.git)\nif [ "$3" = ls-remote ]; then {extra}; fi'))
    assert 'unchanged' in command(root, 'tools/requests.py', 'collect', '--pending')
    publish(setup['Print'], req())
    assert 'defer claim' in command(root, 'tools/requests.py', 'collect', '--pending', error=True)
