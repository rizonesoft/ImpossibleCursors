"""Source, geometry and native visibility rules shared by the pack and individual icons."""
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import check_icons
import palette
import svg_profile

MIN_DELTA = 32
GROUNDS = (32, 243)


def dependencies():
    try:
        from PIL import Image
        _ = Image.frombytes
    except ImportError:
        raise ValueError('Install Pillow for icon validation') from None
    if not shutil.which('rsvg-convert'):
        raise ValueError('Install librsvg2-bin for rsvg-convert')


def app_rule(root, rows=None):
    """App diagnostics shared by the artist, pack and single-family checks."""
    if rows is None:
        if any(node.tag.rsplit('}', 1)[-1] in ('text', 'tspan', 'textPath') for node in root.iter()):
            return 'profile: app text must be drawn as original shapes'
        return None

    from PIL import Image
    size = len(rows)
    image = Image.frombytes('RGBA', (size, size), b''.join(rows))
    alpha = image.getchannel('A')
    if alpha.getextrema()[0]:
        return 'grid: app tile covers the entire canvas'

    # Inspect the composite, including transformed paths, clipping and groups.
    # A plain square filling the live area is a backing plate. The depicted
    # frames of devices and game boards have a distinct modeled rim.
    mask = alpha.point(lambda value: 255 if value > 255 * check_icons.FAINT else 0)
    bounds = mask.getbbox()
    if not bounds:
        return None
    left, top, right, bottom = bounds
    width, height = right - left, bottom - top
    if min(width, height) < round(40 * size / 48) or abs(width - height) > 1:
        return None
    if mask.histogram()[255] < width * height * .90:
        return None
    if bounds != (0, 0, size, size):
        inset = max(1, round(size / 48))
        y = (top + bottom) // 2
        def rim(x, step):
            edge, face = image.getpixel((x, y)), image.getpixel((x + step, y))
            return max(abs(a - b) for a, b in zip(edge[:3], face[:3])) >= MIN_DELTA
        if rim(left, inset) and rim(right - 1, -inset):
            return None
    return 'grid: app tile behind the subject, draw a free-standing object'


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

    if icon and (literals or path.name.startswith('app_')) and (problem := app_rule(root)):
        yield f'{problem} in {path}'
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


