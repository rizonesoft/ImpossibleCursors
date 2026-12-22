"""Exercise the installed project hook and unattended checks in disposable repositories."""
from collections import Counter
from hashlib import sha256
import io
import json
import os
import runpy
import shutil

import palette
import pytest
from gitfixtures import PACK_TIMEOUT, GIT_ENV, REPO, commit_files, git, run_probe, run_tree

PROFILE = json.loads((REPO / '.conclave/unattended.json').read_text())
PREFLIGHT = runpy.run_path(str(REPO / 'scripts/unattended-preflight.py'))
STALE = 'pack/manifest.json: missing or stale'


@pytest.fixture
def repo(tmp_path):
    return make_repo(tmp_path, REPO)


def make_repo(tmp_path, source):
    root = tmp_path / 'brand'
    root.mkdir()
    git(root, 'init', '-q', '-b', 'main')
    for name in ('.githooks', 'scripts', 'tools', 'parts', 'design', 'contract', 'pack', 'icons', 'site',
                 'identity', 'cursors', 'wallpapers', 'todo', 'defaults.json', 'palette.json', 'LICENSE', 'CREDITS.md', '.gitignore'):
        if (source / name).is_symlink():
            raise ValueError(f"linked fixture root {name}")
        if (source / name).is_dir():
            shutil.copytree(source / name, root / name, symlinks=True,
                            ignore=shutil.ignore_patterns('__pycache__', 'tests'))
        else:
            shutil.copy2(source / name, root / name)
    (root / 'docs').mkdir()
    shutil.copy2(source / 'docs/icons.md', root / 'docs')
    commit_files(root, {'README.md': 'fixture'})
    git(root, 'config', 'core.hooksPath', '.githooks')
    return root


def hook(repo, **extra):
    scratch = repo.parent / 'scratch'
    scratch.mkdir(exist_ok=True)
    env = dict(os.environ, **GIT_ENV, TMPDIR=str(scratch))
    before = git(repo, 'write-tree'), git(repo, 'diff', '--binary')
    code, out, err = run_tree(['git', 'hook', 'run', 'pre-commit'], cwd=repo, env=env | extra, timeout=PACK_TIMEOUT)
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
    assert 'Impossible OS: git fetch failed: remote repository unavailable' in run_probe(root, 'fetch')[1].splitlines()[-1]
    out = checks(root, 'fetch')
    assert 'FAIL check fetch' in out and 'Impossible OS: git fetch failed: remote repository unavailable' in out, out


def test_failed_batch(tmp_path, monkeypatch):
    monkeypatch.setenv('PYTEST_ADDOPTS', '--collect-only')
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
    code, out, err = run_tree([shutil.which('bash'), 'scripts/test.sh', '--queued'], cwd=tmp_path)
    assert code == 1 and (tmp_path / 'queued').exists() and '1 failed' in out, (out, err)


def test_start_is_not_gated_on_the_full_suite():
    # On 2026-12-21 one timing-sensitive test failed the 2.5-hour suite twice and refused the start both times.
    # The suite runs in CI and in each section's own gates; the start keeps only the quick checks.
    names = [c['name'] for c in PROFILE['preflight']]
    assert names == ['fetch', 'todo-graph', 'plan-sync', 'review-pin', 'icons', 'brand-check']
    assert all(c['timeout_seconds'] <= 600 for c in PROFILE['preflight'])


def test_without_bosun(tmp_path):
    (tmp_path / 'dirname').symlink_to(shutil.which('dirname'))
    fake = tmp_path / 'python3'
    fake.write_text('#!/bin/sh\necho "$@"\n')
    fake.chmod(0o755)
    code, out, err = run_tree([shutil.which('bash'), 'scripts/test.sh', '--queued'],
                              cwd=REPO, env=dict(os.environ, PATH=str(tmp_path)))
    assert code == 0 and out.count('-m pytest -q') == 4, (out, err)


def test_replacement_cannot_mask_stale_index(repo):
    manifest = repo / 'pack/manifest.json'
    good = git(repo, 'rev-parse', ':pack/manifest.json').strip()
    manifest.write_bytes(manifest.read_bytes() + b'\n')
    git(repo, 'add', 'pack')
    stale = git(repo, 'rev-parse', ':pack/manifest.json').strip()
    git(repo, 'replace', stale, good)
    code, out = hook(repo)
    assert code and STALE in out, out


