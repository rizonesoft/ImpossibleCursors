"""The README banners of the programs match their facts, and a failed render leaves the old ones."""
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import shutil
import subprocess

from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright
import pytest

from tools import identity as art, program_banners as banners

FACTS = json.loads(banners.FACTS.read_bytes())


@pytest.fixture
def family(tmp_path, monkeypatch):
    """A copy of the pictures and facts, so that a test can break them."""
    home = tmp_path / 'programs'
    shutil.copytree(banners.PROGRAMS, home)
    facts = tmp_path / 'facts.json'
    facts.write_bytes(banners.FACTS.read_bytes())
    monkeypatch.setattr(banners, 'FACTS', facts)
    monkeypatch.setattr(banners, 'RECORD', tmp_path / 'record.json')
    return home


def snapshot(folder):
    return {p: p.read_bytes() for p in folder.rglob('*') if p.is_file()}


def test_the_pictures_are_current():
    banners.main(['--check'])


@pytest.mark.parametrize('key', FACTS)
def test_sizes(key):
    for name, (width, height, scale) in art.PROMOS.items():
        with Image.open(banners.PROGRAMS / key / name) as image:
            assert (image.size, image.mode) == ((width * scale, height * scale), 'RGB')


@pytest.mark.parametrize('change', ['line', 'picture', 'record', 'source'])
def test_a_change_without_a_new_render_is_found(family, monkeypatch, change):
    monkeypatch.setattr(banners, 'PROGRAMS', family)
    monkeypatch.setattr(banners.art, 'ROOT', family.parent)
    monkeypatch.setattr(banners, 'programs', lambda: json.loads(banners.FACTS.read_bytes()))
    for key, fact in FACTS.items():
        for path in banners.sources(key, fact):
            path.parent.mkdir(parents=True, exist_ok=True)
            if not path.exists():
                path.write_bytes(b'source')
    record = {key: banners.entry(key, fact, family / key) for key, fact in FACTS.items()}
    banners.RECORD.write_text(json.dumps(record))
    banners.main(['--check'])
    if change == 'line':
        banners.FACTS.write_text(banners.FACTS.read_text().replace('explain themselves', 'explain'))
    elif change == 'picture':
        shutil.copyfile(family / 'calculator/banner-dark.png', family / 'sudoku/banner-dark.png')
    elif change == 'record':
        banners.RECORD.write_text(json.dumps({k: v for k, v in record.items() if k != 'sudoku'}))
    else:
        (family.parent / 'icons/apps/sudoku.svg').write_bytes(b'redrawn')
    with pytest.raises(SystemExit, match='stale banners: sudoku;'):
        banners.main(['--check'])


@pytest.mark.parametrize('field, value, reason', [
    ('line', '', 'sudoku: needs a name'), ('icon', 'sudokku', 'sudoku: unknown icon sudokku'),
    ('strip', [['1', 'tile']] * 6, "sudoku: unknown piece .'1', 'tile'"), ('strip', [['rain', 'scene']] * 6, 'sudoku: unknown scene rain'),
    ('strip', [['1', 'cell']] * 5, 'sudoku: a strip has six to nine pieces, not 5'), ('strip', [['1', 'cell']] * 10, 'not 10'),
    ('strip', [['1', '']] * 6, "sudoku: unknown piece .'1', ''"),
    ('strip', [42], 'sudoku: every piece'), ('strip', [['1', 'cell', 'x']] * 6, 'sudoku: every piece')])
def test_wrong_facts_are_named(tmp_path, monkeypatch, field, value, reason):
    facts = tmp_path / 'facts.json'
    facts.write_text(json.dumps({'sudoku': FACTS['sudoku'] | {field: value}}))
    monkeypatch.setattr(banners, 'FACTS', facts)
    with pytest.raises(ValueError, match=reason):
        banners.programs()


def test_a_missing_field_is_named(tmp_path, monkeypatch):
    facts = tmp_path / 'facts.json'
    facts.write_text(json.dumps({'sudoku': {k: v for k, v in FACTS['sudoku'].items() if k != 'icon'}}))
    monkeypatch.setattr(banners, 'FACTS', facts)
    with pytest.raises(ValueError, match='sudoku: needs a name'):
        banners.programs()


