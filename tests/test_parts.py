"""Compare compositions with Brand's approved main drawings, not native overrides."""
from collections import Counter
import json
from pathlib import Path
import re
import shutil
import sys
import xml.etree.ElementTree as ET

import pytest
from PIL import Image, ImageChops

import check
import check_icons
from gitfixtures import REPO, run_tree
import palette
from tools.parts import Part, compose

SPEC = json.loads((REPO / 'contract/os.json').read_bytes())
ROLES = palette.theme_lookup()
CASES = {
    'computer': ('monitor', {}),
    'network': ('monitor', {'network': True}),
    'folder_closed': ('folder', {}),
    'folder_open': ('folder', {'opened': True}),
    'file_default': ('document', {}),
    'drive_system': ('drive', {}),
    'drive_removable': ('drive', {'kind': 'removable'}),
    'recycle_bin_empty': ('bin', {}),
}


def source(name):
    return (REPO / f'icons/src/{name}.svg').read_text()


def pixels(svg, size, theme='light'):
    text = palette.resolve(svg.encode(), theme).decode()
    return b''.join(check_icons.render(text, size))


def validate(name, svg):
    assert not list(check.drawing(Path(f'icons/src/{name}.svg'), svg.encode(), SPEC, ROLES))
    ids = [e.get('id') for e in ET.fromstring(svg).iter() if e.get('id')]
    assert len(ids) == len(set(ids))
    assert all(i.startswith(name + '-') for i in ids)
    assert set(re.findall(r'url\(#([^)]+)\)', svg)) <= set(ids)


@pytest.mark.parametrize('name', CASES)
def test_seed(name):
    kind, options = CASES[name]
    svg = compose(name, Part(kind, **options))
    validate(name, svg)
    expected = source(name)
    def roles(text):
        return Counter(re.findall(r'palette:[a-z0-9.]+', text))
    assert roles(svg) == roles(expected)
    for theme in ('light', 'contrast'):
        for size in (48, 256):
            assert pixels(svg, size, theme) == pixels(expected, size, theme)


def test_no_source_dependency(tmp_path):
    shutil.copytree(REPO / 'parts', tmp_path / 'parts')
    (tmp_path / 'tools').mkdir()
    shutil.copy2(REPO / 'tools/parts.py', tmp_path / 'tools')
    script = """from tools.parts import Part, compose
import json, sys
print(json.dumps([compose(name, Part(kind, **opts)) for name, (kind, opts) in json.loads(sys.argv[1]).items()]))
"""
    code, out, err = run_tree([sys.executable, '-c', script, json.dumps(CASES)], cwd=tmp_path)
    assert code == 0, err
    assert json.loads(out) == [compose(name, Part(k, **p)) for name, (k, p) in CASES.items()]


def test_occurrence_scope():
    left = Part('monitor', x=0, y=9, scale=.5)
    right = Part('monitor', x=24, y=9, scale=.5)
    svg = compose('network', left, right)
    validate('network', svg)
    assert svg.count(' id="') == 6
    compose('computer', right)
    assert compose('network', left, right) == svg
    image = Image.frombytes('RGBA', (48, 48), pixels(svg, 48))
    assert image.getpixel((12, 18))[3] == image.getpixel((36, 18))[3] == 255
    assert not image.getpixel((24, 18))[3]


@pytest.mark.parametrize('name,kind,layers,opts', [
    ('folder_closed', 'folder', ('back', 'paper', 'front'), {}),
    ('folder_open', 'folder', ('back', 'paper', 'front'), {'opened': True}),
    ('recycle_bin_empty', 'bin', ('back', 'glass', 'rim'), {}),
])
def test_layers(name, kind, layers, opts):
    svg = compose(name, *(Part(kind, layer=layer, **opts) for layer in layers))
    validate(name, svg)
    assert pixels(svg, 256) == pixels(source(name), 256)


def test_full_bin_inserts():
    # Reuse the real paper only as the test input. The glass comes from the part.
    original = source('recycle_bin_full')
    defs = original.split('</clipPath>', 1)[1].split('</defs>', 1)[0]
    pile, rest = original.split('<g clip-path="url(#recycle_bin_full-interior)">')[1].split('</g>\n', 1)
    mouth = rest.split('\n')[0]
    from tools.parts import filled_bin
    svg = filled_bin('recycle_bin_full', defs, pile, mouth)
    validate('recycle_bin_full', svg)
    for size in (48, 256):
        assert pixels(svg, size) == pixels(original, size)


@pytest.mark.parametrize('kind,params', [
    ('missing', {}), ('monitor', {'surprise': 1}), ('monitor', {'scale': 0}),
    ('monitor', {'x': float('inf')}), ('monitor', {'network': 1}),
    ('drive', {'kind': 'sky'}), ('document', {'fold': 'yes'}), ('bin', {'layer': []}),
    ('folder', {'opened': 1}), ('folder', {'layer': 'other'}), ('badge', {'corner': 'top'}),
    ('glyph', {'width': 11.999}), ('glyph', {'stroke': 1.599}), ('glyph', {'stroke': True}),
    ('glyph', {'width': float('nan')}), ('glyph', {'width': '12'}),
])
def test_reject(kind, params):
    with pytest.raises(ValueError):
        compose('demo', Part(kind, **params))


@pytest.mark.parametrize('name', ['', '../a', 'bad"', 'x-16', None])
def test_invalid_destination(name):
    with pytest.raises(ValueError):
        compose(name, Part('folder'))


def test_overlays():
    base = compose('folder_closed', Part('folder'))
    glyph = compose('folder_documents', Part('folder'), Part('glyph', width=12, stroke=1.6))
    badge = compose('folder_ok', Part('folder'), Part('badge'))
    validate('folder_documents', glyph)
    validate('folder_ok', badge)
    assert all('palette:folder.glyph.' + end in glyph for end in ('top', 'bottom'))
    assert pixels(glyph, 256) == pixels(source('folder_documents'), 256)
    for size in (16, 24):
        for ground in ('#202020', '#F3F3F3'):
            def view(svg):
                frame = Image.new('RGB', (size, size), ground)
                art = Image.frombytes('RGBA', frame.size, pixels(svg, size))
                frame.paste(art, mask=art.getchannel('A'))
                return frame
            for overlay, region in ((glyph, (18, 21, 30, 37)), (badge, (26, 26, 44, 44))):
                delta = ImageChops.difference(view(base), view(overlay))
                box = tuple(round(v * size / 48) for v in region)
                assert max(delta.crop(box).getextrema()[2]) > 50


def test_badge_check_is_visible_in_both_corners():
    for corner, cx in [('bottom_left', 13), ('bottom_right', 35)]:
        svg = compose('badge', Part('badge', corner=corner))
        validate('badge', svg)
        for size in (16, 24):
            img = Image.frombytes('RGBA', (size, size), pixels(svg, size))
            x, y = round(cx * size / 48), round(35 * size / 48)
            # Require both the check and the green disc inside the outer rim.
            core = img.crop((x - size // 8, y - size // 8, x + size // 8, y + size // 8))
            colors = list(core.get_flattened_data())
            assert any(min(r, g, b) > 210 and a == 255 for r, g, b, a in colors)
            assert any(g > r + 60 and a == 255 for r, g, b, a in colors)
            assert not img.getpixel((size - x, y))[3]
