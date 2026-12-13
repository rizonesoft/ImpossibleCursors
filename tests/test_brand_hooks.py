"""Exercise the installed project hook and unattended checks in disposable repositories."""
import io
import json
import os
import runpy
import shutil

import pytest
from gitfixtures import GIT_ENV, REPO, commit_files, git, run_probe, run_tree

PROFILE = json.loads((REPO / '.conclave/unattended.json').read_text())
PREFLIGHT = runpy.run_path(str(REPO / 'scripts/unattended-preflight.py'))
STALE = 'pack/manifest.json: missing or stale'


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / 'brand'
    root.mkdir()
    git(root, 'init', '-q', '-b', 'main')
    for name in ('.githooks', 'scripts', 'tools', 'design', 'contract', 'pack', 'icons',
                 'identity', 'cursors', 'wallpapers', 'defaults.json', 'palette.json', 'LICENSE', '.gitignore'):
        if (REPO / name).is_dir():
            shutil.copytree(REPO / name, root / name, ignore=shutil.ignore_patterns('__pycache__', 'tests'))
        else:
            shutil.copy2(REPO / name, root / name)
    commit_files(root, {'README.md': 'fixture'})
    git(root, 'config', 'core.hooksPath', '.githooks')
    return root


def hook(repo, **extra):
    scratch = repo.parent / 'scratch'
    scratch.mkdir(exist_ok=True)
    env = dict(os.environ, **GIT_ENV, TMPDIR=str(scratch))
    before = git(repo, 'write-tree'), git(repo, 'diff', '--binary')
    code, out, err = run_tree(['git', 'hook', 'run', 'pre-commit'], cwd=repo, env=env | extra, timeout=90)
    assert before == (git(repo, 'write-tree'), git(repo, 'diff', '--binary'))
    assert not list(scratch.iterdir())
    return code, out + err


def test_partial_staging(repo):
    manifest = repo / 'pack/manifest.json'
    good = manifest.read_bytes()
    manifest.write_bytes(good + b'\n')
    git(repo, 'add', 'pack')
    manifest.write_bytes(good)
    code, out = hook(repo)
    assert code and STALE in out, out
    git(repo, 'add', 'pack')
    (repo / 'design/new.json').write_text('{}')
    git(repo, 'add', 'design')
    manifest.write_bytes(b'broken')
    code, out = hook(repo)
    assert not code and 'Brand pack verified' in out, out
    assert manifest.read_bytes() == b'broken'


@pytest.mark.parametrize('change', ['link', 'delete', 'rename', 'docs', 'snapshot'])
def test_staged_changes(repo, change):
    extra = {}
    if change == 'link':
        (repo / 'design/new.json').symlink_to('apps.json')
    elif change == 'delete':
        (repo / 'pack/manifest.json').unlink()
    elif change == 'rename':
        (repo / 'pack/manifest.json').rename(repo / 'elsewhere.json')
    elif change == 'docs':
        (repo / 'README.md').write_text('new')
    else:
        (repo / 'design/new.json').write_text('{}')
        fake = repo.parent / 'git'
        fake.write_text(f'#!/bin/sh\ncase " $* " in *" cat-file "*) exit 19;; esac\nexec {shutil.which("git")} "$@"\n')
        fake.chmod(0o755)
        extra['GIT_EXEC_PATH'] = str(repo.parent)
    git(repo, 'add', '-A')
    code, out = hook(repo, **extra)
    if change == 'docs':
        assert not code and 'Brand pack verified' not in out, out
    elif change == 'snapshot':
        assert code and 'staged snapshot' in out, out
    else:
        assert code and ('design/new.json' if change == 'link' else 'pack/manifest.json') in out, out


def checks(root, *names, resume=False):
    stream = io.StringIO()
    report = PREFLIGHT['Report'](stream)
    profile = dict(PROFILE, preflight=[c for c in PROFILE['preflight'] if c['name'] in names])
    PREFLIGHT['check_git'](root, profile, report, resuming=resume)
    PREFLIGHT['check_profile_commands'](root, profile, report)
    return stream.getvalue()


def test_clean_and_interrupted_preflight(repo):
    manifest = repo / 'pack/manifest.json'
    stale = manifest.read_bytes() + b'\n'
    manifest.write_bytes(stale)
    for resume in (False, True):
        out = checks(repo, 'brand-check', resume=resume)
        assert ('PASS git-clean' if resume else 'FAIL git-clean') in out
        assert f'FAIL check brand-check: exit 1: {STALE}' in out, out
        assert manifest.read_bytes() == stale
    git(repo, 'config', '--unset', 'core.hooksPath')
    commit_files(repo, {})
    out = checks(repo, 'icons', 'brand-check')
    assert 'PASS git-clean' in out and 'PASS check icons' in out, out
    assert f'FAIL check brand-check: exit 1: {STALE}' in out, out


def test_fetch_preflight(world):
    root = world['brand']
    commit_files(world['os_work'], {'docs/design/brand-contract.json': '{}'})
    git(world['os_work'], 'push', '-q', 'origin', 'main')
    assert run_probe(root, 'contract')[0] == 1
    assert 'PASS check fetch' in checks(root, 'fetch')
    assert run_probe(root, 'contract')[0] == 0

def test_failed_fetch(world):
    root = world['brand']
    world['os_bare'].rename(world['tmp'] / 'offline')
    assert 'Impossible OS: git fetch failed' in run_probe(root, 'fetch')[1].splitlines()[-1]
    out = checks(root, 'fetch')
    assert 'FAIL check fetch' in out and 'Impossible OS: git fetch failed' in out, out


def test_failed_batch(tmp_path, monkeypatch):
    names = [c['name'] for c in PROFILE['preflight']]
    assert names == ['fetch', 'todo-graph', 'plan-sync', 'review-pin', 'icons', 'brand-check', 'tests']
    git(tmp_path, 'init', '-q', '-b', 'main')
    fake = tmp_path / 'bosun'
    fake.write_text('#!/bin/sh\n[ "$1 $2" = "run --" ] || exit 7\ntouch queued\nshift 2\nexec "$@"\n')
    fake.chmod(0o755)
    monkeypatch.setenv('PATH', f"{tmp_path}:{os.environ['PATH']}")
    commit_files(tmp_path, {'scripts/test.sh': (REPO / 'scripts/test.sh').read_text(),
                            'tests/test_ok.py': 'def test_ok(): pass',
                            'scripts/tests/test_three_pass.py': 'def test_ok(): pass',
                            'scripts/tests/test_run.py': 'def test_ok(): pass',
                            'scripts/tests/test_last.py': 'def test_last(): assert False'})
    out = checks(tmp_path, 'tests')
    assert (tmp_path / 'queued').exists() and 'FAIL check tests: exit 1: 1 failed' in out, out


def test_suite_timeout_covers_all_batches():
    # The real preflight timed out partway through batch three at 900 seconds.
    suite = next(c for c in PROFILE['preflight'] if c['name'] == 'tests')
    assert suite['timeout_seconds'] >= 4 * 900


def test_without_bosun(tmp_path):
    (tmp_path / 'dirname').symlink_to(shutil.which('dirname'))
    fake = tmp_path / 'python3'
    fake.write_text('#!/bin/sh\necho "$@"\n')
    fake.chmod(0o755)
    code, out, err = run_tree([shutil.which('bash'), 'scripts/test.sh', '--queued'],
                              cwd=REPO, env=dict(os.environ, PATH=str(tmp_path)))
    assert code == 0 and out.count('-m pytest -q') == 4, (out, err)
