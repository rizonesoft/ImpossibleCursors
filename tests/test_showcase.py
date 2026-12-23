"""The website: every asset has one card, and the desktop works by mouse, touch and keyboard."""
import functools
from hashlib import sha256
import http.server
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
from urllib.parse import quote

from PIL import Image
import pytest
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import showcase

ROOT = showcase.ROOT
FOUND = showcase.assets()
MANIFEST = json.loads((ROOT / 'pack/manifest.json').read_bytes())['assets']
ONE = {'icon': 'icon-folder_music', 'cursor': 'cursor-mac-wait', 'wallpaper': 'wallpaper-silk-dark', 'identity': 'identity-logo-svg'}
WIDE = dict(viewport=dict(width=1440, height=900))


@pytest.fixture(scope='session')
def site(tmp_path_factory):
    """The website as pages.yml makes it, behind a server of this computer."""
    folder = tmp_path_factory.mktemp('site') / 'out'
    showcase.main(['--out', str(folder)])

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *_):
            pass
    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=str(folder)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield folder, f'http://127.0.0.1:{server.server_port}/'
    server.shutdown()


@pytest.fixture(scope='module')
def chromium():
    with sync_playwright() as api:
        browser = api.chromium.launch()
        yield browser
        browser.close()


@pytest.fixture
def visit(site, chromium):
    """Open a page. A script error, a missing file and a request to another host each fail the test."""
    opened, faults = [], []

    def go(path='', storage='', **options):
        context = chromium.new_context(**(WIDE | options))
        if storage:
            context.add_init_script(storage)
        opened.append(context)
        page = context.new_page()
        page.asked = []
        page.on('request', lambda r: page.asked.append(r.url) if not r.url.startswith('data:') else None)
        page.on('pageerror', lambda e: faults.append(str(e)))
        page.on('response', lambda r: faults.append(f'{r.status} {r.url}') if r.status >= 400 else None)
        page.goto(site[1] + path)
        page.wait_for_load_state('networkidle')
        return page
    yield go
    asked = [url for context in opened for page in context.pages for url in page.asked]
    for context in opened:
        context.close()
    assert not faults
    assert all(url.startswith(site[1]) for url in asked)


def test_the_pages_are_made_from_their_sources():
    showcase.main(['--check'])


@pytest.mark.parametrize('name', showcase.PAGES)
def test_each_asset_has_one_card(name):
    cards = re.findall(r'<li id="[^"]+" class="[^"]+" data-kind="([^"]+)" data-group="([^"]+)".*?<code>([^<]+)</code>', (ROOT / 'site' / name).read_text())
    assert sorted((k, g if k == 'cursor' else '', n) for k, g, n in cards) == sorted((a['kind'], a.get('theme', ''), a['name']) for a in MANIFEST)


@pytest.mark.parametrize('change', [lambda found: found[1:], lambda found: [*found, dict(found[0], address='icon-more')]])
def test_a_missing_and_an_extra_card_stop_the_run(change):
    with pytest.raises(ValueError, match='the cards are not the assets'):
        showcase.pages(change(FOUND))


def test_an_old_page_is_named(tmp_path, monkeypatch):
    folder = tmp_path / 'site'
    folder.mkdir()
    for name in showcase.PAGES:
        shutil.copyfile(ROOT / 'site' / name, folder / name)
    (folder / 'assets.html').write_text('old')
    pages = showcase.pages()
    monkeypatch.setattr(showcase, 'pages', lambda _: pages)
    monkeypatch.setattr(showcase, 'assets', lambda: FOUND)
    monkeypatch.setattr(showcase, 'ROOT', tmp_path)
    with pytest.raises(SystemExit, match='stale website: assets.html;'):
        showcase.main(['--check'])


def test_a_source_that_is_not_the_one_of_the_manifest_stops_the_copy(tmp_path):
    with pytest.raises(ValueError, match='is not the file of the manifest'):
        showcase.copy(tmp_path / 'out', [dict(FOUND[0], sha256='0' * 64)])


def test_a_stopped_copy_leaves_no_website(tmp_path, monkeypatch):
    def full(*_):
        raise OSError(28, 'No space left on device')
    monkeypatch.setattr(showcase, 'copy', full)
    with pytest.raises(OSError):
        showcase.main(['--out', str(tmp_path / 'out')])
    assert not list(tmp_path.iterdir())
    (tmp_path / 'out').mkdir()
    with pytest.raises(SystemExit, match='exists'):
        showcase.main(['--out', str(tmp_path / 'out')])


