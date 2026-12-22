"""The README banners of the programs match their facts, and a failed render leaves the old ones."""
import io
import json
import shutil

from PIL import Image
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
    monkeypatch.setattr(art, 'publish', lambda folder, _: real(folder, home))
    with pytest.raises(ValueError, match=failed):
        banners.main(['sudoku'])
    assert snapshot(home) == before


def test_the_four_programs_are_there():
    assert set(FACTS) == {'calculator', 'minesweeper', 'sudoku', 'screensavers'}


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
    monkeypatch.setattr(art, 'publish', lambda folder, _: publish(folder, home))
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
