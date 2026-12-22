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


def test_pinned_wordmark_font():
    html = art.page(True,1280,360,False)
    assert 'fonts.googleapis.com' not in html
    assert 'Segoe' not in html and 'sans-serif' not in html
    for weight in ('400','700','800'):
        assert f'font-weight:{weight};src:url("https://fonts.gstatic.com/s/plusjakartasans/v12/' in html


def test_icon_resolution():
    for social in (False, True):
        html = art.page(False,1280,640 if social else 360,social)
        for name in art.PACK:
            size = 64 if social else 96
            assert art.uri(art.ROOT/f'icons/color/{size}/{name}.png') in html


def test_no_rewrite(family,monkeypatch):
    monkeypatch.setattr(art,"pending",lambda: ["png/icon-48.png"])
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


@pytest.mark.parametrize('failure',['copy','replace'])
def test_publish_failure(family,monkeypatch,failure):
    staging = family.parent/'new'
    staging.mkdir()
    for name in art.PROMOS:
        (staging/name).write_bytes(b'changed')
    before = snapshot(family)
    owner, attr = (shutil,'copyfile') if failure == 'copy' else (art.Path,'replace')
    real = getattr(owner,attr)
    calls = []
    def failing(*args,**kwargs):
        calls.append(True)
        if len(calls)==2:
            raise OSError('disk')
        return real(*args,**kwargs)
    monkeypatch.setattr(owner,attr,failing)
    with pytest.raises(OSError,match='disk'):
        art.publish(staging)
    assert snapshot(family) == before


def test_partial(tmp_path):
    path = tmp_path/'social-preview.png'
    im = Image.new('RGB',(1280,640),'white')
    im.putpixel((0,0),(0,0,0))
    im.save(path)
    with pytest.raises(ValueError,match=path.name):
        art.validate(path,im.size,'RGB')


def test_loaded():
    with pytest.raises(ValueError,match='800'):
        art.loaded_fonts(['400','700'],[])


def test_no_unverified_record(monkeypatch):
    from tools import brand_quality as qa
    monkeypatch.setattr(sys,'argv',['qa'])
    with pytest.raises(SystemExit):
        qa.main()


def test_svg_views():
    from tools import brand_quality as qa
    views = qa.inspect(None)
    assert all(f'{path}/{ground}' in views for path in qa.DRAWINGS for ground in ('light','dark'))


def test_once(family,monkeypatch):
    calls = []
    real = art.Path.read_bytes
    def record(self):
        calls.append(self)
        return real(self)
    monkeypatch.setattr(art.Path,'read_bytes',record)
    art.pending()
    assert len(calls) == len(set(calls))


@pytest.mark.parametrize('name',art.PROMOS)
def test_tagline(family,monkeypatch,name):
    before = snapshot(family)
    monkeypatch.setattr(art,'pending',lambda:[name])
    def omit(browser,html,out,width,height,scale):
        with Image.open(family/name) as im:
            box = (213,447,1067,475) if scale==1 else (220,347,1785,397)
            im.paste(im.getpixel(box[:2]),box)
            im.save(out)
    monkeypatch.setattr(art,'shoot',omit)
    with pytest.raises(ValueError,match='tagline'):
        art.main()
    assert snapshot(family)==before


def test_unseen():
    from tools import brand_quality as qa
    row = {'rgb':'new'}
    with pytest.raises(ValueError,match='unreviewed'):
        qa.decisions({'ico/40/light':row},{'ico/40/light':{'rgb':'old','decision':'keep'}})
    assert 'decision' not in row


def test_capture_swap(tmp_path):
    from tools import brand_quality as qa
    record = json.loads(qa.REPORT.with_name('brand-inspection.json').read_bytes())
    dark = qa.REPORT.with_name('brand-readme-dark.png').read_bytes()
    with pytest.raises(ValueError,match='light'):
        qa.read_capture('light',dark,record['captures'])