@pytest.fixture
def old_site(tmp_path, monkeypatch):
    """A website with old pages, and a tool that makes new ones."""
    (tmp_path / 'site').mkdir()
    for name in (*showcase.PAGES, 'icons.html'):
        (tmp_path / 'site' / name).write_text('old')
    monkeypatch.setattr(showcase, 'assets', lambda: FOUND)
    monkeypatch.setattr(showcase, 'pages', lambda _: dict.fromkeys(showcase.PAGES, 'new'))
    monkeypatch.setattr(showcase, 'ROOT', tmp_path)
    return lambda: {path.name: path.read_text() for path in (tmp_path / 'site').iterdir()}


def test_the_pages_become_new_together(old_site, tmp_path):
    showcase.main([])
    assert old_site() == dict.fromkeys(showcase.PAGES, 'new') | {'icons.html': 'old'} and not list((tmp_path / 'build').iterdir())


@pytest.mark.parametrize('where', ['Path.write_bytes', 'shutil.copytree', 'ctypes.CDLL'])
@pytest.mark.parametrize('stop', [OSError, KeyboardInterrupt])
def test_a_run_that_stops_leaves_every_page_old(old_site, tmp_path, monkeypatch, where, stop):
    monkeypatch.setattr(f'showcase.{where}', lambda *_, **__: (_ for _ in ()).throw(stop()))
    with pytest.raises(stop):
        showcase.main([])
    assert old_site() == dict.fromkeys((*showcase.PAGES, 'icons.html'), 'old') and not list((tmp_path / 'build').iterdir())


def test_a_killed_run_never_shows_two_versions(old_site, tmp_path):
    """The process ends without any clean-up right before and right after the one step that shows the pages."""
    code = f"""import os, sys
from pathlib import Path
sys.path.insert(0, {str(ROOT / 'tools')!r})
import showcase
showcase.ROOT = Path({str(tmp_path)!r})
real = showcase.ctypes.CDLL(None, use_errno=True)
class Libc:
    def renameat2(self, *arguments):
        if sys.argv[1] == 'after': real.renameat2(*arguments)
        os._exit(9)
showcase.ctypes.CDLL = lambda *_, **__: Libc()
showcase.publish(showcase.ROOT / 'site', dict.fromkeys(showcase.PAGES, b'new'))"""
    for when, text in (('before', 'old'), ('after', 'new')):
        assert subprocess.run([sys.executable, '-c', code, when]).returncode == 9
        assert {old_site()[name] for name in showcase.PAGES} == {text}
        assert len(list((tmp_path / 'build').iterdir())) == 1  # nothing was left to clean up, and each run takes away what the last one left
    showcase.main([])
    assert not list((tmp_path / 'build').iterdir())


def test_a_refused_exchange_is_told(old_site, monkeypatch, tmp_path):
    monkeypatch.setattr(showcase.shutil, 'copytree', lambda *_: Path(_[1]).mkdir())
    monkeypatch.setattr(showcase.os, 'fsencode', lambda _: b'/nowhere')
    with pytest.raises(OSError, match='did not get its new pages'):
        showcase.main([])


def test_an_icon_has_the_name_of_the_catalogue():
    titles = {a['name']: a['title'] for a in FOUND if a['kind'] == 'icon'}
    assert [titles[name] for name in ('folder_closed', 'folder_desktop', 'obbrowse', 'exe_default', 'app_diskmap')] == ['Folder', 'Desktop', 'ObBrowse', 'Application', 'Disk Map']


def test_a_small_picture_opens_its_original():
    for asset in FOUND:
        if asset['kind'] in ('wallpaper', 'identity'):
            assert re.search(rf'<a class="art[^>]*href="pack/{re.escape(asset["source"])}"[^>]*><img', showcase.card(asset)), asset['name']


def test_every_link_of_a_card_gives_the_file_of_the_manifest(site):
    text = (site[0] / 'assets.html').read_text()
    cards = dict(re.findall(r'<li id="([^"]+)"(.*?)</li>', text))
    licences = {theme['name']: theme['licence'] for theme in json.loads((ROOT / 'pack/manifest.json').read_bytes())['themes']}
    for asset in FOUND:
        links = re.findall(r'href="(pack/[^"]+)"', cards[asset['address']])
        assert f'pack/{asset["source"]}' in links
        assert links[-1] == 'pack/' + licences.get(asset.get('theme'), 'LICENSE')
        assert sha256((site[0] / 'pack' / asset['source']).read_bytes()).hexdigest() == asset['sha256']
        for link in links:
            assert (site[0] / link).read_bytes() == (ROOT / link.removeprefix('pack/')).read_bytes()


