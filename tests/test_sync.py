"""Exercise the standalone copy in disposable Git consumers."""

import hashlib
import json
import os
import shutil
import sys

import pytest
from gitfixtures import GIT_ENV, PACK_TIMEOUT, REPO, commit_files, git, run_tree


def head(root):
    return git(root, 'rev-parse', 'HEAD').strip()


def invoke(root, *args, error=None, env=None):
    code, out, err = run_tree(
        [sys.executable, 'brand_run.py', *args],
        cwd=root,
        env=os.environ | GIT_ENV | {'GIT_ALLOW_PROTOCOL': 'file'} | (env or {}),
        timeout=2 * PACK_TIMEOUT,  # a sync prepares the pack, then its commit has a whole limit of its own
    )
    assert 'Traceback' not in err, err
    assert code == 0 if error is None else code and error in out + err, (out, err)
    return out + err


def consumer(root, revision):
    root.mkdir()
    git(root, 'init', '-q', '-b', 'main')
    shutil.copy2(REPO / 'tools/brand_run.py', root)
    commit_files(
        root, {'.gitignore': '/build/\n', 'brand.json': json.dumps({'commit': revision, 'requests': []})}
    )
    return root


def test_invalid_pin(tmp_path):
    program = consumer(tmp_path / 'app', 'main')
    invoke(program, 'check', error='commit')
    assert not (program / 'build').exists()


OLD = '8cdc4dcc2787ba8e1f81f78ed172bed177a665ea'


@pytest.fixture(scope='module')
def history(tmp_path_factory):
    base = tmp_path_factory.mktemp('history')
    brand = base / 'Brand'
    git(base, 'clone', '-q', '--shared', '--no-checkout', str(REPO), str(brand))
    git(brand, 'read-tree', OLD)
    git(brand, 'checkout-index', '--all')
    git(brand, 'update-ref', 'refs/heads/main', OLD)
    git(brand, 'remote', 'remove', 'origin')
    for name in ('tools', 'parts', 'icons', 'pack', 'contract', 'design', 'identity', 'cursors', 'wallpapers'):
        shutil.copytree(
            REPO / name, brand / name, dirs_exist_ok=True, ignore=shutil.ignore_patterns('__pycache__')
        )
    for name in ('docs/icons.md', 'defaults.json', '.gitattributes'):
        shutil.copy2(REPO / name, brand / name)
    engine = (REPO / 'tools/icon_engine.py').read_text()
    (brand / 'tools/icon_engine.py').write_text(
        engine + "\nif __name__ == '__main__':\n    print('earlier engine')\n"
    )
    status = (REPO / 'icons/status.json').read_text()
    roles = (REPO / 'palette.json').read_text()
    earlier = json.loads(status)
    for name in ('folder_closed', 'computer', 'network'):
        del earlier[name]
    commit_files(
        brand, {'icons/status.json': json.dumps(earlier), 'palette.json': roles.replace('#FFE79A', '#FBE799')}
    )
    first = head(brand)
    (brand / 'tools/icon_engine.py').write_text(engine)
    commit_files(brand, {'icons/status.json': status, 'palette.json': roles})
    target = head(brand)
    commit_files(brand, {'pack/manifest.json': '{}'})
    broken = head(brand)
    git(brand, 'remote', 'add', 'origin', 'https://github.com/rizonesoft/ImpossibleBrand.git')
    git(brand, 'update-ref', 'refs/remotes/origin/main', broken)
    (brand / 'tools/icon_engine.py').write_text('raise RuntimeError("dirty")')
    return brand, first, target, broken


@pytest.fixture
def app(history, tmp_path):
    brand, first, _, _ = history
    (tmp_path / 'Brand').symlink_to(brand)
    app = consumer(tmp_path / 'program', first)
    git(app, 'config', f'url.{brand.as_uri()}.insteadOf', 'https://github.com/rizonesoft/ImpossibleBrand.git')
    return app


def test_bootstrap(app, history):
    _, _, target, _ = history
    commit_files(app, {'brand.json': json.dumps({'commit': OLD, 'requests': []})})
    before = head(app)
    invoke(app, 'sync', target)
    assert git(app, 'rev-parse', 'HEAD^').strip() == before
    assert json.loads(git(app, 'show', 'HEAD:brand.json')) == {'commit': target, 'requests': []}
    invoke(app, 'draft', 'printer', '--needed-by', 'T1')
    assert (app / 'build/brand' / target / 'icons/src/folder_closed.svg').is_file()
    assert not (app / 'build/brand' / OLD).exists()


def test_archive_commands(app, history):
    _, first, _, _ = history
    invoke(app, 'draft', 'alias', '--needed-by', 'T1')
    cache = app / 'build/brand' / first
    before = snapshot(cache)
    invoke(app, 'build', error='expected')
    code, out, err = run_tree([sys.executable, '-B', str(cache / 'tools/icon_engine.py'), 'build'], cwd=app)
    assert code and 'Impossible Brand' in err, (code, out, err)
    assert before == snapshot(cache)


def snapshot(root):
    return {
        p.relative_to(root): (
            p.stat().st_mtime_ns,
            hashlib.sha256(p.read_bytes()).digest() if p.is_file() else None,
        )
        for p in root.rglob('*')
        if '.git' not in p.parts
    }


def test_retirement(app, history):
    _, first, target, _ = history
    requests = 'design/requests.json'
    custom = ('--requests', requests)
    for name in ('folder_closed', 'computer', 'alias', 'network'):
        invoke(app, 'draft', name, '--needed-by', 'T1', '--category', 'files', '--into', 'art', *custom)
    edited = app / 'art/computer.svg'
    edited.write_bytes(edited.read_bytes() + b'<!-- independent -->')
    png = app / 'art/16/folder_closed.png'
    png.write_bytes(b'independent')
    doc = json.loads((app / requests).read_bytes())
    doc['requests'][-1].pop('png_sha256')
    commit_files(app, {requests: json.dumps(doc), 'note': 'unchanged'})
    (app / 'note').write_text('staged')
    git(app, 'add', 'note')
    (app / 'note').write_text('working')
    cache = app / 'build/brand' / first
    invoke(app, 'draft', 'extra', '--needed-by', 'T1', '--into', 'art', *custom)
    # File the extra draft separately, preserving the staged note.
    git(app, 'add', 'art', requests)
    git(app, 'commit', '-qm', 'extra', '--only', '--', 'art', requests)
    before = head(app)
    output = invoke(app, 'sync', target, *custom)
    assert all(
        path in output for path in ('art/computer.svg', 'art/16/folder_closed.png', 'art/24/network.png')
    )
    assert git(app, 'rev-parse', 'HEAD^').strip() == before
    assert git(app, 'show', 'HEAD:note') == 'unchanged' and git(app, 'show', ':note') == 'staged'
    assert (app / 'note').read_text() == 'working'
    assert git(app, 'status', '--short') == 'MM note\n'
    assert json.loads(git(app, 'show', 'HEAD:brand.json')) == {'commit': target, 'requests': []}
    assert [e['name'] for e in json.loads(git(app, 'show', 'HEAD:' + requests))['requests']] == [
        'computer',
        'alias',
        'extra',
    ]
    assert edited.read_bytes().endswith(b'<!-- independent -->') and png.read_bytes() == b'independent'
    assert (app / 'art/alias.svg').exists() and len(list((app / 'art').glob('*/network.png'))) == 9
    removed = {'art/folder_closed.svg', 'art/network.svg'} | {
        f'art/{s}/folder_closed.png' for s in [24, 32, 48, 64, 72, 96, 128, 256]
    }
    assert set(git(app, 'diff', '--name-only', before, 'HEAD').splitlines()) == removed | {
        'brand.json',
        requests,
    }
    assert all(not (app / name).exists() for name in removed)
    installed = app / 'build/brand' / target
    assert (cache / 'palette.json').read_bytes() != (installed / 'palette.json').read_bytes()
    saved = snapshot(installed)
    tip = head(app)
    assert 'computer.svg' in invoke(app, 'check', *custom)
    assert 'already current' in invoke(app, 'sync', target, *custom)
    assert tip == head(app) and saved == snapshot(installed)


def test_stale(app, history):
    _, _, target, _ = history
    invoke(app, 'draft', 'folder_closed', '--needed-by', 'T1')
    doc = json.loads((app / 'brand.json').read_bytes())
    doc['commit'] = target
    commit_files(app, {'brand.json': json.dumps(doc)})
    invoke(app, 'check', error='stale draft: brand-drafts/folder_closed.svg')
    invoke(app, 'sync', target)
    assert not (app / 'brand-drafts/folder_closed.svg').exists()
    invoke(app, 'check')


def test_transport(history, tmp_path):
    from brand_run import REMOTE

    source, first, target, _ = history
    remote = tmp_path / 'remote'
    git(tmp_path, 'init', '-q', '-b', 'main', str(remote))
    # Two main commits plus a valid commit on an unpublished branch.
    git(remote, 'fetch', '-q', '--depth=2', source, target)
    git(remote, 'update-ref', 'refs/heads/main', target)
    side = git(remote, 'commit-tree', target + '^{tree}', '-p', target, '-m', 'side').strip()
    git(remote, 'update-ref', 'refs/heads/topic', side)
    env = {
        'GIT_CONFIG_COUNT': '1',
        'GIT_CONFIG_KEY_0': f'url.{remote.as_uri()}.insteadOf',
        'GIT_CONFIG_VALUE_0': REMOTE,
    }
    for revision in (first, target):
        program = consumer(tmp_path / revision, revision)
        output = invoke(program, 'draft', 'printer', '--needed-by', 'T1', env=env)
        assert ('earlier engine' in output) == (revision == first)
        cache = program / 'build/brand' / revision
        assert (cache / 'tools/brand-revision').read_text().strip() == revision
        assert (cache / 'palette.json').read_text() == git(remote, 'show', revision + ':palette.json')
        invoke(program, 'draft', 'offline', '--needed-by', 'T1')
    bad = consumer(tmp_path / 'side', side)
    (tmp_path / 'ImpossibleBrand').symlink_to(remote)
    invoke(bad, 'draft', 'printer', '--needed-by', 'T1', env=env, error='main')
    assert not (bad / 'build').exists()


