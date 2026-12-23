"""Read the shipped files in isolation and exercise real browser controls."""

import json
import re
import shutil
import sys
from pathlib import Path

import gallery
import pytest
import render
import score
import showcase
from gitfixtures import PACK_TIMEOUT, REPO, git, run_tree
from markdown_it import MarkdownIt
from playwright.sync_api import sync_playwright
from test_brand_hooks import make_repo
from test_polish import draft as draft_fixture
from test_polish import polish, prepare, revise
from test_sheet import floor
from test_validate import SPEC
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
    code, out, err = run_tree(cmd, cwd=root, timeout=PACK_TIMEOUT)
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
    allowed = {(folder / 'icons.html').as_uri()}
    page.on(
        'request',
        lambda r: traffic.append(r.url) if r.url not in allowed and not r.url.startswith('data:') else None,
    )
    page.goto((folder / 'icons.html').as_uri())
    page.wait_for_load_state()
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    return page, traffic


def test_no_card_of_the_gallery_is_pending():
    # A new drawing changes the picture of each icon that it stands next to, so those approvals are due again too.
    page = (REPO / 'site/icons.html').read_text()
    assert 'data-verdict="pending"' not in page
    # Each icon has its card with a verdict, so a card that is gone does not pass for one that is not pending.
    names = {p.stem for p in (REPO / 'icons/src').glob('*.svg') if p.stem.count('.') == 0}
    cards = {re.search(r'alt="(\w+) at 16 pixels"', card)[1]: re.search(r'data-verdict="([\w-]+)"', card)[1]
             for card in page.split('<div class="heading">')[1:]}
    assert names <= cards.keys(), names - cards.keys()
    assert cards['folder_fonts'] == 'finished'


def test_published_artifact(tmp_path, browser):
    import base64

    shutil.copytree(REPO / 'site', tmp_path / 'isolated')
    page, traffic = offline(browser, tmp_path / 'isolated', 1440)
    family = json.loads((REPO / 'design/family.json').read_bytes())
    projects = {entry['name']: entry['address'] for entry in family['links'] + family['programs']}
    readme = browser.new_page(offline=True)
    readme.set_content(MarkdownIt().render((REPO / 'README.md').read_text()))
    navigation = page.get_by_role('navigation', name='Impossible projects', exact=True)
    assert navigation.is_visible()
    for label, url in projects.items():
        links = navigation.get_by_role('link', name=label, exact=True)
        assert any(link.is_visible() and link.get_attribute('href') == url for link in links.all())
        references = readme.get_by_role('link', name=label, exact=True)
        assert any(ref.is_visible() and ref.get_attribute('href') == url for ref in references.all())
    readme.close()
    assets = json.loads((REPO / 'pack/manifest.json').read_bytes())['assets']
    expected = {a['name']: a for a in assets if a['kind'] == 'icon'}
    rows = (REPO / 'docs/icons.md').read_text().split('## App icons\n')[1].split('\n## ')[0]
    labels = {row.split('|')[3].strip(): row.split('|')[1].strip()
              for row in rows.splitlines() if row.startswith('| ') and '| icons/apps/' in row}
    assert set(labels) == {k for k, item in expected.items() if item['source'].startswith('icons/apps/')}
    check_titles(page, labels)
    for key, label in {'app_ftp': 'FTP', 'app_ssh': 'SSH', 'app_newsreader': 'News Reader',
                       'app_remotedesktop': 'Remote Desktop', 'app_stillframe': 'Screenshot'}.items():
        assert page.locator(f'article[data-key="{key}"] h3').inner_text() == label
    keys = page.locator('article').evaluate_all('cards => cards.map(c=>c.dataset.key)')
    previews = {p.stem for p in (REPO / 'icons/drafts').glob('*.svg')}
    assert sorted(keys) == sorted(set(expected) | previews)
    groups = page.locator('article').evaluate_all("""cards => cards.map(c =>
        ['draft','rejected'].includes(c.dataset.state) ? 'Outstanding' :
        c.querySelector('.verdict').textContent)""")
    assert groups == sorted(groups, key=['Outstanding', 'Needs review', 'Pending', 'Finished'].index)
    headings = page.locator('article').evaluate_all(
        "cards => cards.map(c=>c.closest('section').querySelector('h2').textContent)"
    )
    assert all(h.startswith(group) for h, group in zip(headings, groups, strict=True))
    card = page.locator('[data-key=file_default]')
    assert card.locator('img:visible').count() == 18
    assert page.locator('article:has(.pending) .verdict').filter(has_text='Finished').count() == 0
    assert page.locator('header').evaluate('e=>getComputedStyle(e).position') == 'sticky'
    assert gallery.SIZES is render.SIZES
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
    (root / 'pack/manifest.json').write_text(json.dumps({'assets': assets, 'themes': []}))
    guide = root / 'docs/icons.md'
    rows = ''.join(f'| {key.title()} | `{key}.svg` | Test |\n' for key in records)
    guide.write_text(guide.read_text().split('\n## The set\n')[0] + f'\n## The set\n\n| Icon | File | Used for |\n| --- | --- | --- |\n{rows}')
    shutil.copy2(REPO / 'defaults.json', root / 'defaults.json')
    mark = 'identity/png/os_logo_32.png'
    (root / mark).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(REPO / mark, root / mark)


