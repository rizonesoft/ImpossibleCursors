"""Publish a cursor preview folder in one atomic exchange, and recover what an interrupted run left behind."""
import ctypes
import errno
import json
import os
import re
import secrets
import select
import stat
from contextlib import contextmanager
from itertools import chain
from pathlib import Path

from safe_files import RENAME_EXCHANGE, RENAME_NOREPLACE, digest, rename_atomic, verify_parent
from hashlib import file_digest, sha256

LIST = 'SOURCES.sha256'
PREVIEW_MARK = 'user.impossible-cursors.preview'
CURSOR_CAPTURE = 'user.impossible-cursors.cursor-capture'
CURSOR_STAGE = 'user.impossible-cursors.cursor-stage'
CURSOR_PEER = 'user.impossible-cursors.cursor-peer'


def descend(folder):
    for path in folder.iterdir():
        yield path
        if path.is_dir() and not path.is_symlink():
            yield from descend(path)


@contextmanager
def regular_output(path):
    """Inspect the opened file, even if a restore changed its type since snapshot."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError(f'unsafe output entry: {path}')
        with os.fdopen(fd, 'rb', closefd=False) as stream:
            yield stream
    finally:
        os.close(fd)


def output_bytes(path):
    with regular_output(path) as stream:
        return stream.read()


def shared_digest(path):
    try:
        with regular_output(path) as stream:
            return file_digest(stream, 'sha256').digest()
    except PermissionError:
        # A private file can be retained by inode without reading its contents.
        # Managed exports still require their own successful verification.
        return b''


def snapshot(folder):
    """Detect simultaneous edits to the directory before publishing its replacement."""
    files = {}
    if not folder.exists():
        return files
    for path in chain((folder,), descend(folder)):
        if path.is_symlink() or not (path.is_dir() or path.is_file()):
            raise ValueError(f'unsafe output entry: {path}')
        stat = path.stat()
        mark = None
        if path.is_dir():
            try:
                mark = os.getxattr(path, PREVIEW_MARK)
            except OSError as exc:
                if exc.errno != errno.ENODATA:
                    raise
        # Link creation changes ctime for every alias. Compare shared files by
        # content so a link operation cannot mask an in-place restore.
        revision = None
        if path.is_file():
            revision = shared_digest(path) if stat.st_nlink > 1 else stat.st_ctime_ns
        files[path.relative_to(folder)] = (stat.st_dev, stat.st_ino, stat.st_size,
                                           stat.st_mtime_ns, stat.st_mode, mark, revision)
    return files


def preview_digest(directory, out, listing):
    # A copied directory, list or cache cannot grant ownership of another destination.
    stat = directory.stat()
    identity = json.dumps([str(out), stat.st_dev, stat.st_ino]).encode()
    return sha256(identity + listing).digest()


def publish(selected, out, before, updated, listing, verify_inputs, retained):
    """Stage beside the preview, keep the unchanged files by hard link and exchange the two directories."""
    reserve_fd = None
    stage = out.parent / ('.renders-' + secrets.token_hex(16))
    create_cursor_directory(stage, selected)
    discard = True
    retirement = None
    try:
        stage.chmod(0o755)
        snapshot(stage)  # Refuse links planted before anything is written.
        # Authorise only this transaction's inventory, even before a first preview exists.
        os.setxattr(stage, PREVIEW_MARK, preview_digest(stage, selected, listing))
        # Reserve an inode and blocks for the capture directory, parent growth and attributes.
        reserve_fd = os.open(stage, os.O_RDWR | os.O_TMPFILE, 0o600)
        os.posix_fallocate(reserve_fd, 0, 4 * os.fstatvfs(reserve_fd).f_frsize)
        save_cursor(stage / LIST, listing)
        if out.exists():
            os.setxattr(stage, CURSOR_PEER, cursor_pair(selected, out, stage))
        for path, data in updated.items():
            (stage / path).parent.mkdir(exist_ok=True)
            save_cursor(stage / path, data)
        for name, data in retained.items():
            path = Path(name)
            record = before[path]
            (stage / path).parent.mkdir(exist_ok=True)
            if (out / path).lstat().st_ctime_ns != record[-1]:
                raise ValueError(f'cursor changed during staging: {path}')
            os.link(out / path, stage / path, follow_symlinks=False)
            before[path] = (*record[:-1], sha256(data).digest())
        prepared = snapshot(stage)
        retirement = prepared
        verify_inputs()
        verify_parent(selected, out)
        existed = out.exists()
        if snapshot(out) != before:
            raise ValueError('output changed during rendering')
        check_cursor_links(stage, prepared, retained)
        # Failure before the atomic rename leaves our original stage in place.
        identity = stage.stat()
        discard = False
        try:
            rename_atomic(stage, out, RENAME_EXCHANGE if existed else RENAME_NOREPLACE)
        except OSError:
            discard = stage.exists() and os.path.samestat(identity, stage.lstat()) and snapshot(stage) == prepared
            raise
        try:
            verify_inputs()
            verify_parent(selected, out)
            if (existed and snapshot(stage) != before) or snapshot(out) != prepared:
                raise ValueError('output changed during publication')
            check_cursor_links(out, prepared, retained)
        except BaseException as error:
            if existed:
                rename_atomic(stage, out, RENAME_EXCHANGE)
            else:
                rename_atomic(out, stage, RENAME_NOREPLACE)
            if snapshot(stage) != prepared:
                raise ValueError(f'{error}. Concurrent output preserved at {stage.resolve()}') from error
            discard = True
            raise
        retirement = before
        discard = True
    finally:
        if reserve_fd is not None:
            os.close(reserve_fd)
        if discard and stage.exists():
            try:
                if retirement is not None:
                    if claim_retirement(stage, selected, retirement):
                        retire_cursor_stage(stage, retirement, selected)
                else:
                    recover_cursor_stage(selected, out, stage)
            except OSError as exc:
                raise ValueError(f'cursor stage changed during cleanup: {stage.resolve()}') from exc


def save_cursor(path, data):
    # Linux discards an unfinished write on close, even if the writer is killed.
    parent = os.open(path.parent, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
    try:
        fd = os.open('.', os.O_RDWR | os.O_TMPFILE, 0o600, dir_fd=parent)
        with os.fdopen(fd, 'w+b') as stream:
            stream.write(data)
            stream.flush()
            os.fchmod(fd, 0o644)
            os.fsync(fd)
            os.link(f'/proc/self/fd/{fd}', path.name, dst_dir_fd=parent, follow_symlinks=True)
    finally:
        os.close(parent)


def cursor_pair(selected, out, stage, *, name=None):
    # Directory identities survive the exchange in either order.
    pair = sorted((st.st_dev, st.st_ino) for st in (out.stat(), stage.stat()))
    return sha256(json.dumps([str(selected), name or stage.name, pair]).encode()).digest()


def check_cursor_links(folder, records, retained):
    for path, record in records.items():
        if record[-1] is not None and (folder / path).lstat().st_nlink != 1 + (str(path) in retained):
            raise ValueError(f'linked cursor preview entry: {folder / path}')


def original_name(child):
    # A stop after the final rename leaves the original inode marker intact.
    return re.sub(r'\.drop-[0-9a-f]{32}$', '', child.name)


def cursor_marker(child, selected):
    name = original_name(child)
    if selected is None:
        return cursor_pair(name, child.parent, child, name=name)
    return preview_digest(child, selected, name.encode())


def marked(child, selected=None):
    return (CURSOR_STAGE in os.listxattr(child, follow_symlinks=False)
            and os.getxattr(child, CURSOR_STAGE, follow_symlinks=False) == cursor_marker(child, selected))


@contextmanager
def creation_watch():
    # Reuse one queue across all captures in a retirement. Closing an inotify
    # instance per file adds a kernel grace period to every deletion.
    fd = ctypes.CDLL(None, use_errno=True).inotify_init1(os.O_CLOEXEC | os.O_NONBLOCK)
    if fd < 0:
        raise OSError(ctypes.get_errno(), 'cannot watch cursor creation')
    try:
        yield fd
    finally:
        os.close(fd)


def create_cursor_directory(child, selected=None, watch=None):
    # A move or removal before open vetoes marking a live replacement.
    # The watch conveys no ownership on a later run.
    if watch is None:
        with creation_watch() as queue:
            return create_cursor_directory(child, selected, queue)
    moved_from, moved_to, deleted = 0x40, 0x80, 0x200
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.inotify_add_watch(watch, os.fsencode(child.parent), moved_from | moved_to | deleted) < 0:
        raise OSError(ctypes.get_errno(), 'cannot watch cursor parent')
    try:
        os.read(watch, 4096)  # Events from the previous capture precede mkdir.
    except BlockingIOError:
        pass
    child.mkdir(mode=0o700)
    fd = os.open(child, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
    try:
        marker = cursor_marker(child, selected)
        events = select.poll()
        events.register(watch, select.POLLIN)
        if (events.poll(0) or os.listdir(fd) or not os.path.samestat(os.fstat(fd), child.lstat())):
            raise ValueError(f'cursor directory changed during creation: {child}')
        os.setxattr(fd, CURSOR_STAGE, marker, os.XATTR_CREATE)
        if not os.path.samestat(os.fstat(fd), child.lstat()):
            raise ValueError(f'cursor directory changed during creation: {child}')
    finally:
        os.close(fd)


def expire_attribute(folder, key):
    try:
        os.removexattr(folder, key)
    except OSError as exc:
        if exc.errno != errno.ENODATA:
            raise


def remove_cursor_directory(child, selected=None):
    # Take the entry out of the shared name before checking what we got.
    # Restore a replacement without overwriting a concurrent save.
    private = child.with_name(original_name(child) + '.drop-' + secrets.token_hex(16))
    rename_atomic(child, private, RENAME_NOREPLACE)
    try:
        if not marked(private, selected):
            raise ValueError(f'cursor directory changed during cleanup: {child}')
        private.rmdir()
    except BaseException:
        rename_atomic(private, child, RENAME_NOREPLACE)
        raise


def capture_cursor_file(target, expected, watch=None):
    # Take the name out of the shared namespace before deciding what to delete.
    content = sha256(output_bytes(target)).digest()
    current = target.lstat()
    revision = content if current.st_nlink > 1 else current.st_ctime_ns
    if revision != expected[-1]:
        raise ValueError(f'cursor file changed during cleanup: {target.resolve()}')
    private = target.parent / ('.retire-' + secrets.token_hex(16))
    create_cursor_directory(private, watch=watch)
    try:
        captured = private / target.name
        rename_atomic(target, captured, RENAME_NOREPLACE)
        try:
            st = captured.lstat()
            if ((st.st_dev, st.st_ino) != expected[:2] or st.st_nlink != current.st_nlink
                    or sha256(output_bytes(captured)).digest() != content):
                raise ValueError(f'cursor file changed during cleanup: {target.parent.resolve() / target.name}')
            captured.unlink()
        except BaseException:
            rename_atomic(captured, target, RENAME_NOREPLACE)
            raise
    finally:
        if marked(private) and not any(private.iterdir()):
            remove_cursor_directory(private)


def resume_captures(stage):
    # Interrupted between capture and removal. Restore without replacing a new save.
    expire_attribute(stage, CURSOR_CAPTURE)
    for folder in stage.glob('[0-9]*'):
        if not folder.is_symlink() and folder.is_dir():
            expire_attribute(folder, CURSOR_CAPTURE)
    for private in [*stage.glob('.retire-*'), *stage.glob('[0-9]*/.retire-*')]:
        if private.is_symlink() or not private.is_dir():
            continue
        if not marked(private):
            continue
        for entry in private.iterdir():
            rename_atomic(entry, private.parent / entry.name, RENAME_NOREPLACE)
        if marked(private):
            remove_cursor_directory(private)


def retire_cursor_stage(stage, held, selected, keep=()):
    # Delete only verified entries. A new snapshot may veto cleanup but never authorise it.
    if not marked(stage, selected) or snapshot(stage) != held:
        raise ValueError(f'cursor stage changed before cleanup: {stage.resolve()}')
    # Pin each parent so a directory replacement cannot redirect a removal.
    paths = sorted(held.keys() - {Path('.'), Path(LIST)} - set(keep), reverse=True)
    if Path(LIST) in held:
        paths.append(Path(LIST))
    with creation_watch() as watch:
        for path in paths:
            fd = os.open(stage / path.parent, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
            try:
                parent = os.fstat(fd)
                target = Path(f'/proc/self/fd/{fd}') / path.name
                current = target.lstat()
                expected = held[path]
                if ((parent.st_dev, parent.st_ino) != held[path.parent][:2]
                        or (current.st_dev, current.st_ino) != expected[:2]):
                    raise ValueError(f'cursor entry changed during cleanup: {stage / path}')
                if expected[-1] is None:
                    target.rmdir()
                else:
                    capture_cursor_file(target, expected, watch)
            finally:
                os.close(fd)
    if not marked(stage, selected):
        raise ValueError(f'cursor stage changed during cleanup: {stage.resolve()}')
    if keep:
        # Only the inspection directories remain. Leave them out of future transactions.
        expire_attribute(stage, CURSOR_STAGE)
    else:
        remove_cursor_directory(stage, selected)


def cursor_intent(selected):
    return 'user.impossible-cursors.cursor-intent-' + digest(os.fsencode(selected))


def claim_retirement(stage, selected, held):
    if marked(stage, selected):
        return True
    # An exchanged preview has its own inventory marker. Validate it before
    # installing an independent stage marker that survives removal of LIST.
    if Path(LIST) not in held:
        return False
    fd = os.open(stage, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
    try:
        info = os.fstat(fd)
        listing = output_bytes(stage / LIST)
        if (info.st_dev, info.st_ino) != held[Path('.')][:2]:
            raise ValueError(f'cursor stage changed during cleanup: {stage.resolve()}')
        if os.getxattr(fd, PREVIEW_MARK) != preview_digest(stage, selected, listing):
            return False
        os.setxattr(fd, CURSOR_STAGE, cursor_marker(stage, selected))
        return True
    finally:
        os.close(fd)


def recover_cursor_links(selected, out):
    """Retire only a verified partial or exchanged sibling left by this publisher."""
    expire_attribute(out.parent, cursor_intent(selected))
    for stage in out.parent.glob('.renders-*'):
        if stage.is_symlink() or not stage.is_dir():
            continue
        if marked(stage, selected):
            recover_cursor_stage(selected, out, stage)
        elif out.is_dir() and PREVIEW_MARK in os.listxattr(stage):
            pair = cursor_pair(selected, out, stage)
            if not any(CURSOR_PEER in os.listxattr(p) and os.getxattr(p, CURSOR_PEER) == pair
                       for p in (stage, out)):
                continue
            held = snapshot(stage)
            if Path(LIST) not in held:
                # Legacy captures have independent markers. Restore a captured
                # inventory or retire the empty capture even after its unlink.
                resume_captures(stage)
                held = snapshot(stage)
            if claim_retirement(stage, selected, held):
                recover_cursor_stage(selected, out, stage)


def recover_cursor_stage(selected, out, stage):
    if not marked(stage, selected):
        raise ValueError(f'unowned interrupted preview: {stage.resolve()}')
    snapshot(stage)  # Refuse links before descending into interrupted captures.
    resume_captures(stage)
    held = snapshot(stage)
    # Leave unmarked capture directories and their ancestors in place, while
    # releasing the verified hard links that would block the next render.
    keep = set()
    for path, record in held.items():
        if (record[-1] is None and path.name.startswith('.retire-')
                and (path.parent == Path('.') or (len(path.parts) == 2 and path.parent.name.isdigit()))
                and not any((stage / path).iterdir())):
            keep.update((path, *path.parents))
    if held.keys() <= keep | {Path('.')}:
        retire_cursor_stage(stage, held, selected, keep)
        return
    listing = output_bytes(stage / LIST)
    if os.getxattr(stage, PREVIEW_MARK) != preview_digest(stage, selected, listing):
        raise ValueError(f'unowned interrupted preview: {stage.resolve()}')
    files = json.loads(listing)['files']
    folders = {Path(p).parent for p in files} | {Path('.')}
    for path, record in held.items():
        if path in keep or (record[-1] is None and path in folders) or path == Path(LIST):
            continue
        if str(path) not in files or digest(output_bytes(stage / path)) != files[str(path)]:
            raise ValueError(f'changed interrupted preview: {stage.resolve() / path}')
    verify_parent(selected, out)
    if snapshot(stage) != held:
        raise ValueError('interrupted cursor preview changed during recovery')
    retire_cursor_stage(stage, held, selected, keep)


def cursor_previous(selected, out, before):
    # A shared inode carries a content digest instead of a change timestamp in snapshot().
    for path, record in before.items():
        if isinstance(record[-1], bytes):
            raise TypeError(f'linked cursor preview entry: {selected / path}')
    if not out.exists() or len(before) == 1:
        return {}, {}
    try:
        listing = output_bytes(out / LIST)
        if os.getxattr(out, PREVIEW_MARK) != preview_digest(out, selected, listing):
            raise ValueError('inventory ownership changed')
        inventory = json.loads(listing)
        files = inventory['files']
        expected = {Path('.'), Path(LIST)}
        previous = {}
        for name, checksum in files.items():
            if not re.fullmatch(r'(24|32|48|64|96)/(?:[A-Za-z0-9_-]+(?:\.[0-9]+)?\.png|frames\.json)', name):
                raise ValueError(f'invalid cursor output {name}')
            path = Path(name)
            expected.update((path.parent, path))
            data = output_bytes(out / path)
            if digest(data) != checksum:
                raise ValueError(f'modified cursor output {name}')
            previous[name] = data
        if before.keys() != expected:
            raise ValueError('unexpected cursor preview entry')
        return previous, inventory['inputs']
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        raise ValueError(f'unowned cursor preview {selected}: {error}') from error


def expire_publication(out):
    for key in (CURSOR_PEER, CURSOR_STAGE):
        expire_attribute(out, key)
