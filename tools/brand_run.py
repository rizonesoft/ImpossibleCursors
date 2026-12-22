"""Copy this file beside brand.json. Only run consumer commands from committed Brand code."""

import ctypes
import errno
import fcntl
import json
import os
import re
import runpy
import select
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
from contextlib import ExitStack, contextmanager
from contextvars import ContextVar
from pathlib import Path

REMOTE = 'https://github.com/rizonesoft/ImpossibleBrand.git'

# Seconds before a git call counts as hung. A commit runs the program's own hooks, which may check its whole build:
# on a busy machine one such check took over ten minutes, so a commit has an hour.
GIT_LIMIT = 90
COMMIT_LIMIT = 3600


def git(repo, *args, optional=False, index=None, data=None, private_history=False):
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
    operation = next(a for a in args if not a.startswith('-'))
    if private_history:
        # Reference transactions in the private bare cache use its own hooks.
        # Consumer operations keep the developer's complete Git configuration.
        args = ('-c', f'core.hooksPath={repo / "hooks"}', *args)
    if index:
        env['GIT_INDEX_FILE'] = str(index)
    if 'commit' in args and '--only' in args:
        import render

        try:
            return render.supervised(['git', '-C', str(repo), *args], b'', COMMIT_LIMIT, env=env)
        except (subprocess.TimeoutExpired, ValueError) as error:
            raise ValueError('Brand git commit failed') from error
    # A separate interpreter can safely supervise Git even from a worker thread.
    with tempfile.TemporaryFile() as stream, tempfile.TemporaryFile() as output:
        if data is not None:
            stream.write(data)
            stream.seek(0)
        source = stream.fileno()
        # Closing stdin cancels the whole Git group on signal or exception.
        with subprocess.Popen(
            [*HELPER, 'supervise', str(source), 'git', '-C', repo, *args],
            env=env,
            stdin=subprocess.PIPE,
            stdout=output,
            stderr=subprocess.DEVNULL,
            pass_fds=(source, *LEASE.get(), *LOCK.get()),
            start_new_session=True,
        ) as proc:
            proc.wait()
        if proc.returncode == 2:
            raise TimeoutError('Brand Git timeout')
        if not proc.returncode:
            output.seek(0)
            return output.read()
    if not optional:
        raise ValueError(f'Brand git {operation} failed')


# The copied launcher must work before the pinned modules are available.
HELPER = [
    sys.executable,
    '-I',
    '-S',
    '-c',
    'import runpy, sys; runpy.run_path(sys.argv[1])[sys.argv[2]](*sys.argv[3:])',
    str(Path(__file__).resolve()),
]
LEASE = ContextVar('attempt', default=())
LOCK = ContextVar('metadata_lock', default=())


def supervise(source, *command):
    poll = select.poll()
    poll.register(sys.stdin, select.POLLIN)
    child = subprocess.Popen(command, stdin=int(source), start_new_session=True)
    try:
        done = os.pidfd_open(child.pid)
        poll.register(done, select.POLLIN)
        finished = (done, select.POLLIN) in poll.poll(GIT_LIMIT * 1000)
    finally:
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        code = child.wait()
    sys.exit(int(code != 0) if finished else 2)


def attempt_name(path):
    return re.sub(r'\.cleanup-[0-9a-f]{32}$', '', path.name)


def move_exclusive(source, target, directory=-100):
    # RENAME_NOREPLACE keeps an independently restored destination intact.
    rename = ctypes.CDLL(None, use_errno=True).renameat2
    if rename(directory, os.fsencode(source), directory, os.fsencode(target), 1):
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), target)


def retire_entry(directory, name, checked):
    # An open descriptor can still publish at the old name after detachment.
    # Take that entry first, then compare what we actually took.
    private = f'.retire-{name}-{os.urandom(16).hex()}'
    move_exclusive(name, private, directory)
    claimed = os.stat(private, dir_fd=directory, follow_symlinks=False)
    if not os.path.samestat(os.fstat(checked), claimed):
        move_exclusive(private, name, directory)
        return False
    try:
        if name == 'history':
            os.rmdir(private, dir_fd=directory)
        else:
            os.unlink(private, dir_fd=directory)
    except OSError as error:
        if error.errno == errno.ENOTEMPTY and name == 'history':
            preserve_history(directory)
            move_exclusive(private, name, directory)
            return False
        move_exclusive(private, name, directory)
        raise
    return True


def preserve_history(directory):
    # Once emptied, any new content is independent. Persist that fact before
    # returning it to the ordinary name, including during crash recovery.
    try:
        os.close(os.open('.preserved', os.O_CREAT | os.O_EXCL, 0o600, dir_fd=directory))
    except FileExistsError:
        pass
    os.fsync(directory)