@pytest.mark.parametrize('path', ['', 'assets.html'])
@pytest.mark.parametrize('kind', ONE)
def test_an_address_opens_its_card(visit, path, kind):
    page = visit(f'{path}#{ONE[kind]}')
    page.wait_for_function('id => document.activeElement.id === id', arg=ONE[kind])
    assert page.locator('#' + ONE[kind]).evaluate('e => { const b = e.getBoundingClientRect(); return b.top >= 0 && b.bottom <= innerHeight }')
    assert page.locator(f'#{ONE[kind]} img').first.evaluate('async i => { await i.decode(); return i.naturalWidth > 0 }')


def test_a_card_stays_in_view_when_the_ones_above_it_get_their_height(visit):
    """Safari does not hold the place of a page whose content grows above it, so the page does it."""
    page = visit('assets.html')
    page.add_style_tag(content='* { overflow-anchor: none }')
    page.evaluate('''() => { location.hash = "identity-logo-svg"
        requestAnimationFrame(() => requestAnimationFrame(() => document.querySelector("#list").style.paddingTop = "900px")) }''')
    page.wait_for_timeout(1000)
    assert page.locator('#identity-logo-svg').evaluate('e => { const b = e.getBoundingClientRect(); return b.top >= 0 && b.bottom <= innerHeight }')
    page.mouse.move(400, 400)
    page.mouse.wheel(0, -4000)
    page.wait_for_function('document.querySelector("#identity-logo-svg").getBoundingClientRect().top > innerHeight')


def test_an_address_behind_a_filter_opens_too(visit):
    page = visit('assets.html?q=silk#icon-folder_music')
    page.wait_for_function('document.activeElement.id === "icon-folder_music"')


@pytest.mark.parametrize('path', ['', 'assets.html'])
def test_what_a_visitor_brings_stays_text(visit, path):
    text = '<img src=x onerror=document.title=1>'
    page = visit(f'{path}?q={quote(text)}&kind={quote(text)}&theme=constructor#%E0%A4%A')
    assert page.locator('#empty p').text_content().startswith(f'"{text}"') and page.locator('#kind').input_value() == ''
    for saved in (dict(look=text, wallpaper=text, cursors='constructor'), 5, None, [text]):
        page.evaluate('saved => localStorage.setItem("impossible-brand", JSON.stringify(saved))', saved)
        page.reload()
        page.wait_for_load_state('networkidle')
        assert page.locator('#look').get_attribute('aria-pressed') == 'false'
    if not path:
        assert page.locator('.wall').evaluate('i => i.currentSrc').endswith('/silk-light-1600.webp')
        page.locator('[data-start]').click()
        page.keyboard.type(text)
        assert window(page, 'Start').locator('h2').text_content() == 'Nothing has that name'
    assert page.locator('img[src=x]').count() == 0


@pytest.mark.parametrize('saved', ['{', '5', '{"cursors":{"toString":null},"look":{"toString":null},"wallpaper":{"toString":null}}'])
def test_a_choice_replaces_a_saved_text_that_is_none(visit, saved):
    page = visit()
    page.evaluate('saved => localStorage.setItem("impossible-brand", saved)', saved)
    page.reload()
    page.locator('#look').click()
    page.get_by_role('button', name='Personalise').last.click()
    window(page, 'Personalise').get_by_text('Mac', exact=True).click()
    page.reload()
    assert page.locator('html').get_attribute('data-look') == 'dark'
    assert page.evaluate('getComputedStyle(document.querySelector("#desk")).cursor').count('/mac/') == 2


@pytest.mark.parametrize('query', ['kind=wallpaper&theme=unknown', 'kind=unknown&theme=mac', 'kind=unknown', 'theme=unknown'])
def test_a_wrong_value_in_the_address_shows_the_whole_list(visit, query):
    assert visit(f'assets.html?{query}').locator('li[data-kind]:visible').count() == len(MANIFEST)


@pytest.mark.parametrize('path', ['', 'assets.html'])
def test_it_works_without_storage(visit, path):
    page = visit(path, storage='Object.defineProperty(window, "localStorage", { get() { throw new DOMException("no", "SecurityError") } })')
    page.locator('#look').click()
    assert page.locator('html').get_attribute('data-look') == 'dark'
    assert page.locator('li[data-kind]').count() == len(MANIFEST)


def test_the_look_goes_back_to_the_system(visit):
    page = visit('assets.html')
    pressed = lambda: page.locator('#look').get_attribute('aria-pressed')
    page.locator('#look').click()
    page.emulate_media(color_scheme='dark')
    page.emulate_media(color_scheme='light')
    assert pressed() == 'true'
    page.locator('#look').click()
    page.reload()
    page.emulate_media(color_scheme='dark')
    page.wait_for_function('document.querySelector("#look").getAttribute("aria-pressed") === "true"')
    page.emulate_media(color_scheme='light')
    page.wait_for_function('document.querySelector("#look").getAttribute("aria-pressed") === "false"')


