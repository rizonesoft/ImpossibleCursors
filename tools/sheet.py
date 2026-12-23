"""Blind, actual-size comparisons from the same SVG sources as mechanical scoring."""
import io
import shutil
import subprocess
from pathlib import Path

import icon_engine as engine
import icon_quality
import os_probe
import pack_inputs
import palette
import render
import score
import validate
from PIL import Image, ImageDraw, ImageFont

import contract
import reconcile

WIDTH, HEIGHT = 1120, 432
COLUMNS = (64, 64, 64, 72, 80, 96, 104, 128, 160, 288)
TIMEOUT = 15


def sources(root, key, spec, *, validated=None):
    files = engine.inputs()
    files[engine.LEDGER] = reconcile.read(root, engine.LEDGER)
    roles = engine.parse(files['palette.json'], 'palette.json')['roles']
    records = engine.ownership(root)
    mains = engine.verify(root, spec, roles=roles)
    paths = {}
    for name in mains:
        source = Path('icons') / name
        label = ('app_' if source.parent.name == 'apps' else '') + source.stem
        paths[label] = source

    def read(path):
        files[str(path)] = reconcile.read(root, str(path))
        return files[str(path)]

    draft = Path('icons/drafts') / (key + '.svg')
    raw, metadata = read(draft), read(draft.with_suffix('.json'))
    if key in records:
        if raw is not None or metadata is not None:
            raise ValueError(f'ambiguous draft: {key}')
        category = records[key]['category']
    else:
        if raw is None or metadata is None:
            raise ValueError(f'unknown icon or incomplete draft: {key}')
        entry = engine.mapping(engine.parse(metadata), ('category', 'definition'))
        category = pack_inputs.category(key, entry)
        paths[key] = draft

    finished = sorted(k for k in records if records[k]['status'] != 'draft' and k != key)
    neighbours = [k for k in finished if records[k]['category'] == category][:6]
    lookup = palette.theme_lookup(roles=roles)
    for name in [key, *finished]:
        source = paths[name]
        if source == draft:
            continue
        sizes = (16, 24, None) if name == key or name in neighbours else (16,)
        for size in sizes:
            path = source.with_suffix(f'.{size}.svg') if size else source
            data = read(path) if size else mains[str(path.relative_to('icons'))]
            if data is None:
                raise ValueError(f'missing: {path}')
            files[str(path)] = data
            # This cache belongs to one gallery snapshot and pinned contract.
            identity = (path, data)
            if validated is not None and identity in validated:
                continue
            problems = list(validate.drawing(path, data, spec, lookup))
            if problems:
                raise ValueError('\n'.join(problems))
            if validated is not None:
                validated[identity] = True
    return files, paths, roles, finished, neighbours


def include_peer(root, spec, inputs, name):
    """Capture just the selected native drawing in the sheet input snapshot."""
    files, paths, roles, _, _ = inputs
    path = paths[name].with_suffix('.24.svg')
    if str(path) in files:
        return
    data = reconcile.read(root, str(path))
    if data is None:
        raise ValueError(f'missing: {path}')
    problems = list(validate.drawing(path, data, spec, palette.theme_lookup(roles=roles)))
    if problems:
        raise ValueError('\n'.join(problems))
    files[str(path)] = data


