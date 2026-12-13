"""Switch-over must compare the recorded base with the exact OS candidate."""
from datetime import date
import json
import os
import sys

import pytest

from gitfixtures import GIT_ENV, commit_files, git, run_tree
from test_reconcile import ART, BASE, DOC, LOCAL, RULES, pair, push, run, snapshot, token

STATE = 'reconcile/state.json'


def tip(pair):
    return git(pair['os'], 'rev-parse', 'origin/main').strip()


def check(pair, revision, ok=False):
    before = [snapshot(pair[k]) for k in ('brand', 'os')]
    code, out, err = run_tree([sys.executable, 'tools/reconcile.py', 'check', '--', revision],
                              cwd=pair['brand'], env=os.environ | GIT_ENV, timeout=45)
    assert code == (0 if ok else 1), (out, err)
    assert [snapshot(pair[k]) for k in ('brand', 'os')] == before
    assert 'Traceback' not in err
    return out + err


def test_initial_and_reversible(pair):
    root = pair['brand']
    assert STATE in check(pair, tip(pair))
    run(pair)
    path = root / STATE
    data = json.loads(path.read_bytes())
    assert data['base'] == tip(pair)
    date.fromisoformat(data['reconciled'])
    commit_files(root, {})
    initial = git(root, 'rev-parse', 'HEAD').strip()
    push(pair, {ART+'b': 'updated'})
    check(pair, data['base'], ok=True)
    assert ART+'b' in check(pair, tip(pair))
    run(pair)
    assert json.loads(path.read_bytes())['base'] == tip(pair)
    assert (root / (LOCAL+'b')).read_text() == 'updated'
    commit_files(root, {})
    git(root, 'revert', '--no-edit', 'HEAD')
    assert git(root, 'diff', '--name-only', initial, 'HEAD') == ''


def test_all_changes(pair):
    run(pair)
    os = pair['os_work']
    (os / (ART+'a')).rename(os / (ART+'moved'))
    (os / (ART+'c')).unlink()
    (os / (ART+'b')).rename(os / 'other')
    changes = {'resources/brand/new.svg': 'mark', 'resources/cursors/more': 'new',
               'resources/icons/src/x.svg': 'new', 'resources/icons/color/16/x.png': 'new',
               'resources/logo/x.png': 'new', 'resources/brand/logo.svg': 'changed',
               'gh-pages/logo.svg': 'changed', DOC: BASE+'hello'}
    push(pair, {**changes, 'unrelated': 'ignore'})
    out = check(pair, tip(pair))
    assert set(out.splitlines()) == set(changes) | {'other'} | {ART+key for key in ('a', 'b', 'c', 'moved')}


def test_only_deletion(pair):
    run(pair)
    (pair['os_work'] / (ART+'b')).unlink()
    push(pair, {})
    assert check(pair, tip(pair)).strip() == ART+'b'


def test_unrelated_and_unavailable(pair):
    previous = tip(pair)
    push(pair, {'unrelated': 'ignore'})
    run(pair)
    push(pair, {'unrelated': 'more'})
    check(pair, tip(pair), ok=True)
    for revision in (previous, '0'*40, '--help', 'HEAD', git(pair['os'], 'rev-parse', 'origin/main^{tree}').strip()):
        check(pair, revision)


@pytest.mark.parametrize('case', ['deleted', 'staged', 'invalid', 'date', 'link', 'duplicate'])
def test_invalid_state(pair, case):
    root = pair['brand']
    run(pair)
    commit_files(root, {})
    path = root / STATE
    if case == 'deleted':
        path.unlink()
    if case == 'staged':
        original = path.read_bytes()
        path.write_text('{}')
        git(root, 'add', STATE)
        path.write_bytes(original)
    if case == 'invalid':
        path.write_text('not json')
    if case == 'date':
        path.write_text(json.dumps({'base': tip(pair), 'reconciled': 'bad'}))
    if case == 'link':
        path.unlink()
        path.symlink_to('paths.json')
    if case == 'duplicate':
        path.write_text('{"base":"bad",' + path.read_text()[1:])
    push(pair, {ART+'b': 'new'})
    before = snapshot(root)
    assert STATE in run(pair, ok=False)
    assert STATE in check(pair, tip(pair))
    assert before == snapshot(root)