def test_fixture_does_not_copy_external_files(tmp_path):
    source = tmp_path / 'source'
    external = tmp_path / 'external'
    external.mkdir()
    (external / 'marker').write_text('outside')
    for name in ('.githooks', 'scripts', 'tools', 'parts', 'design', 'contract', 'pack', 'icons', 'site',
                 'identity', 'cursors', 'wallpapers', 'todo', 'defaults.json', 'palette.json', 'LICENSE', 'CREDITS.md', '.gitignore'):
        (source / name).mkdir(parents=True)
    (source / 'docs').mkdir()
    (source / 'docs/icons.md').write_text('fixture')
    (source / 'design/new').symlink_to(external)
    root = make_repo(tmp_path, source)
    assert 'marker' not in git(root, 'ls-files')


def test_long_fetch_reason(world):
    root = world['brand']
    (root / '.conclave').mkdir()
    (root / '.conclave/local.toml').write_text(f'[paths]\nimpossible_os = "{"missing/" * 30}"\n')
    out = checks(root, 'fetch')
    assert 'FAIL check fetch' in out and 'Impossible OS: paths.impossible_os is not a git checkout' in out, out


def test_docs_hook_order_without_packages(repo):
    (repo / 'README.md').write_text('docs')
    git(repo, 'add', 'README.md')
    fake = repo.parent / 'python3'
    log = repo.parent / 'commands'
    fake.write_text(f'#!/bin/sh\necho "$@" >> "{log}"\nexec "{shutil.which("python3")}" -S "$@"\n')
    fake.chmod(0o755)
    code, out = hook(repo, PATH=f"{repo.parent}:{os.environ['PATH']}")
    commands = log.read_text()
    assert commands.index('todo-graph.py') < commands.index('check_icons.py --staged') < commands.index('check.py --staged')
    assert code == 0, out


def test_icon_only_commit_checks_fingerprints(repo):
    name = 'icons/src/camera.svg'
    drawing = repo / name
    drawing.write_bytes(drawing.read_bytes() + b'\n')
    git(repo, 'add', name)
    assert git(repo, 'diff', '--cached', '--name-only').strip() == name
    code, out = hook(repo)
    assert code and '0 problems' in out and f'fingerprint: missing or stale {name}' in out, out


def test_preflight_fetch_reason_omits_remote_details(world, monkeypatch):
    fake = world['tmp'] / 'git'
    fake.write_text(f'''#!/bin/sh
case " $* " in
    *" fetch "*) echo "fatal: Authentication failed for 'private-fixture-marker'" >&2; exit 128 ;;
esac
exec "{shutil.which('git')}" "$@"
''')
    fake.chmod(0o755)
    monkeypatch.setenv('PATH', f"{world['tmp']}:{os.environ['PATH']}")
    out = checks(world['brand'], 'fetch')
    assert 'Impossible OS: git fetch failed: authentication failed' in out and 'private-fixture-marker' not in out


def test_palette_commit_renders_once(repo):
    source = repo / 'palette.json'
    source.write_bytes(source.read_bytes() + b'\n')
    git(repo, 'add', 'palette.json')
    converter = repo.parent / 'rsvg-convert'
    calls = repo.parent / 'main-renders'
    converter.write_text(f'''#!/bin/sh
if [ "$2" = 256 ]; then
    input=$(mktemp) || exit 1
    trap 'rm -f "$input"' EXIT
    cat > "$input"
    sha256sum < "$input" >> "{calls}"
    "{shutil.which('rsvg-convert')}" "$@" < "$input"
    exit $?
fi
exec "{shutil.which('rsvg-convert')}" "$@"
''')
    converter.chmod(0o755)
    code, out = hook(repo, PATH=f"{repo.parent}:{os.environ['PATH']}")
    assert code == 0, out
    # App layer diagnostics also run at 256px. Count each full drawing by its input bytes.
    observed = Counter(line.split()[0] for line in calls.read_text().splitlines())
    lookup = palette.theme_lookup(roles=palette.read(source)['roles'])
    tokens = json.loads((repo / 'contract/os.json').read_bytes())['tokens']
    expected = Counter()
    for key in json.loads((repo / 'icons/status.json').read_bytes()):
        app = key.startswith('app_')
        path = repo / 'icons' / ('apps' if app else 'src') / (key.removeprefix('app_') + '.svg')
        data = palette.transform(path.read_bytes(), lookup, tokens=tokens, token_theme='light', allow_literals=app)
        expected[sha256(data).hexdigest()] += 1
    assert {digest: observed[digest] for digest in expected} == expected