@pytest.mark.parametrize('failed', list(art.PROMOS))
def test_a_failed_render_leaves_the_old_pictures(tmp_path, monkeypatch, failed):
    home = tmp_path / 'programs'
    shutil.copytree(banners.PROGRAMS, home)
    before = snapshot(home)

    def shoot(browser, html, out, width, height, scale, pieces, ground):
        if out.name == failed:
            raise ValueError(failed)
        Image.new('RGB', (width * scale, height * scale), 'red').save(out)
        return dict(boxes=[], ground=out.read_bytes())
    monkeypatch.setattr(art, 'shoot', shoot)
    monkeypatch.setattr(art, 'chrome', lambda: 'none')
    real = art.publish
    monkeypatch.setattr(art, 'publish', lambda folder, _, last: real(folder, home, last))
    with pytest.raises(ValueError, match=failed):
        banners.main(['sudoku'])
    assert snapshot(home) == before


def test_the_programs_are_there():
    assert set(FACTS) == {'calculator', 'minesweeper', 'sudoku', 'screensavers', 'iodine'}


@pytest.mark.parametrize('name', ['icon/icon.svg', 'icon/icon-small.svg', 'symbols/Home.svg'])
def test_a_changed_source_of_iodine_makes_its_pictures_stale(monkeypatch, name):
    """Its own icon and symbols count as sources, unlike the programs with an icon in icons/apps."""
    real = Path.read_bytes
    monkeypatch.setattr(Path, 'read_bytes', lambda path: real(path) + (b' ' if path == banners.PROGRAMS / 'iodine' / name else b''))
    assert banners.stale(FACTS) == ['iodine']


def test_iodine_is_drawn_as_a_sibling_of_fonts():
    """Fifteen cards beside the name in a banner, the first row of five in a square picture."""
    fact = FACTS['iodine']
    assert len(banners.shown(fact, False)) == 15 and len(banners.shown(fact, True)) == 5
    assert banners.strip('iodine', fact, True).count('<svg') == 15
    assert set(banners.files(fact)) == set(art.outputs())


def test_the_symbols_are_the_ones_of_the_list():
    """docs/program-banners.md names the source, style, code point and digest of each."""
    rows = re.findall(r'^\| (\w+) \| (Regular|Filled|Accent) \| U\+(\w+) \| `(\w{64})` \|$',
                      (art.ROOT / 'docs/program-banners.md').read_text(), re.M)
    assert [f'{name} {code}' for name, _, code, _ in rows] == [text for text, _ in FACTS['iodine']['strip']]
    folder = banners.PROGRAMS / 'iodine/symbols'
    assert {p.stem for p in folder.iterdir()} == {name for name, *_ in rows}
    for name, _, _, digest in rows:
        assert sha256((folder / f'{name}.svg').read_bytes()).hexdigest() == digest
    # Named here again, from icons/<style>/ of Impossible SDK, so two styles cannot change places in the list.
    styles = dict(Regular='Search Settings Folder Calendar Game', Filled='Home Save Heart Cloud', Accent='Mail Camera Lock Wifi Microphone Download')
    assert {name: style for name, style, *_ in rows} == {name: style for style, names in styles.items() for name in names.split()}
    assert {name: digest for name, *_, digest in rows} == FACTS['iodine']['symbols']


def test_another_style_of_a_symbol_is_refused(family, monkeypatch):
    before = snapshot(family)
    path, good = family / 'iodine/symbols/Mail.svg', (family / 'iodine/symbols/Mail.svg').read_bytes()
    path.write_bytes((family / 'iodine/symbols/Camera.svg').read_bytes())
    monkeypatch.setattr(banners, 'PROGRAMS', family)
    with pytest.raises(ValueError, match='iodine: Mail.svg is not the drawing whose digest'):
        banners.main(['iodine'])
    path.write_bytes(good)
    assert snapshot(family) == before


def test_the_size_of_a_symbol_does_not_hang_on_how_it_is_written(tmp_path):
    good = (banners.PROGRAMS / 'iodine/symbols/Search.svg').read_text()
    (tmp_path / 'other.svg').write_text(good.replace('width="20" height="20"', "height='20.0' width='20'"))
    svg = banners.symbol(tmp_path / 'other.svg')
    assert 'width="40"' in svg and 'height="40"' in svg


