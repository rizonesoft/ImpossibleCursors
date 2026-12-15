"""Application catalogue, shared drawing checks and native family entry points."""
import json
import sys
from pathlib import Path

import check_icons
import pack_inputs
import promote
import pytest
import validate
from gitfixtures import REPO, run_tree
from test_validate import CHECK, LOOKUP, SPEC, command, run, svg
from test_validate import repo as fixture_repo

repo = fixture_repo
HEADER = '| Program | Repository | Name | File | The icon shows |'
OBJECT = '<circle cx="24" cy="24" r="18" fill="#1450C8"/>'
PLATE = '<rect x="4" y="4" width="40" height="40" rx="9" fill="#1450C8"/>'
BLEED = '<path fill="#1450C8" d="M0 0H48V48H0Z"/>'


def test_catalogue():
    guide = (REPO / 'docs/icons.md').read_text().splitlines(keepends=True)
    start = guide.index(HEADER + '\n') + 2
    registry = json.loads((REPO / 'consumers.json').read_bytes())['consumers']
    expected = {row['name'] for row in registry if row['kind'] == 'program'}
    assert [row['remote'].lower() for row in registry if row['kind'] == 'os'] == ['rizonesoft/impossible-os']
    expected.add('OS')
    files = set()
    found = []
    status = json.loads((REPO / 'icons/status.json').read_bytes())
    preceding = None
    for number, line in enumerate(guide[start:], start):
        if not line.startswith('|'):
            break
        assert len(line.rstrip()) <= 120
        label, program, name, path, metaphor = [v.strip().strip('`') for v in line.split('|')[1:-1]]
        if label == '+':
            assert program == preceding
            continue
        preceding = name
        assert label and metaphor and program in expected
        found.append(program)
        if program == 'Heliograph':
            assert (name, path) == ('heliograph', 'brand/icon/icon.svg')
            assert 'app_heliograph' not in status
            continue
        stem = 'fonts' if program == 'OS' else program.lower()
        assert name == 'app_' + stem
        assert path == f'icons/apps/{stem}.svg'
        assert status[name]['category'] == 'app'
        assert promote.catalogue_position(guide, name, Path(path)) == number + 1
        for suffix in ('.svg', '.16.svg', '.24.svg'):
            drawing = str(Path(path).with_suffix(suffix))
            assert (REPO / drawing).is_file()
            files.add(drawing)
    assert len(found) == len(expected) == 41 and set(found) == expected
    approved = json.loads((REPO / 'design/apps.json').read_bytes())
    assert sorted(files) == sorted(approved['files']) and len(files) == 120


def test_wrong_category():
    with pytest.raises(ValueError, match='category must be app'):
        pack_inputs.category('app_browser', {'category': 'system'})


def artist(root, error=None):
    code, out, err = run_tree([sys.executable, 'tools/check_icons.py'], cwd=root, timeout=30)
    assert code == int(error is not None), (out, err)
    if error:
        assert error in out + err
    return out + err


def example(root):
    record = {'category': 'app', 'requested_by': [], 'status': 'hand-authored'}
    (root / 'icons/status.json').write_text(json.dumps({'app_demo': record}))
    for suffix in ('', '.16', '.24'):
        (root / f'icons/apps/demo{suffix}.svg').write_bytes(svg(OBJECT))


@pytest.mark.parametrize('suffix', ['', '.16', '.24'])
@pytest.mark.parametrize('body,rule', [
    (BLEED, 'app tile'), (PLATE, 'app tile'), ('<text x="9" y="24">A</text>' + OBJECT, 'app text')])
def test_artist_and_engine_refuse(repo, suffix, body, rule):
    example(repo)
    filename = f'demo{suffix}.svg'
    (repo / 'icons/apps' / filename).write_bytes(svg(body))
    assert filename in artist(repo, rule)
    assert filename in run(repo, 'app_demo', error=rule)
    assert filename in command(repo, CHECK, error=rule)


def test_inset_backing(repo):
    example(repo)
    artist(repo)
    run(repo, 'app_demo')
    drawing = svg(PLATE + '<path d="M15 24h18M24 15v18" stroke="#FFFFFF" stroke-width="3"/>')
    assert not check_icons.check_drawing(drawing.decode(), 'demo.svg', 'demo', None, [])[0]
    (repo / 'icons/apps/demo.svg').write_bytes(drawing)
    assert 'demo.svg' in artist(repo, 'app tile')
    assert 'demo.svg' in run(repo, 'app_demo', error='app tile')


def test_system_floor():
    from parts import Part, compose
    part = Part('tile')
    record = {'status': 'draft', 'parts': [{'name': 'tile'}]}
    raw = compose('sample', part).encode()
    assert not list(validate.draft('sample', raw, record, SPEC, LOOKUP))
    raw = compose('app_demo', part).encode()
    assert not list(validate.draft('app_demo', raw, record, SPEC, LOOKUP))
    errors = list(validate.family('apps', 'demo', {'demo.svg': raw}, SPEC, LOOKUP))
    assert any('app tile' in error and 'demo.svg' in error for error in errors)


@pytest.mark.parametrize('program', ['iconeditor', 'minesweeper', 'sudoku', 'stickynotes', 'perihelion', 'ssh', 'fonts', 'charactermap', 'calendar', 'nibble', 'imprint'])
def test_approved_subjects(program):
    files = {file.name: file.read_bytes() for file in (REPO / 'icons/apps').glob(program + '.*svg')}
    assert not list(validate.family('apps', program, files, SPEC, LOOKUP))


def test_promotion_uses_app_key_and_file():
    lines = ['## App icons', HEADER, '| --- | --- | --- | --- | --- |',
             '| Demo | Demo | app_demo | icons/apps/demo.svg | A clear object |']
    path = Path('icons/apps/demo.svg')
    assert promote.catalogue_position(lines, 'app_demo', path) == 4
    for column in (2, 3, 4):
        fields = lines[-1].split('|')
        fields[column] = ' Other '
        with pytest.raises(ValueError, match='inconsistent app catalogue'):
            promote.catalogue_position(lines[:-1] + ['|'.join(fields)], 'app_demo', path)


def test_os_fonts_catalogue():
    lines = ['## App icons', HEADER, '| --- | --- | --- | --- | --- |',
             '| Fonts | OS | app_fonts | icons/apps/fonts.svg | A specimen |']
    path = Path('icons/apps/fonts.svg')
    assert promote.catalogue_position(lines, 'app_fonts', path) == 4
    for field in ('OS', 'app_fonts', 'icons/apps/fonts.svg'):
        with pytest.raises(ValueError, match='inconsistent app catalogue'):
            promote.catalogue_position(lines[:-1] + [lines[-1].replace(field, 'Other')], 'app_fonts', path)