def build(root):
    code, out, err = run_tree([sys.executable, 'tools/gallery.py'], cwd=root, timeout=PACK_TIMEOUT)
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
    write_family(draft, 'other', 'palette:logo.blue.mid')
    assert b'Earlier artwork' in build(draft)
    write_family(draft, 'other', 'palette:logo.blue.dark')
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
        json.dumps({'declined': ['old', '<script>broken()</script>'], 'other': ['Previous reason']})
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
    assert 'T4' in cards.nth(1).text_content()
    assert 'Earlier rejection · old' in cards.first.text_content()
    assert 'Rejected · old' not in cards.first.text_content()
    assert 'OS <shell>, App & Tools' in cards.first.text_content()
    assert 'Rejected · <script>broken()</script>' in cards.first.text_content()
    assert 'Earlier rejection · Previous reason' in cards.last.text_content()
    assert (
        cards.first.locator('ol li').filter(has_text='Distance').locator('strong').text_content()
        == 'Needs review'
    )
    assert page.locator('article script').count() == 0
    for value, label in gallery.VERDICTS.items():
        expected = [
            key for key in order if label in page.locator(f'[data-key={key}] .verdict').all_text_contents()
        ]
        page.select_option('#state', value)
        assert names() == expected
    page.select_option('#state', 'needs-review')
    assert 'declined' in names()
    assert all(t == 'Needs review' for t in cards.locator('.verdict').all_text_contents())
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


def test_changed_batch(draft, monkeypatch):
    fixtures(draft)
    monkeypatch.setattr(gallery, 'ROOT', draft)
    monkeypatch.setattr(gallery.engine, 'ROOT', draft)
    monkeypatch.setattr(render, 'ROOT', draft)
    original = gallery.card

    def edit(*args):
        html = original(*args)
        (draft / 'docs/icons.md').write_text('changed')
        return html

    monkeypatch.setattr(gallery, 'card', edit)
    monkeypatch.setattr(showcase, 'pages', dict)
    with pytest.raises(ValueError, match='changed during'):
        gallery.outputs(SPEC, write_scores=True)
    assert not list((draft / 'build/icons').glob('*.score.json'))


def test_pair_measurements(draft, monkeypatch):
    monkeypatch.setattr(gallery.engine, 'ROOT', draft)
    monkeypatch.setattr(render, 'ROOT', draft)
    calls = []
    original = score.different

    def compare(left, right):
        if len(left) == 256 and len(set(right)) > 1:
            calls.append(1)
        return original(left, right)

    monkeypatch.setattr(score, 'different', compare)
    reports = dict(score.batch(SPEC, ['other', 'sample']))
    assert len(calls) == 2
    for key, report in reports.items():
        assert report == score.compute(key, SPEC, *score.snapshot(key, SPEC))[1]


def test_contrast():
    points = {name: {'status': 'pending'} for name in gallery.polish.POINTS}
    points['contrast'] = {'status': 'fail', 'value': -4}
    verdict, html = gallery.rubric({'points': points, 'rejections': []}, {}, '', 'generated')
    assert verdict == 'needs-review' and 'Needs review' in html
    assert 'Awaiting visual review' in html and 'Too few contrasting pixels' in html
    points['contrast'] = {'status': 'pass', 'value': 1}
    verdict, _ = gallery.rubric({'points': points, 'rejections': []}, {}, '', 'generated')
    assert verdict == 'pending'