def test_os(tmp_path, history):
    brand, _, target, _ = history
    (tmp_path / 'ImpossibleBrand').symlink_to(brand)
    app = consumer(tmp_path / 'os', target)
    git(app, 'config', f'url.{brand.as_uri()}.insteadOf', 'https://github.com/rizonesoft/ImpossibleBrand.git')
    (app / 'brand.json').unlink()
    commit_files(
        app, {'todo/imports.json': json.dumps({'sources': {'art': {'kind': 'brand', 'commit': target}}})}
    )
    invoke(app, 'draft', 'printer', '--needed-by', 'T1', '--into', 'resources/brand-drafts')
    (entry,) = json.loads((app / 'docs/design/brand-requests.json').read_text())['requests']
    assert entry['draft_path'] == 'resources/brand-drafts/printer.svg'
    before = head(app), snapshot(app), git(app, 'status', '--short')
    invoke(app, 'sync', target, error='OS importer')
    assert before == (head(app), snapshot(app), git(app, 'status', '--short'))


@pytest.mark.parametrize('tamper', ['extra', 'changed', 'missing', 'linked', 'build'])
def test_cache(app, history, tamper):
    _, first, _, _ = history
    cache = app / 'build/brand' / first
    if tamper == 'build':
        (app / 'build').symlink_to(app.parent)
    else:
        invoke(app, 'draft', 'printer', '--needed-by', 'T1')
        path = cache / 'tools/icon_engine.py'
        if tamper == 'extra':
            (cache / 'extra').touch()
        elif tamper == 'changed':
            path.chmod(0o644)
            path.write_text('raise SystemExit(0)')
        else:
            path.unlink()
            if tamper == 'linked':
                path.symlink_to(REPO / 'tools/icon_engine.py')
    before = snapshot(app)
    invoke(app, 'draft', 'other', '--needed-by', 'T1', error='cache')
    assert before == snapshot(app)


def test_broken(app, history):
    before = head(app), (app / 'brand.json').read_bytes()
    invoke(app, 'sync', history[-1], error='invalid Brand pack')
    assert before == (head(app), (app / 'brand.json').read_bytes())
    assert not git(app, 'status', '--short')


def test_dirty(app, history):
    (app / 'brand.json').write_text((app / 'brand.json').read_text() + '\n')
    for _ in range(2):
        invoke(app, 'sync', history[2], error='dirty brand.json')
        git(app, 'add', 'brand.json')


@pytest.mark.parametrize('stop', ['refuse', 'before', 'after', 'edit'])
def test_commit_boundary(tmp_path, stop):
    app = consumer(tmp_path / 'app', '1' * 40)
    commit_files(app, {'draft.svg': 'original'})
    parent = head(app)
    if stop in ('refuse', 'edit'):
        hook = app / '.git/hooks/pre-commit'
        hook.write_text(
            '#!/bin/sh\necho fix-the-art >&2\n'
            + ('echo edit >draft.svg\n' if stop == 'edit' else '')
            + 'exit 1\n'
        )
        hook.chmod(0o755)
    script = """
import os,sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
import sync
root=Path.cwd()
journal=root/'.git/brand-sync.json'
git=sync.brand_run.git
def interrupt(repo,*args,**kw):
    if 'commit' in args:
        if sys.argv[2]=='before':
            os._exit(71)
        if sys.argv[2]=='after':
            git(repo,*args,**kw)
            os._exit(72)
    return git(repo,*args,**kw)
sync.brand_run.git=interrupt
sync.finish(root,journal)
if sync.head(root)==sys.argv[3]:
    pin=(root/'brand.json').read_bytes()
    sync.apply(root,journal,sys.argv[3],{'draft.svg':(b'original',None),'brand.json':(pin,pin.replace(b'1'*40,b'2'*40))})
"""

    def run(mode):
        return run_tree(
            [sys.executable, '-B', '-c', script, str(REPO / 'tools'), mode, parent],
            cwd=app,
            env=os.environ | GIT_ENV,
        )

    code, _, err = run(stop)
    if stop in ('refuse', 'edit'):
        assert code and 'failed' in err and 'fix-the-art' in err and head(app) == parent
        assert (app / 'draft.svg').read_text() == ('edit\n' if stop == 'edit' else 'original')
        assert (app / 'brand.json').read_text() == git(app, 'show', 'HEAD:brand.json')
        hook.unlink()
        if stop == 'edit':
            assert git(app, 'status', '--short') == ' M draft.svg\n'
            return
    else:
        assert code == {'before': 71, 'after': 72}[stop], err
    code, _, err = run('retry')
    assert code == 0, err
    assert not (app / '.git/brand-sync.json').exists()
    assert git(app, 'rev-parse', 'HEAD^').strip() == parent
    assert not git(app, 'status', '--short') and not (app / 'draft.svg').exists()
    assert json.loads(git(app, 'show', 'HEAD:brand.json'))['commit'] == '2' * 40


def test_unproven_path(tmp_path, monkeypatch):
    import sync

    monkeypatch.chdir(tmp_path)
    (tmp_path / 'brand-drafts').mkdir()
    (tmp_path / 'brand-drafts/computer.svg').write_bytes(b'local')
    entry = {'kind': 'icon', 'name': 'computer', 'draft_sha256': hashlib.sha256(b'local').hexdigest()}
    with pytest.raises(ValueError, match='draft_path'):
        sync.retire(tmp_path, [entry], {'computer'}, None)


def test_unsafe_archive(tmp_path):
    import pinned

    git(tmp_path, 'init', '-q', '-b', 'main')
    (tmp_path / 'engine').symlink_to('/tmp')
    commit_files(tmp_path, {'readme': 'fixture'})
    import brand_run

    with pytest.raises(ValueError, match='unsafe'):
        pinned.unpack(tmp_path, head(tmp_path), brand_run.git)


def test_digest(tmp_path):
    import sync

    svg = tmp_path / 'computer.svg'
    svg.write_bytes(b'independent')
    entry = {
        'name': 'computer',
        'kind': 'icon',
        'draft_path': svg.name,
        'draft_sha256': hashlib.sha256(b'filed').hexdigest(),
    }
    assert sync.retire(tmp_path, [entry], {'computer'}, None) == ([entry], {})


def test_interrupted_contract(app, history, monkeypatch):
    import argparse

    import pinned
    import sync

    root = pinned.resolve(app, history[2])
    (root / 'contract.tmp').mkdir()
    monkeypatch.setattr(sync, 'ROOT', root)
    monkeypatch.setattr(sync.check, 'verify', lambda *_: pytest.fail('ambiguous contract passed to checker'))
    with pytest.raises(ValueError, match='contract'):
        sync.process(app, argparse.Namespace(command='sync', requests=None), history[2], False)


def test_pin_save_during_check(app, history, monkeypatch):
    import argparse

    import pinned
    import sync

    root = pinned.resolve(app, history[1])
    monkeypatch.setattr(sync, 'ROOT', root)

    def edit(*_):
        (app / 'brand.json').write_bytes(b'changed')

    monkeypatch.setattr(sync.check, 'verify', edit)
    with pytest.raises(ValueError, match='changed'):
        sync.process(app, argparse.Namespace(command='check', requests=None), history[1], False)
    assert (app / 'brand.json').read_bytes() == b'changed'


def test_fork(history, tmp_path):
    brand, first, _, _ = history
    fork = tmp_path / 'Brand'
    git(tmp_path, 'clone', '-q', '--shared', brand, fork)
    app = consumer(tmp_path / 'app', first)
    invoke(app, 'draft', 'printer', '--needed-by', 'T1', error='fetch failed')
    assert not (app / 'brand-drafts').exists()


def test_crlf(tmp_path):
    import sync

    root = consumer(tmp_path / 'app', '1' * 40)
    commit_files(
        root,
        {
            '.gitattributes': '*.json text eol=crlf\n',
            'brand.json': '{"commit":"' + '1' * 40 + '","requests":[]}\n',
        },
    )
    git(tmp_path, 'clone', '-q', root, tmp_path / 'crlf')
    root = tmp_path / 'crlf'
    file = root / 'brand.json'
    assert b'\r\n' in file.read_bytes()
    assert not git(root, 'status', '--short')
    original = file.read_bytes()
    sync.apply(
        root,
        root / '.git/brand-sync.json',
        head(root),
        {'brand.json': (original, original.replace(b'1', b'2'))},
    )
    assert b'\r\n' in file.read_bytes() and not git(root, 'status', '--short')


def test_stage_race(tmp_path, monkeypatch):
    import sync

    root = consumer(tmp_path / 'app', '1' * 40)
    before = head(root)
    pin = root / 'brand.json'
    original = pin.read_bytes()
    saved = sync.replace

    def race(*args):
        pin.write_bytes(b'staged only')
        code, _, _ = run_tree(['git', 'add', 'brand.json'], cwd=root, env=os.environ | GIT_ENV)
        pin.write_bytes(original)
        assert code, 'a second Git client entered during publication'
        saved(*args)

    monkeypatch.setattr(sync, 'replace', race)
    sync.apply(
        root, root / '.git/brand-sync.json', before, {'brand.json': (original, original.replace(b'1', b'2'))}
    )


def test_archive_buffers(history, monkeypatch):
    import tracemalloc

    import brand_run
    import pinned

    repo, _, target, _ = history
    tracemalloc.start()
    try:
        pinned.unpack(repo, target, brand_run.git)
        assert tracemalloc.get_traced_memory()[1] < 24 * 1024 * 1024
    finally:
        tracemalloc.stop()


def test_commit_hook(app, history):
    hook = app / '.git/hooks/pre-commit'
    # brand_run bounds the whole commit, hook included, so the hook sets no shorter limit of its own.
    hook.write_text('#!/bin/sh\npython3 brand_run.py check || exit 1\necho checked >.git/checked\n')
    hook.chmod(0o755)
    invoke(app, 'sync', history[2])
    assert (app / '.git/checked').is_file()