def test_historical_catalogue():
    lines = ['## App icons', '| Program | Repository | The icon shows |', '| --- | --- | --- |',
             '| Demo | Demo | A clear object |']
    path = Path('icons/apps/demo.svg')
    assert promote.catalogue_position(lines, 'app_demo', path) == 4
    with pytest.raises(ValueError):
        promote.catalogue_position(lines + [HEADER], 'app_demo', path)
    with pytest.raises(ValueError):
        promote.catalogue_position(lines, 'app_other', path)


@pytest.mark.parametrize('body', [
    '<rect x="6" y="6" width="36" height="36" rx="6" fill="#1450C8"/>',
    '<path d="M6 6H42V42H6Z" fill="#1450C8"/>',
    '<rect x="12" y="12" width="24" height="24" rx="3" fill="#1450C8"/>',
])
def test_smaller_backings(body):
    assert_plate_refused(body)


def assert_plate_refused(body):
    data = svg(body + '<circle cx="24" cy="24" r="6" fill="#FFFFFF"/>')
    files = {f'demo{suffix}.svg': data for suffix in ('', '.16', '.24')}
    artist_errors = check_icons.check_family('demo', lambda key: files[key].decode(), app=True)
    engine_errors = list(validate.family('apps', 'demo', files, SPEC, LOOKUP))
    for errors in (artist_errors, engine_errors):
        for filename in files:
            assert any('app tile' in error and filename in error for error in errors)


def test_square_behind_horizontal_mark():
    body = '<path d="M6 6H42V42H6Z" fill="#1B74E2"/><path d="M12 18H36V24H12Z" fill="#FFFFFF"/>'
    errors = check_icons.check_family('demo', lambda _: svg(body).decode(), app=True)
    assert len(errors) == 3 and all('app tile' in issue for issue in errors)


@pytest.mark.parametrize('radius', [0, 3, 6, 9, 12, 15, 17.9])
@pytest.mark.parametrize('kind', ['rect', 'path'])
def test_plate_radius(radius, kind):
    if radius and kind == 'path':
        a, b = 6 + radius, 42 - radius
        arc = f'A{radius} {radius} 0 0 1'
        plate = (f'<path d="M{a} 6H{b}{arc} 42 {a}V{b}{arc} {b} 42H{a}{arc} 6 {b}V{a}{arc} {a} 6Z" '
                 'fill="#1450C8"/>')
    else:
        plate = f'<rect x="6" y="6" width="36" height="36" rx="{radius}" fill="#1450C8"/>'
    assert_plate_refused(plate)


@pytest.mark.parametrize('group', [True, False])
@pytest.mark.parametrize('clip', [
    '<circle cx="24" cy="24" r="18"/>',
    '<rect x="6" y="6" width="36" height="36" rx="15"/>',
])
def test_visible_clip(group, clip):
    attr = 'clip-path="url(#demo-mask)"'
    body = '<rect x="6" y="6" width="36" height="36" fill="#1450C8"/>'
    body = f'<g {attr}>{body}</g>' if group else body.replace('<rect', f'<rect {attr}')
    data = svg(f'<defs><clipPath id="demo-mask">{clip}</clipPath></defs>' + body +
               '<circle cx="24" cy="24" r="6" fill="#FFFFFF"/>')
    files = {'demo.svg': data, 'demo.16.svg': svg(OBJECT), 'demo.24.svg': svg(OBJECT)}
    artist_errors = check_icons.check_family('demo', lambda key: files[key].decode(), app=True)
    engine_errors = list(validate.family('apps', 'demo', files, SPEC, LOOKUP))
    for errors in (artist_errors, engine_errors):
        if clip.startswith('<circle'):
            assert not errors
        else:
            assert len(errors) == 1 and 'app tile' in errors[0] and 'demo.svg' in errors[0]


@pytest.mark.parametrize('body,expected', [
    (OBJECT, False),
    ('<rect x="6" y="6" width="36" height="36" rx="15" fill="#1450C8"/>', True),
])
@pytest.mark.parametrize('inset', [0, 6])
def test_nonlimiting_clip(body, expected, inset):
    extent = 48 - 2 * inset
    clip = f'<rect x="{inset}" y="{inset}" width="{extent}" height="{extent}"/>'
    data = svg(f'<defs><clipPath id="demo-mask">{clip}</clipPath></defs>'
               f'<g clip-path="url(#demo-mask)">{body}</g><circle cx="24" cy="24" r="6" fill="#FFFFFF"/>')
    errors = check_icons.check_drawing(data.decode(), 'demo.svg', 'demo', None, [], app=True)[0]
    assert bool(errors) == expected
    assert not errors or 'app tile' in errors[0]


@pytest.mark.parametrize('clip', [
    '<rect x="0" y="6" width="48" height="36"/>',
    '<rect x="6" y="0" width="36" height="48"/>',
    '<path d="M0 6H48V42H0Z"/>',
    '<rect x="0" y="0" width="48" height="48" rx="10"/>',
])
def test_equivalent_render(clip):
    body = ('<rect x="6" y="6" width="36" height="36" rx="15" fill="#1450C8"/>'
            '<circle cx="24" cy="24" r="6" fill="#FFFFFF"/>')
    data = svg(f'<defs><clipPath id="demo-mask">{clip}</clipPath></defs>'
               f'<g clip-path="url(#demo-mask)">{body}</g>')
    assert check_icons.render(data.decode(), 256) == check_icons.render(svg(body).decode(), 256)
    files = {'demo.svg': data, 'demo.16.svg': svg(OBJECT), 'demo.24.svg': svg(OBJECT)}
    artist_errors = check_icons.check_family('demo', lambda key: files[key].decode(), app=True)
    engine_errors = list(validate.family('apps', 'demo', files, SPEC, LOOKUP))
    for errors in (artist_errors, engine_errors):
        assert len(errors) == 1 and 'app tile' in errors[0] and 'demo.svg' in errors[0]


@pytest.mark.parametrize('x', [4, 5.5, 6.1, 7])
def test_subpixel_main_plate(x):
    for radius, expected in ((17.5, False), (17.4, True)):
        data = svg(f'<rect x="{x}" y="{x}" width="35" height="35" rx="{radius}" fill="#1450C8"/>'
                   '<circle cx="24" cy="24" r="5" fill="#FFFFFF"/>')
        errors = check_icons.check_drawing(data.decode(), 'demo.svg', 'demo', None, [], app=True)[0]
        assert bool(errors) == expected
        assert not errors or 'app tile' in errors[0]