@pytest.mark.parametrize('path', ['', 'assets.html'])
def test_search_and_filters(visit, path):
    page = visit(path)
    shown = page.locator('li[data-kind]:visible')
    for word, found in (('folder music', ['icon-folder_music']), ('minesweeper', ['icon-app_minesweeper', *sorted(a['address'] for a in FOUND if a['kind'] == 'identity' and 'minesweeper' in a['name'])]),
                        ('zoom in', [f'cursor-{theme}-zoom-in' for theme in showcase.THEMES]), ('tideglass light', ['wallpaper-tideglass-light'])):
        page.locator('#q').fill(word)
        assert sorted(shown.evaluate_all('cards => cards.map(card => card.id)')) == sorted(found), word
    page.locator('#q').fill('')
    page.locator('#theme').select_option('mac')
    mac = sum(a.get('theme') == 'mac' for a in MANIFEST)
    assert (page.locator('#kind').input_value(), shown.count(), page.locator('output').text_content()) == ('cursor', mac, f'{mac} assets')
    assert shown.evaluate_all('cards => [...new Set(cards.map(card => card.dataset.group))]') == ['mac']
    page.reload()
    assert shown.count() == mac and page.url.endswith('?kind=cursor&theme=mac')
    page.locator('#kind').select_option('wallpaper')
    assert (page.locator('#theme').input_value(), shown.count()) == ('', sum(a['kind'] == 'wallpaper' for a in MANIFEST))
    page.locator('#q').fill('no such thing')
    assert shown.count() == 0 and page.locator('#empty p').text_content().startswith('"no such thing" is not in Wallpapers.')
    assert page.locator('#filters [type=reset]').is_enabled()
    page.get_by_role('button', name='Clear the search').click()
    page.wait_for_function(f'document.querySelector("output").textContent === "{len(MANIFEST):,} assets"')
    assert shown.count() == len(MANIFEST) and page.evaluate('document.activeElement.id') == 'q'
    assert page.locator('#filters [type=reset]').is_disabled()


@pytest.mark.parametrize('path', ['', 'assets.html'])
@pytest.mark.parametrize('theme', ['light', 'dark'])
@pytest.mark.parametrize('width', [320, 768, 1440])
def test_it_fits_and_reads(visit, path, theme, width):
    page = visit(path, viewport=dict(width=width, height=800), color_scheme=theme)
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    contrast = page.locator('h1').evaluate('''e => {
        const light = colour => { const [r, g, b] = colour.match(/[\\d.]+/g).map(v => (v /= 255) <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4); return .2126 * r + .7152 * g + .0722 * b }
        const [a, b] = [getComputedStyle(e).color, getComputedStyle(document.body).backgroundColor].map(light).sort((a, b) => b - a)
        return (a + .05) / (b + .05)}''')
    assert contrast > 7
    background = page.evaluate('getComputedStyle(document.body).backgroundColor')
    page.locator('#look').click()
    assert page.evaluate('getComputedStyle(document.body).backgroundColor') != background
    page.reload()
    assert page.evaluate('getComputedStyle(document.body).backgroundColor') != background


@pytest.mark.parametrize('path', ['', 'assets.html'])
def test_each_control_has_a_name(visit, path):
    page = visit(path)
    unnamed = page.evaluate('''() => [...document.querySelectorAll("a, button, input, select")].filter(e =>
        !(e.getAttribute("aria-label") || (e.matches("input, select") ? [...e.labels].some(label => [...label.childNodes].some(n => n.nodeType === 3 && n.data.trim())) : e.textContent.trim()))).map(e => e.outerHTML)''')
    assert unnamed == []
    assert page.evaluate('[...document.querySelectorAll("img")].every(i => i.hasAttribute("alt"))')


SEEN = '''() => [...document.querySelectorAll("li[data-kind]")].filter(card => {
        const all = card.getBoundingClientRect(), links = [...card.querySelectorAll(".take a")];
        if (all.top < 0 || all.bottom > innerHeight || all.width < 100 || all.height < 100 || links.length !== 2) return false;
        return links.every(link => {
            const box = link.getBoundingClientRect();
            return box.width >= 15 && box.height >= 15 && box.left >= all.left && box.right <= all.right && box.top >= all.top && box.bottom <= all.bottom &&
                link.checkVisibility({visibilityProperty: true, opacityProperty: true, contentVisibilityAuto: true});
        });
    }).map(card => card.id)'''