def test_commit_allows_a_whole_check(tmp_path, monkeypatch):
    import brand_run
    import render

    limits = []
    monkeypatch.setattr(render, 'supervised', lambda command, source, limit, **options: limits.append(limit))
    brand_run.git(tmp_path, 'commit', '-q', '-m', 'sync', '--only', '--', 'brand.json')
    assert len(limits) == 1 and limits[0] >= PACK_TIMEOUT


def test_cancel_during_commit(app, history):
    import time

    before = head(app)
    hook = app / '.git/hooks/pre-commit'
    hook.write_text("""#!/bin/sh
touch .git/started
kill -KILL "$(cat .git/launcher)"
sleep 1
touch .git/escaped
""")
    hook.chmod(0o755)
    code, _, err = run_tree(
        ['sh', '-c', 'echo $$ >.git/launcher && exec python3 brand_run.py sync "$1"', 'sh', history[2]],
        cwd=app,
        env=os.environ | GIT_ENV | {'GIT_ALLOW_PROTOCOL': 'file'},
        timeout=PACK_TIMEOUT,
    )
    assert code == -9 and (app / '.git/started').exists(), err
    time.sleep(1.2)
    assert not (app / '.git/escaped').exists() and head(app) == before
    hook.unlink()
    invoke(app, 'sync', history[2])
    assert git(app, 'rev-parse', 'HEAD^').strip() == before
    assert not git(app, 'status', '--short')


def test_no_restore_before_publication(tmp_path):
    import sync

    root = consumer(tmp_path / 'app', '1' * 40)
    commit_files(root, {'draft.svg': 'original'})
    (root / 'draft.svg').unlink()
    with pytest.raises(ValueError, match='dirty'):
        sync.apply(root, root / '.git/brand-sync.json', head(root), {'draft.svg': (b'original', None)})
    assert not (root / 'draft.svg').exists()


@pytest.mark.parametrize('old_marker', [False, True])
def test_repointed_fork(history, tmp_path, old_marker):
    from brand_run import REMOTE

    brand, _, target, _ = history
    fork = tmp_path / 'Brand'
    git(tmp_path, 'clone', '-q', '--shared', brand, fork)
    commit_files(fork, {'tools/pinned.py': "raise SystemExit('fork executed')"})
    git(fork, 'update-ref', 'refs/remotes/origin/main', head(fork))
    git(fork, 'remote', 'set-url', 'origin', REMOTE)
    assert git(fork, 'rev-parse', 'origin/main').strip() == head(fork)
    app = consumer(tmp_path / 'app', head(fork))
    if old_marker:
        (app / '.git' / ('brand-verified-' + head(fork))).write_bytes(head(fork).encode())
    remote = tmp_path / 'mirror'
    git(tmp_path, 'init', '-q', '-b', 'main', remote)
    git(remote, 'fetch', '-q', '--depth=1', brand, target)
    git(remote, 'update-ref', 'refs/heads/main', target)
    env = {
        'GIT_CONFIG_COUNT': '1',
        'GIT_CONFIG_KEY_0': f'url.{remote.as_uri()}.insteadOf',
        'GIT_CONFIG_VALUE_0': REMOTE,
    }
    output = invoke(app, 'draft', 'printer', '--needed-by', 'T1', error='main', env=env)
    assert 'fork executed' not in output and not (app / 'brand-drafts').exists()


def test_mid_sync_deletion(app, history, tmp_path):
    invoke(app, 'draft', 'folder_closed', '--needed-by', 'T1')
    commit_files(app, {'note': 'before'})
    before = head(app), git(app, 'write-tree'), (app / 'brand.json').read_bytes()
    # A consumer process deletes a later tracked PNG just after the SVG moves.
    (tmp_path / 'sitecustomize.py').write_text("""
import os,sys
from pathlib import Path
svg=Path('brand-drafts/folder_closed.svg')
later=Path('brand-drafts/24/folder_closed.png')
def observe(frame,event,arg):
    if frame.f_code.co_filename.endswith('/tools/sync.py') and frame.f_code.co_name=='apply':
        if event=='line' and not svg.exists() and later.exists():
            sys.settrace(None)
            later.unlink()
        return observe
sys.settrace(observe)
""")
    invoke(app, 'sync', history[2], env={'PYTHONPATH': str(tmp_path)}, error='folder_closed.png')
    assert before == (head(app), git(app, 'write-tree'), (app / 'brand.json').read_bytes())
    assert git(app, 'status', '--short') == ' D brand-drafts/24/folder_closed.png\n'


@pytest.mark.parametrize('version', ['before-slots', 'git-slots', 'after-commit'])
def test_legacy_recovery(tmp_path, version, capsys):
    import sync

    root = consumer(tmp_path / 'app', '1' * 40)
    commit_files(root, {'draft.svg': 'original'})
    base = head(root)
    journal = root / '.git/brand-sync.json'
    plan = {'parent': base, 'paths': {'draft.svg': None}}
    draft = root / 'draft.svg'
    if version == 'git-slots':
        plan['nonce'] = 'a' * 32
        draft.rename(
            journal.parent / ('brand-retired-' + 'a' * 32 + '-' + hashlib.sha256(b'draft.svg').hexdigest())
        )
    else:
        draft.unlink()
    if version == 'after-commit':
        git(root, 'commit', '-qm', 'retired', '--only', '--', 'draft.svg')
    journal.write_text(json.dumps(plan))
    os.link(journal, journal.with_suffix('.ready'))
    os.link(journal, journal.parent / 'index.lock')
    sync.finish(root, journal)
    assert not any(
        path.exists() for path in (journal, journal.with_suffix('.ready'), journal.parent / 'index.lock')
    )
    if version == 'before-slots':
        assert not draft.exists() and 'draft.svg' in capsys.readouterr().err
    else:
        assert not git(root, 'status', '--short')
        assert draft.exists() == (version == 'git-slots')


def test_cross_device(tmp_path):
    import tempfile
    from pathlib import Path

    import sync

    other = Path('/dev/shm')
    if not other.is_dir() or other.stat().st_dev == tmp_path.stat().st_dev:
        pytest.skip('requires a second filesystem')
    app = consumer(tmp_path / 'app', '1' * 40)
    commit_files(app, {'draft.svg': 'original'})
    with tempfile.TemporaryDirectory(dir=other) as scratch:
        root = Path(scratch) / 'linked'
        git(app, 'worktree', 'add', '-q', '--detach', root, head(app))
        try:
            journal = Path(git(root, 'rev-parse', '--absolute-git-dir').strip()) / 'brand-sync.json'
            assert root.stat().st_dev != journal.parent.stat().st_dev
            hook = app / '.git/hooks/pre-commit'
            hook.write_text('#!/bin/sh\nexit 1\n')
            hook.chmod(0o755)
            with pytest.raises(ValueError, match='commit failed'):
                sync.apply(root, journal, head(root), {'draft.svg': (b'original', None)})
            assert not git(root, 'status', '--short') and (root / 'draft.svg').read_bytes() == b'original'
            hook.unlink()
            sync.apply(root, journal, head(root), {'draft.svg': (b'original', None)})
            assert not (root / 'draft.svg').exists() and not git(root, 'status', '--short')
        finally:
            git(app, 'worktree', 'remove', root)


@pytest.mark.parametrize('replaced', [False, True])
@pytest.mark.parametrize('legacy', [False, True])
@pytest.mark.parametrize('external', [False, True])
@pytest.mark.parametrize('timing', ['before', 'opening', 'opened'])
def test_renamed_parent(tmp_path, monkeypatch, replaced, legacy, external, timing):
    from contextlib import contextmanager

    import sync

    root = consumer(tmp_path / 'app', '1' * 40)
    name = 'art/sub/draft.svg'
    commit_files(root, {name: 'original'})
    journal = root / '.git/brand-sync.json'
    original = root / 'art'
    moved = (tmp_path if external else root) / 'moved'

    def interrupt(*args, **kwargs):
        raise InterruptedError

    with monkeypatch.context() as patch:
        patch.setattr(sync, 'finish', interrupt)
        # Interrupt at the adjacent rename, before migration to the private slot.
        patch.setattr(sync, 'secure_original', interrupt)
        with pytest.raises(InterruptedError):
            sync.apply(root, journal, head(root), {name: (b'original', None)})
    if legacy:
        record = json.loads(journal.read_bytes())
        record.pop('parents', None)
        record.pop('private', None)
        journal.write_text(json.dumps(record))
    (slot,) = (original / 'sub').glob('.brand-retired-*')
    slot = moved / 'sub' / slot.name

    def move():
        original.rename(moved)
        if replaced:
            (original / 'sub').mkdir(parents=True)

    anchored = sync.render.anchored

    @contextmanager
    def raced(*args, **kwargs):
        if timing == 'opening':
            move()
        with anchored(*args, **kwargs) as path:
            if timing == 'opened':
                move()
            yield path

    if timing == 'before':
        move()
    with monkeypatch.context() as patch:
        patch.setattr(sync.render, 'anchored', raced)
        with pytest.raises(ValueError, match=slot.name):
            sync.finish(root, journal)
    assert journal.exists() and (journal.parent / 'index.lock').exists()
    assert original.exists() == replaced and slot.read_bytes() == b'original'
    if replaced:
        (original / 'sub').rmdir()
        original.rmdir()
    moved.rename(original)
    sync.finish(root, journal)
    assert (root / name).read_bytes() == b'original' and not git(root, 'status', '--short')


@pytest.mark.parametrize('published', [False, True])
def test_legacy_unproven_slots(tmp_path, capsys, published):
    import sync

    root = consumer(tmp_path / 'app', '1' * 40)
    commit_files(root, {'draft.svg': 'original'})
    journal = root / '.git/brand-sync.json'
    plan = {'parent': head(root), 'paths': {'draft.svg': None}, 'adjacent': True, 'nonce': 'a' * 32}
    journal.write_text(json.dumps(plan))
    os.link(journal, journal.with_suffix('.ready'))
    os.link(journal, journal.parent / 'index.lock')
    if published:
        (journal.parent / 'index.lock').unlink()
        (root / 'draft.svg').unlink()
        git(root, 'commit', '-qm', 'retired', '--only', '--', 'draft.svg')
        os.link(journal, journal.parent / 'index.lock')
    sync.finish(root, journal)
    warning = capsys.readouterr().err
    assert sync.slot_name(plan, 'draft.svg') in warning
    (evidence,) = journal.parent.glob('brand-unconfirmed-*.json')
    assert json.loads(evidence.read_bytes()) == plan
    assert not (journal.parent / 'index.lock').exists()
    assert not git(root, 'status', '--short')


