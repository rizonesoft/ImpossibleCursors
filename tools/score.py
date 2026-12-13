"""Measure current icon sources at actual sizes, keeping visual judgement separate."""
from pathlib import Path
import subprocess

import check_icons
import contract
import icon_engine as engine
import palette
import reconcile
import render
import svg_profile
import validate

GROUNDS = {'light': 243, 'dark': 32}
VIEWS = {16: 16, 20: 24, 24: 24, 32: None, 48: None}
JUDGED = ('optical_size', 'light', 'stroke', 'corners', 'legibility', 'recognition', 'cohesion')
MIN_DISTANCE = 5


def different(first, second):
    return sum(max(abs(a-b) for a, b in zip(p, q)) >= validate.MIN_DELTA
               for p, q in zip(first, second, strict=True))


def minimum(value, threshold, reason=None):
    if reason:
        return dict(status='not measured', value=None, threshold=threshold, operator='>=', reason=reason)
    return dict(status='pass' if value >= threshold else 'fail', value=value, threshold=threshold, operator='>=')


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
    files[engine.LEDGER] = reconcile.read(root, engine.LEDGER)
    roles = engine.parse(files['palette.json'], 'palette.json')['roles']
    mains = engine.verify(root, spec, roles=roles)
    families = {}
    for relative, main in mains.items():
        path = Path('icons') / relative
        name = ('app_' if path.parent.name == 'apps' else '') + path.stem
        families[name] = path
        files[str(path)] = main
        for size in ((16, 24) if key == name else (16,)):
            native = str(path.with_suffix(f'.{size}.svg'))
            files[native] = reconcile.read(root, native)
            if files[native] is None:
                raise ValueError(f'missing: {native}')
    if key not in families:
        raise ValueError(f'unknown icon: {key}')
    if len(families) < 2:
        raise ValueError('distance: no siblings to compare')
    return files, families, roles


def measure(key, spec, files, families, roles):
    path = families[key]
    folder = path.parent.name
    drawings = {p.name: files[str(p)] for p in (path, path.with_suffix('.16.svg'), path.with_suffix('.24.svg'))}
    lookups = {theme: palette.theme_lookup(theme, roles) for theme in GROUNDS}
    errors = dict(grid=[], palette=[], profile=[], native=[])
    for problem in validate.family(folder, path.stem, drawings, spec, lookups['light']):
        kind = problem.split(':')[0]
        if kind == 'render':
            raise ValueError(problem)
        point = ('grid' if kind in ('edge', 'space', 'grid') else 'palette' if kind == 'palette'
                 else 'profile' if kind in ('profile', 'id', 'empty') else 'native')
        errors[point].append(problem)
    cache = {}

    def pixels(source, size, theme):
        data = files[str(source)]
        resolved = palette.transform(data, lookups[theme], tokens=spec['tokens'], token_theme=theme,
                                     allow_literals=source.parent.name == 'apps')
        if (resolved, size) not in cache:
            cache[resolved, size] = check_icons.render(resolved.decode(), size)
        return [validate.composite(row[i:i+4], GROUNDS[theme])
                for row in cache[resolved, size] for i in range(0, size*4, 4)]

    blocked = {}
    for source, data in drawings.items():
        problems = list(validate.drawing(path.parent / source, data, spec, lookups['light']))
        if problems:
            blocked[source] = '\n'.join(problems)
            # A bad paint blocks rasterization but need not hide a snapped-edge error.
            try:
                text = data.decode()
                svg_profile.check_prolog(text)
            except ValueError:
                continue
            stem = Path(source).stem
            size = None if stem == path.stem else int(stem.split('.')[-1])
            geometry, _ = check_icons.check_drawing(
                text, source, stem.replace('.', '-'), size, [] if size else
                [stem + '-16', stem + '-24'], geometry_only=True)
            errors['grid'].extend(item for item in geometry if item.startswith(('edge:', 'grid:', 'space:')))
    contrasts, distances = {}, {}
    for theme, ground in GROUNDS.items():
        for size, native in VIEWS.items():
            source = path.with_suffix(f'.{native}.svg') if native else path
            reason = blocked.get(source.name)
            count = None
            if not reason:
                image = pixels(source, size, theme)
                count = different(image, [(ground,)*3] * size**2)
            contrasts[f'{theme}/{size}'] = minimum(count, (size**2 + 9)//10, reason)
            if size == 16:
                for other, sibling in families.items():
                    if other == key:
                        continue
                    peer = sibling.with_suffix('.16.svg')
                    problems = list(validate.drawing(peer, files[str(peer)], spec, lookups[theme]))
                    if problems:
                        raise ValueError(f'distance: {other}: ' + '\n'.join(problems))
                    delta = None if reason else different(image, pixels(peer, 16, theme))
                    distances[f'{theme}/{other}'] = minimum(delta, MIN_DISTANCE, reason)
    points = {name: dict(value=len(items), threshold=0, operator='==', errors=items,
                         status='fail' if items else 'pass') for name, items in errors.items()}

    points['contrast'] = summarize(contrasts, 0)
    points['distance'] = summarize(distances, MIN_DISTANCE)
    points.update({name: dict(status='pending') for name in JUDGED})
    return points


def run(key):
    if not render.NAME.fullmatch(key + '.svg') or '.' in key:
        raise ValueError(f'invalid icon name: {key}')
    root = engine.ROOT
    target = f'build/icons/{key}.score.json'
    with render.render_lock():
        render.checked(root / 'build/contract.lock')
        with contract.pinned(root) as (spec, pin):
            previous = reconcile.read(root, target)
            files, families, roles = snapshot(key, spec)
            try:
                points = measure(key, spec, files, families, roles)
            except subprocess.TimeoutExpired as error:
                raise ValueError(f'render: {error}') from error
            evidence = {p: render.digest(data) if data is not None else None for p, data in files.items()}
            report = engine.encode(dict(name=key, inputs=evidence, channel_delta=validate.MIN_DELTA,
                                        grounds=GROUNDS, points=points))
            if snapshot(key, spec)[0] != files:
                raise ValueError('score inputs changed, retry')
            engine.publish(target, previous, report)
    failures = [name for name, point in points.items() if point['status'] in ('fail', 'not measured')]
    if failures:
        raise ValueError(f'{target}: ' + ', '.join(failures))
    print(f'{target}: mechanical checks passed, visual judgement pending')
