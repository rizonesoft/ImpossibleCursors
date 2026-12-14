"""Read the shipped files in isolation and exercise real browser controls."""

import json
import shutil
import sys
from pathlib import Path

import gallery
import pytest
from gitfixtures import REPO, git, run_tree
from playwright.sync_api import sync_playwright
from test_brand_hooks import make_repo
from test_polish import draft as draft_fixture
from test_polish import polish, prepare, revise
from test_sheet import floor
from test_validate import repo as source_tree

draft = draft_fixture
repo = source_tree


def test_stale_index(tmp_path):
    root = make_repo(tmp_path, REPO)
    site = root / 'site'
    page = site / 'icons.html'
    good = page.read_bytes()
    page.write_bytes(good.replace(b'<article ', b'<removed ', 1))
    git(root, 'add', 'site')
    page.write_bytes(good)
    cmd = [sys.executable, 'tools/check.py', '--staged']
    code, out, err = run_tree(cmd, cwd=root, timeout=110)
    assert code == 1 and 'stale icon gallery' in err, (out, err)
    assert page.read_bytes() == good


@pytest.fixture
def browser():
    with sync_playwright() as api:
        instance = api.chromium.launch()
        try:
            yield instance
        finally:
            instance.close()


def offline(browser, folder, width):
    page = browser.new_page(viewport={'width': width, 'height': 900}, offline=True)
    traffic = []
    page.on('request', lambda r: traffic.append(r.url) if not r.url.startswith(('file:', 'data:')) else None)
    page.goto((folder / 'index.html').as_uri())
    page.wait_for_url('**/icons.html')
    page.wait_for_load_state()
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    return page, traffic


def test_published_artifact(tmp_path, browser):
    import base64

    shutil.copytree(REPO / 'site', tmp_path / 'isolated')
    page, traffic = offline(browser, tmp_path / 'isolated', 1440)
    assets = json.loads((REPO / 'pack/manifest.json').read_bytes())['assets']
    expected = {a['name']: a for a in assets if a['kind'] == 'icon'}
    keys = page.locator('article').evaluate_all('cards => cards.map(c=>c.dataset.key)')
    previews = {p.stem for p in (REPO / 'icons/drafts').glob('*.svg')}
    assert sorted(keys) == sorted(set(expected) | previews)
    card = page.locator('[data-key=file_default]')
    assert card.locator('.verdict').text_content() == 'Needs review'
    assert 'Needs review' in card.locator('summary').last.text_content()
    assert card.locator('img:visible').count() == 18
    assert 'Too few contrasting pixels' in card.text_content()
    assert 'Awaiting visual review' in card.text_content()
    assert page.locator('.verdict').filter(has_text='Finished').count() > 0
    page.evaluate('document.querySelectorAll("details").forEach(d=>d.open=true)')
    page.evaluate('Promise.all([...document.images].map(i=>i.decode()))')
    data = page.locator('article .tile img').evaluate_all("""imgs => imgs.map(img => [
        img.closest('article').dataset.key, img.closest('.tile').className, img.naturalWidth,
        img.naturalHeight, img.clientWidth, img.clientHeight, img.getAttribute('src')
    ])""")
    seen = set()
    for key, ground, n, h, w, displayed, src in data:
        assert n == h == w == displayed and src.startswith('data:image/png;base64,')
        assert (key, ground, n) not in seen
        seen.add((key, ground, n))
        if key in expected:
            stem = Path(expected[key]['source']).stem
            assert base64.b64decode(src.split(',')[1]) == (REPO / f'icons/color/{n}/{stem}.png').read_bytes()
    assert seen == {(k, 'tile ' + g, n) for k in keys for g in ('light', 'dark') for n in gallery.SIZES}
    assert page.locator('article[data-key=file_default] .extra').is_visible()
    page.locator('#search').fill('file_default')
    assert page.locator('article:visible').count() == 1
    assert not traffic


def fixtures(root):
    from PIL import Image

    records = json.loads((root / 'icons/status.json').read_bytes())
    assets = []
    for key, row in records.items():
        assets.append(dict(kind='icon', name=key, source=f'icons/src/{key}.svg', sizes=gallery.SIZES, **row))
        for size in gallery.SIZES:
            png = root / f'icons/color/{size}/{key}.png'
            png.parent.mkdir(parents=True, exist_ok=True)
            Image.new('RGBA', (size, size), 'blue').save(png)
    (root / 'pack').mkdir(exist_ok=True)
    (root / 'pack/manifest.json').write_text(json.dumps({'assets': assets}))
    mark = 'identity/png/os_logo_32.png'
    (root / mark).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(REPO / mark, root / mark)


