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