@pytest.mark.parametrize('path', ['', 'assets.html'])
def test_the_list_works_without_javascript(visit, path):
    page = visit(path, java_script_enabled=False)
    assert page.locator('li[data-kind]').count() == len(MANIFEST) and not page.locator('#filters').is_visible()
    # The visitor scrolls down. Each card that comes into view has its size and both of its links theirs, inside the card.
    lost, bottom = {asset['address'] for asset in FOUND}, page.evaluate('document.documentElement.scrollHeight')
    step = page.viewport_size['height'] // 2
    for top in range(0, 10 * bottom, step):
        page.evaluate('top => scrollTo(0, top)', top)
        page.screenshot()  # draws what came into view, as the visitor's browser does
        lost -= set(page.evaluate(SEEN))
        if top >= page.evaluate('document.documentElement.scrollHeight'):  # it grows while cards get their true size
            break
    assert not lost
    if not path:
        assert page.locator('.wall').is_visible() and page.locator('#desk p').is_visible()


@pytest.mark.parametrize('phone', [False, True])
def test_the_first_view_of_the_list_asks_for_no_wallpaper(visit, phone):
    page = visit('assets.html', **(dict(viewport=dict(width=390, height=844), has_touch=True, is_mobile=True) if phone else {}))
    assert not [url for url in page.asked if 'wallpapers/' in url]


def test_the_list_by_keyboard(visit):
    page = visit('assets.html')
    held = lambda: page.evaluate('document.activeElement.id || document.activeElement.textContent.trim()')

    def reach(name):
        for _ in range(40):
            if held() == name:
                return
            page.keyboard.press('Tab')
        raise AssertionError(f'{name} is not reached, {held()} is')
    reach('q')
    page.keyboard.type('silk')
    reach('kind')
    page.keyboard.type('Wall')
    assert page.locator('li[data-kind]:visible').evaluate_all('all => all.map(e => e.id)') == ['wallpaper-silk-dark', 'wallpaper-silk-light']
    reach('JPEG of Silk dark')
    with page.expect_download() as taken:
        page.keyboard.press('Enter')
    assert sha256(Path(taken.value.path()).read_bytes()).hexdigest() == next(a['sha256'] for a in MANIFEST if a['name'] == 'silk-dark')
    page.keyboard.press('Shift+Tab')
    for _ in range(40):
        if held() == 'Reset':
            break
        page.keyboard.press('Shift+Tab')
    page.keyboard.press('Enter')
    page.wait_for_function('document.activeElement.id === "q"')
    assert page.locator('li[data-kind]:visible').count() == len(MANIFEST)


def test_the_list_by_touch(visit):
    page = visit('assets.html', viewport=dict(width=390, height=844), has_touch=True, is_mobile=True)
    # The menu that a phone opens for a select is its own, outside the page: the tap has to open it, and it gives the choice.
    every = page.locator('li[data-kind]:visible').count()
    for field, value in (('#kind', 'cursor'), ('#theme', 'mac')):
        page.locator(field).tap()
        assert page.locator(f'{field}:open').count() == 1
        page.keyboard.press('Escape')
        assert page.locator(f'{field}:open').count() == 0
        page.locator(field).select_option(value)
        assert 0 < page.locator('li[data-kind]:visible').count() < every
        every = page.locator('li[data-kind]:visible').count()
    with page.expect_download() as taken:
        page.locator('li[data-kind]:visible .take a').first.tap()
    assert sha256(Path(taken.value.path()).read_bytes()).hexdigest() in {a['sha256'] for a in MANIFEST if a['kind'] == 'cursor' and a['theme'] == 'mac'}
    page.get_by_role('button', name='Reset').tap()
    page.locator('#q').tap()
    page.keyboard.type('folder music')
    card = page.locator('li[data-kind]:visible')
    assert card.count() == 1
    with page.expect_download() as taken:
        card.get_by_role('link', name='SVG of Music', exact=True).tap()
    assert sha256(Path(taken.value.path()).read_bytes()).hexdigest() == next(a['sha256'] for a in MANIFEST if a['name'] == 'folder_music')
    page.get_by_role('button', name='Reset').tap()
    page.wait_for_function(f'document.querySelectorAll("li[data-kind]:not([hidden])").length === {len(MANIFEST)}')


def test_the_first_view_is_light(visit):
    page = visit()
    walls = [url for url in page.asked if 'wallpapers/' in url and not re.search(r'-(light|dark)\.webp$', url)]
    assert len(walls) == 1 and walls[0].endswith('silk-light-1600.webp')
    assert len(page.asked) < 120
    pictures = [url.split('/previews/')[1] for url in page.asked if '/previews/' in url]  # one loads when it comes near, its copy too
    assert sorted(pictures) == ['wallpapers/silk-light-1600.webp', *(f'windows-11/{role}.png' for role in ('default', 'move', 'pointer', 'se-resize'))]


def window(page, name):
    return page.get_by_role('dialog', name=name)


