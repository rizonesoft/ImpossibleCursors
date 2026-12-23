"""The paints of a cursor drawing: palette roles and OS tokens resolve, and nothing else passes."""
import json

import palette
import pytest
from gitfixtures import REPO

SVG = """<svg xmlns='http://www.w3.org/2000/svg'>\r
<!-- fill="palette:paper.white" --><g id="palette:paper.white" fill='none'>
<path fill = 'palette:paper.white' opacity=".8" stroke="url(#x) palette:terminal.prompt" stop-color="palette:paper.white"/>
</g></svg>"""


def test_only_paints_change():
    lookup = palette.theme_lookup()
    roles = palette.read()['roles']
    white, prompt = roles['paper.white']['light'], roles['terminal.prompt']['light']
    expected = SVG.replace("fill = 'palette:paper.white'", f"fill = '{white}'")
    expected = expected.replace('stop-color="palette:paper.white"', f'stop-color="{white}"')
    expected = expected.replace('url(#x) palette:terminal.prompt', f'url(#x) {prompt}')
    assert palette.transform(SVG.encode(), lookup) == expected.encode()


def test_tokens_wait_for_a_theme():
    data = b'<svg xmlns="http://www.w3.org/2000/svg"><path fill="var(--accent)"/></svg>'
    tokens = json.loads((REPO / 'contract/os.json').read_bytes())['tokens']
    assert palette.transform(data, {}, tokens=tokens) == data
    colours = tokens['values']['accent']
    expected = colours.get('light', colours[tokens['fallback_theme']])
    assert palette.transform(data, {}, tokens=tokens, token_theme='light') == data.replace(b'var(--accent)', expected.encode())
    with pytest.raises(ValueError, match='fill.*absent'):
        palette.transform(data.replace(b'accent', b'absent'), {}, tokens=tokens)


@pytest.mark.parametrize('data, said', [
    (b'<document fill="#FFFFFF"/>', 'SVG'),
    (b'<!DOCTYPE svg><svg/>', 'doctype'),
    (b'<svg', 'invalid SVG'),
    (b'<svg><q:path fill="palette:paper.white"/></svg>', 'invalid SVG'),
    (b'<svg fill="#012345"/>', 'paint'),
    (b'<svg fill="url(#x) #012345"/>', 'paint'),
    (b'<svg fill="palette:missing.name"/>', 'missing.name'),
])
def test_refusals(data, said):
    with pytest.raises(ValueError, match=said):
        palette.transform(data, palette.theme_lookup())


@pytest.mark.parametrize('roles, said', [
    ([], 'role map'),
    ({'paper"&.white': {'light': '#FFFFFF'}}, 'role'),
    ({'paper.white': {'light': 'broken'}}, 'light colour'),
    ({'paper.white': None}, 'light colour'),
])
def test_invalid_roles(roles, said):
    with pytest.raises(ValueError, match=said):
        palette.theme_lookup(roles=roles)


def test_duplicate_keys(tmp_path):
    path = tmp_path / 'palette.json'
    path.write_text('{"roles": {}, "roles": {}}')
    with pytest.raises(ValueError, match='duplicate'):
        palette.read(path)