def test_failure_before_finished(draft, browser):
    from test_sheet import write_family

    # Matching packed siblings fail distance while the distinct subject passes.
    write_family(draft, 'twin', 'palette:logo.blue.dark')
    prepare(draft, fail=None)
    polish(draft)
    write_family(draft, 'sample', 'palette:logo.blue.mid')
    (draft / 'docs/icons.md').write_text(
        (draft / 'docs/icons.md').read_text().replace('| sample | sample.svg | T1 | 2026-12-14 |\n', '')
    )
    fixtures(draft)
    build(draft)
    page, traffic = offline(browser, draft / 'site', 1440)
    assert page.locator('article:visible').evaluate_all('cards => cards.map(c=>c.dataset.key)') == [
        'other',
        'twin',
        'sample',
    ]
    assert page.locator('article:visible .verdict').all_text_contents() == [
        'Needs review',
        'Needs review',
        'Finished',
    ]
    assert page.locator('h2:visible').all_text_contents() == ['Needs review · System 2', 'Finished · System 1']
    assert not traffic


def test_stale_membership_before_scoring(monkeypatch):
    read = gallery.reconcile.read
    page = read(REPO, 'site/icons.html')
    def unexpected(*args):
        pytest.fail('scoring started for an incomplete gallery')
    monkeypatch.setattr(gallery.score, 'batch', unexpected)
    start = page.index(b'<article data-key="app_mail"')
    stop = page.index(b'</article>', start) + len(b'</article>')
    for stale in (page[:start] + page[stop:], page + page[start:stop]):
        def staged(root, path, stale=stale):
            return stale if str(path) == 'site/icons.html' else read(root, path)
        monkeypatch.setattr(gallery.reconcile, 'read', staged)
        with pytest.raises(ValueError, match='stale icon gallery'):
            gallery.verify(SPEC, {})


def test_release_previous_page_before_scoring(monkeypatch):
    import weakref

    class Page(bytearray):
        pass

    read = gallery.reconcile.read
    pages = []
    def tracked(root, path):
        data = read(root, path)
        if str(path) == 'site/icons.html':
            data = Page(data)
            pages.append(weakref.ref(data))
        return data
    def scored(*args, pictures):
        assert pictures == {}
        assert pages and all(ref() is None for ref in pages)
        raise StopIteration
    monkeypatch.setattr(gallery.reconcile, 'read', tracked)
    monkeypatch.setattr(gallery.score, 'batch', scored)
    with pytest.raises(StopIteration):
        gallery.verify(SPEC, {})


def check_titles(page, labels):
    titles = page.locator('article').evaluate_all("""(cards, labels) => {
        const result = {};
        for (const card of cards) {
            const key = card.dataset.key;
            if (!Object.hasOwn(labels, key)) continue;
            const headings = card.querySelectorAll('h3');
            if (headings.length !== 1 || Object.hasOwn(result, key)) return null;
            const heading = headings[0];
            if (!heading.checkVisibility({opacityProperty:true, visibilityProperty:true})
                || !heading.offsetWidth || !heading.offsetHeight) return null;
            result[key] = heading.innerText;
        }
        return result;
    }""", labels)
    assert titles == labels


def test_preview_and_hidden_titles(browser):
    page = browser.new_page(offline=True)
    page.set_content('<article data-key="app_imprint"><h3>Image Writer</h3></article>'
                     '<article data-key="app_example"><h3>Preview</h3></article>')
    labels = {'app_imprint': 'Image Writer'}
    check_titles(page, labels)
    card = page.locator('[data-key=app_imprint]')
    for html in ['<h3 hidden>Image Writer</h3>', '<h3 style="opacity:0">Image Writer</h3>',
                 '<h3>Imprint</h3>', '<h3>Image Writer</h3><h3>Image Writer</h3>']:
        card.evaluate('(e, html) => e.innerHTML = html', html)
        with pytest.raises(AssertionError):
            check_titles(page, labels)