def difference(a, b):
    """The largest difference of one channel between two pictures."""
    with Image.open(a) as one, Image.open(b) as two:
        assert one.size == two.size
        return max(high for _, high in ImageChops.difference(one.convert('RGBA'), two.convert('RGBA')).getextrema())


def test_iodine_drawn_into_an_empty_folder_is_the_one_of_the_repository(tmp_path):
    banners.draw('iodine', FACTS['iodine'], tmp_path / 'new')
    made = {str(p.relative_to(tmp_path / 'new')) for p in (tmp_path / 'new').rglob('*') if p.is_file()}
    assert made == set(art.outputs())
    for name in made:
        assert difference(tmp_path / 'new' / name, banners.PROGRAMS / 'iodine' / name) <= 8, name


def on_page(name, selector, question):
    """Ask the browser about the elements of one picture of Iodine."""
    fact, social = FACTS['iodine'], name == 'social-preview.png'
    width, height, _ = art.PROMOS[name]
    light = name == 'banner-light.png'
    html = art.page(light, width, height, social, fact['name'], fact['line'], banners.picture(fact), banners.strip('iodine', fact, light, social),
                    banners.pieces(light) + ('' if social else banners.CARDS), not social)
    with sync_playwright() as api:
        browser = api.chromium.launch(executable_path=art.chrome())
        page = browser.new_page(viewport=dict(width=width, height=height))
        page.set_content(html)
        page.evaluate('document.fonts.ready')
        found = page.locator(selector).evaluate_all(question)
        browser.close()
    return found


def test_a_changed_symbol_changes_its_own_card(tmp_path, family, monkeypatch):
    monkeypatch.setattr(banners, 'PROGRAMS', family)
    symbols = family / 'iodine/symbols'
    (symbols / 'Mail.svg').write_bytes((symbols / 'Search.svg').read_bytes())
    banners.draw('iodine', FACTS['iodine'], tmp_path / 'new')
    for name in art.PROMOS:
        with Image.open(tmp_path / 'new' / name) as new, Image.open(family / 'iodine' / name) as old:
            box = ImageChops.difference(new.convert('RGB'), old.convert('RGB')).convert('L').point(lambda v: 255 if v > 8 else 0).getbbox()
        scale = art.PROMOS[name][2]
        left, top = on_page(name, '.card', 'cards => [cards[1].children[0].getBoundingClientRect()].map(b => [b.left, b.top])[0]')
        assert box and all(v >= scale * low for v, low in zip(box, (left, top))) and all(v <= scale * (low + 40) for v, low in zip(box[2:], (left, top))), name


def test_a_card_without_its_symbol_stops_the_run(tmp_path, family, monkeypatch):
    monkeypatch.setattr(banners, 'PROGRAMS', family)
    (family / 'iodine/symbols/Mail.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20" width="20" height="20"></svg>')
    with pytest.raises(ValueError, match='the card Mail E715 has no symbol'):
        banners.draw('iodine', FACTS['iodine'], tmp_path / 'new')


CARDS = """cards => cards.map(card => {
    const inside = e => { const a = card.getBoundingClientRect(), b = e.getBoundingClientRect(); return b.width > 0 && b.left >= a.left && b.right <= a.right && b.top >= a.top && b.bottom <= a.bottom }
    const [svg, code, name] = card.children
    return [[...svg.querySelectorAll('path,circle,rect,ellipse,line')].map(e => e.getAttribute('d')), name.textContent, code.textContent, [svg, code, name].every(inside),
        code.getBoundingClientRect().left > svg.getBoundingClientRect().right]})"""


@pytest.mark.parametrize('name', art.PROMOS)
def test_each_card_holds_its_symbol_name_and_code(name):
    import xml.etree.ElementTree as ET
    fact, social = FACTS['iodine'], name == 'social-preview.png'
    found = on_page(name, '.card', CARDS)
    wanted = []
    for text, _ in banners.shown(fact, social):
        symbol, code = text.split()
        root = ET.parse(banners.PROGRAMS / f'iodine/symbols/{symbol}.svg').getroot()
        wanted.append([[p.get('d') for p in root.iter() if p.tag.rpartition('}')[2] not in ('svg', 'g', 'defs', 'mask')], symbol, code, True, True])
    assert len(wanted) == (5 if social else 15) and found == wanted