@pytest.mark.parametrize('opacity', ['.01', '.05', '.1', '.25', '.3', '.35', '.5', '.75', '.9', '1'])
@pytest.mark.parametrize('kind', ['fill', 'group', 'clipped', 'path'])
def test_translucent_plate(opacity, kind):
    plate = '<rect x="6" y="6" width="36" height="36" rx="15" fill="#1450C8"/>'
    if kind == 'group':
        plate = f'<g opacity="{opacity}">{plate}</g>'
    elif kind == 'clipped':
        clip = '<defs><clipPath id="demo-frame"><rect y="6" width="48" height="36"/></clipPath></defs>'
        data = svg(clip + f'<g opacity="{opacity}" clip-path="url(#demo-frame)">{plate}</g>'
                   '<circle cx="24" cy="24" r="6" fill="#FFFFFF"/>')
        errors = check_icons.check_drawing(data.decode(), 'demo.svg', 'demo', None, [], app=True)[0]
        assert any('app tile' in error for error in errors)
        return
    elif kind == 'path':
        plate = (f'<path fill-opacity="{opacity}" fill="#1450C8" d="M21 6H27A15 15 0 0 1 42 21V27'
                 'A15 15 0 0 1 27 42H21A15 15 0 0 1 6 27V21A15 15 0 0 1 21 6Z"/>')
    else:
        plate = plate.replace('<rect ', f'<rect fill-opacity="{opacity}" ')
    assert_plate_refused(plate)


@pytest.mark.parametrize('shape', [
    'M6 6H30L42 18V42H6Z', 'M18 6H42V42H6V18Z',
    'M6 6H42V30L30 42H6Z', 'M6 6H42V42H18L6 30Z',
])
def test_folded_page(shape):
    data = svg(f'<path d="{shape}" fill="#1450C8"/><circle cx="24" cy="24" r="6" fill="#FFFFFF"/>')
    files = {f'demo{suffix}.svg': data for suffix in ('', '.16', '.24')}
    assert not check_icons.check_family('demo', lambda key: files[key].decode(), app=True)
    assert not list(validate.family('apps', 'demo', files, SPEC, LOOKUP))


def test_nine_unit_fold():
    body = '<path d="M6 6H33L42 15V42H6Z" fill="#1450C8"/><circle cx="24" cy="24" r="6" fill="#FFFFFF"/>'
    files = {'demo.svg': svg(body), 'demo.16.svg': svg(OBJECT), 'demo.24.svg': svg(OBJECT)}
    assert not check_icons.check_family('demo', lambda key: files[key].decode(), app=True)
    assert not list(validate.family('apps', 'demo', files, SPEC, LOOKUP))


@pytest.mark.parametrize('width', [35, 38])
def test_boundary_antialiasing(width):
    x = (48 - width) / 2
    data = svg(f'<rect x="{x}" y="{x}" width="{width}" height="{width}" rx="{width / 2 - .1}" '
               'fill-opacity=".9" fill="#1450C8"/><circle cx="24" cy="24" r="5" fill="#FFFFFF"/>')
    errors = check_icons.check_drawing(data.decode(), 'demo.svg', 'demo', None, [], app=True)[0]
    assert any('app tile' in error for error in errors)


@pytest.mark.parametrize('rx,ry', [(15, 12), (12, 15), (15, 15), (3, 9), (17, 16)])
@pytest.mark.parametrize('dx,dy', [(0, 0), (0, 2), (-2, 0), (1, 2)])
@pytest.mark.parametrize('clipped', [True, False])
def test_plate_layers(rx, ry, dx, dy, clipped):
    box = f'<rect x="6" y="6" width="36" height="36" rx="{rx}" ry="{ry}"'
    shadow = f'{box} fill="#000000" fill-opacity=".15" transform="translate({dx} {dy})"/>' if dx or dy else ''
    body = f'{shadow}{box} fill="#1450C8"/><circle cx="24" cy="24" r="6" fill="#FFFFFF"/>'
    if clipped:
        body = ('<defs><clipPath id="demo-frame"><rect width="48" height="48"/></clipPath></defs>'
                f'<g clip-path="url(#demo-frame)">{body}</g>')
    files = {'demo.svg': svg(body), 'demo.16.svg': svg(OBJECT), 'demo.24.svg': svg(OBJECT)}
    artist_errors = check_icons.check_family('demo', lambda key: files[key].decode(), app=True)
    engine_errors = list(validate.family('apps', 'demo', files, SPEC, LOOKUP))
    for errors in (artist_errors, engine_errors):
        assert any('demo.svg' in error and 'app tile' in error for error in errors)


@pytest.mark.parametrize('paint,shade', [('.25', '.15'), ('1', '.35'), ('.15', '.5'), ('.9', '.9'), ('1', '1')])
@pytest.mark.parametrize('clipped', [True, False])
@pytest.mark.parametrize('dx,dy', [(0, 2), (1, -2), (-2, 0)])
def test_independent_layers(paint, shade, clipped, dx, dy):
    shape = '<rect x="6" y="6" width="36" height="36" rx="15" ry="12"'
    body = (f'<g opacity="{shade}" transform="translate({dx} {dy})">{shape} fill="#000000"/></g>'
            f'<g opacity="{paint}">{shape} fill="#1450C8"/></g><circle cx="24" cy="24" r="6" fill="#FFFFFF"/>')
    if clipped:
        body = ('<defs><clipPath id="demo-mask"><rect width="48" height="48"/></clipPath></defs>'
                f'<g clip-path="url(#demo-mask)">{body}</g>')
    files = {'demo.svg': svg(body), 'demo.16.svg': svg(OBJECT), 'demo.24.svg': svg(OBJECT)}
    artist_errors = check_icons.check_family('demo', lambda key: files[key].decode(), app=True)
    engine_errors = list(validate.family('apps', 'demo', files, SPEC, LOOKUP))
    for errors in (artist_errors, engine_errors):
        assert any('demo.svg' in error and 'app tile' in error for error in errors)


def test_spread_shadow():
    data = svg('<rect x="4" y="8" width="40" height="40" rx="16" fill="#000000" opacity=".2"/>'
               '<rect x="6" y="6" width="36" height="36" rx="15" fill="#1450C8" opacity=".25"/>'
               '<circle cx="24" cy="24" r="6" fill="#FFFFFF"/>')
    errors = check_icons.check_drawing(data.decode(), 'demo.svg', 'demo', None, [], app=True)[0]
    assert any('app tile' in error for error in errors)


