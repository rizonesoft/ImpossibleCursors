"""Native boot shortcut regressions."""
import json
import shutil
import sys

from PIL import Image
import pytest

from gitfixtures import REPO
from tools.os_identity_quality import gaps

ART = REPO/'identity/shortcuts'
NAMES = ('boot-tcg', 'boot-vbox', 'boot-whpx')


@pytest.mark.parametrize('name', NAMES)
@pytest.mark.parametrize('size', [16,24,32,48,64,256])
def test_ribbons(name, size):
    with Image.open(ART/f'{name}.ico') as icon:
        image = icon.ico.getimage((size, size))
        assert gaps(image) == 0
        center = size//2
        assert image.getpixel((center-1,center-1))[3] == 0
        # At 16 px the original badge rim enters the lower right centre pixel.
        assert image.getpixel((center,center))[3] == (31 if size == 16 else 0)


@pytest.fixture
def family(tmp_path, monkeypatch):
    from tools import shortcut_quality as tool
    path = tmp_path/'shortcuts'
    shutil.copytree(ART,path)
    shutil.copyfile(ART.parent/'logo.svg',tmp_path/'logo.svg')
    monkeypatch.setattr(tool, 'ART', path)
    monkeypatch.setattr(sys, 'argv', ['qa','--check','--render'])
    return tool


def test_swapped_badges(family):
    tool = family
    a,b = [tool.ART/f'{name}.svg' for name in NAMES[:2]]
    x,y = a.read_bytes(), b.read_bytes()
    a.write_bytes(y)
    b.write_bytes(x)
    tool.build(tool.ART)
    with pytest.raises(ValueError, match='boot-tcg.svg'):
        tool.main()


def test_stale_frame(family):
    tool = family
    path = tool.ART/'boot-vbox.ico'
    pngs = [tool.render((tool.ART/'boot-vbox.svg').read_bytes(),size) for size in tool.SIZES]
    pngs[-1] = tool.render((tool.ART/'boot-tcg.svg').read_bytes(),256)
    path.write_bytes(tool.encode(pngs))
    before = tool.inventory(tool.ART)
    with pytest.raises(ValueError, match='boot-vbox/256'):
        tool.main()
    assert tool.inventory(tool.ART) == before


@pytest.mark.parametrize('damage', ['missing','reference','verdict'])
def test_observations(family,monkeypatch,damage):
    tool = family
    report = tool.ART.parent/'shortcuts.md'
    shutil.copyfile(tool.REPORT,report)
    evidence = json.loads(tool.REPORT.with_suffix('.json').read_bytes())
    key = 'boot-tcg/16/dark'
    row = evidence['views'][key]
    if damage == 'missing':
        del evidence['views'][key]
    elif damage == 'reference':
        row['rgb'] = evidence['views']['boot-tcg/16/light']['rgb']
    else:
        row['verdict'] = 'keep'
    report.with_suffix('.json').write_text(json.dumps(evidence))
    monkeypatch.setattr(tool,'REPORT',report)
    with pytest.raises(ValueError, match=key):
        tool.main()


@pytest.mark.parametrize('offset', [4,6,7,10,12,14,18,22])
def test_directory(offset):
    from tools import shortcut_quality as tool
    payload = bytearray((ART/'boot-tcg.ico').read_bytes())
    payload[offset] ^= 1
    with pytest.raises(ValueError,match='boot-tcg'):
        list(tool.frames(payload,'boot-tcg'))


def test_local(family,monkeypatch):
    monkeypatch.setattr(sys,'argv',['qa','--check'])
    monkeypatch.setenv('PATH','')
    family.main()


def test_measure_has_no_verdict(family,monkeypatch,capsys):
    monkeypatch.setattr(sys,'argv',['qa','--measure'])
    family.main()
    assert all('verdict' not in row and 'observation' not in row
               for row in json.loads(capsys.readouterr().out)['views'].values())


def test_inherited_style(family):
    assets = family.inventory(family.ART)
    changed = dict(assets)
    def hide(svg):
        return svg.replace(b'<defs>',b'<defs><style>rect{opacity:0}</style>')
    for name in NAMES:
        changed[name+'.svg'] = hide(assets[name+'.svg'])
    with pytest.raises(ValueError, match='boot-tcg.svg'):
        family.validate_sources(changed, hide((family.ART.parent/'logo.svg').read_bytes()), assets)


def test_render_cost(family,monkeypatch):
    calls = []
    render = family.render
    def count(svg,n):
        calls.append(n)
        return render(svg,n)
    monkeypatch.setattr(family,'render',count)
    family.build(family.ART)
    assert calls == []
    (family.ART/'boot-whpx.ico').unlink()
    family.build(family.ART)
    assert calls == list(family.SIZES)


@pytest.mark.parametrize('damage',['link','oversize'])
def test_local_asset(family,damage):
    path = family.ART/'boot-tcg.ico'
    path.unlink()
    if damage == 'link':
        path.symlink_to(ART/path.name)
    else:
        path.write_bytes(bytes(1024*1024+1))
    with pytest.raises(ValueError,match=path.name):
        family.inventory(family.ART)


def test_two_clean_rebuilds(family, monkeypatch):
    tool = family
    assets = tool.inventory(tool.ART)
    original = {p:tool.qa.pinned(REPO,tool.BASE,'identity/shortcuts/'+p) for p in tool.FILES}
    real_build = tool.build
    absent = []
    def rebuild(folder):
        absent.append([name for name in NAMES if not (folder/f'{name}.ico').exists()])
        real_build(folder)
    monkeypatch.setattr(tool,'build',rebuild)
    tool.replay(assets,original,None)
    assert absent == [list(NAMES),list(NAMES)]


def test_palette_change_invalidates_shortcut(family, monkeypatch):
    original = family.qa.light_svg
    def recolor(svg):
        data = original(svg)
        return data.replace(b'#5CE6F7', b'#000000') if b'badge-boot-tcg' in svg else data
    monkeypatch.setattr(family.qa, 'light_svg', recolor)
    path = family.ART/'boot-tcg.ico'
    before = path.read_bytes()
    family.build(family.ART)
    assert path.read_bytes() != before