def test_each_wallpaper_and_look_can_be_chosen_and_is_kept(visit):
    page = visit()
    page.get_by_role('button', name='Personalise').last.click()
    pairs = sorted({a['name'].rsplit('-', 1)[0] for a in MANIFEST if a['kind'] == 'wallpaper'})
    assert sorted(window(page, 'Personalise').locator('[name=wallpaper]').evaluate_all('all => all.map(i => i.value)')) == pairs
    for look in ('Dark', 'Light'):
        window(page, 'Personalise').get_by_text(look, exact=True).click()
        for pair in pairs:
            window(page, 'Personalise').get_by_text(pair.capitalize(), exact=True).click()
            page.wait_for_function('part => document.querySelector(".wall").currentSrc.includes(part)', arg=f'/{pair}-{look.lower()}')
    page.reload()
    page.wait_for_function('part => document.querySelector(".wall").currentSrc.includes(part)', arg=f'/{pairs[-1]}-light')


@pytest.mark.parametrize('theme', showcase.THEMES)
def test_each_cursor_role_has_a_pad_with_its_own_click_point(visit, site, theme):
    page = visit()
    page.locator('.taskbar').get_by_role('button', name='Cursors').click()
    pads = window(page, 'Cursors')
    pads.get_by_text(showcase.THEMES[theme], exact=True).click()
    found = pads.locator('[data-role]').evaluate_all('all => all.map(e => [e.dataset.role, getComputedStyle(e).cursor, "moves" in e.dataset])')
    roles = {a['name']: showcase.frames(a) for a in FOUND if a.get('theme') == theme}
    assert [role for role, _, _ in found] == sorted(roles)
    for role, cursor, moves in found:
        assert f'/{theme}/{role}.png' in cursor and f'/{theme}/{role}-64.png' in cursor
        assert f' {roles[role][0].x} {roles[role][0].y}, ' in cursor
        assert moves == (len(roles[role]) > 1)
    wait = pads.locator('[data-role=wait]')
    wait.scroll_into_view_if_needed()
    wait.hover()
    assert page.locator('#moving').get_attribute('src').endswith(f'{theme}/wait.webp') and page.locator('#moving').is_visible()
    with Image.open(site[0] / f'pack/previews/{theme}/wait.webp') as moving:
        assert moving.n_frames == len(roles['wait']) > 1


def test_nothing_moves_when_less_motion_is_asked(visit):
    page = visit(reduced_motion='reduce')
    page.locator('.taskbar').get_by_role('button', name='Cursors').click()
    pad = window(page, 'Cursors').locator('[data-role=wait]')
    pad.scroll_into_view_if_needed()
    pad.hover()
    assert pad.locator('img').get_attribute('src').endswith('wait.png')
    assert not page.locator('#moving').is_visible()


def test_the_desktop_holds_every_asset():
    data = showcase.desktop(FOUND)
    shown = [('icon', '', i[2].removeprefix('icon-')) for group in data['icons'].values() for i in group]
    shown += [('cursor', theme, role) for theme, roles in data['cursors'].items() for role in roles]
    shown += [('wallpaper', '', f'{name}-{look}') for name in data['wallpapers'] for look in ('light', 'dark')]
    shown += [('identity', '', name) for name, _, _ in data['identity']]
    assert sorted(shown) == sorted((a['kind'], a.get('theme', ''), a['name']) for a in MANIFEST)


def test_the_identity_files_lead_to_their_cards(visit):
    page = visit()
    page.locator('.shortcuts').get_by_role('button', name='Identity', exact=True).click()
    links = window(page, 'File Explorer').locator('.files a')
    assert sorted(links.evaluate_all('all => all.map(a => a.textContent)')) == sorted(a['name'] for a in MANIFEST if a['kind'] == 'identity')
    links.filter(has_text='logo.svg').first.click()
    page.wait_for_function('document.activeElement.id === "identity-logo-svg"')


def test_the_folders_hold_every_icon(visit):
    page = visit()
    names = []
    for name in showcase.FOLDERS.values():
        page.locator('.shortcuts').get_by_role('button', name=name, exact=True).click()
        names += window(page, 'File Explorer').locator('[data-icon]').evaluate_all('all => all.map(e => e.dataset.icon)')
    assert sorted(names) == sorted(a['name'].removeprefix('app_') for a in MANIFEST if a['kind'] == 'icon')
    window(page, 'File Explorer').locator('[data-icon=sudoku]').click()
    window(page, 'Icon sizes').get_by_role('link', name='Show it in the list').click()
    page.wait_for_function('document.activeElement.id === "icon-app_sudoku"')


