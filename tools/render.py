"""Render Brand icons or native cursor previews with per-frame metadata."""
import argparse
import ctypes
import errno
import fcntl
import io
import json
import os
import re
import secrets
import select
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
from collections import Counter
from contextlib import contextmanager
from hashlib import file_digest, sha256
from itertools import chain
from pathlib import Path

import palette
import svg_profile
from check_icons import NAME
from PIL import Image

import contract
from reconcile import RENAME_EXCHANGE, RENAME_NOREPLACE, rename_atomic

ROOT = Path(__file__).resolve().parents[1]
CANONICAL = ROOT / 'icons/color'
CACHE = ROOT / 'build/render-cache'
LIST = 'SOURCES.sha256'
SIZES = (16, 24, 32, 48, 64, 72, 96, 128, 256)
# Hash of the 26 source lines at Brand 0a43272, before native overrides.
SEED = '5099cb6a00693316f865f854f1f11dda440bc315eeda6e289efa369bf827198b'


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


def destination(path, theme):
    path = checked(ROOT / path)
    reserved = (*contract.folders(ROOT), contract.old_folder(ROOT), ROOT / 'build/contract.lock')
    if any(path.is_relative_to(folder) for folder in reserved):
        raise ValueError(f'unsafe contract output directory: {path}')
    if any(path.is_relative_to(ROOT / item) for item in ('cursors', 'pack', 'build/cursors', 'build/cursor-frames')):
        raise ValueError(f'unsafe cursor or pack output directory: {path}')
    if path == CANONICAL:
        if theme != 'light':
            raise ValueError('use a separate --out directory for non-light output')
    elif (path == ROOT or path.is_relative_to(ROOT / 'icons') or path in CACHE.parents
          or path.is_relative_to(CACHE) or path.is_relative_to(ROOT / 'tools')):
        raise ValueError(f'unsafe output directory: {path}')
    if path.exists() and not path.is_dir():
        raise ValueError(f'expected output directory: {path}')
    return path


def supervised(command, source, timeout, *, env=None):
    """A Linux group leader watches both the caller and the converter, even on SIGKILL."""
    with (tempfile.TemporaryFile() as stream, tempfile.TemporaryFile() as output,
          tempfile.TemporaryFile() as result):
        stream.write(source)
        stream.seek(0)
        parent = os.pidfd_open(os.getpid())
        try:
            leader = os.fork()
        finally:
            if 'leader' not in locals() or leader:
                os.close(parent)
        if leader == 0:
            outcome = b'failed'
            try:
                os.setsid()
                child = subprocess.Popen(command, stdin=stream, stdout=output, env=env)
                poll = select.poll()
                poll.register(parent, select.POLLIN)
                done = os.pidfd_open(child.pid)
                poll.register(done, select.POLLIN)
                if (done, select.POLLIN) not in poll.poll(int(timeout * 1000)):
                    os.killpg(os.getpid(), signal.SIGKILL)
                if child.wait() == 0:
                    outcome = b'ok'
            finally:
                # The supervisor is in the group too. Send the exit result first.
                try:
                    os.write(result.fileno(), outcome)
                finally:
                    if os.getpgrp() == os.getpid():
                        os.killpg(os.getpid(), signal.SIGKILL)
                    os._exit(1)
        try:
            _, status = os.waitpid(leader, 0)
        except BaseException:
            try:
                os.killpg(leader, signal.SIGKILL)
            except ProcessLookupError:
                pass
            os.waitpid(leader, 0)
            raise
        result.seek(0)
        outcome = result.read()
        if not outcome and os.WIFSIGNALED(status):
            raise subprocess.TimeoutExpired(command, timeout)
        if outcome != b'ok':
            raise ValueError(f'{Path(command[0]).name} failed')
        output.seek(0)
        return output.read()


