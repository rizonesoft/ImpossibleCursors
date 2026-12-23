"""Check Brand sources and the shipped pack against the local OS pin."""
import argparse
import hashlib
import json
import runpy
import subprocess
import sys
import tempfile
from pathlib import Path

if __name__ == '__main__':
    # A cold verification must leave the source checkout unchanged.
    sys.dont_write_bytecode = True

import consistency
import limits
import palette
import validate
from pack_inputs import CURSOR_ALIASES
from pack_inputs import INPUTS as PACK_INPUTS
from pack_inputs import shipped
from validate import drawing

import contract

PLANS = ("todo/*/TODO-*.md",)  # read beside the inputs, for the owners that icons/exceptions.json names
INPUTS = (*PACK_INPUTS, "docs/icons.md", "parts", "tools/*.py", "tools/gallery.*", "tools/site", "defaults.json", "site",
          *shipped())  # what a release ships is weighed, so a snapshot needs all of it

ROOT = Path(__file__).resolve().parents[1]
ERRORS = (ValueError, OSError, TypeError, KeyError, AttributeError, contract.ContractError,
          subprocess.CalledProcessError, RecursionError)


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
    # Reviewed at 7fb01f6, independently of the editable theme catalogue.
    if hashlib.sha256(data).hexdigest() != CURSOR_ALIASES:
        raise ValueError('cursors/names.json: cursor alias map changed')
    return names


def missing(spec, manifest, aliases=(), registered=()):
    icons = {a['name'] for a in manifest['assets'] if a['kind'] == 'icon'}
    cursors = {(a['theme'], a['name']) for a in manifest['assets'] if a['kind'] == 'cursor'}
    for item in spec['icons']:
        if item['provider'] == 'colour' and item['name'] not in icons:
            purpose = f" (needed for {item['used_for']})" if item.get('used_for') else ''
            yield f"missing: icon {item['name']}{purpose}"
    themes = {row['name'] for row in manifest['themes']}
    for theme in sorted(set(registered) - themes):
        yield f'missing: cursor theme {theme}'
    names = set(aliases) | {item['name'] for item in spec['cursors']['files']}
    for theme in sorted(themes):
        for name in sorted(names):
            if (theme, name) not in cursors:
                yield f'missing: cursor {theme}/{name}'


def main(root=ROOT, *, required=None):
    try:
        root = root.resolve()
        with contract.pinned(root) as snapshot:
            return verify(root, snapshot, website=root == ROOT, required=required)
    except ERRORS as error:
        print(f'contract: {error}', file=sys.stderr)
        return 1


def verify(root, snapshot, *, website=False, required=None):
    validate.dependencies()
    import pack

    spec, pin = snapshot
    errors = []
    aliases = registered = ()
    try:
        aliases = cursor_names(root, spec)
    except ERRORS as error:
        errors.append(f'cursors: {error}')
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
        roles = palette.read(root / 'palette.json')['roles']
        lookup = palette.theme_lookup(roles=roles)
    except ERRORS as error:
        errors.append(f'palette: {error}')
        roles = lookup = None
    mains = {}
    try:
        engine = root / 'tools/icon_engine.py'
        if engine.resolve() != engine or not engine.is_file():
            raise ValueError('missing or linked generation checker')
        mains = runpy.run_path(str(engine))['verify'](root, spec, roles=roles)
    except ERRORS as error:
        errors.append(f'generation: {error}')
    try:
        import promote
        promote.check_table(root)
    except ERRORS as error:
        errors.append(f'drafts: {error}')
    icons = sorted((root / 'icons').glob('*/*.svg'))
    families = {}
    sources = [*icons, root / 'identity/logo.svg', *sorted((root / 'identity/shortcuts').glob('*.svg'))]
    for path in sources:
        relative = path.relative_to(root)
        try:
            if path.resolve() != path:
                raise ValueError('linked source')
            key = relative.as_posix().removeprefix('icons/')
            data = mains[key] if key in mains else path.read_bytes()
            if relative.parts[0] == 'icons' and path.parent.name in ('apps', 'src'):
                key = path.parent.name, path.name.split('.')[0]
                families.setdefault(key, {})[path.name] = data
            else:
                errors.extend(drawing(relative, data, spec, lookup))
        except ERRORS as error:
            errors.append(f'profile: {error} in {relative}')
    try:
        promote.check_system_catalogue(root, {f'{name}.svg' for folder, name in families if folder == 'src'})
    except ERRORS as error:
        errors.append(f'catalogue: {error}')
    pictures = {} if website else None

    def picture(svg, size):  # validate.family has rendered it already
        text = palette.transform(svg.encode(), lookup, tokens=spec['tokens'], token_theme='light', allow_literals=True)
        return pictures.get((text, size)) or consistency.image(svg, size)
    accepted = {}
    if website:  # the author's checkout, or the staged copy of it
        try:
            accepted = consistency.load(root)
            errors.extend(consistency.owners(root, accepted))
            errors.extend(consistency.strays((('app_' if folder == 'apps' else '') + name for folder, name in families), accepted))
        except ERRORS as error:
            errors.append(f'consistency: {error}')
    for (folder, name), files in families.items():
        found = list(validate.family(folder, name, files, spec, lookup, pictures=pictures))
        if website and not found:  # a family that is broken otherwise says so first
            icon = ('app_' if folder == 'apps' else '') + name
            try:
                found = list(consistency.problems(icon, consistency.family(icon, lambda file: files[file].decode(), picture), accepted))
            except ERRORS as error:
                found = [f'consistency: {icon}: {error}']
        errors.extend(found)
    try:
        manifest = pack.read(root / 'pack/manifest.json')
        errors.extend(missing(spec, manifest, aliases, registered))
        if required and not any((a['kind'], a['name']) == tuple(required) for a in manifest['assets']):
            errors.append(f'missing requested {required[0]} {required[1]}')
    except ERRORS as error:
        errors.append(f'manifest: pack/manifest.json: {error}')
    try:
        pack.pack(root, snapshot=snapshot)
    except ERRORS as error:
        errors.extend(str(error).splitlines())
    if website:
        errors.extend(limits.problems(root))
    if website and not errors:
        import gallery
        try:
            gallery.verify(spec, families, raster_cache=pictures)
        except ERRORS as error:
            errors.append(f'gallery: {error}')
    if errors:
        for error in errors:
            print(' '.join(error.splitlines()), file=sys.stderr)
        return 1
    print(f"Brand pack verified against {pin['commit']}: {sum(map(len, families.values()))} icon drawings")
    return 0


def materialize(root, target):
    """Use raw index blobs, independent of working-tree attributes and checkout filters."""
    listing = subprocess.run(['git', '--no-replace-objects', 'ls-files', '--stage', '-z', '--', *INPUTS, *PLANS], cwd=root,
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
        with tempfile.TemporaryDirectory(prefix='brand-index-') as folder:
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
