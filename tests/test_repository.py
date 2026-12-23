"""README.md, the website and the showcase follow their sources."""
import json
import re

import pytest

from tools import readme_picture as showcase, repository

README = (repository.ROOT / 'README.md').read_text()


def test_the_public_face_is_current():
    repository.main(['--check'])
    showcase.main(['--check'])


def test_a_project_added_to_the_family_is_missed_in_the_readme(tmp_path, monkeypatch):
    listed = json.loads((repository.ROOT / 'design/family.json').read_bytes())
    listed['programs'].append(dict(name='Chess', address='https://github.com/rizonesoft/Chess', repository='rizonesoft/Chess'))
    (tmp_path / 'design').mkdir()
    (tmp_path / 'design/family.json').write_text(json.dumps(listed))
    (tmp_path / 'README.md').write_text(README)
    monkeypatch.setattr(repository, 'ROOT', tmp_path)
    monkeypatch.setattr(repository.family, '__defaults__', (tmp_path,))
    monkeypatch.setattr(repository.readme, '__defaults__', (tmp_path,))
    with pytest.raises(SystemExit, match='stale family links'):
        repository.main(['--check'])
    repository.main([])
    repository.main(['--check'])
    made = (tmp_path / 'README.md').read_text()
    assert '[Chess](https://github.com/rizonesoft/Chess)' in made
    assert made.replace(' · [Chess](https://github.com/rizonesoft/Chess)', '') == README


@pytest.mark.parametrize('field, value', [('address', 'javascript:alert(1)'), ('name', 'A"><b>'), ('repository', 'someone/else')])
def test_a_wrong_family_entry_is_refused(tmp_path, field, value):
    listed = json.loads((repository.ROOT / 'design/family.json').read_bytes())
    listed['links'][0][field] = value
    (tmp_path / 'design').mkdir()
    (tmp_path / 'design/family.json').write_text(json.dumps(listed))
    with pytest.raises(ValueError, match='wrong entry'):
        repository.family(tmp_path)


def test_a_readme_without_its_marks_is_refused():
    with pytest.raises(ValueError, match='once each'):
        repository.readme(README.replace(repository.END, ''))


def test_the_website_links_the_family():
    page = (repository.ROOT / 'site/icons.html').read_text()
    nav = page[page.index('<nav aria-label="Impossible projects">'):].split('</nav>')[0]
    wanted = [(e['address'], e['name']) for entries in repository.family() for e in entries]
    assert re.findall(r'<a href="([^"]+)">([^<]+)</a>', nav) == wanted


def test_the_old_address_is_gone():
    for name in ('README.md', 'tools/gallery.html', 'docs/icons.md', 'site/index.html', 'site/icons.html'):
        assert 'rizonesoft.github.io' not in (repository.ROOT / name).read_text(), name


def test_every_badge_is_read_from_a_live_source():
    badges = re.findall(r'\[!\[[^\]]+\]\(([^)]+)\)\]', README)
    home = 'https://github.com/rizonesoft/ImpossibleBrand/actions/workflows/'
    assert badges[:2] == [f'{home}{name}.yml/badge.svg?branch=main' for name in ('tests', 'pages')]
    assert [b.split('?')[0] for b in badges[2:]] == [
        f'https://img.shields.io/github/{kind}/rizonesoft/ImpossibleBrand' for kind in ('v/tag', 'license')]


def test_the_about_box_names_this_repository_and_its_address():
    wanted = json.loads((repository.ROOT / 'design/repository.json').read_bytes())
    assert (wanted['repository'], wanted['homepage']) == ('rizonesoft/ImpossibleBrand', 'https://brand.impossibleos.co/')


PUBLIC = {e['repository'] for entries in repository.family() for e in entries}
TAG = 'brand-2027.01.01.1'


