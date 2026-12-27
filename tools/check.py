"""Check the cursor sources and the shipped pack against the local OS pin."""
import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

if __name__ == '__main__':
    # A cold verification must leave the source checkout unchanged.
    sys.dont_write_bytecode = True

import limits
import pack_inputs
import palette
import rsvg
from pack_inputs import CURSOR_ALIASES
from pack_inputs import INPUTS as PACK_INPUTS
from pack_inputs import shipped

import contract

INPUTS = (*PACK_INPUTS, "tools/*.py", *shipped())  # what a release ships is weighed, so a snapshot needs all of it

ROOT = Path(__file__).resolve().parents[1]
ERRORS = (ValueError, OSError, TypeError, KeyError, AttributeError, contract.ContractError,
          subprocess.CalledProcessError, RecursionError)


def dependencies():
    try:
        from PIL import Image
        _ = Image.frombytes
    except ImportError:
        raise ValueError('Install Pillow for cursor validation') from None
    rsvg.version()


def cursor_names(root, spec):
    """Check contract coverage independently of the generated manifest and registry."""
    path = root / 'cursors/names.json'
    if path.parent.is_symlink() or path.is_symlink() or not path.is_file():
        raise ValueError('cursors/names.json must be an ordinary file')
    data = path.read_bytes()
    names = json.loads(data)
    if not isinstance(names, dict):
        raise TypeError('invalid cursors/names.json')
    missing = {item['name'] for item in spec['cursors']['files']} - names.keys()
    if missing:
        raise ValueError(f'cursors/names.json: missing contract cursor names {sorted(missing)}')
    # Reviewed at 435dd72, independently of the editable theme catalogue.
    if hashlib.sha256(data).hexdigest() != CURSOR_ALIASES:
        raise ValueError('cursors/names.json: cursor alias map changed')
    return names


def missing(spec, manifest, aliases=(), registered=(), own=lambda theme: ()):
    """What the manifest lacks. OWN(theme): the names that this set has beyond those of all."""
    cursors = {(a['theme'], a['name']) for a in manifest['assets'] if a['kind'] == 'cursor'}
    themes = {row['name'] for row in manifest['themes']}
    for theme in sorted(set(registered) - themes):
        yield f'missing: cursor theme {theme}'
    names = set(aliases) | {item['name'] for item in spec['cursors']['files']}
    for theme in sorted(themes):
        for name in sorted(names | set(own(theme))):
            if (theme, name) not in cursors:
                yield f'missing: cursor {theme}/{name}'


def main(root=ROOT, *, required=None):
    try:
        root = root.resolve()
        with contract.pinned(root) as snapshot:
            return verify(root, snapshot, weigh=root == ROOT, required=required)
    except ERRORS as error:
        print(f'contract: {error}', file=sys.stderr)
        return 1


def verify(root, snapshot, *, weigh=False, required=None):
    dependencies()
    import colours
    import pack

    spec, pin = snapshot
    errors = []
    aliases = registered = ()
    try:
        aliases = cursor_names(root, spec)
    except ERRORS as error:
        errors.append(f'cursors: {error}')
    try:
        colours.named(root)
    except ERRORS as error:
        errors.append(f'colours: {error}')
    try:
        registry = root / 'cursors/themes.json'
        if registry.parent.is_symlink() or registry.is_symlink() or not registry.is_file():
            raise ValueError('cursors/themes.json must be an ordinary file')
        registered = {row['name'] for row in pack.read(registry)['themes']}
    except ERRORS as error:
        errors.append(f'cursors: {error}')
    try:
        if (root / 'palette.json').is_symlink():
            raise ValueError('linked palette.json')
        palette.theme_lookup(roles=palette.read(root / 'palette.json')['roles'])
    except ERRORS as error:
        errors.append(f'palette: {error}')
    try:
        manifest = pack.read(root / 'pack/manifest.json')
        errors.extend(missing(spec, manifest, aliases, registered, lambda theme: pack_inputs.own_names(root, theme, {})))
        if required and not any((a['kind'], a['name']) == tuple(required) for a in manifest['assets']):
            errors.append(f'missing requested {required[0]} {required[1]}')
    except ERRORS as error:
        errors.append(f'manifest: pack/manifest.json: {error}')
    try:
        pack.pack(root, snapshot=snapshot)
    except ERRORS as error:
        errors.extend(str(error).splitlines())
    if weigh:
        errors.extend(limits.problems(root))
    if errors:
        for error in errors:
            print(' '.join(error.splitlines()), file=sys.stderr)
        return 1
    print(f"Cursor pack verified against {pin['commit']}: {len(manifest['themes'])} themes, {len(manifest['assets'])} cursors")
    return 0


def materialize(root, target):
    """Use raw index blobs, independent of working-tree attributes and checkout filters."""
    listing = subprocess.run(['git', '--no-replace-objects', 'ls-files', '--stage', '-z', '--', *INPUTS], cwd=root,
                             stdout=subprocess.PIPE, check=True).stdout
    files = []
    for entry in listing.split(b'\0')[:-1]:
        meta, raw = entry.split(b'\t', 1)
        mode, oid, stage = meta.split()
        name = Path(raw.decode())
        if mode not in (b'100644', b'100755') or stage != b'0' or name.is_absolute() or '..' in name.parts:
            raise ValueError(f'{name}: expected an ordinary staged file')
        files.append((name, oid))
    # Request one blob at a time. Git flushes each reply before reading another request.
    command = ['git', '--no-replace-objects', 'cat-file', '--batch']
    with subprocess.Popen(command, cwd=root, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as git:
        for name, oid in files:
            git.stdin.write(oid + b'\n')
            git.stdin.flush()
            found, kind, size = git.stdout.readline().split()
            if found != oid or kind != b'blob':
                raise ValueError(f'{name}: unexpected Git object')
            path = target / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(git.stdout.read(int(size)))
            if git.stdout.read(1) != b'\n':
                raise ValueError(f'{name}: incomplete Git object')
        git.stdin.close()
        if git.wait():
            raise subprocess.CalledProcessError(git.returncode, command)


def raised(root, path):
    """The limits that the index raises over those of HEAD without saying why. The first version has none before it."""
    before = limits.committed(root, 'HEAD')
    if before is None or not path.is_file():  # a file that is gone is the error of limits.problems
        return []
    return list(limits.unexplained(before, path.read_bytes()))


def staged(root=ROOT):
    try:
        diff = subprocess.run(['git', '--no-replace-objects', 'diff', '--cached', '--quiet', '--no-renames', '--', *INPUTS], cwd=root, check=False)
        if diff.returncode != 1:
            diff.check_returncode()
            return 0
        with tempfile.TemporaryDirectory(prefix='cursors-index-') as folder:
            materialize(root, Path(folder))
            found = raised(root, Path(folder) / limits.FILE)
            if found:
                print('\n'.join(found), file=sys.stderr)
                return 1
            # Import the same rule modules the commit will contain.
            return subprocess.run([sys.executable, '-B', 'tools/check.py'], cwd=folder, check=False).returncode
    except ERRORS as error:
        print(f'staged snapshot: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--require-asset', nargs=2, metavar=('KIND', 'NAME'))
    mode.add_argument('--staged', action='store_true', help='verify the Git index when pack inputs change')
    args = parser.parse_args()
    sys.exit(staged() if args.staged else main(required=args.require_asset))
