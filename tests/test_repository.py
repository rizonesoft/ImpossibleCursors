"""README.md, the website and the showcase follow their sources."""
import http.server
import json
from pathlib import Path
import re
import subprocess
import sys
import threading
import time

import pytest

from tools import readme_picture as showcase, repository

ROOT = repository.ROOT
README = (ROOT / 'README.md').read_text()


def test_the_public_face_is_current():
    repository.main(['--check'])
    showcase.main(['--check'])


def test_a_project_added_to_the_family_is_missed_in_the_readme(tmp_path, monkeypatch):
    listed = json.loads((repository.ROOT / 'design/family.json').read_bytes())
    listed['programs'].append(dict(name='Chess', address='https://github.com/rizonesoft/Chess', repository='rizonesoft/Chess'))
    (tmp_path / 'design').mkdir()
    (tmp_path / 'design/family.json').write_text(json.dumps(listed))
    (tmp_path / 'README.md').write_text(README)
    for folder in ('icons', 'wallpapers', 'identity'):
        (tmp_path / folder).symlink_to(ROOT / folder)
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


@pytest.mark.parametrize('field, value', [('address', 'javascript:alert(1)'), ('address', None), ('name', 'A"><b>'), ('name', None), ('repository', 'someone/else'), ('address', 'https://github.com/other/x'), ('address', 'https://impossibleos.co.evil.example/'), ('repository', ...)])
def test_a_wrong_family_entry_is_refused(tmp_path, field, value):
    listed = json.loads((repository.ROOT / 'design/family.json').read_bytes())
    listed['links'][0][field] = value
    if value is ...:
        del listed['links'][0][field]
    (tmp_path / 'design').mkdir()
    (tmp_path / 'design/family.json').write_text(json.dumps(listed))
    with pytest.raises(ValueError, match='wrong entry'):
        repository.family(tmp_path)


@pytest.mark.parametrize('name', ['impossible-os', 'ImpossibleSDK', 'ImpossibleFonts', 'Iodine'])
def test_each_project_of_the_family_must_be_listed(tmp_path, name):
    listed = json.loads((repository.ROOT / 'design/family.json').read_bytes())
    listed['links'] = [e for e in listed['links'] if e['repository'] != 'rizonesoft/' + name]
    (tmp_path / 'design').mkdir()
    (tmp_path / 'design/family.json').write_text(json.dumps(listed))
    with pytest.raises(ValueError, match=f'rizonesoft/{name} is missing'):
        repository.family(tmp_path)


def test_every_byte_outside_the_marks_stays(tmp_path, monkeypatch):
    old = README.replace('[Sudoku]', '[Old]').replace('\n', '\r\n').encode()
    (tmp_path / 'README.md').write_bytes(old)
    for folder in ('design', 'icons', 'wallpapers', 'identity'):
        (tmp_path / folder).symlink_to(ROOT / folder)
    monkeypatch.setattr(repository, 'ROOT', tmp_path)
    repository.main([])
    assert (tmp_path / 'README.md').read_bytes() == README.replace('\n', '\r\n').encode()


def test_two_tasks_at_once_are_refused(monkeypatch):
    monkeypatch.setattr(repository, 'about', lambda: pytest.fail('--check wrote'))
    with pytest.raises(SystemExit) as stop:
        repository.main(['--check', '--about'])
    assert stop.value.code == 2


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


def hub(monkeypatch, hidden=(), shown=(), dead=None, tag=TAG, licence='GPL-3.0'):
    """Stand-ins for GitHub and the network."""
    def gh(_, path):
        if path.endswith('/tags?per_page=1'):
            return json.dumps([dict(name=TAG)])
        name = path.removeprefix('repos/')
        return json.dumps(dict(private=name not in (PUBLIC | set(shown)) - set(hidden), license=dict(spdx_id='GPL-3.0')))

    asked = []

    def fetch(address):
        asked.append(address)
        if address == dead:
            raise ValueError(f'{address}: timed out')
        return f'<title>pack: {tag}</title>'.encode() if '/v/tag/' in address else f'<title>licence: {licence}</title>'.encode()
    monkeypatch.setattr(repository, 'gh', gh)
    monkeypatch.setattr(repository, 'fetch', fetch)
    return asked


def test_every_address_and_badge_agrees(monkeypatch):
    asked = hub(monkeypatch)
    repository.main(['--links'])
    assert sorted(asked) == repository.addresses()  # each once, the badges too


