"""The Brand generator must leave a complete family even after failures."""
import json
import shutil
import sys

from PIL import Image
import pytest

from tools import identity as art


@pytest.fixture
def family(tmp_path,monkeypatch):
    root = tmp_path/'impossible-brand'
    shutil.copytree(art.HERE,root)
    monkeypatch.setattr(art,'HERE',root)
    return root


def snapshot(folder):
    return {p:(p.stat().st_mtime_ns,p.read_bytes()) for p in folder.rglob('*') if p.is_file()}


@pytest.mark.parametrize('fail',['banner-dark.png','social-preview.png'])
def test_no_screenshot(family,monkeypatch,fail):
    monkeypatch.setattr(art,"pending",art.outputs)
    before = snapshot(family)
    def shoot(browser,html,out,width,height,scale):
        if out.name != fail:
            shutil.copyfile(family/out.name,out) if out.parent != family else None
        elif fail.startswith('social'):
            raise ValueError(fail)
    monkeypatch.setattr(art,'shoot',shoot)
    with pytest.raises(ValueError,match=fail):
        art.main()
    assert snapshot(family) == before


def test_fallback():
    with pytest.raises(ValueError, match='700'):
        art.require_face([{'familyName':'Arial','isCustomFont':False}], '700','700')


def test_icon_resolution():
    for social in (False, True):
        html = art.page(False,1280,640 if social else 360,social)
        for name in art.PACK:
            size = 64 if social else 96
            assert art.uri(art.ROOT/f'icons/color/{size}/{name}.png') in html


def test_no_rewrite(family):
    before = snapshot(family)
    art.main()
    assert snapshot(family) == before


def test_readme():
    from tools import brand_quality as qa
    text = (art.ROOT/'README.md').read_text()
    qa.picture(text)
    for before,after in [('banner-dark','banner-light'),('src="identity','src="wrong')]:
        with pytest.raises(ValueError,match='README'):
            qa.picture(text.replace(before,after))


@pytest.mark.parametrize('change',['missing','swapped','pending','stale'])
def test_evidence(change):
    from tools import brand_quality as qa
    record = json.loads(qa.REPORT.with_suffix('.json').read_bytes())
    saved = json.loads(json.dumps(record))
    key = 'ico/40/dark'
    if change == 'missing':
        del saved['views'][key]
    elif change == 'swapped':
        saved['views'][key] = saved['views']['ico/40/light']
    elif change == 'pending':
        key = 'desktop/860'
        saved['views'][key]['decision'] = 'keep'
    else:
        key = 'identity/impossible-brand/banner-dark.png'
        saved['files'][key] = 'stale'
    with pytest.raises(ValueError, match=key):
        qa.verify(saved,record)


def test_offline_no_changes(family,monkeypatch):
    monkeypatch.setenv('PATH','')
    monkeypatch.delenv('CHROME',raising=False)
    before = snapshot(family)
    art.main()
    assert snapshot(family) == before
