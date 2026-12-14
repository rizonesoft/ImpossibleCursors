"""Copy this file beside brand.json. Only run consumer commands from committed Brand code."""

import fcntl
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


def git(repo, *args, optional=False, index=None, data=None):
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
    if index:
        env['GIT_INDEX_FILE'] = str(index)
    if 'commit' in args and '--only' in args:
        import render

        try:
            return render.supervised(['git', '-C', str(repo), *args], b'', 120, env=env)
        except (subprocess.TimeoutExpired, ValueError) as error:
            raise ValueError('Brand git commit failed') from error
    proc = subprocess.Popen(
        ['git', '-C', repo, *args],
        env=env,
        stdin=subprocess.DEVNULL if data is None else subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    try:
        data = proc.communicate(input=data, timeout=90)[0]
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
    directory = git(root, 'rev-parse', '--absolute-git-dir', optional=True)
    metadata = Path(os.fsdecode(directory.rstrip(b'\n'))) if directory else None
    if metadata is None:
        return resolve_history(root, revision, None)
    # The history repository and its proof records publish as one operation.
    # The separate worktree lock remains available to an invoking commit hook.
    fd = os.open(metadata, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        return resolve_history(root, revision, metadata)
    finally:
        os.close(fd)


def resolve_history(root, revision, metadata):
    def install(repo):
        # Bootstrap only from the requested object, never the sibling's files or the cache.
        code = git(repo, 'cat-file', 'blob', revision + ':tools/pinned.py')
        with tempfile.TemporaryDirectory() as temp:
            module = Path(temp) / 'pinned.py'
            module.write_bytes(code)
            api = runpy.run_path(str(module))
        return api['install'](root, revision, repo, git)

    main = 'refs/remotes/origin/main'

    # A remote URL change does not clear tracking refs. Remember only revisions
    # proved against the canonical server, outside the untrusted build tree.
    # Version 1 allowed cache-local settings to select the remote.
    proof = metadata / ('brand-verified-v2-' + revision) if metadata else None
    record = f'{REMOTE} refs/heads/main {revision}\n'.encode()

    def verified():
        return proof and not proof.is_symlink() and proof.is_file() and proof.read_bytes() == record

    def remember(repo):
        if repo == cache:
            # A later shallow fetch can sever main ancestry. Retain each
            # proved object independently of FETCH_HEAD and shallow edges.
            ref = 'refs/brand-pins/' + revision
            current = git(repo, 'rev-parse', '--verify', ref, optional=True)
            if current is None:
                git(repo, 'update-ref', ref, revision, '0' * 40)
            elif current.strip() != revision.encode():
                raise ValueError('unexpected retained Brand revision')
        if proof and not verified():
            with tempfile.TemporaryDirectory(dir=proof.parent) as temp:
                marker = Path(temp) / 'revision'
                marker.write_bytes(record)
                try:
                    os.link(marker, proof)
                except FileExistsError:
                    if not verified():
                        raise ValueError(f'unexpected verification record: {proof}') from None
        return install(repo)

    def available(repo, tip=main):
        return (
            git(repo, 'cat-file', '-t', revision, optional=True) == b'commit\n'
            and git(repo, 'merge-base', '--is-ancestor', revision, tip, optional=True) is not None
        )

    def canonical(repo):
        url = git(repo, 'config', '--get', 'remote.origin.url', optional=True) or b''
        return re.fullmatch(
            rb'(https://github.com/|git@github.com:|ssh://git@github.com/)rizonesoft/ImpossibleBrand(\.git)?/?',
            url.strip(),
            re.IGNORECASE,
        )

    # Resolve online evidence only from the consumer. Restored build files
    # never supply a repository configuration, tracking ref or transport.
    siblings = [root.parent / name for name in ('Brand', 'ImpossibleBrand')]
    sources = [repo for repo in siblings if (repo / '.git').exists() and canonical(repo) and available(repo)]
    cache = metadata / 'brand-history-v2.git' if metadata else None
    if (
        cache
        and cache.exists()
        and not cache.is_symlink()
        and canonical(cache)
        and git(cache, 'cat-file', '-t', revision, optional=True) == b'commit\n'
    ):
        sources.append(cache)
    if verified() and sources:
        return remember(sources[0])
    remote = git(root, 'ls-remote', '--refs', REMOTE, 'refs/heads/main', optional=True)
    if not remote:
        raise ValueError('Brand git fetch failed: cannot verify canonical main')
    tip = commit(remote.decode().split('\t')[0])
    for repo in sources:
        if available(repo, tip):
            return remember(repo)
    with tempfile.TemporaryDirectory(dir=metadata) as scratch:
        if cache and cache.is_symlink():
            raise ValueError('unsafe Brand history cache')
        repo = cache if cache and cache.exists() else Path(scratch) / 'history'
        if repo.resolve() != repo:
            raise ValueError('unsafe Brand history cache')
        if not repo.exists():
            git(scratch, 'init', '-q', '--bare', str(repo))
            git(repo, 'remote', 'add', 'origin', REMOTE)
        if not canonical(repo):
            raise ValueError('unexpected Brand history cache')
        depth = 1
        while True:
            git(repo, 'fetch', '--quiet', '--no-tags', f'--depth={depth}', REMOTE, 'refs/heads/main')
            if available(repo, tip):
                if cache and repo != cache:
                    # Expose the initial history only once it is configured
                    # and its first verified revision is present.
                    os.rename(repo, cache)
                    repo = cache
                return remember(repo)
            if not (repo / 'shallow').exists() or depth >= 1048576:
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