@pytest.mark.parametrize('piece, reason', [
    (['../Mail E715', 'card'], 'unknown piece'), (['Mail', 'card'], 'unknown piece'), (['Mail E715', 'card cell'], 'unknown piece'),
    (['Post E715', 'card'], 'unknown symbol Post.svg')])
def test_a_wrong_card_is_refused(tmp_path, monkeypatch, piece, reason):
    facts = tmp_path / 'facts.json'
    facts.write_text(json.dumps(dict(iodine=FACTS['iodine'] | dict(strip=[piece, *FACTS['iodine']['strip'][1:]]))))
    monkeypatch.setattr(banners, 'FACTS', facts)
    with pytest.raises(ValueError, match=reason):
        banners.main([])


@pytest.mark.parametrize('inside', ['<script>1</script>', '<path STYLE="fill:red" d="M0 0"/>', '<path onLoad="x()" d="M0 0"/>', '<path onload="x()" d="M0 0"/>', '<use href="https://a.example/x"/>', '<path style="fill:red" d="M0 0"/>',
                                    '<path fill="url(https://a.example/x)" d="M0 0"/>', '<image/>', '<path'])
def test_a_symbol_with_more_than_shapes_is_refused(family, monkeypatch, inside):
    before = snapshot(family)
    path = family / 'iodine/symbols/Mail.svg'
    good = path.read_bytes()
    path.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20" width="20" height="20">{inside}</svg>')
    monkeypatch.setattr(banners, 'PROGRAMS', family)
    with pytest.raises(ValueError, match='Mail.svg: a symbol holds shapes alone'):
        banners.main([])
    path.write_bytes(good)
    assert snapshot(family) == before


def test_a_record_that_cannot_be_replaced_leaves_everything_as_it_was(family, monkeypatch):
    """The pictures and their record are one publication."""
    banners.RECORD.write_text('{}')
    before = snapshot(family)
    monkeypatch.setattr(banners, 'draw', lambda key, fact, folder: [folder.mkdir(parents=True), *((folder / n).write_bytes(b'new') for n in art.PROMOS)])
    real = Path.replace
    def replace(path, target):
        if Path(target) == banners.RECORD:
            raise PermissionError('in use')
        return real(path, target)
    monkeypatch.setattr(Path, 'replace', replace)
    publish = art.publish
    monkeypatch.setattr(art, 'publish', lambda folder, _, last: publish(folder, family, last))
    with pytest.raises(PermissionError):
        banners.main(['sudoku'])
    assert snapshot(family) == before and banners.RECORD.read_text() == '{}'
    monkeypatch.setattr(Path, 'replace', real)
    banners.main(['sudoku'])
    assert (family / 'sudoku/banner-dark.png').read_bytes() == b'new' and 'sudoku' in json.loads(banners.RECORD.read_text())