@pytest.mark.parametrize('fault, reason', [
    (dict(dead='https://impossibleos.co/'), 'https://impossibleos.co/: timed out'),
    (dict(hidden=['rizonesoft/Sudoku']), 'rizonesoft/Sudoku: a private repository is named'),
    (dict(shown=['rizonesoft/Chess']), 'rizonesoft/Chess: a public program is missing'),
    (dict(tag='brand-2020.01.01.1'), 'shows brand-2020.01.01.1, not brand-2027.01.01.1'),
    (dict(tag='brand-2027.01.01'), 'shows brand-2027.01.01, not brand-2027.01.01.1'),
    (dict(licence=''), 'shows , not GPL-3.0')])
def test_a_fault_outside_is_named(monkeypatch, fault, reason):
    hub(monkeypatch, **fault)
    with pytest.raises(SystemExit, match=reason):
        repository.main(['--links'])


@pytest.fixture
def server():
    """Two hosts of this computer: a page, a slow one, one without an end and one that leads to the other host."""
    asked = []

    class Host(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            asked.append((self.headers['Host'].split(':')[0], self.path))
            if self.path == '/dumb':
                time.sleep(6)
            for n in range(120 if self.path == '/drip' else 0):  # a header that never ends
                self.wfile.write(b'HTTP/1.0 200 OK\r\n' if not n else b'X: y\r\n')
                time.sleep(.05)
            self.send_response(302 if self.path in ('/away', '/near') else 200)
            if self.path == '/away':
                self.send_header('Location', f'http://localhost:{self.server.server_port}/')
            if self.path == '/near':
                self.send_header('Location', '/')
            self.end_headers()
            try:
                self.wfile.write(b'' if self.path in ('/away', '/near') else b'page')
                self.wfile.flush()
                time.sleep(6 if self.path == '/stall' else 0)
                for _ in range(200 if self.path in ('/slow', '/long') else 0):
                    self.wfile.write(b'x' * (1 << 16 if self.path == '/long' else 1))
                    time.sleep(0 if self.path == '/long' else .05)
            except OSError:
                pass

        def log_message(self, *_):
            pass
    host = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Host)
    threading.Thread(target=host.serve_forever, daemon=True).start()
    yield f'http://127.0.0.1:{host.server_port}', asked
    host.shutdown()
    host.server_close()


def test_a_reply_is_bounded_and_stays_on_its_host(server, monkeypatch):
    home, asked = server
    monkeypatch.setattr(repository, 'SECONDS', 3)
    monkeypatch.setattr(repository, 'MOST', 1 << 20)
    assert repository.fetch(home + '/') == repository.fetch(home + '/near') == b'page'
    with pytest.raises(ValueError, match='leads to http://localhost'):
        repository.fetch(home + '/away')
    assert {host for host, _ in asked} == {'127.0.0.1'}  # the other host was never asked
    with pytest.raises(ValueError, match='/long: sends more than 1048576 bytes'):
        repository.fetch(home + '/long')
    with pytest.raises(ValueError, match='/slow: not whole after 3 seconds'):
        repository.fetch(home + '/slow')
    assert asked.count(('127.0.0.1', '/slow')) == 2


@pytest.mark.parametrize('path', ['/dumb', '/drip', '/stall', '/slow'])
def test_one_clock_runs_over_the_whole_attempt(server, monkeypatch, path):
    """No answer, a header without an end, a page that stops half way and one that comes a byte at a time."""
    home, asked = server
    monkeypatch.setattr(repository, 'SECONDS', 1.5)
    tries, real = [], repository.subprocess.Popen

    def popen(*arguments, **options):
        tries.append(real(*arguments, **options))
        return tries[-1]
    monkeypatch.setattr(repository.subprocess, 'Popen', popen)
    start = time.monotonic()
    with pytest.raises(ValueError, match=f'{path}: not whole after 1.5 seconds'):
        repository.fetch(home + path)
    assert 3 <= time.monotonic() - start < 4.5 and len(asked) == 2
    assert len(tries) == 2 and all(try_.poll() in (-9, repository.AGAIN) for try_ in tries), 'a try goes on after its time'


@pytest.mark.parametrize('path', ['/dumb', '/drip', '/stall', '/slow'])
def test_a_try_whose_parent_is_killed_ends_by_itself(server, path):
    """The parent here starts the try and is killed at once, so only the try itself can keep the limit."""
    home, _ = server
    parent = subprocess.Popen([sys.executable, '-c', 'import subprocess, sys, time; print(subprocess.Popen(sys.argv[1:], '
                               'stdout=subprocess.DEVNULL).pid, flush=True); time.sleep(60)', sys.executable, repository.__file__,
                               '--ask', home + path, '99999', '1.5'], stdout=subprocess.PIPE, text=True)
    child = Path(f'/proc/{int(parent.stdout.readline())}/stat')
    parent.kill()
    parent.communicate()

    def alive():
        try:
            return child.read_text().rsplit(')', 1)[1].split()[0] != 'Z'
        except (FileNotFoundError, ProcessLookupError):  # it can end between the opening and the reading
            return False
    assert alive()
    end = time.monotonic() + 5
    while alive() and time.monotonic() < end:
        time.sleep(.05)
    assert not alive(), 'a try goes on without its parent'


