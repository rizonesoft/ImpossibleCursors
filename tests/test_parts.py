"""Compare compositions with Brand's approved main drawings, not native overrides."""
from collections import Counter
import hashlib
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


# The pre-definition artwork also works in a shallow checkout while its bytes match.
SEED = 'bff50b9fe30e20e7cc1640fbe24cd6d6e55b6603'
DIGESTS = {
    'computer': '1794de0d1e19d7be2dc208317ddbe7654703602f1d487428bf236568fa45b985',
    'network': 'ff040961fae70469848f9f917ff0ce4fb1317749ed0158efa3d9877a0731d090',
    'folder_open': '19ccff9bc5f8d34708fb83178b531a5f8c33bd568ec1a96e65d932a3f3005de7',
    'folder_closed': '8dee3b28d1b50ed7e2ca9256cfb02428a3366cd43aefe5ef3349dac93192bffe',
    'folder_documents': 'db7d490aa1aa537090044914afbde5173d81b2181fc19fecaae9ac6382c95809',
    'drive_system': 'c39bf7802a442ebb52b8d4d772dcfc09b032cefd620e61a1a024cc20fd9490aa',
    'drive_removable': 'cc3fd9a933c3efbbd3073a422c0c5c9887ccf79e9b8c1d35c0c3b7d522dd57e1',
    'recycle_bin_empty': '654b2cf9e77e5fb3f7af837cd310f2a0969b265f9983aa5f4e30cd18c3115cad',
    'recycle_bin_full': '659271c9f2f3e404006fe46f9c5caf54c35de2dc85959b84c7d410ddf10d5ac6',
    'file_default': 'c4f39e2655259e825cb8047bc7759886ef17a8538e38449b53fc16901dbc5ba1',
}


def source(name):
    path = f'icons/src/{name}.svg'
    data = (REPO / path).read_bytes() if (REPO / path).exists() else b''
    if hashlib.sha256(data).hexdigest() != DIGESTS[name]:
        code, data, err = run_tree(['git', '--no-replace-objects', 'show', f'{SEED}:{path}'],
                                   cwd=REPO, text=False)
        assert code == 0, err
    assert hashlib.sha256(data).hexdigest() == DIGESTS[name]
    return data.decode()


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
    compare_seed(name, svg)


def compare_seed(name, svg):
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
import hashlib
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
    _, first, second = ET.fromstring(svg)
    for i, group in enumerate((first, second)):
        refs = {v for node in group.iter() for v in node.attrib.values() if v.startswith('url(')}
        assert refs == {f'url(#network-p{i}-{key})' for key in ('screen', 'frame', 'stand')}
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
    assert svg.count(' id="') == (5 if kind == 'bin' else 2)
    assert pixels(svg, 256) == pixels(source(name), 256)


def test_full_bin_inserts():
    # Reuse the real paper only as the test input. The glass comes from the part.
    original = source('recycle_bin_full')
    root = ET.fromstring(original)
    for node in root.iter():
        node.tag = node.tag.removeprefix("{http://www.w3.org/2000/svg}")
    clips = [el for el in root[0] if el.get('id', '').startswith('recycle_bin_full-b') and
             el.tag.endswith('clipPath')]
    pile = next(el for el in root if el.get('clip-path'))
    glass = next(el for el in root if el.get('fill') == 'url(#recycle_bin_full-glass)')
    mouth = list(root)[list(root).index(pile) + 1:list(root).index(glass)]

    def paper(prefix):
        def markup(nodes):
            return ''.join(ET.tostring(e, encoding='unicode') for e in nodes).replace(
                'recycle_bin_full-b', prefix + '-b')
        return markup(clips), markup(pile), markup(mouth)

    from tools.parts import FilledBin
    bin_part = FilledBin(paper)
    svg = compose('recycle_bin_full', bin_part)
    validate('two_bins', compose('two_bins', bin_part, bin_part, Part('badge')))
    validate('recycle_bin_full', svg)
    compare_seed('recycle_bin_full', svg)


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
    compare_seed('folder_documents', glyph)
    approved = source('folder_documents')
    for size in (16, 24):
        for ground in ('#202020', '#F3F3F3'):
            def view(svg):
                frame = Image.new('RGB', (size, size), ground)
                art = Image.frombytes('RGBA', frame.size, pixels(svg, size))
                frame.paste(art, mask=art.getchannel('A'))
                return frame
            assert view(glyph).tobytes() == view(approved).tobytes()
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
            assert any(max(r, g, b) < 95 and a == 255 for r, g, b, a in colors)
            assert any(g > r + 60 and a == 255 for r, g, b, a in colors)
            assert not img.getpixel((size - x, y))[3]



def test_badge_contrast():
    svg = compose('badge', Part('badge'))
    root = ET.fromstring(palette.resolve(svg.encode(), 'contrast'))
    mark = root.find('.//{*}path').get('stroke')
    for stop in root.iterfind('.//{*}stop'):
        palette.check_pair({'mark': mark, 'disc': stop.get('stop-color')}, 'mark', 'disc')