def test_each_size_of_the_icon_comes_from_its_master(tmp_path):
    """The bolder master up to 64 pixels, the detailed one above, in the PNG files and in the frames of icon.ico."""
    home = banners.PROGRAMS / 'iodine'
    assert {p.name for p in (home / 'png').iterdir()} == {f'icon-{n}.png' for n in (16, 20, 24, 32, 48, 64, 128, 256)}

    def far(image, size, master):
        """The largest difference of one channel, the alpha too, from the drawing made for this size."""
        art.run(['rsvg-convert', '-w', str(size), '-h', str(size), str(home / f'icon/{master}.svg'), '-o', str(tmp_path / 'one.png')])
        with Image.open(tmp_path / 'one.png') as wanted:
            return max(high for _, high in ImageChops.difference(image.convert('RGBA'), wanted.convert('RGBA')).getextrema())
    with Image.open(home / 'icon.ico') as icon:
        assert icon.ico.sizes() == {(n, n) for n in (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)}
        pictures = [(n, icon.ico.getimage((n, n)).copy()) for n, _ in icon.ico.sizes()]
    files = [(int(p.stem.split('-')[1]), Image.open(p).convert('RGBA')) for p in (home / 'png').iterdir()]
    assert all(dict(pictures)[size].convert('RGBA').tobytes() == image.tobytes() for size, image in files), 'a frame is not its PNG file'
    pictures += files
    # The files are, byte for byte, the ones of the record, on every computer. On the renderer that made them each
    # frame then equals its drawing. Another version rounds some shades otherwise, so there it can prove nothing more.
    assert 'iodine' not in banners.stale(FACTS)
    maker = subprocess.run(['rsvg-convert', '--version'], capture_output=True, text=True, check=True).stdout.startswith('rsvg-convert version 2.61.3')
    for size, image in pictures:
        right, wrong = ('icon-small', 'icon') if size <= 64 else ('icon', 'icon-small')
        assert image.size == (size, size) and (not maker or not far(image, size, right)) and far(image, size, right) < far(image, size, wrong), size


@pytest.mark.parametrize('name', ['png/icon-32.png', 'png/icon-256.png', 'icon.ico', 'banner-light.png'])
@pytest.mark.parametrize('lost', [True, False])
def test_a_lost_or_changed_file_of_iodine_is_named(monkeypatch, family, name, lost):
    home = family / 'iodine' / name
    home.unlink() if lost else home.write_bytes(home.read_bytes() + b' ')
    monkeypatch.setattr(banners, 'RECORD', art.ROOT / 'docs/quality/program-banners.json')
    real = banners.entry
    monkeypatch.setattr(banners, 'entry', lambda key, fact, folder: real(key, fact, family / key))
    assert banners.stale(FACTS) == ['iodine']


def test_the_scenes_are_six_different_pictures():
    scenes = [p.read_bytes() for p in (banners.PROGRAMS / 'screensavers/scenes').glob('*.png')]
    assert len(set(scenes)) == len(scenes) == len(FACTS['screensavers']['strip']) == 6


def test_a_killed_run_is_found_and_mended(tmp_path, monkeypatch):
    """Killed between two files, a run leaves a new picture beside an old record."""
    home = tmp_path / 'programs'
    shutil.copytree(banners.PROGRAMS, home)
    (home / 'sudoku/banner-dark.png').write_bytes((home / 'calculator/banner-dark.png').read_bytes())
    record = tmp_path / 'record.json'
    record.write_bytes(banners.RECORD.read_bytes())
    monkeypatch.setattr(banners, 'RECORD', record)
    real = banners.entry
    monkeypatch.setattr(banners, 'entry', lambda key, fact, folder: real(key, fact, home / key if folder == banners.PROGRAMS / key else folder))
    with pytest.raises(SystemExit, match='stale banners: sudoku;'):
        banners.main(['--check'])
    drawn = []

    def draw(key, fact, folder):
        drawn.append(key)
        shutil.copytree(banners.PROGRAMS / key, folder)
    monkeypatch.setattr(banners, 'draw', draw)
    publish = art.publish
    monkeypatch.setattr(art, 'publish', lambda folder, _, last: publish(folder, home, last))
    banners.main([])
    assert drawn == ['sudoku']
    banners.main(['--check'])
    assert record.read_bytes() == (art.ROOT / 'docs/quality/program-banners.json').read_bytes()
    assert not list(tmp_path.glob('*.tmp'))


def test_words_stay_words():
    html = art.page(True, 1280, 360, False, 'A<b>', 'x & "y" <img src=z>', strip='<b class="key">1</b>')
    assert 'A&lt;b&gt;' in html and 'x &amp; &quot;y&quot; &lt;img src=z&gt;' in html
    assert '<img src=z>' not in html
    assert '&lt;' in banners.strip('demo', dict(strip=[['<', 'key']]), True)


@pytest.fixture(scope='module')
def ground():
    out = io.BytesIO()
    Image.new('RGB', (200, 100), 'white').save(out, 'PNG')
    return out.getvalue()