def build(root):
    code, out, err = run_tree([sys.executable, 'tools/gallery.py'], cwd=root, timeout=120)
    assert code == 0, (out, err)
    return (root / 'site/icons.html').read_bytes()


def test_review_states(draft, browser):
    from test_sheet import write_family

    prepare(draft, fail='light')
    polish(draft)
    fixtures(draft)
    original = (draft / 'build/icons/sample.score.json').read_bytes()
    assert b'Inspected light at native size' in build(draft)
    assert original == (draft / 'build/icons/sample.score.json').read_bytes()
    page, traffic = offline(browser, draft / 'site', 375)
    light = page.locator('[data-key=sample] ol li').filter(has_text='Inspected light')
    assert light.locator('strong').text_content() == 'Needs review'
    assert not traffic
    revise(draft, 1)
    assert b'Earlier artwork' in build(draft)
    page.reload()
    assert (
        page.locator('[data-key=sample] ol li')
        .filter(has_text='Light')
        .filter(has_text='Awaiting visual review')
        .locator('strong')
        .text_content()
        == 'Pending'
    )
    floor(draft, 'preview')
    write_family(draft, 'declined', 'palette:logo.blue.dark', category='folder', status='draft')
    file = draft / 'icons/status.json'
    records = json.loads(file.read_bytes())
    records['declined']['requested_by'] = ['OS <shell>', 'App & Tools']
    file.write_text(json.dumps(records))
    guide = draft / 'docs/icons.md'
    guide.write_text(
        guide.read_text().replace(
            '| sample | sample.svg',
            '| declined | declined.svg | T3 | 2026-12-14 |\n'
            '| preview | preview.svg | T4 | 2026-12-14 |\n| sample | sample.svg',
        )
    )
    (draft / 'icons/rejections.json').write_text(
        json.dumps({'declined': ['<script>broken()</script>'], 'other': ['Previous reason']})
    )
    fixtures(draft)
    build(draft)
    page.reload()
    cards = page.locator('article:visible')
    order = ['declined', 'preview', 'sample', 'other']

    def names():
        return cards.evaluate_all('cs => cs.map(c=>c.dataset.key)')

    assert names() == order
    assert cards.locator('.badge').all_text_contents() == ['Rejected', 'Draft', 'Draft', 'Hand-authored']
    assert 'Unpublished preview' in cards.nth(1).text_content()
    assert 'OS <shell>, App & Tools' in cards.first.text_content()
    assert 'Rejected · <script>broken()</script>' in cards.first.text_content()
    assert 'Earlier rejection · Previous reason' in cards.last.text_content()
    assert (
        cards.first.locator('ol li').filter(has_text='Distance').locator('strong').text_content()
        == 'Needs review'
    )
    assert page.locator('article script').count() == 0
    for state in ['', *gallery.STATES]:
        page.select_option('#state', state)
        for category in ['', *gallery.GROUPS]:
            page.select_option('#category', category)
            states = ['rejected', 'draft', 'draft', 'hand-authored']
            assert names() == [
                key
                for key, badge in zip(order, states, strict=True)
                if state in ('', badge) and category in ('', 'folder' if key == 'declined' else 'system')
            ]
    assert page.locator('#empty').is_visible()
    assert 'Apps' in page.locator('#empty').text_content()
    assert cards.count() == 0
    page.locator('#empty button').focus()
    page.keyboard.press('Enter')
    page.wait_for_selector('article:visible')
    assert names() == order and not traffic
    for ext in ['svg', 'json']:
        (draft / f'icons/drafts/preview.{ext}').unlink()
    write_family(draft, 'preview', 'palette:logo.blue.dark', status='draft')
    fixtures(draft)
    build(draft)
    page.reload()
    assert names() == order
    assert 'Unpublished preview' not in cards.nth(1).text_content()


def test_site_membership(tmp_path, monkeypatch):
    monkeypatch.setattr(gallery, 'ROOT', tmp_path)
    monkeypatch.setattr(
        gallery, 'outputs', lambda *args, **kwargs: {'site/icons.html': b'card', 'site/index.html': b'link'}
    )
    site = tmp_path / 'site'
    site.mkdir()
    (site / 'icons.html').write_bytes(b'card')
    with pytest.raises(ValueError, match='stale icon gallery'):
        gallery.verify({}, {})
    (site / 'index.html').write_bytes(b'link')
    gallery.verify({}, {})
    (site / 'unexpected').touch()
    with pytest.raises(ValueError, match='stale icon gallery'):
        gallery.verify({}, {})
