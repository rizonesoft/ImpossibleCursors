"""Safe paths, the checkout lock and atomic publication for everything that writes in this repository."""
import ctypes
import fcntl
import os
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from tempfile import mkdtemp

ROOT = Path(__file__).resolve().parents[1]
RENAME_NOREPLACE = 1
RENAME_EXCHANGE = 2


def digest(data):
    return sha256(data).hexdigest()


def checked(path, root=None):
    root = root or ROOT
    try:
        relative = path.relative_to(root)
    except ValueError:
        raise ValueError(f'output outside repository: {path}') from None
    node = root
    for part in relative.parts:
        node /= part
        if part in ('..', '.git') or node.is_symlink():
            raise ValueError(f'unsafe output path: {path}')
    return path


@contextmanager
def render_lock(root=None):
    """Serialize the complete transaction, including post-exchange verification."""
    directory = os.open(root or ROOT, os.O_RDONLY | os.O_DIRECTORY)
    try:
        try:
            fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError('another render is running in this checkout') from None
        yield
    finally:
        os.close(directory)


@contextmanager
def anchored(selected, root=None, *, create=True):
    """Walk from the repository root without following links. Pin the parent inode."""
    flags = os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY
    root = root or ROOT
    fd = os.open(root, flags)
    try:
        for part in selected.parent.relative_to(root).parts:
            if create:
                try:
                    os.mkdir(part, dir_fd=fd)
                except FileExistsError:
                    pass
            try:
                child = os.open(part, flags, dir_fd=fd)
            except OSError as exc:
                raise ValueError(f'unsafe output parent: {selected.parent}') from exc
            os.close(fd)
            fd = child
        target = Path(f'/proc/self/fd/{fd}') / selected.name
        verify_parent(selected, target, root)
        yield target
    finally:
        os.close(fd)


def verify_parent(selected, target, root=None):
    if not checked(selected, root).parent.samefile(target.parent):
        raise ValueError(f'output parent changed: {selected.parent}')


def rename_atomic(first, second, flags):
    """Use Linux/WSL rename flags to guard the destination or retain its old inode."""
    rename = ctypes.CDLL(None, use_errno=True).renameat2
    if rename(-100, os.fsencode(first), -100, os.fsencode(second), flags):
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), second)


def occupant(path):
    """The bytes at a path, None where nothing is there. A link or anything but a file is an error."""
    if path.is_symlink():
        raise ValueError(f'unsafe link: {path.name}')
    try:
        path.stat()
    except FileNotFoundError:
        return None
    if not path.is_file():
        raise ValueError(f'unsafe file type: {path.name}')
    return path.read_bytes()


def publish(path, data, expected=None, mode=None, *, staging=None, durable=False):
    """Never discard an unexpected occupant, including on concurrent saves."""
    path.parent.mkdir(parents=True, exist_ok=True)
    folder = Path(mkdtemp(dir=staging or path.parent, prefix='.reconcile-'))
    tmp = folder / 'asset'
    try:
        if data is not None:
            try:
                tmp.write_bytes(data)
                if mode is None:
                    mode = 0o644 if expected is None else path.stat().st_mode & 0o777
                tmp.chmod(mode)
                if durable:
                    with tmp.open("rb") as stream:
                        os.fsync(stream.fileno())
            except OSError:
                tmp.unlink(missing_ok=True)
                raise
        if expected is None:
            try:
                os.link(tmp, path)
            finally:
                tmp.unlink()
        else:
            if data is None:
                os.rename(path, tmp)
            else:
                try:
                    rename_atomic(tmp, path, RENAME_EXCHANGE)
                except OSError:
                    tmp.unlink()
                    raise
            if tmp.is_symlink() or not tmp.is_file() or tmp.read_bytes() != expected:
                if data is None:
                    os.link(tmp, path, follow_symlinks=False)
                elif not path.is_symlink() and path.read_bytes() == data:
                    rename_atomic(tmp, path, RENAME_EXCHANGE)
                else:
                    raise ValueError(f'conflict: {path}, displaced file saved in {folder}')
                tmp.unlink()
                raise ValueError(f'conflict: {path} changed during publication')
            tmp.unlink()
        if occupant(path) != data:
            raise ValueError(f'write failed: {path}')
    finally:
        if not os.path.lexists(tmp):
            folder.rmdir()