def renderer_key(executable):
    """Include dynamically linked rasterizer and encoder libraries in the cache key."""
    binary = Path(executable)
    contents = binary.read_bytes()
    key = sha256(contents)
    linked = False
    ldd = shutil.which('ldd', path=os.defpath)
    if not contents.startswith(b'\x7fELF'):
        return None
    if ldd:
        try:
            dependencies = supervised([ldd, str(binary)], b'', 15)
        except ValueError:
            return None
        for line in dependencies.splitlines():
            path = line.partition(b'=>')[-1].strip().split(b' (0x')[0]
            if path.startswith(b'/'):
                library = Path(os.fsdecode(path))
                key.update(library.read_bytes())
                linked = True
            elif b'=> not found' in line:
                return None
    return key.hexdigest() if linked else None


def convert(executable, source, size, timeout=30):
    png = supervised([executable, '-w', str(size), '-h', str(size)], source, timeout)
    with Image.open(io.BytesIO(png)) as image:
        if image.format != 'PNG' or image.size != (size, size):
            raise ValueError(f'invalid rsvg-convert output at {size}px')
        image.load()
    return png


def inventory(theme, replacements=None):
    icons = ROOT / 'icons'
    sources = {}
    for folder in ('apps', 'src'):
        directory = checked(icons / folder)
        if folder == 'apps' and not directory.exists():
            continue
        for path in sorted(directory.iterdir()):
            if path.suffix != '.svg':
                continue
            if path.is_symlink() or not path.is_file():
                raise ValueError(f'unsafe drawing: {path}')
            sources[path.relative_to(icons).as_posix()] = path.read_bytes()
    if replacements:
        sources.update(replacements)
    if not sources:
        raise ValueError('no icon drawings found')
    header = ''.join(f'{digest(data)}  {key}\n' for key, data in sources.items())
    seed = digest(header.encode()) == SEED
    if seed and theme != 'light':
        raise ValueError('the historical seed supports only light output')
    if not seed:
        if not (icons / 'apps').is_dir():
            raise ValueError('missing icons/apps source directory')
        checked(ROOT / 'build/contract.lock')
        spec, _ = contract.load(ROOT)
        if not set(spec['sizes']).issubset(SIZES):
            raise ValueError('pinned OS sizes exceed supported export sizes')
    roles = {} if seed else palette.read(ROOT / 'palette.json')['roles']
    lookup = palette.theme_lookup(theme, roles)
    families = {}
    owners = {}
    for key in sources:
        folder, filename = key.split('/')
        match = NAME.fullmatch(filename)
        if not match:
            raise ValueError(f'invalid icon name: {key}')
        name = match[1]
        if owners.setdefault(name, folder) != folder:
            raise ValueError(f'duplicate icon name: {name}')
    for name, folder in owners.items():
        drawings = {}
        for size in ([0] if seed else [0, 16, 24]):
            suffix = f'.{size}' if size else ''
            key = f'{folder}/{name}{suffix}.svg'
            if key not in sources:
                raise ValueError(f'missing drawing: {key}')
            raw = sources[key]
            try:
                svg = palette.transform(raw, lookup, token_theme=theme,
                                        tokens={} if seed else spec['tokens'],
                                        allow_literals=seed or folder == 'apps')
                if not seed:
                    svg_profile.validate_svg(raw.decode(), spec, paints=lookup)
            except ValueError as exc:
                raise ValueError(f'{key}: {exc}') from exc
            drawings[size] = (digest(raw), svg)
        families[name] = drawings
    return header, families, None if seed else spec['tokens']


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


def copy_output(source, target):
    with regular_output(source) as src, open(target, 'xb') as dst:
        shutil.copyfileobj(src, dst)
    shutil.copystat(source, target, follow_symlinks=False)
    return target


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


PREVIEW_MARK = 'user.impossible-brand.preview'


def preview_digest(directory, out, listing):
    # A copied directory, list or cache cannot grant ownership of another destination.
    stat = directory.stat()
    identity = json.dumps([str(out), stat.st_dev, stat.st_ino]).encode()
    return sha256(identity + listing).digest()


