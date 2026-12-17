"""Measure current icon sources at actual sizes, keeping visual judgement separate."""
import subprocess
from pathlib import Path

import check_icons
import icon_engine as engine
import pack_inputs
import palette
import render
import svg_profile
import validate

import contract
import reconcile

GROUNDS = {'light': 243, 'dark': 32}
VIEWS = {16: 16, 20: 24, 24: 24, 32: None, 48: None}
JUDGED = ('optical_size', 'light', 'stroke', 'corners', 'legibility', 'recognition', 'cohesion')
MIN_DISTANCE = 5
REJECTIONS = 'icons/rejections.json'


def different(first, second):
    return sum(max(abs(a-b) for a, b in zip(p, q)) >= validate.MIN_DELTA
               for p, q in zip(first, second, strict=True))


def minimum(value, threshold, reason=None):
    if reason:
        return {'status': 'not measured', 'value': None, 'threshold': threshold, 'operator': '>=', 'reason': reason}
    return {'status': 'pass' if value >= threshold else 'fail', 'value': value, 'threshold': threshold, 'operator': '>='}


def summarize(values, threshold):
    # Contrast uses the smallest surplus over the size-specific floor.
    measured = [m['value'] - m['threshold'] + threshold for m in values.values() if m['value'] is not None]
    reason = next((m['reason'] for m in values.values() if 'reason' in m), None)
    result = minimum(min(measured, default=threshold), threshold, reason)
    if any(m['status'] == 'fail' for m in values.values()):
        result['status'] = 'fail'
    return dict(result, measurements=values)


def snapshot(key, spec):
    root = engine.ROOT
    files = engine.inputs()
    files[REJECTIONS] = reconcile.read(root, REJECTIONS)
    files[engine.LEDGER] = reconcile.read(root, engine.LEDGER)
    roles = engine.parse(files['palette.json'], 'palette.json')['roles']
    mains = engine.verify(root, spec, roles=roles, incomplete=key)
    families = {}
    for relative, main in mains.items():
        path = Path('icons') / relative
        name = ('app_' if path.parent.name == 'apps' else '') + path.stem
        families[name] = path
        files[str(path)] = main
        for size in ((16, 24) if key == name else (16,)):
            native = str(path.with_suffix(f'.{size}.svg'))
            files[native] = reconcile.read(root, native)
            if files[native] is None and name != key:
                raise ValueError(f'missing: {native}')
    if key is None:
        return files, families, roles
    return subject(key, files, families, roles)


def subject(key, files, families, roles):
    root = engine.ROOT
    draft = Path('icons/drafts') / (key + '.svg')
    for item in (draft, draft.with_suffix('.json')):
        files[str(item)] = reconcile.read(root, str(item))
    raw, metadata = files[str(draft)], files[str(draft.with_suffix('.json'))]
    if key not in families:
        if raw is None or metadata is None:
            raise ValueError(f'unknown icon or incomplete draft: {key}')
        entry = engine.mapping(engine.parse(metadata), ('category', 'definition'))
        pack_inputs.category(key, entry)
        families[key] = draft
    elif raw is not None or metadata is not None:
        raise ValueError(f'ambiguous draft: {key}')
    if len(families) < 2:
        raise ValueError('distance: no siblings to compare')
    return files, families, roles


def batch(spec, keys, validated=None, *, pictures=None):
    # Share only within this fixed input snapshot. Each report still names
    # exactly the inputs used by the single-icon command.
    common, families, roles = snapshot(None, spec)
    cache = {'validated': validated or {}, 'pictures': pictures}
    for key in keys:
        files = common.copy()
        if key in families:
            native = str(families[key].with_suffix('.24.svg'))
            files[native] = reconcile.read(engine.ROOT, native)
        inputs = subject(key, files, families.copy(), roles)
        yield key, compute(key, spec, *inputs, cache=cache)[1]