def return_attempt(slot, ordinary, preserved):
    retained = slot
    if slot != ordinary:
        try:
            move_exclusive(slot, ordinary)
            retained = ordinary
        except FileExistsError:
            # A restore occupies the public name. Both attempts stay intact.
            preserved = True
    if preserved:
        print(f'Brand retained late changes at {retained}', file=sys.stderr)


def ownership(path, directory=None, history=None):
    outer = path.lstat() if directory is None else os.fstat(directory)
    inner = (path / 'history').lstat() if history is None else os.fstat(history)
    return f'Brand fetch v1 {attempt_name(path)} {outer.st_ino} {inner.st_ino}\n'.encode()


def reclaim(path):
    # Verify and empty the same open directory. A concurrent restore must
    # never redirect recursive removal into a replacement tree.
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY
    with ExitStack() as stack:

        def opened(name, mode, parent=None):
            fd = os.open(name, mode, dir_fd=parent)
            stack.callback(os.close, fd)
            return fd

        def same(fd, name, parent=None):
            return os.path.samestat(os.fstat(fd), os.stat(name, dir_fd=parent, follow_symlinks=False))

        if path.is_symlink() or not path.is_dir():
            return
        directory = opened(path, flags)
        ordinary = path.with_name(attempt_name(path))
        if ordinary != path and not os.listdir(directory) and same(directory, path):
            path.rmdir()
            return
        # Recover both ordinary and detached attempts, but only after
        # proving ownership from the actual marker, even mid-rename.
        names = os.listdir(directory)
        claims = [key for key in names if re.fullmatch(r'\.retire-(owner|history)-[0-9a-f]{32}', key)]
        if len(claims) > 1:
            return
        claim = claims[0] if claims else ''
        owner = claim if claim.startswith('.retire-owner-') else 'owner'
        source = claim if claim.startswith('.retire-history-') else 'history'
        try:
            if not stat.S_ISREG(os.stat(owner, dir_fd=directory, follow_symlinks=False).st_mode):
                return
            marker = opened(owner, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, directory)
        except FileNotFoundError:
            return
        record = os.read(marker, 512)
        prefix = f'Brand fetch v1 {ordinary.name} {os.fstat(directory).st_ino} '.encode()
        if not re.fullmatch(re.escape(prefix) + rb'[0-9]+\n', record):
            return
        try:
            history = opened(source, flags, directory)
        except NotADirectoryError:
            return
        except FileNotFoundError:
            history = None
        if history is not None and (ordinary != path or claim) and os.listdir(history):
            preserve_history(directory)
        if claim:
            try:
                move_exclusive(claim, claim.split('-')[1], directory)
            except FileExistsError:
                return
        if '.preserved' in os.listdir(directory):
            return_attempt(path, ordinary, True)
            return
        if history is not None:
            if record != ownership(path, directory, history) or not same(history, 'history', directory):
                return
            with os.scandir(history) as entries:
                for entry in entries:
                    if entry.is_dir(follow_symlinks=False):
                        shutil.rmtree(entry.name, dir_fd=history)
                    else:
                        os.unlink(entry.name, dir_fd=history)
            if not same(history, 'history', directory):
                return
        if not same(marker, 'owner', directory) or not same(directory, path):
            return
        # Detach the entire empty attempt before final removal. A restore
        # at the public name can no longer change the entries we remove.
        # A crash leaves the original ownership evidence discoverable.
        slot = path.with_name(f'{attempt_name(path)}.cleanup-{os.urandom(16).hex()}')
        move_exclusive(path, slot)
        try:
            if not same(directory, slot) or not same(marker, 'owner', directory):
                return
            if history is not None:
                if not same(history, 'history', directory):
                    return
                if not retire_entry(directory, 'history', history):
                    return
                os.fsync(directory)
            if set(os.listdir(directory)) != {'owner'}:
                return
            if not retire_entry(directory, 'owner', marker):
                return
            slot.rmdir()
        finally:
            if os.path.lexists(slot):
                return_attempt(slot, ordinary, '.preserved' in os.listdir(directory))


def hold_directory(*location):
    path = Path(tempfile.mkdtemp(prefix='brand-fetch-', dir=location[0] if location else None))
    try:
        (path / 'history').mkdir()
        with (path / 'owner').open('xb') as marker:
            marker.write(ownership(path))
            marker.flush()
            os.fsync(marker.fileno())
        for directory in (path / 'history', path, path.parent):
            fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        sys.stdout.buffer.write(os.fsencode(path) + b'\0')
        sys.stdout.flush()
        sys.stdin.buffer.read()
    finally:
        reclaim(path)