def previous_outputs(out, adopt=False):
    """Return verified output paths and whether to establish preview ownership."""
    path = out / LIST
    if path.exists():
        listing = output_bytes(path)
    elif out == CANONICAL and (ROOT / '.git').exists() and out.exists() and any(out.glob('*/*.png')):
        git = shutil.which('git') or shutil.which('git', path=os.defpath)
        if not git:
            raise ValueError(f'install git to recover {path}')
        listing = supervised([git, '-C', str(ROOT), 'cat-file', 'blob', f'HEAD:icons/color/{LIST}'], b'', 15)
    else:
        collision = next(out.glob('[0-9]*/*.png'), None)
        if out != CANONICAL and (adopt or collision):
            raise ValueError(f'unowned preview {collision or out}: restore the matching {path} or choose a fresh directory')
        return set(), False
    upgrade = False
    if out != CANONICAL:
        try:
            mark = os.getxattr(out, PREVIEW_MARK)
        except OSError as exc:
            if exc.errno != errno.ENODATA:
                raise
            if not adopt:
                raise ValueError(f'unowned preview inventory: {path}. Use a fresh comparison directory '
                                 'or --adopt-preview for your own legacy exports') from None
            upgrade = True
        else:
            if mark != preview_digest(out, out, listing):
                raise ValueError(f'unowned preview inventory: {path}. Choose a fresh output directory')

    sources = {}
    pngs = {}
    for line in listing.decode().splitlines():
        row = re.fullmatch(r'([a-f0-9]{64})  (apps|src|[0-9]+)/([^/]+)', line)
        if row:
            value, folder, file = row.groups()
            key = f'{folder}/{file}'
            if folder in ('apps', 'src') and NAME.fullmatch(file) and key not in sources:
                sources[key] = line
                continue
            if folder.isdigit() and file.endswith('.png') and key not in pngs:
                pngs[key] = value
                continue
        raise ValueError(f'unrecognized output inventory: {path}')
    names = {NAME.fullmatch(Path(key).name)[1] for key in sources}
    if not names or pngs.keys() != {f'{size}/{name}.png' for name in names for size in SIZES}:
        raise ValueError(f'incomplete output inventory: {path}')
    if upgrade:
        header = ''.join(line + '\n' for line in sources.values())
        if digest(header.encode()) != SEED:
            triples = {f'{folder}/{name}{suffix}.svg'
                       for folder in ('apps', 'src') for name in names
                       if f'{folder}/{name}.svg' in sources
                       for suffix in ('', '.16', '.24')}
            if sources.keys() != triples or len(sources) != 3 * len(names):
                raise ValueError(f'incomplete source inventory: {path}')
        for name, value in pngs.items():
            try:
                data = output_bytes(out / name)
            except FileNotFoundError:
                continue
            if digest(data) != value:
                raise ValueError(f'unowned preview output: {out / name}. Choose a fresh directory')
    return set(pngs), upgrade


TRANSITION = 'build/promotion.json'


@contextmanager
def render_lock(root=None, *, resume=False):
    """Serialize the complete transaction, including post-exchange verification."""
    directory = os.open(root or ROOT, os.O_RDONLY | os.O_DIRECTORY)
    try:
        try:
            fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError('another render is running in this checkout') from None
        if not resume and checked((root or ROOT) / TRANSITION, root).exists():
            raise ValueError('resume interrupted promotion or rejection first')
        yield
    finally:
        os.close(directory)


def render(out, theme, executable, adopt=False):
    with render_lock():
        render_locked(destination(out, theme), theme, executable, adopt)


