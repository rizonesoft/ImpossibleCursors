"""Resolve a main revision into an immutable, byte-checked consumer installation."""

import os
import stat
import tarfile
import tempfile
from hashlib import sha1
from io import BytesIO
from pathlib import Path


def resolve(root, revision):
    from brand_run import resolve

    return resolve(root, revision)


def inventory(root):
    result = {}
    for path in root.rglob('*'):
        mode = path.lstat().st_mode
        if stat.S_ISDIR(mode):
            record = None
        elif stat.S_ISREG(mode) and path.stat().st_nlink == 1:
            record = (path.read_bytes(), bool(mode & 0o111))
        else:
            raise ValueError(f'unsafe cache entry {path}')
        result[path.relative_to(root).as_posix()] = record
    return result


def unpack(repo, revision, git):
    files = {}
    for line in git(repo, 'ls-tree', '-rz', revision).split(b'\0')[:-1]:
        header, name = line.decode().split('\t', 1)
        mode, kind, digest = header.split()
        if kind != 'blob' or mode not in ('100644', '100755'):
            raise ValueError(f'unsafe Brand entry {name}')
        files[name] = (digest, mode == '100755')
    result = {}
    try:
        with tarfile.open(
            fileobj=BytesIO(git(repo, 'archive', '--format=tar', revision)), mode='r:'
        ) as archive:
            for item in archive:
                name = item.name
                if (
                    name in result
                    or '\\' in name
                    or name.startswith('/')
                    or any(p.lower() in ('', '.', '..', '.git') for p in name.split('/'))
                ):
                    raise ValueError(f'unsafe archive name {name}')
                if item.isdir():
                    result[name] = None
                    continue
                if not item.isfile() or name not in files:
                    raise ValueError(f'unsafe archive entry {name}')
                data = archive.extractfile(item).read()
                digest, executable = files.pop(name)
                raw = data
                if name == 'tools/brand-revision':
                    if data != f'{revision}\n'.encode():
                        raise ValueError('wrong Brand revision')
                    raw = b'$Format:%H$\n'
                if sha1(f'blob {len(raw)}\0'.encode() + raw).hexdigest() != digest:
                    raise ValueError(f'archive disagrees with Git at {name}')
                result[name] = (data, executable)
    except tarfile.TarError as exc:
        raise ValueError('bad Brand archive') from exc
    if files or any(
        not result.get(path) for path in ('tools/brand-revision', 'tools/icon_engine.py', 'pack/manifest.json')
    ):
        raise ValueError('incomplete Brand archive')
    return result


def install(root, revision, repo, git):
    expected = unpack(repo, revision, git)
    base = root / 'build/brand'
    dest = base / revision
    if dest.resolve() != dest or dest.is_symlink():
        raise ValueError('unsafe Brand cache')
    base.mkdir(parents=True, exist_ok=True)
    if not dest.exists():
        with tempfile.TemporaryDirectory(dir=base) as scratch:
            stage = Path(scratch) / 'pack'
            stage.mkdir()
            for name, record in expected.items():
                path = stage / name
                if record is None:
                    path.mkdir()
                else:
                    data, executable = record
                    path.write_bytes(data)
                    path.chmod(0o555 if executable else 0o444)
            try:
                os.rename(stage, dest)
            except OSError:
                if not dest.is_dir():
                    raise
    if dest.resolve() != dest or not dest.is_dir() or inventory(dest) != expected:
        raise ValueError(f'changed Brand cache: preserve edits and move {dest} aside')
    return dest