@contextmanager
def attempt(metadata):
    # The launcher and its Git supervisors hold the write end until every
    # process using this private directory has exited, even on SIGKILL.
    location = [metadata] if metadata else []
    with subprocess.Popen(
        [*HELPER, 'hold_directory', *location],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        pass_fds=LOCK.get(),
        start_new_session=True,
    ) as holder:
        token = LEASE.set((holder.stdin.fileno(),))
        try:
            name = holder.stdout.read1(4096)
            if not name.endswith(b'\0'):
                raise OSError('Brand history setup failed')
            yield os.fsdecode(name[:-1])
        finally:
            LEASE.reset(token)
    if holder.returncode:
        raise OSError('Brand history cleanup failed')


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
        # The directory owner and supervisors inherit this same flock so
        # recovery cannot race a cancelled launcher's live cleanup.
        token = LOCK.set((fd,))
        try:
            for path in metadata.glob('brand-fetch-*'):
                reclaim(path)
            return resolve_history(root, revision, metadata)
        finally:
            LOCK.reset(token)
    finally:
        os.close(fd)


def publish_history(repo, cache, damaged):
    # Flush fetched objects, refs and containing directories from leaves to
    # root before exposing a cache that a later offline launch will trust.
    def fail(error):
        raise error

    for _, _, files, directory in os.fwalk(repo, topdown=False, onerror=fail):
        for name in files:
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=directory)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        os.fsync(directory)
    parent = LOCK.get()[0]
    if damaged is not None:
        if cache.is_symlink() or not os.path.samestat(cache.lstat(), damaged):
            raise ValueError('changed Brand history cache')
        previous = cache.with_name(cache.name + '.damaged-' + os.urandom(16).hex())
        move_exclusive(cache, previous)
        os.fsync(parent)
        print(f'Brand retained damaged history at {previous}', file=sys.stderr)
    move_exclusive(repo, cache)
    os.fsync(parent)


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
        if proof and not verified():
            with tempfile.TemporaryDirectory(dir=proof.parent) as temp:
                marker = Path(temp) / 'revision'
                with marker.open('xb') as stream:
                    stream.write(record)
                    stream.flush()
                    os.fsync(stream.fileno())
                # Only canonical online ancestry reaches publication. Keep
                # the previous bytes and never overwrite a new arrival.
                if proof.is_file() and not proof.is_symlink() and not verified():
                    previous = proof.with_name(proof.name + '.damaged-' + os.urandom(16).hex())
                    move_exclusive(proof, previous)
                    os.fsync(LOCK.get()[0])
                    print(f'Brand retained damaged record at {previous}', file=sys.stderr)
                try:
                    os.link(marker, proof)
                    os.fsync(LOCK.get()[0])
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
    cache = metadata / f'brand-history-v3-{revision}.git' if metadata else None
    damaged = None
    ref = 'refs/brand-pins/' + revision
    if metadata:
        for history in (cache, metadata / 'brand-history-v2.git'):
            if history.is_symlink():
                raise ValueError('unsafe Brand history cache')
            if not history.exists():
                continue
            if (
                git(history, 'rev-parse', '--is-bare-repository', optional=True) == b'true\n'
                and canonical(history)
                and git(history, 'rev-parse', '--verify', ref, optional=True) == revision.encode() + b'\n'
                and git(history, 'cat-file', '-t', revision, optional=True) == b'commit\n'
            ):
                sources.append(history)
            elif history == cache:
                if not cache.is_dir():
                    raise ValueError('unexpected Brand history cache')
                damaged = history.lstat()
    if verified() and sources:
        return install(sources[0])
    remote = git(root, 'ls-remote', '--refs', REMOTE, 'refs/heads/main', optional=True)
    if not remote:
        raise ValueError('Brand git fetch failed: cannot verify canonical main')
    tip = commit(remote.decode().split('\t')[0])
    for repo in sources:
        if available(repo, tip):
            return remember(repo)
    with attempt(metadata) as scratch:
        # Never run a fetch or ref update in a published history. A killed
        # Git process can strand any of its locks in this private attempt.
        repo = Path(scratch) / 'history'
        git(scratch, 'init', '-q', '--bare', '--template=', '--object-format=sha1', str(repo))
        git(repo, 'remote', 'add', 'origin', REMOTE)
        if not canonical(repo):
            raise ValueError('unexpected Brand history cache')
        depth = 1
        while True:
            git(
                repo,
                'fetch',
                '--quiet',
                '--no-tags',
                f'--depth={depth}',
                REMOTE,
                'refs/heads/main',
                private_history=True,
            )
            if available(repo, tip):
                if cache and (damaged is not None or not cache.exists()):
                    git(repo, 'update-ref', ref, revision, '0' * 40, private_history=True)
                    publish_history(repo, cache, damaged)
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