def render_locked(out, theme, executable, adopt, *, verify_generation=None):
    cache = checked(CACHE / (digest(os.fsencode(out)) + '.json'))
    before = snapshot(out)
    owned, upgrade = previous_outputs(out, adopt)
    header, families, tokens = inventory(theme)
    if verify_generation:
        verify_generation(families)
    try:
        prior = json.loads(output_bytes(cache))
    except (FileNotFoundError, ValueError):
        prior = {}
    for name in families:
        for size in SIZES:
            filename = f'{size}/{name}.png'
            if Path(filename) in before and filename not in owned:
                raise ValueError(f'unowned output collision: {filename}')

    renderer = renderer_key(executable)
    fallback = digest(Path(executable).read_bytes()) if renderer is None else None

    def verify_inputs():
        if (renderer_key(executable) != renderer or
                (fallback and digest(Path(executable).read_bytes()) != fallback)):
            raise ValueError('renderer changed during rendering, retry')
        if inventory(theme) != (header, families, tokens):
            raise ValueError('input changed during rendering, retry')
        if verify_generation:
            verify_generation(families)

    hashes = {}
    records = {}
    updated = {}
    for name, drawings in families.items():
        inputs = [renderer, name, SIZES, [(size, raw, digest(svg)) for size, (raw, svg) in drawings.items()]]
        key = digest(json.dumps(inputs).encode())
        old = prior.get(name) if isinstance(prior, dict) else None
        paths = {size: f'{size}/{name}.png' for size in SIZES}
        current = {}
        if renderer and isinstance(old, list) and old[:1] == [key]:
            current = {path: digest(output_bytes(out / path)) for path in paths.values() if (out / path).is_file()}
        if len(current) != len(paths) or old != [key, current]:
            for size, path in paths.items():
                svg = drawings.get(size, drawings[0])[1]
                try:
                    updated[path] = convert(executable, svg, size)
                except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
                    suffix = f'.{size}' if size in drawings else ''
                    raise ValueError(f'{name}{suffix}.svg at {size}px: {exc}') from exc
                current[path] = digest(updated[path])
        records[name] = [key, current]
        for path in paths.values():
            hashes[path] = current[path]
    stale = owned - hashes.keys()
    listing = (header + ''.join(f'{value}  {path}\n' for path, value in hashes.items())).encode()
    rendered = len(updated)
    if upgrade or updated or stale or not (out / LIST).exists() or output_bytes(out / LIST) != listing:
        with anchored(out) as target:
            publish(out, target, before, stale, updated, listing, verify_inputs, set(hashes))
    else:
        verify_inputs()
        if snapshot(out) != before:
            raise ValueError('output changed during rendering')
    if records != prior:
        try:
            with anchored(cache) as target:
                palette.save(target, json.dumps(records, sort_keys=True).encode())
        except (ValueError, OSError) as exc:
            print(f'render: output complete, cache unavailable: {exc}', file=sys.stderr)
    print(f'{len(families)} families, {rendered} PNGs rendered')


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


def preserve_nested_previews(selected, out, stage, copied):
    """Rebind only marks that validated at their original location."""
    for item in copied:
        if item.name != LIST or item.parent == Path('.'):
            continue
        nested = item.parent
        staged = stage / nested
        try:
            mark = os.getxattr(staged, PREVIEW_MARK)
        except OSError as exc:
            if exc.errno == errno.ENODATA:
                continue
            raise
        listing = output_bytes(stage / item)
        logical = selected / nested
        if mark == preview_digest(out / nested, logical, listing):
            os.setxattr(staged, PREVIEW_MARK, preview_digest(staged, logical, listing))


