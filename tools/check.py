"""Check Brand sources and the shipped pack against the local OS pin."""
import argparse
import runpy
import subprocess
import tempfile
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import palette
import svg_profile

import contract
from pack_inputs import INPUTS as PACK_INPUTS

INPUTS = (*PACK_INPUTS, "parts", "tools/parts.py", "tools/icon_engine.py")

ROOT = Path(__file__).resolve().parents[1]
ERRORS = (ValueError, OSError, TypeError, KeyError, AttributeError, contract.ContractError,
          subprocess.CalledProcessError, RecursionError)


def drawing(path, data, spec, lookup):
    icon = path.parts[0] == 'icons'
    literals = path.parent == Path('icons/apps')
    try:
        text = data.decode()
        if icon:
            svg_profile.check_prolog(text)
        elif '<!DOCTYPE' in text:
            raise ValueError('SVG doctypes are unsupported')
        root = ET.fromstring(text)
    except (ValueError, ET.ParseError) as error:
        yield f'profile: {error} in {path}'
        return

    stem = path.stem
    prefix = stem.replace('.', '-') + '-'
    if icon:
        try:
            svg_profile.validate_svg(text, spec, paints=lookup)
        except svg_profile.ProfileErrors as findings:
            for error in findings.errors:
                yield f'profile: {error} in {path}'
        except ValueError as error:
            yield f'profile: {error} in {path}'
    invalid = False
    for el in root.iter():
        kind = el.tag.removeprefix(svg_profile.SVG_NS)
        if not icon and (kind == 'style' or 'style' in el.attrib):
            yield f'palette: use paint attributes instead of style in {path}'
            invalid = True
        if icon:
            ident = el.get('id')
            if ident is not None and kind in ('linearGradient', 'radialGradient', 'clipPath'):
                sibling = '.' not in stem and ident.startswith((stem + '-16-', stem + '-24-'))
                if sibling or not ident.startswith(prefix):
                    yield f'id: {ident} in {path} needs prefix {prefix}'
        for attr in sorted(palette.PAINT.intersection(el.attrib)):
            value = palette.paint_value(el.get(attr))
            if not value or value == 'none':
                continue
            if literals and svg_profile.HEX.fullmatch(value):
                continue
            token = svg_profile.TOKEN.fullmatch(value)
            if token and token[1] in spec['tokens']['values']:
                continue
            if lookup is None and value.startswith('palette:'):
                continue
            if not lookup or value not in lookup:
                invalid = True
                reason = 'literal' if value.startswith('#') else 'unknown'
                yield f'palette: {reason} {attr}={value} in {path}'
    if not icon and not invalid and lookup is not None:
        try:
            palette.transform(data, lookup, tokens=spec['tokens'])
        except ValueError as error:
            yield f'palette: {error} in {path}'


def missing(spec, manifest):
    icons = {a['name'] for a in manifest['assets'] if a['kind'] == 'icon'}
    cursors = {(a['theme'], a['name']) for a in manifest['assets'] if a['kind'] == 'cursor'}
    for item in spec['icons']:
        if item['provider'] == 'colour' and item['name'] not in icons:
            purpose = f" (needed for {item['used_for']})" if item.get('used_for') else ''
            yield f"missing: icon {item['name']}{purpose}"
    for item in spec['cursors']['files']:
        for theme in manifest['themes']:
            if (theme['name'], item['name']) not in cursors:
                yield f"missing: cursor {theme['name']}/{item['name']}"


def main(root=ROOT):
    try:
        root = root.resolve()
        with contract.pinned(root) as snapshot:
            return verify(root, snapshot)
    except ERRORS as error:
        print(f'contract: {error}', file=sys.stderr)
        return 1


def verify(root, snapshot):
    import pack

    spec, pin = snapshot
    errors = []
    try:
        if (root / 'palette.json').is_symlink():
            raise ValueError('linked palette.json')
        lookup = palette.theme_lookup(roles=palette.read(root / 'palette.json')['roles'])
    except ERRORS as error:
        errors.append(f'palette: {error}')
        lookup = None
    try:
        engine = root / 'tools/icon_engine.py'
        if engine.resolve() != engine or not engine.is_file():
            raise ValueError('missing or linked generation checker')
        runpy.run_path(str(engine))['verify'](root, spec)
    except ERRORS as error:
        errors.append(f'generation: {error}')
    icons = sorted((root / 'icons').glob('*/*.svg'))
    sources = [*icons, root / 'identity/logo.svg', *sorted((root / 'identity/shortcuts').glob('*.svg'))]
    for path in sources:
        relative = path.relative_to(root)
        try:
            if path.resolve() != path:
                raise ValueError('linked source')
            errors.extend(drawing(relative, path.read_bytes(), spec, lookup))
        except ERRORS as error:
            errors.append(f'profile: {error} in {relative}')
    try:
        manifest = pack.read(root / 'pack/manifest.json')
        errors.extend(missing(spec, manifest))
    except ERRORS as error:
        errors.append(f'manifest: pack/manifest.json: {error}')
    try:
        pack.pack(root, snapshot=snapshot)
    except ERRORS as error:
        errors.extend(str(error).splitlines())
    if errors:
        for error in errors:
            print(' '.join(error.splitlines()), file=sys.stderr)
        return 1
    print(f"Brand pack verified against {pin['commit']}: {len(icons)} icon drawings")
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


def staged(root=ROOT):
    try:
        diff = subprocess.run(['git', '--no-replace-objects', 'diff', '--cached', '--quiet', '--no-renames', '--', *INPUTS], cwd=root)
        if diff.returncode != 1:
            diff.check_returncode()
            return 0
        with tempfile.TemporaryDirectory(prefix='brand-index-') as folder:
            materialize(root, Path(folder))
            return main(Path(folder))
    except ERRORS as error:
        print(f'staged snapshot: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--staged', action='store_true', help='verify the Git index when pack inputs change')
    sys.exit(staged() if parser.parse_args().staged else main())