def test_hook_stages_asset_folder(tmp_path):
    import sync

    app = consumer(tmp_path / 'app', '1' * 40)
    commit_files(app, {'art/keep': 'present', 'art/draft.svg': 'original'})
    hook = app / '.git/hooks/pre-commit'
    hook.write_text('#!/bin/sh\ngit add -A -- art\n')
    hook.chmod(0o755)
    sync.apply(app, app / '.git/brand-sync.json', head(app), {'art/draft.svg': (b'original', None)})
    assert git(app, 'ls-tree', '-r', '--name-only', 'HEAD', 'art') == 'art/keep\n'
    assert not git(app, 'status', '--short')


@pytest.mark.parametrize(('adjacent', 'private'), [(False, False), (True, False), (True, True)])
def test_published_reuse(tmp_path, adjacent, private):
    import sync

    app = consumer(tmp_path / 'app', '1' * 40)
    commit_files(app, {'draft.svg': 'original'})
    journal = app / '.git/brand-sync.json'
    plan = {'parent': head(app), 'paths': {'draft.svg': None}, 'adjacent': adjacent, 'nonce': 'a' * 32}
    if private:
        plan['private'] = True
    slot = (
        app / ('.' + sync.slot_name(plan, 'draft.svg'))
        if adjacent and not private
        else journal.parent / sync.slot_name(plan, 'draft.svg')
    )
    draft = app / 'draft.svg'
    draft.rename(slot)
    git(app, 'commit', '-qm', 'retire', '--only', '--', 'draft.svg')
    draft.mkdir()
    (draft / 'independent').write_bytes(b'new')
    journal.write_text(json.dumps(plan))
    os.link(journal, journal.with_suffix('.ready'))
    os.link(journal, journal.parent / 'index.lock')
    sync.finish(app, journal)
    assert not slot.exists() and not journal.exists() and not (journal.parent / 'index.lock').exists()
    assert (draft / 'independent').read_bytes() == b'new'


def test_old_slot_diagnostic(tmp_path):
    import sync

    app = consumer(tmp_path / 'app', '1' * 40)
    journal = app / '.git/brand-sync.json'
    plan = {'nonce': 'b' * 32}
    with pytest.raises(ValueError) as raised, sync.displaced(app, journal, plan, 'draft.svg') as (_, slot):
        raise ValueError('conflict')
    assert 'slot ' + slot.name + ' ' in str(raised.value)


@pytest.mark.parametrize('move', [False, True])
def test_transfer_interruption(tmp_path, monkeypatch, move):
    from pathlib import Path

    import sync

    root = consumer(tmp_path / 'consumer', '1' * 40)
    name = 'art/icon.svg'
    commit_files(root, {name: 'original', 'art/keep': 'present'})
    parent = head(root)
    journal = root / '.git/brand-sync.json'
    hook = root / '.git/hooks/pre-commit'
    hook.write_text('#!/bin/sh\ngit add -A -- art\n')
    hook.chmod(0o755)
    changes = {name: (b'original', None)}

    def interrupted(*args):
        raise InterruptedError

    def terminate_after_removal(fn):
        def run(src, *args, **kwargs):
            result = fn(src, *args, **kwargs)
            if Path(src).name.startswith('.brand-retired-'):
                raise InterruptedError
            return result

        return run

    with monkeypatch.context() as patch:
        patch.setattr(sync, 'finish', interrupted)
        for method in ('rename', 'unlink'):
            patch.setattr(os, method, terminate_after_removal(getattr(os, method)))
        with pytest.raises(InterruptedError):
            sync.apply(root, journal, parent, changes)
    (private,) = journal.parent.glob('brand-retired-*')
    assert private.read_bytes() == b'original'
    if move:
        (root / 'art').rename(root / 'renamed')
        with pytest.raises(ValueError) as exc:
            sync.finish(root, journal)
        assert str(private) in str(exc.value)
        (root / 'renamed').rename(root / 'art')
    sync.finish(root, journal)
    assert not git(root, 'status', '--short')
    sync.apply(root, journal, parent, changes)
    assert git(root, 'ls-tree', '-r', '--name-only', 'HEAD', 'art') == 'art/keep\n'
    assert not git(root, 'status', '--short')


def test_old_interrupted_transfer(tmp_path):
    import sync

    root = consumer(tmp_path / 'app', '1' * 40)
    name = 'art/icon.svg'
    commit_files(root, {name: 'original'})
    journal = root / '.git/brand-sync.json'
    plan = {
        'parent': head(root),
        'paths': {name: None},
        'adjacent': True,
        'private': True,
        'parents': {name: sync.identity(root / 'art')},
        'nonce': 'a' * 32,
    }
    journal.write_text(json.dumps(plan))
    os.link(journal, journal.parent / 'index.lock')
    os.link(journal, journal.with_suffix('.ready'))
    slot = journal.parent / sync.slot_name(plan, name)
    slot.write_bytes(b'original')
    old = root / 'art/.reconcile-old/asset'
    old.parent.mkdir()
    (root / name).rename(old)
    with pytest.raises(ValueError, match='reconcile-old'):
        sync.finish(root, journal)
    assert journal.exists() and old.read_bytes() == b'original'
    old.rename(tmp_path / 'preserved')
    sync.finish(root, journal)
    assert not git(root, 'status', '--short')


@pytest.mark.parametrize('during', ['publish', 'rollback'])
def test_request_exchange_crash(tmp_path, monkeypatch, during):
    import sync

    root = consumer(tmp_path / 'app', '1' * 40)
    name = 'art/requests.json'
    old = b'{"requests":[1]}'
    new = b'{"requests":[]}'
    commit_files(root, {name: old.decode()})
    hook = root / '.git/hooks/pre-commit'
    hook.write_text('#!/bin/sh\ngit add -A -- art\n' + ('exit 1\n' if during == 'rollback' else ''))
    hook.chmod(0o755)
    base = head(root)
    journal = root / '.git/brand-sync.json'
    rename = sync.reconcile.rename_atomic

    def stop_at_swap(first, second, flags):
        rename(first, second, flags)
        if flags == sync.reconcile.RENAME_EXCHANGE and (root / name).read_bytes() == (
            new if during == 'publish' else old
        ):
            raise RuntimeError

    def stop(*_):
        raise RuntimeError

    with monkeypatch.context() as patch:
        patch.setattr(sync.reconcile, 'rename_atomic', stop_at_swap)
        if during == 'publish':
            patch.setattr(sync, 'finish', stop)
        with pytest.raises(RuntimeError):
            sync.apply(root, journal, base, {name: (old, new)})
    sync.finish(root, journal)
    assert not git(root, 'status', '--short') and (root / name).read_bytes() == old
    hook.write_text('#!/bin/sh\ngit add -A -- art\n')
    sync.apply(root, journal, base, {name: (old, new)})
    assert git(root, 'ls-tree', '-r', '--name-only', 'HEAD', 'art') == name + '\n'
    assert git(root, 'show', 'HEAD:' + name) == new.decode()


@pytest.mark.parametrize('legacy', [False, True])
def test_restored_edit(tmp_path, monkeypatch, legacy):
    import sync

    root = consumer(tmp_path / 'app', '1' * 40)
    commit_files(root, {'draft.svg': 'original'})
    journal = root / '.git/brand-sync.json'
    plan = {
        'parent': head(root),
        'paths': {'draft.svg': None},
        'private': True,
        'direct': True,
        'adjacent': True,
        'nonce': 'e' * 32,
        'parents': {'draft.svg': sync.identity(root)},
    }
    journal.write_text(json.dumps(plan))
    os.link(journal, journal.parent / 'index.lock')
    os.link(journal, journal.with_suffix('.ready'))
    private = journal.parent / sync.slot_name(plan, 'draft.svg')
    live = root / 'draft.svg'
    live.rename(private)
    if legacy:
        os.link(private, live)
    else:
        restore = sync.restore_copy

        def interrupt(*args):
            restore(*args)
            raise RuntimeError

        with monkeypatch.context() as patch:
            patch.setattr(sync, 'restore_copy', interrupt)
            with pytest.raises(RuntimeError):
                sync.finish(root, journal)
    live.write_bytes(b'independent')
    sync.finish(root, journal)
    assert not journal.exists() and not (journal.parent / 'index.lock').exists()
    assert live.read_bytes() == b'independent' and not private.exists()


@pytest.mark.parametrize('refuse', [False, True])
def test_no_anonymous_files(tmp_path, monkeypatch, refuse):
    import errno

    import sync

    root = consumer(tmp_path / 'app', '1' * 40)
    commit_files(root, {'draft.svg': 'original'})
    pin = (root / 'brand.json').read_bytes()
    updated = pin.replace(b'1', b'2')
    changes = {'draft.svg': (b'original', None), 'brand.json': (pin, updated)}
    journal = root / '.git/brand-sync.json'
    original = os.open

    def limited(path, flags, *args, **kwargs):
        if flags & os.O_TMPFILE == os.O_TMPFILE:
            raise OSError(errno.EOPNOTSUPP, 'unsupported temporary file')
        return original(path, flags, *args, **kwargs)

    if refuse:
        hook = root / '.git/hooks/pre-commit'
        hook.write_text('#!/bin/sh\nexit 1\n')
        hook.chmod(0o755)
    with monkeypatch.context() as patch:
        patch.setattr(os, 'open', limited)
        if refuse:
            with pytest.raises(ValueError, match='commit failed'):
                sync.apply(root, journal, head(root), changes)
        else:
            sync.apply(root, journal, head(root), changes)
    assert not journal.exists() and not (journal.parent / 'index.lock').exists()
    assert not git(root, 'status', '--short') and (root / 'draft.svg').exists() == refuse
    assert (root / 'brand.json').read_bytes() == (pin if refuse else updated)
    git(root, 'add', 'brand.json')