def publish(selected, out, before, stale, updated, listing, verify_inputs, exports, *, retained=None):
    reserve_fd = None
    if retained is None:
        stage = Path(tempfile.mkdtemp(dir=out.parent, prefix='.renders-'))
    else:
        stage = out.parent / ('.renders-' + secrets.token_hex(16))
        create_cursor_directory(stage, selected)
    discard = True
    preserve_original = False
    retirement = None
    try:
        if out.exists() and retained is None:
            replaced = set(updated) | stale | {LIST}

            def skip_replaced(folder, names):
                relative = Path(folder).relative_to(out)
                return [name for name in names if str(relative / name) in replaced
                        and (Path(folder) / name).is_file() and not (Path(folder) / name).is_symlink()]

            # Reserve an entire alias group before publishing any of its names.
            counts = Counter(record[:2] for name, record in before.items()
                             if record[-1] is not None and str(name) not in replaced
                             and str(name) not in exports)
            groups = {}

            def reserve(source, identity):
                nonlocal preserve_original
                names = [Path(pool) / f'{len(groups)}-{n}' for n in range(counts[identity])]
                try:
                    for name in names:
                        os.link(source, name, follow_symlinks=False)
                except OSError as exc:
                    if exc.errno not in (errno.EPERM, errno.EACCES, errno.EMLINK, errno.EOPNOTSUPP, errno.EXDEV):
                        raise
                    # Release partial reservations before copying. An original
                    # may have room for only some of the extra links.
                    for name in names:
                        name.unlink(missing_ok=True)
                    preserve_original = True
                    copy_output(source, names[0])
                    for name in names[1:]:
                        os.link(names[0], name, follow_symlinks=False)
                    return names, False
                return names, True

            def retain(source, target):
                relative = Path(source).relative_to(out)
                if str(relative) in exports:
                    return copy_output(source, target)
                record = before.get(relative)
                if not record or record[-1] is None:
                    raise ValueError('output changed during staging')
                identity = record[:2]
                if identity not in groups:
                    if isinstance(record[-1], int):
                        content = shared_digest(source)
                        if Path(source).lstat().st_ctime_ns != record[-1]:
                            raise ValueError('output changed during staging')
                    groups[identity], linked = reserve(source, identity)
                    if linked and isinstance(record[-1], int):
                        before[relative] = (*record[:-1], content)
                groups[identity].pop().rename(target)
                return target

            with tempfile.TemporaryDirectory(dir=out.parent, prefix='.renders-links-') as pool:
                shutil.copytree(out, stage, dirs_exist_ok=True, ignore=skip_replaced,
                                copy_function=retain, symlinks=True)
        else:
            stage.chmod(0o755)
        # Never traverse a link introduced between the inventory and the copy.
        copied = snapshot(stage)
        preserve_nested_previews(selected, out, stage, copied)
        for path in stale:
            (stage / path).unlink(missing_ok=True)
        if retained is not None:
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
            save = palette.save if retained is None else save_cursor
            save(stage / path, data)
        if retained is None:
            palette.save(stage / LIST, listing)
            if selected != CANONICAL:
                os.setxattr(stage, PREVIEW_MARK, preview_digest(stage, selected, listing))
        if retained:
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
        if retained is not None:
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
            if retained is not None:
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
        discard = not preserve_original
        if preserve_original:
            print(f'render: could not link all unrelated files. Check the originals at {stage.resolve()} '
                  'for later saves before cleanup.', file=sys.stderr)
    finally:
        if reserve_fd is not None:
            os.close(reserve_fd)
        if discard and stage.exists():
            try:
                if retained is None:
                    shutil.rmtree(stage)
                elif retirement is not None:
                    if claim_retirement(stage, selected, retirement):
                        retire_cursor_stage(stage, retirement, selected)
                else:
                    recover_cursor_stage(selected, out, stage)
            except OSError as exc:
                if retained is not None:
                    raise ValueError(f'cursor stage changed during cleanup: {stage.resolve()}') from exc
                print(f'render: cleanup needed at {stage.resolve()}: {exc}', file=sys.stderr)


def cursor_inputs(theme):
    import pack

    # Refuse links before opening any catalogue, source or palette member.
    checked(ROOT / 'build/contract.lock')
    snapshot(checked(ROOT / 'cursors'))
    for name in ('LICENSE', 'palette.json'):
        checked(ROOT / name)
    names, registered = pack.cursor_catalogue(ROOT)
    if theme not in registered or registered[theme]['source'] != 'hand-authored':
        raise ValueError(f'expected a registered drawn cursor theme, got {theme!r}')
    spec, _ = contract.load(ROOT)
    return pack.theme_drawings(ROOT, theme, names, spec)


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


CURSOR_CAPTURE = 'user.impossible-brand.cursor-capture'
CURSOR_STAGE = 'user.impossible-brand.cursor-stage'
CURSOR_PEER = 'user.impossible-brand.cursor-peer'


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
    return 'user.impossible-brand.cursor-intent-' + digest(os.fsencode(selected))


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