@pytest.mark.parametrize('paint,shade', [('.25', '.15'), ('1', '.35')])
@pytest.mark.parametrize('kind', ['g', 'symbol', 'nested', 'shared'])
def test_referenced_layers(paint, shade, kind):
    box = '<rect x="6" y="6" width="36" height="36" rx="15" ry="12"'
    subject = '<circle cx="24" cy="24" r="6" fill="#FFFFFF"/>'
    shadow = f'{box} fill="#000000" transform="translate(0 2)" opacity="{shade}"/>'
    face = f'{box} fill="#1450C8" opacity="{paint}"/>'
    direct = svg(shadow + face + subject)
    definition = ''
    if kind == 'shared':
        definition = f'{box} id="demo-box"/>'
        shadow = shadow.replace(box, '<use href="#demo-box"')
        face = face.replace(box, '<use href="#demo-box"')
    tag = 'symbol' if kind == 'symbol' else 'g'
    art = f'<{tag} id="demo-art">{shadow}{face}{subject}</{tag}>'
    use = '<use href="#demo-art"/>'
    if kind == 'nested':
        definition += f'<g id="demo-outer">{use}</g>'
        use = '<use href="#demo-outer"/>'
    data = svg(f'<defs>{definition}{art}</defs>{use}')
    assert check_icons.render(data.decode(), 256) == check_icons.render(direct.decode(), 256)
    files = {'demo.svg': data, 'demo.16.svg': svg(OBJECT), 'demo.24.svg': svg(OBJECT)}
    artist_errors = check_icons.check_family('demo', lambda key: files[key].decode(), app=True)
    engine_errors = list(validate.family('apps', 'demo', files, SPEC, LOOKUP))
    for errors in (artist_errors, engine_errors):
        assert any('demo.svg' in error and 'app tile' in error for error in errors)


@pytest.mark.parametrize('paint,shade', [('.25', '.15'), ('1', '.35')])
@pytest.mark.parametrize('body', [
    '<rect x="4" y="6" width="40" height="36"/>',
    '<path d="M4 6H44V42H4Z"/>',
    '<ellipse cx="24" cy="24" rx="24" ry="22"/>',
    '<use href="#demo-wide"/>',
])
def test_clip_defines_plate(body, paint, shade):
    box = '<rect x="6" y="6" width="36" height="36" rx="15" ry="12"'
    shadow = f'{box} fill="#000000" transform="translate(0 2)" opacity="{shade}"/>'
    direct = f'{box} fill="#1450C8" opacity="{paint}"/>'
    subject = '<circle cx="24" cy="24" r="6" fill="#FFFFFF"/>'
    data = svg(f'<defs><clipPath id="demo-frame">{box}/></clipPath>'
               '<rect id="demo-wide" x="4" y="6" width="40" height="36"/></defs>'
               f'{shadow}<g clip-path="url(#demo-frame)" fill="#1450C8" opacity="{paint}">{body}</g>{subject}')
    if paint == '1':
        assert check_icons.render(data.decode(), 256) == check_icons.render(svg(shadow + direct + subject).decode(), 256)
    files = {'demo.svg': data, 'demo.16.svg': svg(OBJECT), 'demo.24.svg': svg(OBJECT)}
    artist_errors = check_icons.check_family('demo', lambda key: files[key].decode(), app=True)
    engine_errors = list(validate.family('apps', 'demo', files, SPEC, LOOKUP))
    for errors in (artist_errors, engine_errors):
        assert any('demo.svg' in error and 'app tile' in error for error in errors)


@pytest.mark.parametrize('paint,shade', [('.25', '.15'), ('1', '.35')])
@pytest.mark.parametrize('clip_face', [False, True])
@pytest.mark.parametrize('prefix', ['', '<circle cx="24" cy="24" r="2" opacity=".1"/>'])
def test_clip_defines_shadow(paint, shade, clip_face, prefix):
    box = '<rect x="6" y="6" width="36" height="36" rx="15" ry="12"'
    defs = f'<defs><clipPath id="demo-plate">{box}/></clipPath></defs>'
    shade_body = (f'<g transform="translate(0 2)" opacity="{shade}" clip-path="url(#demo-plate)">'
                  '<rect x="5" y="3" width="38" height="39" fill="#000000"/></g>')
    body = f'{box} fill="#1450C8" opacity="{paint}"/>'
    if clip_face:
        body = (f'<g clip-path="url(#demo-plate)" opacity="{paint}">'
                '<rect x="4" y="6" width="40" height="36" fill="#1450C8"/></g>')
    data = svg(defs + prefix + shade_body + body + '<circle cx="24" cy="24" r="6" fill="#FFFFFF"/>')
    files = {'demo.svg': data, 'demo.16.svg': svg(OBJECT), 'demo.24.svg': svg(OBJECT)}
    artist_errors = check_icons.check_family('demo', lambda key: files[key].decode(), app=True)
    engine_errors = list(validate.family('apps', 'demo', files, SPEC, LOOKUP))
    for errors in (artist_errors, engine_errors):
        assert any('demo.svg' in error and 'app tile' in error for error in errors)


@pytest.mark.parametrize('paint,shade', [('.25', '.15'), ('1', '.35'), ('.7', '.8'), ('1', '1')])
@pytest.mark.parametrize('shadow', [
    '<rect x="4" y="5" width="40" height="39" rx="17" ry="14"/>',
    '<rect x="4" y="4" width="40" height="40" rx="17" ry="14"/>',
    '<ellipse cx="24" cy="24" rx="20" ry="19"/>',
])
def test_surrounding_shadow(paint, shade, shadow):
    data = svg(f'<g opacity="{shade}" fill="#000000">{shadow}</g>'
               f'<rect x="6" y="6" width="36" height="36" rx="15" ry="12" fill="#1450C8" opacity="{paint}"/>'
               '<circle cx="24" cy="24" r="6" fill="#FFFFFF"/>')
    files = {'demo.svg': data, 'demo.16.svg': svg(OBJECT), 'demo.24.svg': svg(OBJECT)}
    artist_errors = check_icons.check_family('demo', lambda key: files[key].decode(), app=True)
    engine_errors = list(validate.family('apps', 'demo', files, SPEC, LOOKUP))
    for errors in (artist_errors, engine_errors):
        assert any('demo.svg' in error and 'app tile' in error for error in errors)