HOME = 'https://brand.impossibleos.co/'


@pytest.mark.parametrize('old', [None, HOME, HOME + 'assets.html', HOME + 'icons.html', HOME + 'pack/CURSOR'])
def test_an_old_website_is_named(monkeypatch, old):
    def fetch(address):
        if address == (old and old.replace('CURSOR', cursor)):
            return b'old'
        path = address.removeprefix(HOME)
        return (repository.ROOT / (path.removeprefix('pack/') if path.startswith('pack/') else 'site/' + (path or 'index.html'))).read_bytes()
    cursor = [a for a in json.loads((repository.ROOT / 'pack/manifest.json').read_bytes())['assets'] if a['kind'] == 'cursor'][-1]['source']
    monkeypatch.setattr(repository, 'fetch', fetch)
    if not old:
        return repository.main(['--live'])
    with pytest.raises(SystemExit, match=re.escape(old.replace('CURSOR', cursor)) + ' is not '):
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


def test_the_showcase_shows_the_twenty_cursors_and_every_wallpaper():
    """Named here again, so a picture that falls out of the lists of the tool is missed."""
    assert [p.stem for p in showcase.cursors()] == (
        'arrow help crosshair text hand grab grabbing move ns-resize ew-resize nwse-resize nesw-resize col-resize row-resize '
        'zoom-in zoom-out copy alias not-allowed cell').split()
    for theme in ('light', 'dark'):
        shown = [p.name for p in showcase.wallpapers(theme)]
        assert sorted(shown) == sorted(p.name for p in (repository.ROOT / 'wallpapers').glob(f'*-{theme}.jpg')) and len(shown) == 5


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


def test_a_record_that_cannot_be_written_leaves_the_old_showcase(tmp_path, monkeypatch):
    home = tmp_path / 'images'
    home.mkdir()
    for name in showcase.PICTURES:
        (home / name).write_bytes(b'old')
    monkeypatch.setattr(showcase, 'FOLDER', home)
    monkeypatch.setattr(showcase, 'RECORD', tmp_path / 'record.json')
    (tmp_path / 'record.json').write_text('{}')
    monkeypatch.setattr(showcase, 'draw', lambda folder: [(folder / name).write_bytes(b'new') for name in showcase.PICTURES])
    real = showcase.Path.replace

    def replace(path, target):
        if target == tmp_path / 'record.json':
            raise OSError(28, 'No space left on device')
        return real(path, target)
    monkeypatch.setattr(showcase.Path, 'replace', replace)
    with pytest.raises(OSError):
        showcase.main([])
    assert {p.read_bytes() for p in home.iterdir()} == {b'old'} and (tmp_path / 'record.json').read_text() == '{}'


@pytest.mark.parametrize('path, before, after', [
    ('icons/defs/new.json', '20 system definitions', '21 system definitions'), ('icons/src/new.svg', '89 system icons', '90 system icons'),
    ('icons/apps/new.svg', '40 app icons', '41 app icons'), ('icons/color/512/new.png', 'at nine sizes', 'at ten sizes'),
    ('wallpapers/new-dark.jpg', 'Five 2560', 'Five 2560'), ('wallpapers/new-light.jpg', 'Five 2560', 'Six 2560'), ('identity/programs/new/banner-light.png', 'banners of five', 'banners of six'),
    ('icons/apps/calculator.32.svg', '40 app icons', '40 app icons')])
def test_each_number_of_the_table_follows_its_source(tmp_path, monkeypatch, path, before, after):
    for old in [*(ROOT / 'icons').glob('*/*'), *(ROOT / 'wallpapers').glob('*'), *(ROOT / 'identity/programs').glob('*/*')]:
        new = tmp_path / old.relative_to(ROOT)
        new.parent.mkdir(parents=True, exist_ok=True)
        new.mkdir() if old.is_dir() else new.touch()
    (tmp_path / 'design').mkdir()
    (tmp_path / 'design/family.json').write_bytes((ROOT / 'design/family.json').read_bytes())
    assert repository.readme(README, tmp_path) == README and README.count(before) == 1
    (tmp_path / path).parent.mkdir(exist_ok=True)
    (tmp_path / path).touch()
    if path.endswith('new-light.jpg'):
        (tmp_path / path.replace('light', 'dark')).touch()  # both of the pair
    monkeypatch.setattr(repository, 'ROOT', tmp_path)
    page = tmp_path / 'README.md'
    page.write_text(README)
    if before != after:
        with pytest.raises(SystemExit, match='stale'):
            repository.main(['--check'])
        assert page.read_text() == README
        repository.main([])
    repository.main(['--check'])
    assert page.read_text() == README.replace(before, after)