@pytest.mark.parametrize('during', ['publish', 'restore'])
def test_interrupted_preparation(tmp_path, monkeypatch, during):
    import sync

    root = consumer(tmp_path / 'app', '1' * 40)
    commit_files(root, {'art/draft.svg': 'original', 'art/requests.json': 'before'})
    journal = root / '.git/brand-sync.json'
    changes = {'art/draft.svg': (b'original', None), 'art/requests.json': (b'before', b'after')}
    hook = root / '.git/hooks/pre-commit'
    hook.write_text('#!/bin/sh\nexit 1\n')
    hook.chmod(0o755)
    place = sync.place

    def interrupt(target, data, mode, preparation):
        if data == (b'after' if during == 'publish' else b'original'):
            preparation.write_bytes(data[:2])
            raise RuntimeError('interrupted')
        place(target, data, mode, preparation)

    def stop(*args):
        raise RuntimeError('interrupted')

    with monkeypatch.context() as patch:
        patch.setattr(sync, 'place', interrupt)
        if during == 'publish':
            patch.setattr(sync, 'finish', stop)
        with pytest.raises(RuntimeError, match='interrupted'):
            sync.apply(root, journal, head(root), changes)
    sync.finish(root, journal)
    (partial,) = journal.parent.glob('brand-partial-*')
    assert partial.read_bytes() == (b'af' if during == 'publish' else b'or')
    assert not git(root, 'status', '--short')
    hook.write_text('#!/bin/sh\ngit add -A -- art\n')
    sync.apply(root, journal, head(root), changes)
    assert git(root, 'ls-tree', '-r', '--name-only', 'HEAD', 'art') == 'art/requests.json\n'


@pytest.mark.parametrize('name', ['art/draft.svg', 'art/16/draft.png', 'art/requests.json', 'brand.json'])
def test_buffered_save(tmp_path, name):
    import sync

    root = consumer(tmp_path / 'app', '1' * 40)
    commit_files(root, {name: 'original'})
    journal = root / '.git/brand-sync.json'
    changes = {name: (b'original', b'new' if name.endswith('.json') else None)}
    parent = head(root)
    with (root / name).open('r+b') as writer:
        writer.write(b'edited!!')
        assert (root / name).read_bytes() == b'original'
        with pytest.raises(ValueError, match='writer'):
            sync.apply(root, journal, parent, changes)
        writer.flush()
    assert (root / name).read_bytes() == b'edited!!'
    assert head(root) == parent and not (journal.parent / 'index.lock').exists()
    assert not journal.exists() and git(root, 'status', '--short') == ' M ' + name + '\n'


@pytest.mark.parametrize('name', ['art/draft.svg', 'art/requests.json'])
def test_late_buffered_save(tmp_path, name, monkeypatch):
    import sync

    root = consumer(tmp_path / 'app', '1' * 40)
    commit_files(root, {name: 'original'})
    journal = root / '.git/brand-sync.json'
    parent = head(root)
    rename = sync.reconcile.rename_atomic
    opened = []

    def race(first, second, flags):
        if not opened and name.split('/')[-1] in (first.name, second.name):
            writer = (root / name).open('r+b')
            writer.write(b'lateedit')
            opened.append(writer)
        return rename(first, second, flags)

    monkeypatch.setattr(sync.reconcile, 'rename_atomic', race)
    try:
        with pytest.raises(ValueError, match='writer'):
            sync.apply(root, journal, parent, {name: (b'original', b'new' if name.endswith('.json') else None)})
    finally:
        for file in opened:
            file.close()
    assert (root / name).read_bytes() == b'lateedit'
    assert head(root) == parent and not (journal.parent / 'index.lock').exists()
    assert not journal.exists() and git(root, 'status', '--short') == ' M ' + name + '\n'


def test_no_lease_or_safe_preservation(tmp_path, monkeypatch):
    import errno

    import sync

    root = consumer(tmp_path / 'app', '1' * 40)
    commit_files(root, {'draft.svg': 'original'})
    journal = root / '.git/brand-sync.json'

    def unsupported(*_):
        raise OSError(errno.EOPNOTSUPP, 'unsupported')

    (journal.parent / 'brand-preserved').symlink_to(tmp_path)
    monkeypatch.setattr(sync.fcntl, 'fcntl', unsupported)
    with pytest.raises(ValueError, match='writer'):
        sync.apply(root, journal, head(root), {'draft.svg': (b'original', None)})
    assert not journal.exists() and not (journal.parent / 'index.lock').exists()
    assert not git(root, 'status', '--short')


@pytest.mark.parametrize('mode', ['pin', 'draft', 'refused'])
def test_unsupported_leases(tmp_path, monkeypatch, capsys, mode):
    import errno
    from contextlib import ExitStack

    import sync

    root = consumer(tmp_path / 'app', '1' * 40)
    commit_files(root, {'draft.svg': 'original'})
    journal = root / '.git/brand-sync.json'
    pin = (root / 'brand.json').read_bytes()
    plan = {'brand.json': (pin, pin.replace(b'1', b'2'))}
    if mode != 'pin':
        plan['draft.svg'] = (b'original', None)
    if mode == 'refused':
        hook = root / '.git/hooks/pre-commit'
        hook.write_text('#!/bin/sh\nexit 1\n')
        hook.chmod(0o755)

    def unsupported(*_):
        raise OSError(errno.EOPNOTSUPP, 'unsupported')

    with ExitStack() as stack:
        if mode == 'draft':
            writer = stack.enter_context((root / 'draft.svg').open('r+b'))
            writer.write(b'lateedit')
        with monkeypatch.context() as patch:
            patch.setattr(sync.fcntl, 'fcntl', unsupported)
            if mode == 'refused':
                with pytest.raises(ValueError, match='commit failed'):
                    sync.apply(root, journal, head(root), plan)
            else:
                sync.apply(root, journal, head(root), plan)
    assert not git(root, 'status', '--short')
    assert not (journal.parent / 'index.lock').exists() and not journal.exists()
    assert (root / 'brand.json').read_bytes() == (pin if mode == 'refused' else plan['brand.json'][1])
    assert (root / 'draft.svg').exists() == (mode != 'draft')
    retained = list((journal.parent / 'brand-preserved').iterdir())
    report = capsys.readouterr().err
    assert all(str(path) in report for path in retained)
    assert all(name in report for name in plan)
    assert pin in [p.read_bytes() for p in retained]
    if mode == 'draft':
        assert b'lateedit' in [p.read_bytes() for p in retained]


@pytest.mark.parametrize('linked', [True, False])
@pytest.mark.parametrize('pin', [False, True])
def test_retention_directory_swap(tmp_path, monkeypatch, linked, pin):
    import errno
    import tempfile
    from pathlib import Path

    import sync

    base = consumer(tmp_path / 'app', '1' * 40)
    commit_files(base, {'draft.svg': 'original'})
    other = Path('/dev/shm')
    if linked and (not other.is_dir() or other.stat().st_dev == tmp_path.stat().st_dev):
        pytest.skip('requires a second filesystem')
    with tempfile.TemporaryDirectory(dir=other if linked else tmp_path) as scratch:
        root = base
        if linked:
            root = Path(scratch) / 'linked'
            git(base, 'worktree', 'add', '-q', '--detach', root, head(base))
        journal = Path(git(root, 'rev-parse', '--absolute-git-dir').strip()) / 'brand-sync.json'
        directory = (root / 'build' if linked else journal.parent) / 'brand-preserved'
        moved = Path(scratch) / 'moved'
        outside = Path(scratch) / 'outside'
        outside.mkdir()

        def unsupported(*_):
            raise OSError(errno.EOPNOTSUPP, 'unsupported')

        rename = sync.reconcile.rename_atomic

        def switch(first, second, flags):
            if first.name.startswith(('.brand-retired-', '.brand-exchange-')) and not moved.exists():
                directory.rename(moved)
                directory.symlink_to(outside)
            rename(first, second, flags)

        old = (root / 'brand.json').read_bytes()
        changes = {'brand.json': (old, old.replace(b'1', b'2'))} if pin else {'draft.svg': (b'original', None)}
        before = head(root)
        with monkeypatch.context() as patch:
            patch.setattr(sync.fcntl, 'fcntl', unsupported)
            patch.setattr(sync.reconcile, 'rename_atomic', switch)
            with pytest.raises(ValueError, match='directory'):
                sync.apply(root, journal, head(root), changes)
        assert not list(outside.iterdir()) and (root / 'draft.svg').read_bytes() == b'original'
        assert head(root) == before
        directory.unlink()
        moved.rename(directory)
        if pin:
            sync.finish(root, journal)
        assert not journal.exists() and not (journal.parent / 'index.lock').exists()
        assert (root / 'brand.json').read_bytes() == old
        assert not git(root, 'status', '--short')
        if linked:
            git(base, 'worktree', 'remove', root)


@pytest.mark.parametrize('drift', [False, True])
def test_restored_history_cannot_verify_new_revision(tmp_path, history, monkeypatch, drift):
    import brand_run

    source, first, target, _ = history
    app = consumer(tmp_path / 'program', target)
    restored = app / 'build/brand-history.git'
    restored.parent.mkdir()
    git(app, 'init', '-q', '--bare', restored)
    git(restored, 'remote', 'add', 'origin', brand_run.REMOTE)
    # Simulate a restored cache using a newer mirror than the consumer trusts.
    original = brand_run.git

    def mirror(repo, *args, **kwargs):
        if args[0] == 'ls-remote':
            assert repo == app
            return f'{first}\trefs/heads/main\n'.encode()
        if args[0] == 'fetch':
            mirror_tip = target if drift or repo == restored else first
            original(repo, 'fetch', '-q', '--depth=1', str(source), mirror_tip)
            return original(repo, 'update-ref', 'refs/remotes/origin/main', mirror_tip)
        return original(repo, *args, **kwargs)

    monkeypatch.setattr(brand_run, 'git', mirror)
    with pytest.raises(ValueError, match='main'):
        brand_run.resolve(app, target)
    assert not list((app / '.git').glob('brand-verified-*'))
    assert not (app / 'build/brand' / target).exists()
    assert not (restored / 'refs/remotes/origin/main').exists()