def hub(monkeypatch, hidden=(), shown=(), dead=None, tag=TAG):
    """Stand-ins for GitHub and the network."""
    def gh(_, path):
        if path.endswith('/tags?per_page=1'):
            return json.dumps([dict(name=TAG)])
        name = path.removeprefix('repos/')
        return json.dumps(dict(private=name not in (PUBLIC | set(shown)) - set(hidden), license=dict(spdx_id='GPL-3.0')))

    def fetch(address):
        if address == dead:
            raise ValueError(f'{address}: timed out')
        return f'<title>pack: {tag}</title>'.encode() if '/v/tag/' in address else b'<title>licence: GPL-3.0</title>'
    monkeypatch.setattr(repository, 'gh', gh)
    monkeypatch.setattr(repository, 'fetch', fetch)


def test_every_address_and_badge_agrees(monkeypatch):
    hub(monkeypatch)
    repository.main(['--links'])


@pytest.mark.parametrize('fault, reason', [
    (dict(dead='https://impossibleos.co/'), 'https://impossibleos.co/: timed out'),
    (dict(hidden=['rizonesoft/Sudoku']), 'rizonesoft/Sudoku: a private repository is named'),
    (dict(shown=['rizonesoft/Chess']), 'rizonesoft/Chess: a public program is missing'),
    (dict(tag='brand-2020.01.01.1'), 'shows brand-2020.01.01.1, not brand-2027.01.01.1')])
def test_a_fault_outside_is_named(monkeypatch, fault, reason):
    hub(monkeypatch, **fault)
    with pytest.raises(SystemExit, match=reason):
        repository.main(['--links'])


class Reply:
    def __init__(self, url):
        self.url = url

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def read(self):
        return b'page'


def test_a_reply_is_bounded_and_stays_on_its_host(monkeypatch):
    asked = []

    def urlopen(request, timeout):
        asked.append(timeout)
        if request.full_url.endswith('/slow'):
            raise TimeoutError('timed out')
        return Reply('https://elsewhere.example/' if request.full_url.endswith('/away') else request.full_url)
    monkeypatch.setattr(repository.urllib.request, 'urlopen', urlopen)
    assert repository.fetch('https://a.example/') == b'page'
    with pytest.raises(ValueError, match='leads to https://elsewhere.example/'):
        repository.fetch('https://a.example/away')
    asked.clear()
    with pytest.raises(ValueError, match='slow: timed out'):
        repository.fetch('https://a.example/slow')
    assert asked == [30, 30]


@pytest.mark.parametrize('old', [None, 'https://brand.impossibleos.co/', 'https://brand.impossibleos.co/icons.html'])
def test_an_old_website_is_named(monkeypatch, old):
    site = repository.ROOT / 'site'
    pages = {'https://brand.impossibleos.co/': 'index.html', 'https://brand.impossibleos.co/icons.html': 'icons.html'}
    monkeypatch.setattr(repository, 'fetch', lambda a: b'old' if a == old else (site / pages[a]).read_bytes())
    if not old:
        return repository.main(['--live'])
    with pytest.raises(SystemExit, match=f'{old} is not site/'):
        repository.main(['--live'])


@pytest.mark.parametrize('kept', [True, False])
def test_the_about_box_is_set_and_read_back(monkeypatch, kept):
    wanted = json.loads((repository.ROOT / 'design/repository.json').read_bytes())
    box = dict(description='old', homepage='', topics=[], private=False)

    def gh(*arguments):
        if '-X' in arguments and kept:
            fields = [a.split('=', 1) for a in arguments if '=' in a]
            if arguments[1].endswith('/topics'):
                box['topics'] = [value for _, value in fields]
            else:
                box.update(fields)
        return json.dumps(box)
    monkeypatch.setattr(repository, 'gh', gh)
    if kept:
        repository.main(['--about'])
        assert box == dict(private=False, **{k: v for k, v in wanted.items() if k != 'repository'})
    else:
        with pytest.raises(SystemExit, match='description reads old, not The art'):
            repository.main(['--about'])


