"""Copy this file beside brand.json. Only run consumer commands from committed Brand code."""

import json
import os
import re
import runpy
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

REMOTE = 'https://github.com/rizonesoft/ImpossibleBrand.git'


def git(repo, *args, optional=False):
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(('GIT_TRACE', 'GIT_CURL_VERBOSE'))
        and k
        not in [
            'GIT_DIR',
            'GIT_WORK_TREE',
            'GIT_INDEX_FILE',
            'GIT_COMMON_DIR',
            'GIT_PREFIX',
            'GIT_NAMESPACE',
            'GIT_OBJECT_DIRECTORY',
            'GIT_ALTERNATE_OBJECT_DIRECTORIES',
            'GIT_SHALLOW_FILE',
            'GIT_GRAFT_FILE',
        ]
    }
    env.update(GIT_NO_REPLACE_OBJECTS='1', GIT_NO_LAZY_FETCH='1', GIT_TERMINAL_PROMPT='0')
    proc = subprocess.Popen(
        ['git', '-C', repo, *args],
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    try:
        data = proc.communicate(timeout=90)[0]
    except BaseException as exc:
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGKILL)
        proc.communicate()
        if isinstance(exc, subprocess.TimeoutExpired):
            raise TimeoutError('Brand Git timeout') from None
        raise
    if not proc.returncode:
        return data
    if not optional:
        raise ValueError(f'Brand git {next(a for a in args if not a.startswith("-"))} failed')


def unique(items):
    if len(dict(items)) != len(items):
        raise ValueError('duplicate pin fields')
    return dict(items)


def pin(root):
    path = root / 'brand.json'
    if path.is_symlink():
        raise ValueError('linked pin')
    if path.exists():
        return json.loads(path.read_bytes(), object_pairs_hook=unique)['commit'], False
    path = root / 'todo/imports.json'
    if path.resolve() != path:
        raise ValueError('linked imports')
    sources = json.loads(path.read_bytes(), object_pairs_hook=unique)['sources']
    (revision,) = [v['commit'] for v in sources.values() if isinstance(v, dict) and v.get('kind') == 'brand']
    return revision, True


def commit(value):
    if not isinstance(value, str) or not re.fullmatch('[a-f0-9]{40}', value):
        raise ValueError('expected full Brand commit')
    return value


def resolve(root, revision):
    commit(revision)

    def install(repo):
        # Bootstrap only from the requested object, never the sibling's files or the cache.
        code = git(repo, 'cat-file', 'blob', revision + ':tools/pinned.py')
        with tempfile.TemporaryDirectory() as temp:
            module = Path(temp) / 'pinned.py'
            module.write_bytes(code)
            api = runpy.run_path(str(module))
        return api['install'](root, revision, repo, git)

    for name in ('Brand', 'ImpossibleBrand'):
        repo = root.parent / name
        if not (repo / '.git').exists() or git(repo, 'cat-file', '-t', revision, optional=True) != b'commit\n':
            continue
        main = 'refs/remotes/origin/main'
        if git(repo, 'show-ref', '--verify', main, optional=True) is None:
            main = 'refs/heads/main'
        if git(repo, 'merge-base', '--is-ancestor', revision, main, optional=True) is not None:
            return install(repo)
    with tempfile.TemporaryDirectory() as tmp:
        git(tmp, 'init', '-q', '--bare')
        depth = 1
        while True:
            git(tmp, 'fetch', '--quiet', '--no-tags', f'--depth={depth}', REMOTE, 'refs/heads/main')
            if (
                git(tmp, 'cat-file', '-t', revision, optional=True) == b'commit\n'
                and git(tmp, 'merge-base', '--is-ancestor', revision, 'FETCH_HEAD', optional=True) is not None
            ):
                return install(tmp)
            if not (Path(tmp) / 'shallow').exists() or depth >= 1048576:
                raise ValueError('expected Brand commit on main')
            depth *= 8


def launch(args):
    if not args or args[0] not in ('draft', 'check', 'sync'):
        raise ValueError('expected draft, check or sync')
    root = Path.cwd()
    current, system = pin(root)
    revision = commit(current)
    if args[0] == 'sync':
        if system:
            raise ValueError('use the OS importer')
        revision = commit(args[1] if len(args) > 1 else None)
    engine = resolve(root, revision) / 'tools/icon_engine.py'
    os.execv(sys.executable, [sys.executable, '-B', str(engine), *args])


if __name__ == '__main__':
    try:
        launch(sys.argv[1:])
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError) as error:
        sys.exit(f'brand_run: {error}')