@pytest.mark.parametrize('size', [16, 24, 256])
@pytest.mark.parametrize('paint,shade', [('.25', '.15'), ('1', '.35'), ('1', '.9'), ('1', '1')])
@pytest.mark.parametrize('stroke', [True, False])
def test_shadow_is_not_a_frame(size, paint, shade, stroke):
    pixel = 48 / size if size != 256 else 2
    x, w = 6 - pixel, 36 + 2 * pixel
    back = f'<rect x="{x:g}" y="{x:g}" width="{w:g}" height="{w:g}" rx="17" ry="14" fill="#000" opacity="{shade}"/>'
    if size == 256:
        back = f'<rect x="4" y="5" width="40" height="39" rx="17" ry="14" fill="#000" opacity="{shade}"/>'
    if stroke:
        offset = 6 - pixel / 2
        y = 5.5 if size == 256 else offset
        back += (f'<rect x="{offset:g}" y="{y:g}" width="{36 + pixel:g}" height="{36 + pixel:g}" '
                 f'rx="16" ry="13" fill="none" stroke="#000" stroke-width="{1 if size == 256 else pixel}" opacity="{shade}"/>')
    data = svg(back + f'<rect x="6" y="6" width="36" height="36" rx="15" ry="12" fill="#1450C8" opacity="{paint}"/>'
               '<circle cx="24" cy="24" r="6" fill="#FFFFFF"/>')
    filename = 'demo.svg' if size == 256 else f'demo.{size}.svg'
    files = {f'demo{suffix}.svg': svg(OBJECT) for suffix in ('', '.16', '.24')}
    files[filename] = data
    artist_errors = check_icons.check_family('demo', lambda key: files[key].decode(), app=True)
    engine_errors = list(validate.family('apps', 'demo', files, SPEC, LOOKUP))
    for errors in (artist_errors, engine_errors):
        assert any(filename in error and 'app tile' in error for error in errors)


@pytest.mark.parametrize('paint', ['.25', '1'])
@pytest.mark.parametrize('depth', [1, 2, 4])
@pytest.mark.parametrize('span', [24, 36, 48])
def test_layer_stack(paint, depth, span):
    origin = 24 - span // 2
    nodes = []
    for i in range(depth):
        nodes.append(f'<clipPath id="demo-disc{i}"><circle cx="24" cy="24" r="{11 - i}"/></clipPath>')
    fills = ''.join(f'<rect x="{origin}" y="{origin}" width="{span}" height="{span}" '
                    f'clip-path="url(#demo-disc{i})" fill="#FFFFFF"/>' for i in range(depth))
    data = svg('<defs>' + ''.join(nodes) + '</defs>'
               '<rect x="8" y="9" width="36" height="35" rx="15" fill="#000" opacity=".15"/>'
               f'<rect x="6" y="6" width="36" height="36" rx="15" ry="12" fill="#1450C8" opacity="{paint}"/>'
               + fills + '<circle cx="24" cy="24" r="4" fill="#212121"/>')
    files = {'demo.svg': data, 'demo.16.svg': svg(OBJECT), 'demo.24.svg': svg(OBJECT)}
    artist_errors = check_icons.check_family('demo', lambda key: files[key].decode(), app=True)
    engine_errors = list(validate.family('apps', 'demo', files, SPEC, LOOKUP))
    for errors in (artist_errors, engine_errors):
        assert any('demo.svg' in error and 'app tile' in error for error in errors)


@pytest.mark.parametrize('angle', [-450, -270, -180, -90, 90, 180, 270, 360, 450])
@pytest.mark.parametrize('paint', ['.25', '1'])
def test_quarter_turns(angle, paint):
    transform = f'rotate({angle} 24 24)'
    matrix = check_icons.parse_transform(transform, small=False)
    shape = '<rect x="6" y="6" width="36" height="36" rx="12" ry="15"'
    body = ('<rect x="8" y="9" width="36" height="35" rx="15" opacity=".15"/>'
            f'<g transform="{transform}">{shape} fill="#1450C8" opacity="{paint}"/></g>'
            '<circle cx="24" cy="24" r="6" fill="#FFFFFF"/>')
    files = {'demo.svg': svg(body), 'demo.16.svg': svg(OBJECT), 'demo.24.svg': svg(OBJECT)}
    artist_errors = check_icons.check_family('demo', lambda key: files[key].decode(), app=True)
    engine_errors = list(validate.family('apps', 'demo', files, SPEC, LOOKUP))
    for errors in (artist_errors, engine_errors):
        assert any('demo.svg' in error and 'app tile' in error for error in errors)
    parts = check_icons.outline(check_icons.ElementTree.fromstring(shape + '/>'))[0]['parts']
    assert check_icons.square_plate(parts, matrix) == pytest.approx((6, 6, 42, 42))


@pytest.mark.parametrize('angle', [-40, -10, 2, 10, 27, 45, 78, 132, 221, 350])
@pytest.mark.parametrize('paint', ['.25', '1'])
def test_oblique_plate(angle, paint):
    body = ('<rect x="8" y="9" width="36" height="35" rx="15" opacity=".15"/>'
            f'<g transform="rotate({angle} 24 24)"><rect x="6" y="6" width="36" height="36" '
            f'rx="12" ry="15" fill="#1450C8" opacity="{paint}"/></g>'
            '<circle cx="24" cy="24" r="6" fill="#FFFFFF"/>')
    files = {'demo.svg': svg(body), 'demo.16.svg': svg(OBJECT), 'demo.24.svg': svg(OBJECT)}
    artist_errors = check_icons.check_family('demo', lambda key: files[key].decode(), app=True)
    engine_errors = list(validate.family('apps', 'demo', files, SPEC, LOOKUP))
    for errors in (artist_errors, engine_errors):
        assert any('demo.svg' in error and 'app tile' in error for error in errors)


@pytest.mark.parametrize('angle', [10, -30, 45, 132])
@pytest.mark.parametrize('paint', ['.25', '1'])
@pytest.mark.parametrize('clip', ['screen', 'local', 'contour'])
def test_oblique_clip(angle, paint, clip):
    box = '<rect x="6" y="6" width="36" height="36" rx="12" ry="15"/>'
    full = '<rect width="48" height="48"/>'
    path, shape = (box, full) if clip == 'contour' else (full, box)
    attr = 'clip-path="url(#demo-clip)"'
    group = f'<g transform="rotate({angle} 24 24)" fill="#1450C8" opacity="{paint}">'
    panel = f'<g {attr}>{group}{shape}</g></g>' if clip == 'screen' else f'{group}<g {attr}>{shape}</g></g>'
    data = svg(f'<defs><clipPath id="demo-clip">{path}</clipPath></defs>'
               '<rect x="8" y="9" width="36" height="35" rx="15" opacity=".15"/>'
               + panel + '<circle cx="24" cy="24" r="6" fill="#FFFFFF"/>')
    files = {'demo.svg': data, 'demo.16.svg': svg(OBJECT), 'demo.24.svg': svg(OBJECT)}
    artist_errors = check_icons.check_family('demo', lambda key: files[key].decode(), app=True)
    engine_errors = list(validate.family('apps', 'demo', files, SPEC, LOOKUP))
    for errors in (artist_errors, engine_errors):
        assert any('demo.svg' in error and 'app tile' in error for error in errors)