@pytest.mark.parametrize('scale', [1, 1.5, 2])
def test_each_size_is_its_own_picture_at_true_pixels(visit, scale):
    page = visit(device_scale_factor=scale)
    page.locator('.taskbar').get_by_role('button', name='Icon sizes').click()
    window(page, 'Icon sizes').locator('select').select_option('clock')
    found = window(page, 'Icon sizes').locator('figure img').evaluate_all('''images => Promise.all(images.map(async i => {
        await i.decode(); return [i.src.split('/').slice(-2).join('/'), i.naturalWidth, i.getBoundingClientRect().width * devicePixelRatio]}))''')
    assert [(name, wide, round(shown, 1)) for name, wide, shown in found] == [(f'{n}/clock.png', n, n) for n in (16, 24, 32, 48, 64, 72, 96, 128, 256)]


def test_the_desktop_by_keyboard(visit):
    page = visit(viewport=dict(width=1100, height=800))
    start = page.locator('[data-start]')
    start.focus()
    page.keyboard.press('Enter')
    page.keyboard.type('sudoku')
    page.keyboard.press('Tab')
    page.keyboard.press('Enter')
    sizes = window(page, 'Icon sizes')
    assert sizes.evaluate('e => e.contains(document.activeElement)') and sizes.locator('select').input_value() == 'sudoku'
    page.keyboard.press('Escape')
    assert sizes.count() == 0 and start.evaluate('e => e === document.activeElement')
    page.keyboard.press('Enter')
    page.keyboard.press('Escape')
    assert start.evaluate('e => e === document.activeElement') and window(page, 'Start').count() == 0


def test_a_window_moves_grows_and_stays_in_reach(visit):
    page = visit()
    win = window(page, 'File Explorer')
    box = win.bounding_box()
    page.mouse.move(box['x'] + 300, box['y'] + 20)
    page.mouse.down()
    page.mouse.move(box['x'] + 340, box['y'] + 60)
    page.mouse.up()
    moved = win.bounding_box()
    assert (round(moved['x'] - box['x']), round(moved['y'] - box['y'])) == (40, 40)
    page.mouse.move(moved['x'] + moved['width'] - 5, moved['y'] + moved['height'] - 5)
    page.mouse.down()
    page.mouse.move(moved['x'] + moved['width'] + 45, moved['y'] + moved['height'] + 15)
    page.mouse.up()
    assert round(win.bounding_box()['width'] - moved['width']) == 50
    page.mouse.move(moved['x'] + 300, moved['y'] + 20)
    page.mouse.down()
    page.mouse.move(5000, 5000)
    page.mouse.up()
    reach = lambda: win.locator('.title').bounding_box()['y'] < page.locator('.taskbar').bounding_box()['y']
    assert reach()
    page.set_viewport_size(dict(width=900, height=620))
    page.wait_for_function('(e => e.offsetLeft + e.offsetWidth <= 900)(document.querySelector(".window"))')
    assert reach()
    fill = win.get_by_role('button', name='Fill the desktop')
    small = win.evaluate('e => [e.offsetWidth, e.offsetHeight]')
    fill.click()
    assert win.evaluate('e => e.offsetWidth === e.parentElement.clientWidth')
    fill.click()
    assert win.evaluate('e => [e.offsetWidth, e.offsetHeight]') == small
    win.focus()
    page.keyboard.press('Escape')
    assert win.count() == 0


def test_a_window_moves_and_grows_by_keyboard(visit):
    page = visit()
    page.locator('.taskbar [data-view=cursors]').press('Enter')
    win = window(page, 'Cursors')
    box = win.bounding_box()
    for keys, change in (('ArrowRight', (24, 0, 0, 0)), ('ArrowUp', (24, -24, 0, 0)), ('Shift+ArrowLeft', (24, -24, -24, 0)), ('Shift+ArrowDown', (24, -24, -24, 24))):
        page.keyboard.press(keys)
        now = win.bounding_box()
        assert tuple(round(now[k] - box[k]) for k in ('x', 'y', 'width', 'height')) == change, keys
    now = win.bounding_box()
    win.locator('input:checked').press('ArrowRight')
    assert win.locator('input:checked').input_value() == 'mac' and win.bounding_box() == now


def test_the_focus_brings_its_window_to_the_front(visit):
    page = visit()
    page.locator('.taskbar [data-view=cursors]').click()
    window(page, 'File Explorer').locator('[data-key=drive]').focus()
    assert page.locator('.window.active').get_attribute('aria-label') == 'File Explorer'


def test_two_windows_name_one_cursor_theme(visit):
    page = visit()
    for name in ('Cursors', 'Personalise'):
        page.locator('.taskbar').get_by_role('button', name=name).click()
    window(page, 'Personalise').get_by_text('Adwaita', exact=True).click()
    for name in ('Cursors', 'Personalise'):
        assert window(page, name).locator('[name^=cursors]:checked').input_value() == 'linux'