def layout(key, spec, inputs, *, subject_pixels=None, cache=None, paired_root=None):
    files, paths, roles, finished, neighbours = inputs
    converter = shutil.which('rsvg-convert')
    if not converter:
        raise ValueError('Install librsvg2-bin for rsvg-convert')
    lookup = {theme: palette.theme_lookup(theme, roles) for theme in score.GROUNDS}
    draft = paths[key]
    if draft.parent.name == 'drafts':
        metadata = engine.parse(files[str(draft.with_suffix('.json'))])
        problems = list(validate.draft(key, files[str(draft)], metadata['definition'], spec, lookup['light'],
                                       measurements=[]))
        if problems:
            raise ValueError('\n'.join(problems))
    cache = {} if cache is None else cache

    def drawing(name, size):
        source = paths[name]
        native = score.VIEWS.get(size)
        if native and source.parent.name != 'drafts':
            source = source.with_suffix(f'.{native}.svg')
        svg = palette.transform(files[str(source)], lookup[theme], tokens=spec['tokens'],
                                token_theme=theme, allow_literals=source.parent.name == 'apps')
        if (svg, size) not in cache:
            data = render.convert(converter, svg, size)
            with Image.open(io.BytesIO(data)) as image:
                cache[svg, size] = image.convert('RGBA')
        return cache[svg, size]

    def place(name, size, x, y):
        row.alpha_composite(drawing(name, size), (x-size//2, y-size//2))

    def small(name):
        # Compare the same rendered peer many times in a gallery snapshot.
        source = paths[name]
        if source.parent.name != 'drafts':
            source = source.with_suffix('.16.svg')
        identity = (source, files[str(source)], theme)
        if identity not in cache:
            image = Image.alpha_composite(Image.new('RGBA', (16, 16), background), drawing(name, 16))
            rgb = image.convert('RGB').tobytes()
            cache[identity] = [rgb[i:i+3] for i in range(0, len(rgb), 3)]
        return cache[identity]

    rows, closest = [], {}
    font = ImageFont.load_default(size=13)
    for theme, level in score.GROUNDS.items():
        background = (level,)*3
        ink = '#354559' if theme == 'light' else '#CFD8E5'
        rule = '#CCD1D7' if theme == 'light' else '#454A51'
        row = Image.new('RGBA', (WIDTH, HEIGHT), background)
        pen = ImageDraw.Draw(row)

        def label(x, y, text, pen=pen, ink=ink):
            pen.text((x, y), text, font=font, anchor='mm', fill=ink)

        left = 0
        for size, width in zip(icon_quality.SIZES, COLUMNS, strict=True):
            centre = left + width//2
            label(centre, 14, f'{size} px')
            place(key, size, centre, 152)
            if subject_pixels is not None:
                subject_pixels.extend(row.crop((centre-size//2, 152-size//2,
                                                centre+size//2, 152+size//2)).tobytes())
            left += width
        pen.line((16, 292, WIDTH-16, 292), fill=rule)
        for x in (644, 810):
            pen.line((x, 308, x, 416), fill=rule)
        label(322, 316, 'Subject and neighbours  /  24 + 48 px')
        for i, name in enumerate([key, *neighbours]):
            place(name, 24, 18 + i*92, 368)
            place(name, 48, 59 + i*92, 368)
        label(46, 411, 'Subject')
        if not neighbours:
            label(322, 368, 'No finished neighbours')
        label(727, 316, 'Closest  /  16 + 24 px' if paired_root is not None else 'Closest  /  16 px')
        if finished:
            subject = small(key)
            match = min(finished, key=lambda name: score.different(subject, small(name)))
            closest[theme] = match
            place(key, 16, 703, 368)
            place(match, 16, 751, 368)
            if paired_root is not None:
                include_peer(paired_root, spec, inputs, match)
                place(key, 24, 703, 400)
                place(match, 24, 751, 400)
        else:
            label(727, 368, 'No match')
        label(965, 316, 'Page edge  /  16 to 48 px')
        for i, size in enumerate(score.VIEWS):
            x = 849 + i*58
            pen.rectangle((x, 340, x+27, 395), fill='white')
            place(key, size, x, 368)
            label(x, 411, str(size))
        rows.append(row.convert('RGB').tobytes())
    return b''.join(rows), closest


def encode(executable, pixels):
    cmd = [executable, '-size', f'{WIDTH}x{HEIGHT}', '-depth', '8', 'rgb:-', '-append', '-strip', 'png24:-']
    data = render.supervised(cmd, pixels, TIMEOUT)
    with Image.open(io.BytesIO(data)) as image:
        if (image.format != 'PNG' or image.size != (WIDTH, HEIGHT*2) or image.n_frames != 1
                or image.mode != 'RGB' or image.tobytes() != pixels):
            raise ValueError('invalid ImageMagick sheet')
    return data


def compute(key, spec, inputs, *, subject_pixels=None, cache=None, paired_root=None):
    executable = shutil.which('magick') or shutil.which('convert')
    if not executable:
        raise ValueError('Install ImageMagick (magick or convert) to render a sheet')
    try:
        pixels, closest = layout(key, spec, inputs, subject_pixels=subject_pixels, cache=cache,
                                 paired_root=paired_root)
        return encode(executable, pixels), closest
    except subprocess.TimeoutExpired as error:
        raise ValueError(f'sheet: {error}') from error


def run(key):
    root = engine.ROOT
    if not render.NAME.fullmatch(key + '.svg') or '.' in key:
        raise ValueError(f'invalid icon name: {key}')
    target = f'build/icons/{key}.sheet.png'
    with render.render_lock():
        render.checked(root / 'build/contract.lock')
        with contract.pinned(root) as (spec, _pin):
            previous = reconcile.read(root, target)
            state = engine.ownership(root).get(key, {}).get('status')
            paired = state == 'hand-authored' and key.startswith('app_')
            if state in ('hand-authored', 'generated') and not key.startswith('app_'):
                manifest = reconcile.read(root, 'design/system-icons.json')
                if manifest is not None:
                    try:
                        approved = os_probe.design_manifest('system-icons', manifest)['files']
                    except os_probe.NotMet as error:
                        raise ValueError(str(error)) from error
                    paired = f'icons/src/{key}.svg' in approved
            inputs = sources(root, key, spec)
            data, closest = compute(key, spec, inputs, paired_root=root if paired else None)
            current = sources(root, key, spec)
            if paired:
                for match in closest.values():
                    include_peer(root, spec, current, match)
            if current != inputs:
                raise ValueError('sheet inputs changed, retry')
            engine.publish(target, previous, data)
    print(f'{target}  neighbours: {", ".join(inputs[-1]) or "none"}  closest: {closest}')