SDK = {'members': [
    *(dict(name=name, short=short, kind='family', site=f'https://{host}impossibleos.co/', repository='https://github.com/rizonesoft/' + repository_)
      for name, short, host, repository_ in (('Impossible OS', 'OS', '', 'impossible-os'), ('Impossible SDK', 'SDK', 'sdk.', 'ImpossibleSDK'), ('Impossible Brand', 'Brand', 'brand.', 'ImpossibleBrand'),
                                             ('Impossible Fonts', 'Fonts', 'fonts.', 'ImpossibleFonts'), ('Impossible Iodine', 'Iodine', 'iodine.', 'Iodine'))),
    *(dict(name=name, short=name, kind='program', site=None, repository='https://github.com/rizonesoft/' + name) for name in ('Calculator', 'Minesweeper', 'Sudoku', 'Screensavers'))]}


@pytest.fixture
def taken(tmp_path, monkeypatch):
    (tmp_path / 'design').mkdir()
    for name in ('family.json', 'repository.json'):
        (tmp_path / 'design' / name).write_bytes((ROOT / 'design' / name).read_bytes())
    monkeypatch.setattr(repository, 'ROOT', tmp_path)

    def go(listed):
        monkeypatch.setattr(repository, 'fetch', lambda address: listed if isinstance(listed, bytes) else json.dumps(listed).encode())
        return repository.take_family()
    return tmp_path / 'design/family.json', go


def test_the_list_of_impossible_sdk_is_taken_by_repository(taken):
    path, go = taken
    before = path.read_bytes()
    assert go(SDK) == [] and path.read_bytes() == before
    listed = json.loads(json.dumps(SDK))
    listed['members'][5]['site'] = 'https://calculator.impossibleos.co/'
    listed['members'].append(dict(name='Chess', short='Chess', kind='program', site=None, repository='https://github.com/rizonesoft/Chess'))
    assert go(listed) == ['Calculator', 'Chess']
    programs = {e['repository']: e['address'] for e in json.loads(path.read_bytes())['programs']}
    assert list(programs) == [f'rizonesoft/{n}' for n in ('Calculator', 'Chess', 'Command', 'Heliograph', 'Minesweeper', 'Screensavers', 'Sudoku')]
    assert programs['rizonesoft/Calculator'] == 'https://calculator.impossibleos.co/' and programs['rizonesoft/Chess'] == 'https://github.com/rizonesoft/Chess'
    after = path.read_bytes()
    assert go(listed) == [] and path.read_bytes() == after


def test_a_program_that_became_a_project_stands_once(taken):
    path, go = taken
    listed = json.loads(json.dumps(SDK))
    listed['members'][5]['kind'] = 'family'
    go(listed)
    made = json.loads(path.read_bytes())
    assert 'rizonesoft/Calculator' in [e['repository'] for e in made['links']] and 'rizonesoft/Calculator' not in [e['repository'] for e in made['programs']]
    made['programs'].append(made['links'][0])
    with pytest.raises(ValueError, match='twice'):
        repository.entries(made)


@pytest.mark.parametrize('change', [lambda _: b'<html>', lambda _: b'[]', lambda _: b'{"members": [{"name": "x"}]}',
                                    lambda s: s['members'][1].update(site='https://evil.example/') or s, lambda s: s['members'][1].update(repository='https://evil.example/x') or s,
                                    lambda _: {'members': []}, lambda s: s['members'].pop(3) and s, lambda s: s['members'].append(s['members'][5]) or s])
def test_a_wrong_list_leaves_the_last_good_one(taken, change):
    path, go = taken
    before = path.read_bytes()
    with pytest.raises(ValueError):
        go(change(json.loads(json.dumps(SDK))))
    assert path.read_bytes() == before


def test_a_failed_write_leaves_the_last_good_list(taken, monkeypatch):
    path, go = taken
    before, listed = path.read_bytes(), json.loads(json.dumps(SDK))
    listed['members'][6]['name'] = 'Mines'
    replace = repository.os.replace

    def full(*_):
        raise OSError('No space left on device')
    monkeypatch.setattr(repository.os, 'replace', full)
    with pytest.raises(OSError, match='No space'):
        go(listed)
    assert path.read_bytes() == before and not path.with_suffix('.tmp').exists()
    monkeypatch.setattr(repository.os, 'replace', replace)
    assert go(listed) == ['Mines']