def render_cursors(theme, executable):
    from xcursor import SIZES as sizes

    with render_lock():
        drawings = cursor_inputs(theme)
        selected = checked(ROOT / 'build/cursors' / theme)
        with anchored(selected) as out:
            recover_cursor_links(selected, out)
            before = snapshot(out)
            previous, inputs = cursor_previous(selected, out, before)
            if previous:
                expire_publication(out)
            renderer = renderer_key(executable)
            binary = digest(Path(executable).read_bytes())

            def verify():
                if (renderer_key(executable) != renderer or digest(Path(executable).read_bytes()) != binary
                        or cursor_inputs(theme) != drawings):
                    raise ValueError('cursor input changed during rendering, retry')

            outputs, current = {}, {}
            rendered = 0
            for size in sizes:
                metadata = {}
                for key, drawing in drawings.items():
                    frames = []
                    for index, frame in enumerate(drawing.frames):
                        suffix = f'.{index:02}' if len(drawing.frames) > 1 else ''
                        filename = f'{key}{suffix}.png'
                        path = f'{size}/{filename}'
                        current[path] = [renderer, digest(frame.source)]
                        if renderer and path in previous and inputs.get(path) == current[path]:
                            png = previous[path]
                        else:
                            try:
                                png = convert(executable, frame.source, size)
                                with Image.open(io.BytesIO(png)) as image:
                                    if not image.convert('RGBA').getbbox():
                                        raise ValueError('blank cursor')
                            except (OSError, ValueError, subprocess.TimeoutExpired) as error:
                                raise ValueError(f'{frame.path} at {size}px: {error}') from error
                            rendered += 1
                        outputs[path] = png
                        frames.append({'file': filename, 'delay_ms': frame.delay})
                    metadata[key] = {'hotspot': drawing.position(size), 'frames': frames}
                outputs[f'{size}/frames.json'] = (json.dumps(metadata, indent=2, sort_keys=True) + '\n').encode()
            hashes = {p: digest(data) for p, data in outputs.items()}
            listing = (json.dumps({'inputs': current, 'files': hashes}, sort_keys=True) + '\n').encode()
            if outputs != previous or current != inputs:
                changed = {name: data for name, data in outputs.items() if previous.get(name) != data}
                retained = {name: data for name, data in outputs.items() if name not in changed}
                publish(selected, out, before, set(), changed, listing, verify, set(), retained=retained)
                verify_parent(selected, out)
                check_cursor_links(out, snapshot(out), set())
                expire_publication(out)
            else:
                verify()
                verify_parent(selected, out)
                if snapshot(out) != before:
                    raise ValueError('cursor output changed during rendering')
            print(f'{len(drawings)} cursor drawings, {rendered} PNGs rendered')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--kind', choices=('icon', 'cursor'), default='icon')
    parser.add_argument('--out', type=Path)
    parser.add_argument('--theme', help='icon colour scheme or registered drawn cursor theme')
    parser.add_argument('--adopt-preview', action='store_true',
                        help='take ownership of a verified legacy --out inventory before updating it')
    args = parser.parse_args()
    try:
        executable = shutil.which('rsvg-convert')
        if not executable:
            raise ValueError('rsvg-convert missing. Install with sudo apt install librsvg2-bin')
        if args.kind == 'cursor':
            if not args.theme:
                raise ValueError('--kind cursor requires --theme')
            if args.out is not None or args.adopt_preview:
                raise ValueError('--out and --adopt-preview are only for icons')
            render_cursors(args.theme, executable)
            return 0
        if args.theme is None:
            args.theme = 'light'
        if args.theme not in ('light', 'dark', 'contrast'):
            raise ValueError(f'unknown icon theme {args.theme!r}')
        if args.out is None:
            args.out = CANONICAL
        if args.adopt_preview and ROOT / args.out == CANONICAL:
            raise ValueError('--adopt-preview requires a separate --out directory')
        render(args.out, args.theme, executable, args.adopt_preview)
        return 0
    except (OSError, ValueError, KeyError, TypeError, contract.ContractError, subprocess.TimeoutExpired) as exc:
        print(f'render: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