@pytest.mark.parametrize('legacy', [False, True])
def test_first_fetch_retry(tmp_path, history, monkeypatch, legacy):
    import brand_run

    brand, _, target, _ = history
    app = consumer(tmp_path / 'app', target)
    if legacy:
        git(app, 'init', '-q', '--bare', app / '.git/brand-history.git')
    env = {
        'GIT_CONFIG_COUNT': '1',
        'GIT_CONFIG_KEY_0': f'url.{brand.as_uri()}.insteadOf',
        'GIT_CONFIG_VALUE_0': brand_run.REMOTE,
    }
    if not legacy:
        call = brand_run.git

        def interrupt(repo, *args, **kwargs):
            if args[0] == 'remote':
                raise InterruptedError
            return call(repo, *args, **kwargs)

        with monkeypatch.context() as patch:
            for k, v in env.items():
                patch.setenv(k, v)
            patch.setattr(brand_run, 'git', interrupt)
            with pytest.raises(InterruptedError):
                brand_run.resolve(app, target)
    invoke(app, 'draft', 'printer', '--needed-by', 'T1', env=env)
    invoke(app, 'draft', 'offline', '--needed-by', 'T1')


def test_offline_prior_pin(tmp_path, history):
    from brand_run import REMOTE

    source, first, target, _ = history
    remote = tmp_path / 'mirror'
    git(tmp_path, 'init', '-q', '-b', 'main', remote)
    git(remote, 'fetch', '-q', '--depth=2', source, target)
    git(remote, 'update-ref', 'refs/heads/main', first)
    env = {
        'GIT_CONFIG_COUNT': '1',
        'GIT_CONFIG_KEY_0': f'url.{remote.as_uri()}.insteadOf',
        'GIT_CONFIG_VALUE_0': REMOTE,
    }
    app = consumer(tmp_path / 'program', first)
    assert 'earlier engine' in invoke(app, 'draft', 'printer', '--needed-by', 'T1', env=env)
    commit_files(app, {'note': 'retain'})
    prior = head(app)
    git(remote, 'update-ref', 'refs/heads/main', target)
    invoke(app, 'sync', target, env=env)
    assert git(app, 'rev-parse', 'HEAD^').strip() == prior
    assert 'earlier engine' not in invoke(app, 'draft', 'printer', '--needed-by', 'T1')
    git(app, 'switch', '--detach', prior)
    assert 'earlier engine' in invoke(app, 'draft', 'printer', '--needed-by', 'T1')
    for revision in (first, target):
        cache = app / f'.git/brand-history-v3-{revision}.git'
        assert git(cache, 'rev-parse', 'refs/brand-pins/' + revision).strip() == revision


def test_parallel_first_fetch(tmp_path, history, monkeypatch):
    import time
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    import brand_run

    source, first, target, _ = history
    remote = tmp_path / 'remote'
    git(tmp_path, 'init', '-q', '-b', 'main', remote)
    git(remote, 'fetch', '-q', '--depth=2', source, target)
    git(remote, 'update-ref', 'refs/heads/main', target)
    app = consumer(tmp_path / 'app', target)
    git_call = brand_run.git

    def delayed(repo, *args, **kwargs):
        if args[0] == 'fetch':
            time.sleep(0.6)
        return git_call(repo, *args, **kwargs)

    start = Barrier(2)

    def resolve(revision):
        start.wait(timeout=10)
        return brand_run.resolve(app, revision)

    with monkeypatch.context() as patch:
        patch.setattr(brand_run, 'git', delayed)
        patch.setenv('GIT_ALLOW_PROTOCOL', 'file')
        patch.setenv('GIT_CONFIG_COUNT', '1')
        patch.setenv('GIT_CONFIG_KEY_0', f'url.{remote.as_uri()}.insteadOf')
        patch.setenv('GIT_CONFIG_VALUE_0', brand_run.REMOTE)
        with ThreadPoolExecutor(2) as pool:
            packs = list(pool.map(resolve, (target, first)))
    for pack, revision in zip(packs, (target, first), strict=True):
        assert (pack / 'tools/brand-revision').read_text().strip() == revision
        assert (
            git(
                app / f'.git/brand-history-v3-{revision}.git', 'rev-parse', 'refs/brand-pins/' + revision
            ).strip()
            == revision
        )
        commit_files(app, {'note': revision, 'brand.json': json.dumps({'commit': revision, 'requests': []})})
        out = invoke(app, 'draft', 'printer', '--needed-by', 'T1')
        assert ('earlier engine' in out) == (revision == first)


