"""Resolve a main revision into an immutable, byte-checked consumer installation."""

import os
import stat
import tarfile
import tempfile
from contextlib import nullcontext
from hashlib import sha1
from pathlib import Path


def resolve(root, revision):
    from brand_run import resolve

    return resolve(root, revision)


def compare(stream, path, size, digest, executable, create):
    h = sha1(f'blob {size}\0'.encode())
    if path and not create:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or bool(info.st_mode & 0o111) != executable:
            raise ValueError(f'unsafe cache entry {path}')
    with path.open('xb' if create else 'rb') if path else nullcontext() as file:
        while data := stream.read(128 * 1024):
            h.update(data)
            if create:
                file.write(data)
            elif file and file.read(len(data)) != data:
                raise ValueError(f'changed cache file {path}')
        if file and not create and file.read(1):
            raise ValueError(f'changed cache size {path}')
    if digest and h.hexdigest() != digest:
        raise ValueError(f'archive disagrees with Git at {path}')
    if create:
        path.chmod(0o555 if executable else 0o444)


def unpack(repo, revision, git, root=None, create=False):
    files = {}
    for line in git(repo, 'ls-tree', '-rz', revision).split(b'\0')[:-1]:
        header, name = line.decode().split('\t', 1)
        mode, kind, digest = header.split()
        if kind != 'blob' or mode not in ('100644', '100755'):
            raise ValueError(f'unsafe Brand entry {name}')
        files[name] = (digest, mode == '100755')
    seen = set()
    with tempfile.TemporaryDirectory() as scratch:
        archive = Path(scratch) / 'pack.tar'
        git(repo, 'archive', '--format=tar', '-o', str(archive), revision)
        with tarfile.open(archive, mode='r|') as entries:
            for item in entries:
                name = item.name
                if (
                    name in seen
                    or '\\' in name
                    or name.startswith('/')
                    or any(p.lower() in ('', '.', '..', '.git') for p in name.split('/'))
                ):
                    raise ValueError(f'unsafe archive name {name}')
                seen.add(name)
                path = root / name if root else None
                if item.isdir():
                    if create:
                        path.mkdir()
                    elif path and not stat.S_ISDIR(path.lstat().st_mode):
                        raise ValueError(f'unsafe cache directory {name}')
                    continue
                if not item.isfile() or name not in files:
                    raise ValueError(f'unsafe archive entry {name}')
                digest, executable = files.pop(name)
                stream = entries.extractfile(item)
                if name == 'tools/brand-revision':
                    from io import BytesIO

                    expected = f'{revision}\n'.encode()
                    if stream.read(42) != expected or digest != sha1(b'blob 12\0$Format:%H$\n').hexdigest():
                        raise ValueError('wrong Brand revision')
                    digest = None
                    stream = BytesIO(expected)
                compare(stream, path, item.size, digest, executable, create)
    if files or not {'tools/brand-revision', 'tools/icon_engine.py', 'pack/manifest.json'} <= seen:
        raise ValueError('incomplete Brand archive')
    if root and not create and {p.relative_to(root).as_posix() for p in root.rglob('*')} != seen:
        raise ValueError('unexpected cache contents')


def install(root, revision, repo, git):
    base = root / 'build/brand'
    dest = base / revision
    if dest.resolve() != dest or dest.is_symlink():
        raise ValueError('unsafe Brand cache')
    base.mkdir(parents=True, exist_ok=True)
    try:
        if not dest.exists():
            with tempfile.TemporaryDirectory(dir=base) as scratch:
                stage = Path(scratch) / 'pack'
                stage.mkdir()
                unpack(repo, revision, git, stage, True)
                try:
                    os.rename(stage, dest)
                    return dest
                except OSError:
                    if not dest.is_dir():
                        raise
        if dest.resolve() != dest or not dest.is_dir():
            raise ValueError('unsafe cache')
        unpack(repo, revision, git, dest)
    except (OSError, tarfile.TarError, ValueError) as error:
        raise ValueError(f'Brand cache: {error}. Preserve any edits and move {dest} aside') from error
    return dest