@pytest.mark.parametrize('paint', ['.25', '1'])
@pytest.mark.parametrize('attribute', ['href', 'xlink:href'])
@pytest.mark.parametrize('offset', [0, 3])
def test_clip_instance(paint, attribute, offset):
    box = f'<rect x="{6 - offset}" y="6" width="36" height="36" rx="12" ry="15"/>'
    use = f'<use xmlns:xlink="http://www.w3.org/1999/xlink" {attribute}="#demo-box" x="{offset}"/>'

    def drawing(clip):
        return svg('<defs>' + box.replace('<rect', '<rect id="demo-box"') +
                   f'<clipPath id="demo-clip">{clip}</clipPath></defs>'
                   '<rect x="8" y="9" width="36" height="35" rx="15" opacity=".15"/>'
                   f'<g transform="rotate(10 24 24)" opacity="{paint}" clip-path="url(#demo-clip)">'
                   '<rect width="48" height="48" fill="#1450C8"/></g>'
                   '<circle cx="24" cy="24" r="6" fill="#FFFFFF"/>')

    data = drawing(use)
    direct = drawing(box.replace('<rect', f'<rect transform="translate({offset} 0)"'))
    assert check_icons.render(data.decode(), 256) == check_icons.render(direct.decode(), 256)
    files = {'demo.svg': data, 'demo.16.svg': svg(OBJECT), 'demo.24.svg': svg(OBJECT)}
    artist_errors = check_icons.check_family('demo', lambda key: files[key].decode(), app=True)
    engine_errors = list(validate.family('apps', 'demo', files, SPEC, LOOKUP))
    for errors in (artist_errors, engine_errors):
        assert any('demo.svg' in error and 'app tile' in error for error in errors)


@pytest.mark.parametrize('width', [9, 12, 16, 18, 19, 20, 24])
@pytest.mark.parametrize('paint', ['.25', '1'])
@pytest.mark.parametrize('clipped', [False, True])
def test_shadow_does_not_set_minimum_size(width, paint, clipped):
    start = 24 - width / 2
    shape = f'<rect x="{start}" y="{start}" width="{width}" height="{width}" rx="{width / 3}"/>'
    panel = f'<g fill="#1450C8" opacity="{paint}">{shape}</g>'
    if clipped:
        panel = (f'<defs><clipPath id="demo-panel">{shape}</clipPath></defs>'
                 f'<rect width="48" height="48" fill="#1450C8" opacity="{paint}" clip-path="url(#demo-panel)"/>')
    data = svg('<ellipse cx="24" cy="33" rx="20" ry="6" fill="#000" opacity=".15"/>' +
               panel + f'<circle cx="24" cy="24" r="{width / 5}" fill="#FFFFFF"/>')
    files = {'demo.svg': data, 'demo.16.svg': svg(OBJECT), 'demo.24.svg': svg(OBJECT)}
    artist_errors = check_icons.check_family('demo', lambda key: files[key].decode(), app=True)
    engine_errors = list(validate.family('apps', 'demo', files, SPEC, LOOKUP))
    for errors in (artist_errors, engine_errors):
        assert any('demo.svg' in error and 'app tile' in error for error in errors)


def test_same_outline_in_different_coordinates():
    body = ('<circle cx="24" cy="24" r="12" fill="#000"/>'
            '<path d="M39 12L42 15L39 18L36 15Z" fill="#FFFFFF"/>'
            '<path transform="translate(3 0)" d="M36 12L39 15L36 18L33 15Z" fill="none" stroke="#1450C8" '
            'stroke-width="1.5"/>')
    assert not check_icons.check_drawing(svg(body).decode(), 'demo.16.svg', 'demo-16', 16, [], app=True)[0]


@pytest.mark.parametrize('paint', ['.25', '1'])
@pytest.mark.parametrize('shade', ['.15', '.35', '1'])
@pytest.mark.parametrize('order', ['before', 'between', 'after', 'both'])
@pytest.mark.parametrize('cx,cy,radius', [(24, 24, 4), (29, 24, 3), (20, 20, 2)])
def test_shadow_order(paint, shade, order, cx, cy, radius):
    plate = f'<rect x="15" y="15" width="18" height="18" rx="6" fill="#1450C8" opacity="{paint}"/>'
    shadow = f'<ellipse cx="24" cy="33" rx="20" ry="6" opacity="{shade}"/>'
    disc = f'<circle cx="{cx}" cy="{cy}" r="{radius}" fill="#FFFFFF"/>'
    body = {'before': shadow + plate + disc, 'between': plate + shadow + disc,
            'after': plate + disc + shadow, 'both': shadow + plate + shadow + disc}[order]
    data = svg(body)
    files = {'demo.svg': data, 'demo.16.svg': svg(OBJECT), 'demo.24.svg': svg(OBJECT)}
    artist_errors = check_icons.check_family('demo', lambda key: files[key].decode(), app=True)
    engine_errors = list(validate.family('apps', 'demo', files, SPEC, LOOKUP))
    for errors in (artist_errors, engine_errors):
        assert any('demo.svg' in error and 'app tile' in error for error in errors)


@pytest.mark.parametrize('paint', ['.25', '1'])
@pytest.mark.parametrize('mark', [
    '<path d="M24 18V30" stroke="#FFFFFF" fill="none" stroke-width="2"/><path d="M18 24H30" stroke="#FFFFFF" fill="none" stroke-width="2"/>',
    '<path d="M24 18V30 M18 24H30" stroke="#FFFFFF" fill="none" stroke-width="2"/>',
    '<path d="M21 18V30 M27 18V30 M18 21H30 M18 27H30" stroke="#FFFFFF" fill="none" stroke-width="2"/>',
    ''.join(f'<circle cx="{x}" cy="{y}" r="1"/>' for x in (20, 28) for y in (20, 24, 28)),
])
def test_detached_marks_on_shadowed_plate(mark, paint):
    plate = f'<rect x="15" y="15" width="18" height="18" rx="6" fill="#1450C8" opacity="{paint}"/>'
    shadow = '<ellipse cx="24" cy="33" rx="20" ry="6" opacity=".35"/>'
    for body in (plate + mark, plate + shadow + mark):
        files = {'demo.svg': svg(body), 'demo.16.svg': svg(OBJECT), 'demo.24.svg': svg(OBJECT)}
        artist = check_icons.check_family('demo', lambda key, files=files: files[key].decode(), app=True)
        engine = list(validate.family('apps', 'demo', files, SPEC, LOOKUP))
        for errors in (artist, engine):
            assert any('demo.svg' in error and 'app tile' in error for error in errors), errors