def test_an_open_window_stops_moving_when_less_motion_is_asked(visit):
    page = visit()
    page.locator('.taskbar [data-view=cursors]').click()
    page.emulate_media(reduced_motion='reduce')
    page.wait_for_function('document.querySelector("[data-role=wait] img").src.endsWith("wait.png")')


def test_the_window_in_front_and_its_folder_are_marked(visit):
    page = visit()
    explorer, cursors = window(page, 'File Explorer'), window(page, 'Cursors')
    page.locator('.shortcuts').get_by_role('button', name='Drives').click()
    drives = explorer.locator('[data-icon]').count()
    assert explorer.locator('h2').text_content() == 'Drives - File Explorer' and explorer.locator('.status').text_content() == f'{drives} items'
    page.locator('.taskbar [data-view=cursors]').click()
    front = lambda: page.locator('.window.active').evaluate_all('all => all.map(e => e.ariaLabel || e.getAttribute("aria-label"))')
    assert front() == ['Cursors']
    cursors.get_by_role('button', name='Close Cursors').click()
    assert front() == ['File Explorer']


def test_a_button_that_goes_up_unseen_ends_the_move(visit):
    page = visit()
    win = window(page, 'File Explorer')
    box = win.bounding_box()
    page.mouse.move(box['x'] + 300, box['y'] + 20)
    page.mouse.down()
    win.locator('.title').evaluate('e => e.dispatchEvent(new PointerEvent("pointermove", {bubbles: true, pointerId: 1, clientX: 9, clientY: 9, buttons: 0}))')
    page.mouse.move(box['x'] + 340, box['y'] + 60)
    assert win.bounding_box() == box


@pytest.mark.parametrize('width', [320, 390])
def test_the_desktop_by_touch(visit, width):
    page = visit(viewport=dict(width=width, height=700), has_touch=True, is_mobile=True)
    page.locator('.shortcuts').get_by_role('button', name='Programs').tap()
    chosen = window(page, 'File Explorer').locator('nav [aria-current]')
    assert chosen.text_content().startswith('Programs') and 0 <= chosen.bounding_box()['x'] <= width - 100
    window(page, 'File Explorer').locator('[data-icon=clock]').tap()
    sizes = window(page, 'Icon sizes')
    assert sizes.locator('select').input_value() == 'clock'
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    clock, bar = page.locator('.taskbar time').bounding_box(), page.locator('.taskbar > div').bounding_box()
    assert bar['x'] + bar['width'] <= clock['x'] and clock['x'] + clock['width'] <= width
    for button in sizes.locator('.title button:visible').all():
        assert min(button.bounding_box()['width'], button.bounding_box()['height']) >= 44
    sizes.get_by_role('button', name='Close Icon sizes').tap()
    assert sizes.count() == 0


def test_the_other_controls_by_touch(visit):
    page = visit(viewport=dict(width=390, height=844), has_touch=True, is_mobile=True)
    bar = page.locator('.taskbar')
    bar.get_by_role('button', name='Personalise').tap()
    look = window(page, 'Personalise')
    look.get_by_text('Tideglass', exact=True).tap()
    look.get_by_text('Dark', exact=True).tap()
    page.wait_for_function('document.querySelector(".wall").currentSrc.includes("/tideglass-dark")')
    look.get_by_role('button', name='Close Personalise').tap()
    bar.get_by_role('button', name='Cursors').tap()
    pads = window(page, 'Cursors')
    pads.get_by_text('Mac', exact=True).tap()
    wait = pads.locator('[data-role=wait]')
    wait.scroll_into_view_if_needed()
    wait.tap()
    assert wait.locator('img').evaluate('async i => { await i.decode(); return i.src }').endswith('/mac/wait.webp') and not page.locator('#moving').is_visible()
    pads.get_by_role('button', name='Close Cursors').tap()
    bar.get_by_role('button', name='Start').tap()
    start = window(page, 'Start')
    start.get_by_role('searchbox').tap()
    page.keyboard.type('sudoku')
    start.locator('[data-icon]').tap()
    assert window(page, 'Icon sizes').locator('select').input_value() == 'sudoku'


def test_the_pages_lead_to_each_other(visit, site):
    for name in ('index.html', 'assets.html', 'icons.html'):
        links = set(re.findall(r'href="([^"#?]+)', (site[0] / name).read_text()))
        assert {'./', 'assets.html', 'icons.html'} - {name.replace('index.html', './')} <= links, name
    assert '$' not in re.sub(r'\$\{', '', (ROOT / 'site/index.html').read_text().split('<script type="application/json"')[0])