def composite(pixel, ground):
    return tuple((value * pixel[3] + ground * (255 - pixel[3]) + 127) // 255 for value in pixel[:3])


def visibility(rows, size):
    """A contrasting interior alone cannot rescue a disappearing light rim."""
    pixels = {(x, y): row[4*x:4*x+4] for y, row in enumerate(rows) for x in range(size)}
    for ground in GROUNDS:
        count = sum(max(abs(v - ground) for v in composite(px, ground)) >= MIN_DELTA
                    for px in pixels.values())
        if count * 10 < size * size:
            yield f'contrast: {count}/{size*size} pixels on #{ground:02X}{ground:02X}{ground:02X}'
    solid = {point for point, pixel in pixels.items() if pixel[3] >= 128}
    rim = [pixels[x, y] for x, y in solid
           if not all(p in solid for p in ((x-1, y), (x+1, y), (x, y-1), (x, y+1)))]
    if rim and sum(min(composite(px, 243)) <= 243 - MIN_DELTA for px in rim) * 4 < len(rim):
        yield 'light-edge: add a darker edge against #F3F3F3'


def decoration(name):
    if name in ('network_share', 'file_explorer'):
        return name
    if name in ('windows_tools', 'user_folder', 'obbrowse') or (
            name.startswith('folder_') and name not in ('folder_closed', 'folder_open')):
        return 'inset'


def native(root, size, rows, folder_glyph, *, draft=False):
    yield from visibility(rows, size)
    # Native drawings permit only translations. Widths stay in 48-grid units.
    marks = []
    problems = []

    def visit(node, style, transform, alpha):
        kind = node.tag.removeprefix(check_icons.SVG)
        if kind in check_icons.CONTAINERS:
            return
        transform = check_icons.multiply(transform, check_icons.parse_transform(node.get('transform'), not draft))
        alpha *= check_icons.opacity(node.get('opacity', 1))
        style = {**style, **{k: node.get(k) for k in check_icons.INHERITED
                             if node.get(k) not in (None, 'inherit')}}
        if kind in check_icons.SHAPES and alpha:
            stroke = style.get('stroke', 'none') != 'none'
            opacity = alpha * check_icons.opacity(style.get('stroke-opacity', 1))
            width = float(style.get('stroke-width', 1))
            rim = kind in ('ellipse', 'circle') and opacity < 1
            if not draft and stroke and not rim and opacity > .6 and 0 < width < 1.6:
                problems.append(f'stroke: {width:g} units, minimum 1.6')
            if folder_glyph:
                points = [check_icons.apply(transform, p)
                          for p in check_icons.shape_points(node, check_icons.outline(node))]
                if points:
                    xs, ys = zip(*points)
                    # The inset face mark sits below the tab, inside the full-width cover.
                    top, width = min(ys), max(xs) - min(xs)
                    if ((folder_glyph == 'inset' and top >= 14 and width < 30)
                            or (folder_glyph == 'network_share' and top >= 27)
                            or (folder_glyph == 'file_explorer' and top >= 30 and width >= 30)):
                        marks.append((node, min(xs), max(xs)))
        for child in node:
            visit(child, style, transform, alpha)

    visit(root, {}, check_icons.IDENTITY, 1)
    yield from problems
    if folder_glyph:
        minimum = 4 * 48 / size
        if not marks or max(x2 for _, _, x2 in marks) - min(x1 for _, x1, _ in marks) < minimum:
            yield f'glyph: folder mark must span {minimum:g} units'
            return
        for node, _, _ in marks:
            node.set('opacity', '0')
        base = check_icons.render(ET.tostring(root, encoding='unicode'), size)
        columns = {x for a, b in zip(rows, base) for x in range(size)
                   if (folder_glyph == 'network_share' or b[4*x+3] >= 128)
                   and max(abs(i-j) for i, j in zip(a[4*x:4*x+4], b[4*x:4*x+4])) >= MIN_DELTA}
        if len(columns) < 4:
            yield 'glyph: folder mark must be visible in four pixel columns'


def family(folder, name, files, spec, lookup, *, native_check=native):
    """Check a published family using only the supplied drawing, palette and pin bytes."""
    glyph = folder == 'src' and decoration(name)
    seen = set()
    for size in (None, *check_icons.SMALL):
        stem = name if size is None else f'{name}.{size}'
        path = Path('icons') / folder / (stem + '.svg')
        data = files.get(path.name)
        if data is None:
            yield f'missing: {path}'
            continue
        errors = list(drawing(path, data, spec, lookup))
        if errors or lookup is None:
            yield from errors
            continue
        try:
            svg = palette.transform(data, lookup, tokens=spec['tokens'], token_theme='light',
                                    allow_literals=folder == 'apps')
            others = [] if size else [name + '-16', name + '-24']
            problems, ids = check_icons.check_drawing(
                svg.decode(), path.name, stem.replace('.', '-'), size, others,
                app_check=app_rule if folder == 'apps' or name.startswith('app_') else None,
                raster=lambda root, s, rows: native_check(root, s, rows, glyph))
            for error in problems:
                yield f'{error} in {path}'
            for ident in sorted(ids & seen):
                yield f'id: {ident} reused in {path}'
            seen.update(ids)
        except (ValueError, OSError) as error:
            yield f'{path}: {error}'


def draft(name, raw, record, spec, lookup, *, captures=None, library=None, measurements=None):
    """A draft is one registered composition, independent of the published families."""
    try:
        if any(i['name'] == name and i['provider'] == 'glyph' for i in spec['icons']):
            raise ValueError(f'{name} is a font-drawn glyph')
        dependencies()
        import icon_engine
        if library is None:
            from parts import Part, compose
        else:
            Part, compose = library['Part'], library['compose']
        parts, scope = icon_engine.definition(icon_engine.encode(record), Part, status='draft')
        if any(part.uses_paper for part in parts):
            paper = icon_engine.reconcile.read(icon_engine.ROOT, 'parts/paper.json')
            icon_engine.bind_paper(parts, paper)
        if raw != compose(name, *parts, scope=scope).encode():
            raise ValueError('drawing differs from its parts definition')
        path = Path('icons/src') / (name + '.svg')
        problems = list(drawing(path, raw, spec, lookup))
        if problems:
            yield from problems
            return
        svg = palette.transform(raw, lookup, tokens=spec['tokens'], token_theme='light').decode()
        problems, _ = check_icons.check_drawing(svg, path.name, name, None, [name + '-16', name + '-24'], captures=captures)
        yield from problems
        for size in check_icons.SMALL:
            try:
                pixels = (check_icons.render(svg, size) if captures is None else
                          check_icons.render(svg, size, captures=captures))
                for problem in native(ET.fromstring(svg), size, pixels, decoration(name), draft=True):
                    if measurements is None:
                        yield f'{name} at {size}px: {problem}'
                    else:
                        measurements.append(f'{problem} in {name} at {size}px')
            except (OSError, ValueError, subprocess.TimeoutExpired) as error:
                yield f'{name} at {size}px: render: {error}'
    except (ValueError, TypeError, KeyError, OSError) as error:
        yield f'{name}: draft definition: {error}'
