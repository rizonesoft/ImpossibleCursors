"""Check Brand sources and the shipped pack against the local OS pin."""
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import palette
import svg_profile

import contract
import pack

ROOT = Path(__file__).resolve().parents[1]
ERRORS = (ValueError, OSError, TypeError, KeyError, AttributeError, contract.ContractError,
          subprocess.CalledProcessError, RecursionError)


def drawing(path, data, spec, lookup):
    icon = path.parts[0] == 'icons'
    literals = path.parent == Path('icons/apps') or path == Path('icons/src/recycle_bin_full.svg')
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
    invalid = False
    for el in root.iter():
        kind = el.tag.removeprefix(svg_profile.SVG_NS)
        if not icon and (kind == 'style' or 'style' in el.attrib):
            yield f'palette: use paint attributes instead of style in {path}'
            invalid = True
        if icon:
            profile = spec['profile']
            if kind in profile['forbidden'] or kind not in profile['elements']:
                yield f'profile: {kind} in {path}'
                invalid = True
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
    if invalid:
        return
    try:
        if lookup is None and 'palette:' in text:
            return
        if 'palette:' in text:
            text = palette.transform(data, lookup, tokens=spec['tokens'], allow_literals=literals).decode()
        if icon:
            svg_profile.validate_svg(text, spec)
    except ValueError as error:
        yield f'profile: {error} in {path}'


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
    spec, pin = snapshot
    errors = []
    try:
        if (root / 'palette.json').is_symlink():
            raise ValueError('linked palette.json')
        lookup = palette.theme_lookup(roles=palette.read(root / 'palette.json')['roles'])
    except ERRORS as error:
        errors.append(f'palette: {error}')
        lookup = None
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


if __name__ == '__main__':
    sys.exit(main())