@pytest.mark.parametrize('paint', ['.25', '1'])
@pytest.mark.parametrize('shadow', [
    '<ellipse cx="30" cy="32" rx="9" ry="6" opacity=".35"/>',
    '<ellipse cx="30" cy="32" rx="9" ry="6"/>',
    '<rect x="21" y="26" width="18" height="12" opacity=".35"/>',
    '<rect x="21" y="26" width="18" height="12"/>',
])
def test_shadow_highlight_is_not_a_card(paint, shadow):
    plate = f'<rect x="15" y="15" width="18" height="18" rx="6" fill="#1450C8" opacity="{paint}"/>'
    mark = '<path d="M24 18V30 M18 24H30" stroke="#FFFFFF" fill="none" stroke-width="2"/>'
    highlight = '<circle cx="35" cy="35" r="1" fill="#FFFFFF"/>'
    files = {'demo.svg': svg(plate + shadow + mark + highlight), 'demo.16.svg': svg(OBJECT), 'demo.24.svg': svg(OBJECT)}
    artist = check_icons.check_family('demo', lambda key: files[key].decode(), app=True)
    engine = list(validate.family('apps', 'demo', files, SPEC, LOOKUP))
    for errors in (artist, engine):
        assert any('demo.svg' in error and 'app tile' in error for error in errors), errors


@pytest.mark.parametrize('paint', ['.25', '1'])
@pytest.mark.parametrize('arms', [('M24 18V30', 'M18 24H36'), ('M24 12V36', 'M12 24H36')])
@pytest.mark.parametrize("width", [2, 2.25])
def test_crossing_subject_subpaths(paint, arms, width):
    plate = f'<rect x="15" y="15" width="18" height="18" rx="6" fill="#1450C8" opacity="{paint}"/>'
    def stroke(path):
        return f'<path d="{path}" fill="none" stroke="#FFFFFF" stroke-width="{width}"/>'
    separate = svg(plate + ''.join(map(stroke, arms)))
    joined = svg(plate + stroke(' '.join(arms)))
    if width == 2.25:  # Whole pixel edges at the diagnostic resolution.
        assert check_icons.render(separate.decode(), 256) == check_icons.render(joined.decode(), 256)
    for data in (joined, separate):
        files = {'demo.svg': data, 'demo.16.svg': svg(OBJECT), 'demo.24.svg': svg(OBJECT)}
        artist = check_icons.check_family('demo', lambda key, files=files: files[key].decode(), app=True)
        engine = list(validate.family('apps', 'demo', files, SPEC, LOOKUP))
        for errors in (artist, engine):
            assert any('demo.svg' in error and 'app tile' in error for error in errors), errors


@pytest.mark.parametrize('paint', ['.25', '1'])
@pytest.mark.parametrize('cap', ['round', 'square'])
@pytest.mark.parametrize('end', [32, 33, 34])
def test_crossing_stroke_cap(paint, cap, end):
    plate = f'<rect x="15" y="15" width="18" height="18" rx="6" fill="#1450C8" opacity="{paint}"/>'
    mark = (f'<path d="M24 18V30 M18 24H{end}" fill="none" stroke="#FFFFFF" stroke-width="4" '
            f'stroke-linecap="{cap}"/>')
    files = {'demo.svg': svg(plate + mark), 'demo.16.svg': svg(OBJECT), 'demo.24.svg': svg(OBJECT)}
    artist = check_icons.check_family('demo', lambda key: files[key].decode(), app=True)
    engine = list(validate.family('apps', 'demo', files, SPEC, LOOKUP))
    for errors in (artist, engine):
        assert any('demo.svg' in error and 'app tile' in error for error in errors), errors


@pytest.mark.parametrize('paint', ['.25', '1'])
@pytest.mark.parametrize('reverse', [False, True])
@pytest.mark.parametrize('relative', [False, True])
def test_compound_backing(paint, reverse, relative):
    plate = 'M21 15H27a6 6 0 0 1 6 6V27a6 6 0 0 1-6 6H21a6 6 0 0 1-6-6V21a6 6 0 0 1 6-6Z'
    shadow = 'M6 39a18 3 0 1 1 36 0a18 3 0 1 1-36 0Z'
    first, last = (shadow, plate) if reverse else (plate, shadow)
    def path(d):
        return f'<path d="{d}" fill="#1450C8" opacity="{paint}"/>'
    mark = '<circle cx="24" cy="24" r="4" fill="#FFFFFF"/>'
    separate = svg(path(first) + path(last) + mark)
    if relative:
        last = ('m15 -24' if reverse else 'm-15 24') + last[6 if reverse else 5:]
    joined = svg(path(first + last) + mark)
    assert check_icons.render(separate.decode(), 256) == check_icons.render(joined.decode(), 256)
    for data in (joined, separate):
        files = {'demo.svg': data, 'demo.16.svg': svg(OBJECT), 'demo.24.svg': svg(OBJECT)}
        artist = check_icons.check_family('demo', lambda key, files=files: files[key].decode(), app=True)
        engine = list(validate.family('apps', 'demo', files, SPEC, LOOKUP))
        for errors in (artist, engine):
            assert any('demo.svg' in error and 'app tile' in error for error in errors), errors


@pytest.mark.parametrize('paint', ['.25', '1'])
@pytest.mark.parametrize('subject_first', [False, True])
@pytest.mark.parametrize('reveal', ['cutout', 'clip', 'overlay'])
def test_cutout_backing(paint, subject_first, reveal):
    plate = 'M21 15H27a6 6 0 0 1 6 6V27a6 6 0 0 1-6 6H21a6 6 0 0 1-6-6V21a6 6 0 0 1 6-6Z'
    hole = 'M20 24a4 4 0 1 1 8 0a4 4 0 1 1-8 0Z'
    shadow = 'M6 39a18 3 0 1 1 36 0a18 3 0 1 1-36 0Z'
    def path(d):
        return f'<path d="{d}" fill="#1450C8" fill-rule="evenodd" opacity="{paint}"/>'
    mark = '<circle cx="24" cy="24" r="4" fill="#FFFFFF"/>'
    def compose(face):
        return mark + face if subject_first else face + mark
    if reveal == 'clip':
        def clip(*parts):
            shapes = ''.join(f'<path d="{d}" fill="#1450C8" fill-rule="evenodd"/>' for d in parts)
            return (f'<defs><clipPath id="demo-hole"><path clip-rule="evenodd" d="M0 0H48V48H0Z{hole}"/>'
                    f'</clipPath></defs><g opacity="{paint}" clip-path="url(#demo-hole)">'
                    f'{shapes}</g>')
        separate = svg(path(shadow) + compose(clip(plate)) if subject_first else compose(clip(shadow, plate)))
        joined = svg(compose(clip(plate + shadow)))
    else:
        face = plate + hole if reveal == 'cutout' else plate
        separate = svg(path(shadow) + compose(path(face)))
        joined = svg(compose(path(face + shadow)))
    assert check_icons.render(separate.decode(), 256) == check_icons.render(joined.decode(), 256)
    variants = [joined, separate]
    if reveal == "clip":
        variants.append(svg(compose(clip(shadow, plate))))
    for data in variants:
        files = {'demo.svg': data, 'demo.16.svg': svg(OBJECT), 'demo.24.svg': svg(OBJECT)}
        artist = check_icons.check_family('demo', lambda key, files=files: files[key].decode(), app=True)
        engine = list(validate.family('apps', 'demo', files, SPEC, LOOKUP))
        for errors in (artist, engine):
            assert any('demo.svg' in error and 'app tile' in error for error in errors), errors