@pytest.mark.parametrize('drawn', [True, False])
def test_a_piece_that_changes_no_pixel_is_refused(tmp_path, ground, drawn):
    image = Image.new('RGB', (200, 100), 'white')
    if drawn:
        image.paste('blue', (20, 20, 100, 80))
    image.save(tmp_path / 'banner.png')
    if drawn:
        return banners.inked(tmp_path / 'banner.png', ground, [[10, 10, 50, 40]], 2)
    with pytest.raises(ValueError, match='nothing drawn'):
        banners.inked(tmp_path / 'banner.png', ground, [[10, 10, 50, 40]], 2)


@pytest.mark.parametrize('count', [6, 7, 8, 9])
def test_every_length_of_a_strip_is_drawn_whole(tmp_path, count):
    """The widest pieces, in all three pictures: the renderer refuses one that is clipped or missing."""
    fact = FACTS['screensavers'] | dict(strip=(FACTS['screensavers']['strip'] * 2)[:count])
    banners.draw('screensavers', fact, tmp_path / 'demo')
    assert {p.name for p in (tmp_path / 'demo').iterdir()} == set(art.PROMOS)


def test_drawing_twice_gives_the_same_pictures(tmp_path):
    for run in 'ab':
        banners.draw('sudoku', FACTS['sudoku'], tmp_path / run)
    assert [p.read_bytes() for p in sorted((tmp_path / 'a').iterdir())] == [p.read_bytes() for p in sorted((tmp_path / 'b').iterdir())]


def test_a_missing_cell_of_a_row_is_refused(tmp_path, monkeypatch):
    looks = banners.pieces
    monkeypatch.setattr(banners, 'pieces', lambda light: looks(light) + '.cell:nth-child(4){visibility:hidden}')
    with pytest.raises(ValueError, match='nothing drawn'):
        banners.draw('sudoku', FACTS['sudoku'], tmp_path / 'demo')


@pytest.mark.parametrize('key', ['/tmp/elsewhere', '../elsewhere', 'Sudoku', ''])
def test_a_name_that_is_a_path_is_refused(tmp_path, monkeypatch, key):
    facts = tmp_path / 'facts.json'
    facts.write_text(json.dumps({key: FACTS['sudoku']}))
    monkeypatch.setattr(banners, 'FACTS', facts)
    with pytest.raises(ValueError, match='small letters'):
        banners.programs()


def test_a_program_dropped_from_the_facts_is_not_repaired_away(tmp_path, monkeypatch):
    facts, record = tmp_path / 'facts.json', tmp_path / 'record.json'
    facts.write_text(json.dumps({k: v for k, v in FACTS.items() if k != 'sudoku'}))
    record.write_bytes(banners.RECORD.read_bytes())
    monkeypatch.setattr(banners, 'FACTS', facts)
    monkeypatch.setattr(banners, 'RECORD', record)
    for arguments, reason in ([], 'sudoku: pictures without facts'), (['--check'], 'stale banners: sudoku'):
        with pytest.raises(SystemExit, match=reason):
            banners.main(arguments)
    assert record.read_bytes() == (art.ROOT / 'docs/quality/program-banners.json').read_bytes()


def test_a_second_run_draws_nothing(monkeypatch):
    monkeypatch.setattr(banners, 'draw', lambda *_: pytest.fail('drew a current program'))
    before, written = snapshot(banners.PROGRAMS), banners.RECORD.stat().st_mtime_ns
    banners.main([])
    assert snapshot(banners.PROGRAMS) == before and banners.RECORD.stat().st_mtime_ns == written


@pytest.mark.parametrize('strip, line, reason', [
    ('<b class="key">√</b>', 'A line.', 'a piece is drawn in'), ('<b class="key">1</b>', 'A line with √.', 'Plus Jakarta Sans 400 unavailable'),
    ('<b class="key" style="font-family:monospace">1</b>', 'A line.', 'a piece is drawn in')])
def test_a_font_of_this_computer_stops_the_render(tmp_path, strip, line, reason):
    html = art.page(True, 1280, 360, False, 'Test', line, strip=strip, looks=banners.pieces(True))
    with pytest.raises(ValueError, match=reason):
        art.shoot(art.chrome(), html, tmp_path / 'banner-light.png', 1280, 360, 1, 1)