@pytest.mark.parametrize('path', ['icons/color/96/calculator.png', 'cursors/windows-11/src/arrow.svg', 'wallpapers/silk-dark.jpg'])
def test_changed_art_makes_the_showcase_stale(monkeypatch, path):
    real = showcase.Path.read_bytes
    monkeypatch.setattr(showcase.Path, 'read_bytes', lambda p: real(p) + (b' ' if p == showcase.art.ROOT / path else b''))
    with pytest.raises(SystemExit, match='stale showcase'):
        showcase.main(['--check'])


def test_the_showcase_shows_every_icon():
    assets = json.loads((repository.ROOT / 'pack/manifest.json').read_bytes())['assets']
    assert len(set(showcase.icons())) == sum(a['kind'] == 'icon' for a in assets)
    assert all(p.is_file() for p in showcase.sources())


@pytest.mark.parametrize('theme', ['light', 'dark'])
def test_each_picture_stands_once_in_the_page(theme):
    wanted = [*showcase.icons(), *showcase.cursors(), *showcase.wallpapers(theme)]
    assert re.findall(r'<img src="([^"]+)">', showcase.page(theme)) == [showcase.art.uri(p) for p in wanted]


@pytest.mark.parametrize('theme', ['light', 'dark'])
@pytest.mark.parametrize('width', [1280, 390])
def test_the_readme_shows_the_picture_of_its_theme(tmp_path, theme, width):
    from markdown_it import MarkdownIt
    from playwright.sync_api import sync_playwright
    file = tmp_path / 'readme.html'
    file.write_text(f'<!doctype html><base href="{repository.ROOT.as_uri()}/"><body style="margin:16px">' + MarkdownIt().render(README))
    with sync_playwright() as api:
        browser = api.chromium.launch()
        page = browser.new_page(viewport=dict(width=width, height=900), color_scheme=theme, offline=True)
        page.goto(file.as_uri())
        found = page.locator('picture img').evaluate_all('''images => Promise.all(images.map(async i => {
            await i.decode(); const box = i.getBoundingClientRect()
            return [i.currentSrc.split('/').pop(), i.naturalWidth, box.left >= 0 && box.right <= innerWidth, i.alt.length > 80]}))''')
        browser.close()
    assert found == [[f'banner-{theme}.png', 2560, True, True], [f'showcase-{theme}.webp', 2560, True, True]]


def test_a_run_killed_between_the_two_pictures_is_found_and_mended(tmp_path, monkeypatch):
    home = tmp_path / 'images'
    home.mkdir()
    for path in showcase.FOLDER.iterdir():
        (home / path.name).write_bytes(path.read_bytes())
    (home / 'showcase-light.webp').write_bytes(b'new')
    monkeypatch.setattr(showcase, 'draw', lambda folder: [(folder / n).write_bytes((showcase.art.ROOT / 'docs/images' / n).read_bytes())
                                                          for n in showcase.PICTURES])
    record = tmp_path / 'record.json'
    record.write_bytes(showcase.RECORD.read_bytes())
    monkeypatch.setattr(showcase, 'FOLDER', home)
    monkeypatch.setattr(showcase, 'RECORD', record)
    with pytest.raises(SystemExit, match='stale showcase'):
        showcase.main(['--check'])
    showcase.main([])
    showcase.main(['--check'])


def test_a_failed_drawing_leaves_the_old_showcase(tmp_path, monkeypatch):
    monkeypatch.setattr(showcase, 'RECORD', tmp_path / 'none.json')
    before = {p: p.read_bytes() for p in showcase.FOLDER.iterdir()}

    def draw(folder):
        (folder / 'showcase-light.webp').write_bytes(b'half')
        raise ValueError('stopped')
    monkeypatch.setattr(showcase, 'draw', draw)
    with pytest.raises(ValueError, match='stopped'):
        showcase.main([])
    assert {p: p.read_bytes() for p in showcase.FOLDER.iterdir()} == before and not (tmp_path / 'none.json').exists()