@pytest.mark.parametrize('paint', ['.25', '1'])
@pytest.mark.parametrize('rounded', [False, True])
def test_detached_accent_order(paint, rounded):
    plate = ('M21 15H27a6 6 0 0 1 6 6V27a6 6 0 0 1-6 6H21a6 6 0 0 1-6-6V21a6 6 0 0 1 6-6Z'
             if rounded else 'M15 15H33V33H15Z')
    shadow = 'M6 39a18 3 0 1 1 36 0a18 3 0 1 1-36 0Z'
    hole = 'M20 24a4 4 0 1 1 8 0a4 4 0 1 1-8 0Z'
    accent = '<circle cx="10" cy="12" r="2" fill="#FFFFFF"/>'
    mark = '<circle cx="24" cy="24" r="4" fill="#FFFFFF"/>'
    def path(d):
        return f'<path d="{d}" fill="#1450C8" opacity="{paint}"/>'
    def body(d):
        if paint == '.25':
            return mark + path(d)
        return (mark + f'<defs><clipPath id="demo-hole"><path clip-rule="evenodd" d="M0 0H48V48H0Z{hole}"/>'
                f'</clipPath></defs><g clip-path="url(#demo-hole)">{path(d)}</g>')
    separate = path(shadow) + body(plate)
    joined = body(plate + shadow)
    images = [svg(scene) for scene in (separate + accent, accent + separate, joined + accent, accent + joined)]
    reference = check_icons.render(images[0].decode(), 256)
    for data in images:
        assert check_icons.render(data.decode(), 256) == reference
        files = {'demo.svg': data, 'demo.16.svg': svg(OBJECT), 'demo.24.svg': svg(OBJECT)}
        artist = check_icons.check_family('demo', lambda key, files=files: files[key].decode(), app=True)
        engine = list(validate.family('apps', 'demo', files, SPEC, LOOKUP))
        for errors in (artist, engine):
            assert any('demo.svg' in error and 'app tile' in error for error in errors), errors


@pytest.mark.parametrize('color', ['#000000', '#FFFFFF'])
@pytest.mark.parametrize('subject_first', [False, True])
def test_alpha_only_mark(color, subject_first):
    plate = f'<rect x="6" y="6" width="36" height="36" fill="{color}" opacity=".25"/>'
    mark = f'<circle cx="24" cy="24" r="6" fill="{color}"/>'
    data = svg(mark + plate if subject_first else plate + mark)
    files = {'demo.svg': data, 'demo.16.svg': svg(OBJECT), 'demo.24.svg': svg(OBJECT)}
    artist = check_icons.check_family('demo', lambda key: files[key].decode(), app=True)
    engine = list(validate.family('apps', 'demo', files, SPEC, LOOKUP))
    for errors in (artist, engine):
        assert any('demo.svg' in error and 'app tile' in error for error in errors), errors


@pytest.mark.parametrize('size', [16, 24, 256])
@pytest.mark.parametrize('side', ['top', 'bottom', 'left', 'right'])
@pytest.mark.parametrize('subject_first', [False, True])
def test_alpha_edge_mark(size, side, subject_first):
    pixel = 48 / size
    plate = '<rect x="6" y="6" width="36" height="36" fill="#808080" opacity=".7"/>'
    edge = 6 if side in ('top', 'left') else 42 - pixel
    x, y, w, h = (18, edge, 12, pixel) if side in ('top', 'bottom') else (edge, 18, pixel, 12)
    mark = f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="#808080"/>'
    name = 'demo.svg' if size == 256 else f'demo.{size}.svg'
    files = {'demo.svg': svg(OBJECT), 'demo.16.svg': svg(OBJECT), 'demo.24.svg': svg(OBJECT)}
    files[name] = svg(mark + plate if subject_first else plate + mark)
    artist = check_icons.check_family('demo', lambda key: files[key].decode(), app=True)
    engine = list(validate.family('apps', 'demo', files, SPEC, LOOKUP))
    for errors in (artist, engine):
        assert any(name in error and 'app tile' in error for error in errors), errors


@pytest.mark.parametrize('size', [16, 24, 256])
@pytest.mark.parametrize('side', ['top', 'bottom', 'left', 'right'])
def test_edge_mark_with_detached_accent(size, side):
    pixel = 48 / size
    edge = 12 if side in ('top', 'left') else 36 - pixel
    x, y, w, h = (18, edge, 12, pixel) if side in ('top', 'bottom') else (edge, 18, pixel, 12)
    mark = f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="#808080"/>'
    def path(d):
        return f'<path d="{d}" fill="#808080" opacity=".7"/>'
    plate, accent = 'M12 12h24v24H12Z', 'M3 21h6v6H3Z' if size != 256 else 'M4 21h6v6H4Z'
    separate = svg(mark + path(plate) + path(accent))
    joined = svg(mark + path(plate + accent))
    assert check_icons.render(separate.decode(), size) == check_icons.render(joined.decode(), size)
    cx = 6 if size != 256 else 7
    circle = svg(mark + path(plate) + f'<circle cx="{cx}" cy="24" r="3" fill="#FFFFFF"/>')
    name = 'demo.svg' if size == 256 else f'demo.{size}.svg'
    for data in (circle, separate, joined):
        files = {'demo.svg': svg(OBJECT), 'demo.16.svg': svg(OBJECT), 'demo.24.svg': svg(OBJECT)}
        files[name] = data
        artist = check_icons.check_family('demo', lambda key, files=files: files[key].decode(), app=True)
        engine = list(validate.family('apps', 'demo', files, SPEC, LOOKUP))
        for errors in (artist, engine):
            assert any(name in error and 'app tile' in error for error in errors), errors