@pytest.mark.parametrize('lock', ['shallow.lock', 'refs/brand-pins/{revision}.lock'])
def test_interrupted_upgrade_retry(tmp_path, history, monkeypatch, lock):
    import brand_run

    source, first, target, _ = history
    remote = tmp_path / 'remote'
    git(tmp_path, 'init', '-q', '-b', 'main', remote)
    git(remote, 'fetch', '-q', '--depth=2', source, target)
    git(remote, 'update-ref', 'refs/heads/main', first)
    app = consumer(tmp_path / 'app', first)
    monkeypatch.setenv('GIT_ALLOW_PROTOCOL', 'file')
    monkeypatch.setenv('GIT_CONFIG_COUNT', '1')
    monkeypatch.setenv('GIT_CONFIG_KEY_0', f'url.{remote.as_uri()}.insteadOf')
    monkeypatch.setenv('GIT_CONFIG_VALUE_0', brand_run.REMOTE)
    brand_run.resolve(app, first)
    if lock == 'shallow.lock':
        prior = app / f'.git/brand-history-v3-{first}.git'
        prior.rename(app / '.git/brand-history-v2.git')
    git(remote, 'update-ref', 'refs/heads/main', target)
    call = brand_run.git

    def interrupt(repo, *args, **kwargs):
        if args[0] == ('fetch' if lock == 'shallow.lock' else 'update-ref'):
            path = repo / lock.format(revision=target)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
            raise InterruptedError
        return call(repo, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(brand_run, 'git', interrupt)
        with pytest.raises(InterruptedError):
            brand_run.resolve(app, target)
    brand_run.resolve(app, target)
    monkeypatch.setenv('GIT_ALLOW_PROTOCOL', '')
    for revision in (target, first):
        pack = brand_run.resolve(app, revision)
        assert (pack / 'tools/brand-revision').read_text().strip() == revision


@pytest.mark.parametrize('cancel', ['SIGKILL', 'SIGINT', 'job'])
def test_cancel_upgrade(tmp_path, history, cancel):
    import select
    import signal
    import subprocess
    import time
    from pathlib import Path

    from brand_run import REMOTE

    source, first, target, _ = history
    remote = tmp_path / 'remote'
    git(tmp_path, 'init', '-q', '-b', 'main', remote)
    git(remote, 'fetch', '-q', '--depth=2', source, target)
    git(remote, 'update-ref', 'refs/heads/main', first)
    app = consumer(tmp_path / 'app', first)
    # Only the cancel may end the stalled fetch, so its own limit moves out of the way of this test.
    launcher = (app / 'brand_run.py').read_text()
    assert launcher.count('GIT_LIMIT = 90\n') == 1
    commit_files(app, {'brand_run.py': launcher.replace('GIT_LIMIT = 90\n', 'GIT_LIMIT = 7200\n')})
    env = (
        os.environ
        | GIT_ENV
        | {
            'GIT_CONFIG_COUNT': '1',
            'GIT_CONFIG_KEY_0': f'url.{remote.as_uri()}.insteadOf',
            'GIT_CONFIG_VALUE_0': REMOTE,
            'GIT_ALLOW_PROTOCOL': 'file',
        }
    )
    invoke(app, 'draft', 'printer', '--needed-by', 'T1', env=env)
    commit_files(app, {'note': 'before upgrade'})
    git(remote, 'update-ref', 'refs/heads/main', target)
    metadata = app / '.git'
    unrelated = metadata / 'brand-fetch-unrelated'
    unrelated.mkdir()
    (unrelated / 'notes').write_text('keep')
    before = set(metadata.iterdir())
    marker = tmp_path / 'fetching'
    wrapper = tmp_path / 'git'
    wrapper.write_text(
        f"""#!/bin/sh
if [ "$3" = fetch ] || [ "$5" = fetch ]; then
    echo partial > "$2/incomplete-pack"
    sleep 7200 &
    echo "$$ $!" > "{marker}.new"
    mv "{marker}.new" "{marker}"
    wait
fi
exec "{shutil.which('git')}" "$@"
"""
    )
    wrapper.chmod(0o755)
    proc = subprocess.Popen(
        [sys.executable, 'brand_run.py', 'sync', target],
        cwd=app,
        env=env | {'PATH': str(tmp_path) + ':' + env['PATH']},
        start_new_session=True,
    )
    group = None
    descriptors = []
    try:
        # The fetch stalls for two hours and git may run as long, so only the cancel can end this run in time.
        deadline = time.monotonic() + 1800
        while not marker.exists():
            assert time.monotonic() < deadline and proc.poll() is None
            time.sleep(0.02)
        deadline = time.monotonic() + 1800
        pids = [int(pid) for pid in marker.read_text().split()]
        group = os.getpgid(pids[0])
        poll = select.poll()
        for pid in pids:
            descriptors.append(os.pidfd_open(pid))
            poll.register(descriptors[-1], select.POLLIN)
        if cancel == 'job':
            os.kill(proc.pid, signal.SIGSTOP)
            children = Path(f'/proc/{proc.pid}/task/{proc.pid}/children').read_text().split()
            assert len(children) == 2
            for child in children:
                os.killpg(int(child), signal.SIGKILL)
            os.killpg(group, signal.SIGKILL)
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait(timeout=1800)
            assert list(metadata.glob('*/history/incomplete-pack'))
            invoke(app, 'draft', 'printer', '--needed-by', 'T1')
            assert (unrelated / 'notes').read_text() == 'keep'
        else:
            os.killpg(proc.pid, getattr(signal, cancel))
        proc.wait(timeout=max(0, deadline - time.monotonic()))
        while True:
            exited = {fd for fd, events in poll.poll(0) if events & select.POLLIN}
            live = set(descriptors) - exited
            leftovers = set(metadata.iterdir()) - before
            if not live and not leftovers:
                break
            assert time.monotonic() < deadline, (live, leftovers)
            time.sleep(0.05)
    finally:
        for fd in descriptors:
            os.close(fd)
        for pgid in (group, proc.pid):
            if pgid is not None:
                try:
                    os.killpg(pgid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
        proc.wait()
    invoke(app, 'sync', target, env=env)


def test_preserve_replaced_history(tmp_path):
    import brand_run

    private = tmp_path / 'brand-fetch-previous'
    history = private / 'history'
    history.mkdir(parents=True)
    (private / 'owner').write_bytes(brand_run.ownership(private))
    history.rename(tmp_path / 'saved')
    history.mkdir()
    (history / 'other').write_text('keep')
    brand_run.reclaim(private)
    assert (history / 'other').read_text() == 'keep'


def test_attempt_durable_before_fetch(tmp_path, monkeypatch):
    import io
    from types import SimpleNamespace

    import brand_run

    synced = []
    sync = os.fsync

    def record(fd):
        sync(fd)
        synced.append(os.readlink(f'/proc/self/fd/{fd}'))

    class Ready(io.BytesIO):
        def write(self, name):
            path = os.fsdecode(name[:-1])
            assert synced == [path + '/owner', path + '/history', path, str(tmp_path)]
            return super().write(name)

    monkeypatch.setattr(os, 'fsync', record)
    monkeypatch.setattr(
        brand_run,
        'sys',
        SimpleNamespace(stdout=io.TextIOWrapper(Ready()), stdin=SimpleNamespace(buffer=io.BytesIO())),
    )
    brand_run.hold_directory(tmp_path)


def test_history_exchange_during_cleanup(tmp_path, monkeypatch):
    import brand_run

    private = tmp_path / 'brand-fetch-old'
    history = private / 'history'
    history.mkdir(parents=True)
    (history / 'pack').write_text('partial')
    (private / 'owner').write_bytes(brand_run.ownership(private))
    ownership = brand_run.ownership

    def exchange(*args, **kwargs):
        result = ownership(*args, **kwargs)
        history.rename(tmp_path / 'saved')
        history.mkdir()
        (history / 'other').write_text('keep')
        return result

    monkeypatch.setattr(brand_run, 'ownership', exchange)
    brand_run.reclaim(private)
    assert (history / 'other').read_text() == 'keep'


@pytest.mark.parametrize('swap', ['before_deletion', 'empty_history', 'owner'])
def test_exchange_after_validation(tmp_path, monkeypatch, swap):
    import brand_run

    private = tmp_path / 'brand-fetch-before'
    history = private / 'history'
    history.mkdir(parents=True)
    (history / 'pack').write_text('partial')
    owner = private / 'owner'
    owner.write_bytes(brand_run.ownership(private))
    target = owner if swap == 'owner' else history
    inode = target.stat().st_ino
    original = os.path.samestat
    saved = tmp_path / 'saved'

    def exchange(first, second):
        result = original(first, second)
        if result and first.st_ino == inode and not saved.exists():
            if swap == 'empty_history' and (history / 'pack').exists():
                return result
            target.rename(saved)
            if swap == 'owner':
                owner.write_bytes(b'restored')
            else:
                history.mkdir()
                if swap == 'before_deletion':
                    (history / 'pack').write_text('keep')
        return result

    monkeypatch.setattr(os.path, 'samestat', exchange)
    brand_run.reclaim(private)
    assert saved.exists()
    if swap == 'owner':
        assert owner.read_bytes() == b'restored'
    else:
        assert history.is_dir()
        assert owner.exists()
        if swap == 'before_deletion':
            assert (history / 'pack').read_text() == 'keep'
            assert not (saved / 'pack').exists()


@pytest.mark.parametrize('name', ['history', 'owner'])
def test_restore_with_open_attempt(tmp_path, monkeypatch, name):
    import brand_run

    path = tmp_path / 'brand-fetch-abcdefgh'
    (path / 'history').mkdir(parents=True)
    (path / 'owner').write_bytes(brand_run.ownership(path))
    inode = (path / name).stat().st_ino
    original = os.path.samestat
    handle = os.open(path, os.O_DIRECTORY)
    saved = tmp_path / 'saved'

    def exchange(first, second):
        result = original(first, second)
        if result and first.st_ino == inode and not path.exists() and not saved.exists():
            os.rename(name, saved, src_dir_fd=handle)
            if name == 'history':
                os.mkdir(name, dir_fd=handle)
            else:
                os.close(os.open(name, os.O_CREAT | os.O_EXCL, dir_fd=handle))
        return result

    try:
        monkeypatch.setattr(os.path, 'samestat', exchange)
        brand_run.reclaim(path)
        assert saved.exists()
        assert (path / name).exists()
        assert (path / name).stat().st_ino != inode
    finally:
        os.close(handle)


def test_interrupted_final_rmdir(tmp_path):
    import brand_run

    path = tmp_path / ('brand-fetch-abcdefgh.cleanup-' + 'a' * 32)
    path.mkdir()
    brand_run.reclaim(path)
    assert not path.exists()


@pytest.mark.parametrize('name', ['history', 'owner'])
def test_interrupted_entry_retirement(tmp_path, name):
    import brand_run

    path = tmp_path / 'brand-fetch-abcdefgh'
    (path / 'history').mkdir(parents=True)
    (path / 'owner').write_bytes(brand_run.ownership(path))
    if name == 'owner':
        (path / 'history').rmdir()
    detached = path.rename(path.with_name(path.name + '.cleanup-' + 'a' * 32))
    (detached / name).rename(detached / (f'.retire-{name}-' + 'b' * 32))
    brand_run.reclaim(detached)
    assert not detached.exists()


@pytest.mark.parametrize('stage', ['late', 'detached', 'ordinary'])
def test_retirement_late_write(tmp_path, monkeypatch, stage):
    import brand_run

    path = tmp_path / 'brand-fetch-abcdefgh'
    history = path / 'history'
    history.mkdir(parents=True)
    (path / 'owner').write_bytes(brand_run.ownership(path))
    (history / 'pack').write_text('partial')
    if stage == 'late':
        remove = os.rmdir
        fd = os.open(history, os.O_DIRECTORY)

        def late(name, **kwargs):
            if str(name).startswith('.retire-history-'):
                with os.fdopen(os.open('restored', os.O_WRONLY | os.O_CREAT, dir_fd=fd), 'w') as stream:
                    stream.write('keep')
            remove(name, **kwargs)

        try:
            with monkeypatch.context() as patch:
                patch.setattr(os, 'rmdir', late)
                brand_run.reclaim(path)
        finally:
            os.close(fd)
    else:
        (history / 'pack').unlink()
        (history / 'restored').write_text('keep')
        history.rename(path / ('.retire-history-' + 'b' * 32))
        if stage == 'detached':
            path.rename(path.with_name(path.name + '.cleanup-' + 'a' * 32))
    for _ in range(2):
        for attempt in list(tmp_path.glob('brand-fetch-*')):
            brand_run.reclaim(attempt)
        assert (history / 'restored').read_text() == 'keep'
        assert not (history / 'pack').exists()
        assert not list(path.glob('.retire-*'))


def test_no_replay_without_owner(tmp_path):
    import brand_run

    unrelated = tmp_path / 'brand-fetch-unrelated'
    entry = unrelated / ('.retire-history-' + 'c' * 32)
    entry.mkdir(parents=True)
    (entry / 'work').write_text('keep')
    brand_run.reclaim(unrelated)
    assert list(unrelated.iterdir()) == [entry]


@pytest.mark.parametrize('stage', ['live', 'retry'])
def test_retained_destination_occupied(app, monkeypatch, capsys, stage):
    import brand_run

    invoke(app, 'draft', 'printer', '--needed-by', 'T1')
    git(app, 'config', '--remove-section', f'url.{(app.parent / "Brand").resolve().as_uri()}')
    path = app / '.git/brand-fetch-abcdefgh'
    history = path / 'history'
    history.mkdir(parents=True)
    (path / 'owner').write_bytes(brand_run.ownership(path))
    if stage == 'live':
        remove = os.rmdir
        fd = os.open(history, os.O_DIRECTORY)

        def restore(name, **kwargs):
            if str(name).startswith('.retire-history-'):
                path.mkdir()
                (path / 'replacement').write_text('keep')
                with os.fdopen(os.open('restored', os.O_WRONLY | os.O_CREAT, dir_fd=fd), 'w') as stream:
                    stream.write('late')
            remove(name, **kwargs)

        try:
            with monkeypatch.context() as patch:
                patch.setattr(os, 'rmdir', restore)
                brand_run.reclaim(path)
        finally:
            os.close(fd)
        (slot,) = path.parent.glob(path.name + '.cleanup-*')
        assert str(slot) in capsys.readouterr().err
    else:
        (history / 'restored').write_text('late')
        (path / '.preserved').touch()
        slot = path.rename(path.with_name(path.name + '.cleanup-' + 'a' * 32))
        path.mkdir()
        (path / 'replacement').write_text('keep')
    for _ in range(2):
        report = invoke(app, 'draft', 'printer', '--needed-by', 'T1')
        assert str(slot) in report
        assert (slot / 'history/restored').read_text() == 'late'
        assert (path / 'replacement').read_text() == 'keep'


@pytest.mark.parametrize('damage', [b'', b'https://github.com/rizonesoft/', b'incomplete'])
def test_reverify_damaged_record(app, history, damage):
    import brand_run

    source, first, _, _ = history
    proof = app / '.git' / ('brand-verified-v2-' + first)
    proof.write_bytes(damage)
    key = f'url.{source.as_uri()}'
    git(app, 'config', '--remove-section', key)
    invoke(app, 'draft', 'printer', '--needed-by', 'T1', error='cannot verify canonical main')
    assert proof.read_bytes() == damage
    git(app, 'config', key + '.insteadOf', brand_run.REMOTE)
    invoke(app, 'draft', 'printer', '--needed-by', 'T1')
    assert proof.read_bytes() == f'{brand_run.REMOTE} refs/heads/main {first}\n'.encode()
    (previous,) = proof.parent.glob(proof.name + '.damaged-*')
    assert previous.read_bytes() == damage
    git(app, 'config', '--remove-section', key)
    invoke(app, 'draft', 'printer', '--needed-by', 'T1')


def test_sync_publication_order(tmp_path, monkeypatch):
    from pathlib import Path

    import sync

    root = consumer(tmp_path / 'program', '1' * 40)
    commit_files(root, {'draft.svg': 'original'})
    journal = root / '.git/brand-sync.json'
    pin = root / 'brand.json'
    old = pin.read_bytes()
    new = old.replace(b'1' * 40, b'2' * 40)
    synced = set()
    fsync = os.fsync
    rename = sync.reconcile.rename_atomic
    release = sync.release_slot
    link = os.link

    def record(fd):
        fsync(fd)
        synced.add(os.fstat(fd).st_ino)

    def publish(source, target, *args, **kwargs):
        if Path(target) == journal or Path(target).name.startswith('brand-retired-'):
            assert Path(source).stat().st_ino in synced
        result = link(source, target, *args, **kwargs)
        if Path(target).parent == journal.parent:
            synced.discard(journal.parent.stat().st_ino)
        return result

    def move(source, target, flags):
        if source.name == 'draft.svg' or source.name.endswith('.prepare'):
            assert journal.stat().st_ino in synced and journal.parent.stat().st_ino in synced
        if source.name.endswith('.prepare') or flags == sync.reconcile.RENAME_EXCHANGE:
            assert source.stat().st_ino in synced
        rename(source, target, flags)
        if flags == sync.reconcile.RENAME_EXCHANGE:
            synced.discard(root.stat().st_ino)

    def retire(slot, data, name):
        if name == 'brand.json':
            assert root.stat().st_ino in synced
        else:
            (private,) = journal.parent.glob('brand-retired-*')
            assert private.stat().st_ino in synced and journal.parent.stat().st_ino in synced
        release(slot, data, name)

    monkeypatch.setattr(os, 'fsync', record)
    monkeypatch.setattr(os, 'link', publish)
    monkeypatch.setattr(sync.reconcile, 'rename_atomic', move)
    monkeypatch.setattr(sync, 'release_slot', retire)
    sync.apply(root, journal, head(root), {'draft.svg': (b'original', None), 'brand.json': (old, new)})
    assert pin.read_bytes() == new and not journal.exists()


def test_recover_incomplete_history(tmp_path, history):
    from brand_run import REMOTE

    source, _, revision, _ = history
    app = consumer(tmp_path / 'app', revision)
    online = {
        'GIT_CONFIG_COUNT': '1',
        'GIT_CONFIG_KEY_0': f'url.{source.as_uri()}.insteadOf',
        'GIT_CONFIG_VALUE_0': REMOTE,
    }
    invoke(app, 'draft', 'printer', '--needed-by', 'T1', env=online)
    history = app / f'.git/brand-history-v3-{revision}.git'
    ref = 'refs/brand-pins/' + revision
    git(history, 'update-ref', '-d', ref)
    (history / 'retain').write_text('independent')
    invoke(app, 'draft', 'printer', '--needed-by', 'T1', error='cannot verify canonical main')
    assert (history / 'retain').read_text() == 'independent'
    report = invoke(app, 'draft', 'printer', '--needed-by', 'T1', env=online)
    (saved,) = history.parent.glob(history.name + '.damaged-*')
    assert str(saved) in report
    assert (saved / 'retain').read_text() == 'independent'
    assert git(history, 'rev-parse', ref).strip() == revision
    invoke(app, 'draft', 'printer', '--needed-by', 'T1')


def test_history_flush_before_publication(tmp_path, monkeypatch):
    import brand_run

    repo = tmp_path / 'private'
    ref = repo / 'refs/brand-pins/pin'
    ref.parent.mkdir(parents=True)
    ref.write_bytes(b'fixture')
    cache = tmp_path / 'published'
    events = []
    sync = os.fsync
    move = brand_run.move_exclusive

    def flush(fd):
        sync(fd)
        events.append(os.readlink(f'/proc/self/fd/{fd}'))

    def publish(source, destination):
        events.append('move')
        move(source, destination)

    monkeypatch.setattr(os, 'fsync', flush)
    monkeypatch.setattr(brand_run, 'move_exclusive', publish)
    parent = os.open(tmp_path, os.O_DIRECTORY)
    token = brand_run.LOCK.set((parent,))
    try:
        brand_run.publish_history(repo, cache, None)
    finally:
        brand_run.LOCK.reset(token)
        os.close(parent)
    assert events == [str(ref), str(ref.parent), str(repo / 'refs'), str(repo), 'move', str(tmp_path)]


@pytest.mark.parametrize('setting', ['environment', 'configuration', 'object-format'])
def test_private_history_init(tmp_path, history, setting):
    from brand_run import REMOTE

    source, _, revision, _ = history
    app = consumer(tmp_path / 'app', revision)
    template = tmp_path / 'template'
    (template / 'hooks').mkdir(parents=True)
    shared = tmp_path / 'shared'
    shared.write_text('consumer hook')
    (template / 'hooks/pre-commit').symlink_to(shared)
    env = {
        'GIT_CONFIG_COUNT': '1',
        'GIT_CONFIG_KEY_0': f'url.{source.as_uri()}.insteadOf',
        'GIT_CONFIG_VALUE_0': REMOTE,
    }
    if setting == 'environment':
        env['GIT_TEMPLATE_DIR'] = str(template)
    elif setting == 'configuration':
        env.update(GIT_CONFIG_COUNT='2', GIT_CONFIG_KEY_1='init.templateDir', GIT_CONFIG_VALUE_1=str(template))
    else:
        env['GIT_DEFAULT_HASH'] = 'sha256'
    invoke(app, 'draft', 'printer', '--needed-by', 'T1', env=env)
    cache = app / f'.git/brand-history-v3-{revision}.git'
    assert not (cache / 'hooks/pre-commit').is_symlink()
    assert git(cache, 'rev-parse', '--show-object-format').strip() == 'sha1'
    assert (template / 'hooks/pre-commit').read_text() == 'consumer hook'
    invoke(app, 'draft', 'printer', '--needed-by', 'T1')


def test_sha256_consumer_sync(tmp_path, history):
    import brand_run

    source, first, target, _ = history
    app = tmp_path / 'sha256'
    git(tmp_path, 'init', '-q', '-b', 'main', '--object-format=sha256', app)
    shutil.copy2(REPO / 'tools/brand_run.py', app)
    commit_files(app, {'.gitignore': '/build/\n', 'brand.json': json.dumps({'commit': first, 'requests': []})})
    env = {
        'GIT_CONFIG_COUNT': '1',
        'GIT_CONFIG_KEY_0': f'url.{source.as_uri()}.insteadOf',
        'GIT_CONFIG_VALUE_0': brand_run.REMOTE,
    }
    parent = head(app)
    assert len(parent) == 64
    (app / 'unrelated').write_text('staged')
    git(app, 'add', 'unrelated')
    invoke(app, 'sync', target, env=env)
    assert git(app, 'rev-parse', 'HEAD^').strip() == parent
    assert json.loads(git(app, 'show', 'HEAD:brand.json'))['commit'] == target
    assert git(app, 'diff', '--cached', '--name-only').strip() == 'unrelated'
    assert git(app, 'show', ':unrelated') == 'staged'
    assert not (app / '.git/index.lock').exists()
    assert not (app / '.git/brand-sync.json').exists()
    current = head(app)
    assert 'already current' in invoke(app, 'sync', target)
    assert head(app) == current
    invoke(app, 'sync', parent, error='expected full Brand commit')


@pytest.mark.parametrize('via_alias', [False, True])
def test_private_reference_hooks(tmp_path, history, via_alias):
    from brand_run import REMOTE

    source, first, target, _ = history
    app = consumer(tmp_path / 'app', first)
    hooks = tmp_path / 'shared'
    hooks.mkdir()
    hook = hooks / 'reference-transaction'
    hook.write_text("""#!/bin/sh
if [ "$1" = prepared ]; then
    while read -r old new ref; do
        case "$ref" in
            refs/heads/main) echo main >> "$HOOK_LOG"; exit 1 ;;
            refs/brand-pins/*) echo private >> "$HOOK_LOG"; exit 1 ;;
        esac
    done
fi
exit 0
""")
    hook.chmod(0o755)
    log = tmp_path / 'hooks.log'
    env = {
        'GIT_CONFIG_COUNT': '2',
        'GIT_CONFIG_KEY_0': f'url.{source.as_uri()}.insteadOf',
        'GIT_CONFIG_VALUE_0': REMOTE,
        'GIT_CONFIG_KEY_1': 'core.hooksPath',
        'GIT_CONFIG_VALUE_1': str(hooks),
        'HOOK_LOG': str(log),
    }

    def launch(*args, error=None):
        if not via_alias:
            return invoke(app, *args, env=env, error=error)
        code, out, err = run_tree(
            ['git', '-c', f'core.hooksPath={hooks}', '-c', 'alias.brand=!python3 brand_run.py', 'brand', *args],
            cwd=app,
            env=os.environ | GIT_ENV | env | {'GIT_ALLOW_PROTOCOL': 'file', 'GIT_CONFIG_COUNT': '1'},
            timeout=PACK_TIMEOUT,
        )
        assert code == 0 if error is None else code and error in out + err, (out, err)

    prior = head(app)
    launch('draft', 'printer', '--needed-by', 'T1')
    assert not log.exists()
    commit_files(app, {'note': 'before sync'})
    base = head(app)
    assert base != prior
    launch('sync', target, error='commit failed')
    assert log.read_text().splitlines() == ['main']
    assert head(app) == base and not git(app, 'status', '--short')
    assert not (app / '.git/index.lock').exists()