def measure(key, spec, files, families, roles, cache=None):
    path = families[key]
    folder = path.parent.name
    single = folder == 'drafts'
    variants = (path,) if single else (path, path.with_suffix('.16.svg'), path.with_suffix('.24.svg'))
    drawings = {p.name: files[str(p)] for p in variants}
    lookups = {theme: palette.theme_lookup(theme, roles) for theme in GROUNDS}
    errors = {'grid': [], 'palette': [], 'profile': [], 'native': []}
    unavailable = {}

    def record(problem):
        kind = problem.split(':')[0]
        if kind == 'render':
            raise ValueError(problem)
        point = ('grid' if kind in ('edge', 'space', 'grid') else 'palette' if kind == 'palette'
                 else 'native' if kind in ('cap', 'stroke', 'glyph', 'contrast', 'light-edge') else 'profile')
        if problem not in errors[point]:
            errors[point].append(problem)

    def native(root, size, rows, glyph):
        checked.add(size)
        return validate.native(root, size, rows, glyph)

    checked = set()
    if single:
        entry = engine.parse(files[str(path.with_suffix('.json'))])
        measurements = []
        problems = list(validate.draft(key, files[str(path)], entry['definition'], spec, lookups['light'],
                                       measurements=measurements))
        for finding in measurements:
            record(finding)
        if problems:
            raise ValueError('\n'.join(problems))
    elif cache is None or cache['validated'].get((folder, path.stem)) != drawings:
        for problem in validate.family(folder, path.stem, drawings, spec, lookups['light'], native_check=native):
            record(problem)
        if checked != {16, 24}:
            unavailable['native'] = 'native validation incomplete at ' + str(sorted({16, 24} - checked))

    if cache is None:
        cache = {}

    def pixels(source, size, theme):
        label = (source, size, theme)
        if label in cache:
            return cache[label]
        data = files[str(source)]
        resolved = palette.transform(data, lookups[theme], tokens=spec['tokens'], token_theme=theme,
                                     allow_literals=source.parent.name == 'apps')
        if (resolved, size) not in cache:
            pictures = cache.get('pictures')
            if pictures is not None and (resolved, size) in pictures:
                data = pictures[resolved, size].tobytes()
                stride = 4 * size
                cache[resolved, size] = [data[i:i+stride] for i in range(0, len(data), stride)]
            else:
                cache[resolved, size] = check_icons.render(resolved.decode(), size)
                if pictures is not None:
                    from PIL import Image
                    pictures[resolved, size] = Image.frombytes(
                        'RGBA', (size, size), b''.join(cache[resolved, size]))
        result = [validate.composite(row[i:i+4], GROUNDS[theme])
                  for row in cache[resolved, size] for i in range(0, size*4, 4)]
        if size == 16:
            cache[label] = result
        return result

    blocked = {}
    for source, data in drawings.items():
        problems = ([f'missing: {source}'] if data is None else
                    list(validate.drawing(path.parent / source, data, spec, lookups['light'])))
        if problems:
            blocked[source] = '\n'.join(problems)
            # Only paint errors permit the recursive geometry walk after profile rejection.
            parsed = safe = data is not None
            if safe:
                try:
                    text = data.decode()
                    svg_profile.validate_svg(text, spec, paints=lookups['light'])
                except svg_profile.ProfileErrors as error:
                    safe = error.paint_only
                except ValueError:
                    parsed = safe = False
            # ProfileErrors follow a successful parse. The iterative paint scan completed
            # even if geometry cannot run, including on trees beyond the nesting limit.
            if not parsed:
                unavailable['palette'] = blocked[source]
            if not safe:
                unavailable['grid'] = blocked[source]
                continue
            stem = Path(source).stem
            size = None if stem == path.stem else int(stem.split('.')[-1])
            geometry, _ = check_icons.check_drawing(
                text, source, stem.replace('.', '-'), size, [] if size else
                [stem + '-16', stem + '-24'], geometry_only=True)
            for finding in geometry:
                record(f'{finding} in {path.parent / source}')

    peers = {}
    for other, sibling in families.items():
        if other != key:
            peer = sibling.with_suffix('.16.svg')
            if peer not in cache:
                cache[peer] = list(validate.drawing(peer, files[str(peer)], spec, lookups['light']))
            problems = cache[peer]
            if problems:
                raise ValueError(f'distance: {other}: ' + '\n'.join(problems))
            peers[other] = peer
    contrasts, distances = {}, {}
    for theme, ground in GROUNDS.items():
        for size, native in VIEWS.items():
            source = path.with_suffix(f'.{native}.svg') if native and not single else path
            reason = blocked.get(source.name)
            count = None
            if not reason:
                image = pixels(source, size, theme)
                count = different(image, [(ground,)*3] * size**2)
            contrasts[f'{theme}/{size}'] = minimum(count, (size**2 + 9)//10, reason)
            if size == 16:
                for other, peer in peers.items():
                    pair = (theme, *sorted((source, peer)))
                    if not reason and pair not in cache:
                        cache[pair] = different(image, pixels(peer, 16, theme))
                    delta = None if reason else cache[pair]
                    distances[f'{theme}/{other}'] = minimum(delta, MIN_DISTANCE, reason)
    points = {name: {'value': len(items), 'threshold': 0, 'operator': '==', 'errors': items,
                         'status': 'fail' if items else 'pass'} for name, items in errors.items()}

    for name, reason in unavailable.items():
        if not errors[name]:
            points[name].update(status='not measured', value=None, reason=reason)
    points['contrast'] = summarize(contrasts, 0)
    points['distance'] = summarize(distances, MIN_DISTANCE)
    points.update({name: {'status': 'pending'} for name in JUDGED})
    return points


def ledger(raw):
    records = {} if raw is None else engine.parse(raw, REJECTIONS)
    for name, values in records.items():
        if (not render.NAME.fullmatch(name + '.svg') or '.' in name or not isinstance(values, list)
                or not values or not all(isinstance(v, str) and v.strip() and v.isprintable() for v in values)):
            raise ValueError(f'{name}: invalid rejection history')
    return records


def reasons(key, raw):
    return ledger(raw).get(key, [])


def reason_label(values, width):
    reason = values[-1]
    number = f'Rejected R{len(values)}'
    if len(reason) <= 50 and all(c.isalnum() or c in ' .,?!' for c in reason):
        label = f'{number} {reason.strip()}'
        if len(label) + width <= 120:
            return label
    link = f'{number} [reason](../icons/rejections.json)'
    if len(link) + width <= 120:
        return link
    return f'{number} [reason][rejections]'


def rejection_points(values):
    return {f'rejection_{n}': {'status': 'pending', 'reason': value}
            for n, value in enumerate(values, 1)}


def compute(key, spec, files, families, roles, *, cache=None):
    try:
        options = {} if cache is None else {'cache': cache}
        points = measure(key, spec, files, families, roles, **options)
    except subprocess.TimeoutExpired as error:
        raise ValueError(f'render: {error}') from error
    history = reasons(key, files[REJECTIONS])
    points.update(rejection_points(history))
    evidence = {p: render.digest(data) if data is not None else None for p, data in files.items()}
    report = engine.encode({'name': key, 'inputs': evidence, 'channel_delta': validate.MIN_DELTA,
                                'grounds': GROUNDS, 'points': points, 'rejections': history})
    return points, report


def run(key):
    if not render.NAME.fullmatch(key + '.svg') or '.' in key:
        raise ValueError(f'invalid icon name: {key}')
    root = engine.ROOT
    target = f'build/icons/{key}.score.json'
    with render.render_lock():
        render.checked(root / 'build/contract.lock')
        with contract.pinned(root) as (spec, _pin):
            previous = reconcile.read(root, target)
            files, families, roles = snapshot(key, spec)
            points, report = compute(key, spec, files, families, roles)
            if snapshot(key, spec)[0] != files:
                raise ValueError('score inputs changed, retry')
            engine.publish(target, previous, report)
    failures = [name for name, point in points.items() if point['status'] in ('fail', 'not measured')]
    if failures:
        raise ValueError(f'{target}: ' + ', '.join(failures))
    print(f'{target}: mechanical checks passed, visual judgement pending')