def test_failed_publish_and_stale_token(pair, monkeypatch):
    import reconcile
    root = pair['brand']
    run(pair)
    path = root / STATE
    data = json.loads(path.read_bytes())
    data['reconciled'] = '2020-01-01'
    path.write_text(json.dumps(data))
    commit_files(root, {})
    old = path.read_bytes()
    run(pair)
    assert path.read_bytes() == old
    push(pair, {DOC: BASE.replace('Original', 'New').replace('OS steps.', 'Revised')})
    accepted = token(run(pair, ok=False))
    original = reconcile.publish_state

    def fail(target, *args, **kwargs):
        if target == path:
            raise OSError('disk full')
        original(target, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(reconcile, 'publish_state', fail)
        assert reconcile.main(['run', '--accept', accepted], root=root) == 1
    assert path.read_bytes() == old
    assert (root / RULES).read_text() == BASE.replace('Original', 'New')
    run(pair, '--accept', accepted)
    assert json.loads(path.read_bytes())['base'] == tip(pair)
    before = snapshot(root)
    run(pair)
    assert 'stale' in run(pair, '--accept', accepted, ok=False)
    assert snapshot(root) == before


def test_archive_pin(pair, tmp_path):
    import tarfile
    run(pair)
    commit_files(pair['brand'], {})
    archive = tmp_path / 'pin.tar'
    git(pair['brand'], 'archive', '-o', str(archive), 'HEAD')
    cache = tmp_path / 'cache'
    with tarfile.open(archive) as tar:
        tar.extractall(cache, filter='data')
    assert not (cache / '.git').exists()
    (cache / '.conclave/local.toml').unlink()
    push(pair, {ART+'b': 'new'})
    code, out, err = run_tree([sys.executable, 'tools/reconcile.py', 'check', '--os', str(pair['os']), tip(pair)], cwd=cache,
                              env=os.environ | GIT_ENV, timeout=45)
    assert code == 1 and err.strip() == ART+'b'


def test_mode_only(pair):
    run(pair)
    (pair['os_work'] / (ART+'b')).chmod(0o755)
    push(pair, {})
    check(pair, tip(pair), ok=True)


def test_unchanged_tree_once(pair, monkeypatch):
    import reconcile
    original = reconcile.tree
    calls = []

    def track(*args):
        calls.append(args[-1])
        return original(*args)

    monkeypatch.setattr(reconcile, 'tree', track)
    assert reconcile.main(['run'], root=pair['brand']) == 0
    assert calls == [tip(pair)]


def test_state_readback_error(pair, monkeypatch):
    import reconcile
    from pathlib import Path
    root = pair['brand']
    run(pair)
    path = root / STATE
    old = path.read_bytes()
    push(pair, {ART+'b': 'updated'})
    original = Path.read_bytes
    failed = False

    def fail(target):
        nonlocal failed
        data = original(target)
        if target == path and data != old and not failed:
            failed = True
            raise OSError('state readback failed')
        return data

    with monkeypatch.context() as patch:
        patch.setattr(Path, 'read_bytes', fail)
        assert reconcile.main(['run'], root=root) == 1
    assert failed and path.read_bytes() == old
    run(pair)
    assert json.loads(path.read_bytes())['base'] == tip(pair)


@pytest.mark.parametrize('bootstrap', [False, True])
def test_cancel_after_exchange(pair, monkeypatch, bootstrap):
    import reconcile
    root = pair['brand']
    path = root / STATE
    if not bootstrap:
        run(pair)
    old = path.read_bytes() if path.exists() else None
    push(pair, {ART+'b': 'updated'})
    original = reconcile.rename_atomic

    def cancel(source, dest, flags):
        original(source, dest, flags)
        if dest == path:
            raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(reconcile, 'rename_atomic', cancel)
        with pytest.raises(KeyboardInterrupt):
            reconcile.main(['run'], root=root)
    assert (path.read_bytes() if path.exists() else None) == old
    assert not list(path.parent.glob('.state-*'))
    run(pair)
    assert json.loads(path.read_bytes())['base'] == tip(pair)


def test_unusual_paths(pair):
    run(pair)
    invalid = os.fsdecode(b'bad-' + bytes([255]))
    push(pair, {invalid: 'ignore', ART+invalid: 'new', ART+'a': 'updated', ART+'two\nlines': 'new'})
    out = check(pair, tip(pair))
    assert set(out.splitlines()) == {ART+'a', ascii(ART+invalid), ascii(ART+'two\nlines')}


@pytest.mark.parametrize('sig', ['SIGTERM', 'SIGHUP'])
def test_supervisor_cancellation(pair, sig):
    root = pair['brand']
    run(pair)
    old = (root / STATE).read_bytes()
    push(pair, {ART+'b': 'updated'})
    script = """
import os, signal, sys
sys.path.insert(0, 'tools')
import reconcile
signal.signal(getattr(signal, sys.argv[1]), signal.SIG_DFL)
original = reconcile.rename_atomic

def cancel(source, dest, flags):
    original(source, dest, flags)
    if dest.name == 'state.json':
        os.kill(os.getpid(), getattr(signal, sys.argv[1]))

reconcile.rename_atomic = cancel
sys.exit(reconcile.main(['run']))
"""
    code, _, err = run_tree([sys.executable, '-B', '-c', script, sig], cwd=root,
                            env=os.environ | GIT_ENV, timeout=45)
    assert (root / STATE).read_bytes() == old
    assert code != 0 and 'Traceback' not in err
    assert not list((root / STATE).parent.glob('.state-*'))
    run(pair)
    assert json.loads((root / STATE).read_bytes())['base'] == tip(pair)


def test_verify_before_publication(pair, monkeypatch):
    import reconcile
    root = pair['brand']
    run(pair)
    old = (root / STATE).read_bytes()
    push(pair, {ART+'b': 'updated'})
    original = reconcile.rename_atomic

    def guard(source, dest, flags):
        if dest.name == 'state.json':
            assert source in reads
        original(source, dest, flags)

    from pathlib import Path
    reads = set()
    read = Path.read_bytes

    def observe(path):
        reads.add(path)
        return read(path)

    monkeypatch.setattr(Path, 'read_bytes', observe)
    monkeypatch.setattr(reconcile, 'rename_atomic', guard)
    assert reconcile.main(['run'], root=root) == 0
    assert (root / STATE).read_bytes() != old


@pytest.mark.parametrize('phase', ['create', 'commit'])
def test_publication_cutoff(pair, phase):
    root = pair['brand']
    run(pair)
    before = (root / STATE).read_bytes()
    push(pair, {ART+'b': 'updated'})
    script = """
import os, signal, sys
from pathlib import Path
sys.path.insert(0, 'tools')
import reconcile
signal.signal(signal.SIGTERM, signal.SIG_DFL)
create = reconcile.NamedTemporaryFile
remove = Path.unlink

def start(*args, **kwargs):
    stream = create(*args, **kwargs)
    os.kill(os.getpid(), signal.SIGTERM)
    return stream

def finish(path, *args, **kwargs):
    remove(path, *args, **kwargs)
    if path.name.startswith('.state-'):
        os.kill(os.getpid(), signal.SIGTERM)

if sys.argv[1] == 'create':
    reconcile.NamedTemporaryFile = start
else:
    Path.unlink = finish
sys.exit(reconcile.main(['run']))
"""
    code, out, err = run_tree([sys.executable, '-B', '-c', script, phase], cwd=root,
                              env=os.environ | GIT_ENV, timeout=45)
    assert not list((root / STATE).parent.glob('.state-*'))
    if phase == 'create':
        assert code == 1 and (root / STATE).read_bytes() == before
    else:
        assert code == 0 and json.loads((root / STATE).read_bytes())['base'] == tip(pair)


def test_distinct_escaped_names(pair):
    run(pair)
    new = ART+'two\nlines'
    outside = ascii(new)
    path = pair['os_work'] / outside
    path.parent.mkdir(parents=True)
    (pair['os_work'] / (ART+'a')).rename(path)
    push(pair, {new: 'other'})
    out = check(pair, tip(pair))
    assert set(out.splitlines()) == {ART+'a', ascii(outside), ascii(new)}


@pytest.mark.parametrize('ignored', ['SIGINT', 'SIGQUIT', 'SIGHUP', 'SIGTERM'])
def test_ignored_signal_and_restoration(pair, ignored):
    root = pair['brand']
    run(pair)
    old = (root / STATE).read_bytes()
    push(pair, {ART+'b': 'updated'})
    script = """
import os, signal, sys
sys.path.insert(0, 'tools')
import reconcile

managed = (signal.SIGINT, signal.SIGQUIT, signal.SIGHUP, signal.SIGTERM)
ignored = getattr(signal, sys.argv[1])
def caller(number, frame):
    raise AssertionError('unexpected delivery')

if signal.getsignal(ignored) is not signal.SIG_IGN:
    raise SystemExit('ignored signal not inherited')
others = [sig for sig in managed if sig != ignored]
for i, sig in enumerate(others):
    signal.signal(sig, caller if i else signal.SIG_DFL)
before = [signal.getsignal(sig) for sig in managed]
original = reconcile.rename_atomic
observed = []

def interrupt(source, dest, flags):
    original(source, dest, flags)
    if dest.name == 'state.json':
        observed.append(signal.getsignal(ignored))
        os.kill(os.getpid(), ignored)
        if len(observed) == 1:
            raise OSError('injected publication failure')

reconcile.rename_atomic = interrupt
for expected in (1, 0):
    result = reconcile.main(['run'])
    if any(signal.getsignal(sig) is not prior for sig, prior in zip(managed, before)):
        raise SystemExit('handler identity changed')
    if result != expected:
        raise SystemExit('publication outcome changed')
if len(observed) != 2 or any(handler is not signal.SIG_IGN for handler in observed):
    raise SystemExit('ignored disposition changed')
"""
    launcher = """
import os, signal, sys
signal.signal(getattr(signal, sys.argv[1]), signal.SIG_IGN)
os.execv(sys.executable, [sys.executable, '-B', '-O', '-c', sys.argv[2], sys.argv[1]])
"""
    code, out, err = run_tree([sys.executable, '-B', '-c', launcher, ignored, script], cwd=root,
                              env=os.environ | GIT_ENV, timeout=45)
    assert code == 0 and 'injected publication failure' in err, (out, err)
    assert (root / STATE).read_bytes() != old
    assert json.loads((root / STATE).read_bytes())['base'] == tip(pair)


def test_callable_cancellation(pair):
    root = pair['brand']
    run(pair)
    old = (root / STATE).read_bytes()
    push(pair, {ART+'b': 'updated'})
    script = """
import os, signal, sys
sys.path.insert(0, 'tools')
import reconcile

class Caller:
    called = False

    def __eq__(self, other):
        return other is signal.SIG_IGN or other is self

    def __call__(self, number, frame):
        self.called = True

caller = Caller()
signal.signal(signal.SIGTERM, caller)
original = reconcile.rename_atomic

def cancel(source, dest, flags):
    original(source, dest, flags)
    if dest.name == 'state.json':
        os.kill(os.getpid(), signal.SIGTERM)

reconcile.rename_atomic = cancel
result = reconcile.main(['run'])
if caller.called or signal.getsignal(signal.SIGTERM) is not caller:
    raise SystemExit('caller ran or changed')
sys.exit(result)
"""
    code, out, err = run_tree([sys.executable, '-B', '-c', script], cwd=root,
                              env=os.environ | GIT_ENV, timeout=45)
    assert code == 1 and 'publication cancelled by SIGTERM' in err and 'caller ran' not in err, (out, err)
    assert (root / STATE).read_bytes() == old
