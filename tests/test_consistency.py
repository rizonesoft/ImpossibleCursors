"""tools/consistency.py: each rule refuses its own faulty drawing and passes a sound one, and an exception is held to
the value it was given for."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import consistency  # noqa: E402
from gitfixtures import APPROVED_ART, git, run_tree  # noqa: E402


def svg(body, size=48):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}">{body}</svg>'


def disc(x=24, y=24, r=20, fill='#1B74E2'):
    return svg(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{fill}"/>')


def at(revision, name):
    return subprocess.run(['git', 'show', f'{revision}:icons/src/{name}'], cwd=ROOT, check=True, capture_output=True, text=True).stdout


def said(main=None, accepted=(), **small):
    drawings = {16: small.get('small16', disc()), 24: small.get('small24', disc())}
    records = {(r['icon'], r['rule'], r['size']): r for r in accepted}
    return list(consistency.problems('demo', consistency.measure(main or disc(), drawings), records))


def test_a_sound_family_passes():
    assert said() == []


@pytest.mark.parametrize('side, x, y', [('left', 21, 24), ('right', 27, 24), ('top', 24, 21), ('bottom', 24, 27)])
def test_a_pixel_on_the_edge_is_named_with_its_side(side, x, y):
    line, = said(small16=disc(x, y, 19))  # two units from the edge, where a pixel is three
    assert line.startswith(f'consistency: demo: margin at 16 px: {side} ') and 'the limit is alpha 0' in line


def test_the_margin_is_one_clear_pixel():
    assert said(small16=disc(r=21)) == []  # 14 px across
    found = said(small16=disc(r=22.05))  # 14.7 px across: the faintest pixel counts
    assert len(found) == 4 and all('margin at 16 px' in line for line in found)


def test_another_outline_is_refused():
    ring = svg('<circle cx="24" cy="24" r="17" fill="none" stroke="#1B74E2" stroke-width="6"/>')
    line, = said(small24=ring)
    assert 'outline at 24 px: overlap 0.' in line and 'at least 0.75' in line


def test_another_width_to_height_is_refused():
    wide = svg('<rect x="4" y="10" width="40" height="28" rx="2" fill="#1B74E2"/>')
    square = svg('<rect x="6" y="6" width="36" height="36" rx="2" fill="#1B74E2"/>')
    assert [line.split(':')[2] for line in said(wide, small16=square, small24=wide)] == [' shape at 16 px']


def test_the_deep_gold_archive_of_an_earlier_set_is_refused_and_the_approved_one_passes():
    for revision, expected in (('febaada3', {'colour at 16 px', 'colour at 24 px'}), (APPROVED_ART, set())):
        found = said(at(revision, 'file_archive.svg'), small16=at(revision, 'file_archive.16.svg'), small24=at(revision, 'file_archive.24.svg'))
        assert {line.split(': ')[2] for line in found} == expected


@pytest.mark.parametrize('part, x, y', [('across', -1, 0), ('across', 1, 0), ('down', 0, -1), ('down', 0, 1)])
def test_two_pixels_off_centre_is_refused_in_each_direction(part, x, y):
    def moved(px):
        return disc(24 + 2 * px * x, 24 + 2 * px * y, 14)  # 24 px: one pixel is two units
    assert said(small24=moved(0)) == said(small24=moved(1)) == []
    line, = said(small24=moved(2))
    assert f'centre at 24 px: {part} {2 * (x + y)},' in line


def limits(rule, good, bad):
    """The value on the limit passes and the one just beyond it is refused, whatever the drawing."""
    part = next(iter(good))
    assert list(consistency.problems('demo', {(rule, 16): good}, {})) == []
    line, = consistency.problems('demo', {(rule, 16): bad}, {})
    assert f'{rule} at 16 px: {part} ' in line


@pytest.mark.parametrize('rule, part, good, bad', [
    ('margin', 'top', 0, 1), ('outline', 'overlap', .75, .7499), ('shape', 'ratio', 1.25, 1.2501), ('shape', 'ratio', .8, .7999),
    ('colour', 'blue', 30, 30.01), ('colour', 'red', -30, -30.01), ('centre', 'down', 1, 1.5), ('centre', 'across', -1, -1.5),
    ('size', 'fill', .88, .8799)])
def test_each_limit_is_inclusive(rule, part, good, bad):
    limits(rule, {part: good}, {part: bad})


@pytest.mark.parametrize('channel, fill', [('red', '#4074E2'), ('green', '#1B99E2'), ('blue', '#1B74BD')])
def test_one_channel_is_enough_in_either_direction(channel, fill):
    line, = said(small16=disc(fill=fill))
    assert f'colour at 16 px: {channel} ' in line
    line, = said(disc(fill=fill), small16=disc(), small24=disc(fill=fill))
    assert f'colour at 16 px: {channel} ' in line


def test_a_missing_arc_is_found_before_any_exception():
    found = said(at(APPROVED_ART, 'settings_network.svg'), small16=at(APPROVED_ART, 'settings_network.16.svg'),
                 small24=at(APPROVED_ART, 'settings_network.24.svg'))
    assert 'consistency: demo: outline at 16 px: overlap 0.39' in '\n'.join(found)


def test_a_main_drawing_at_70_percent_is_refused():
    line, = said(disc(r=14))
    assert line.startswith('consistency: demo: size: fill 0.7')


def test_an_empty_drawing_is_told():
    with pytest.raises(ValueError, match='the 16 px drawing paints nothing'):
        said(small16=svg(''))


def record(**change):
    return {'icon': 'demo', 'rule': 'size', 'size': None, 'value': {'fill': 0.7}, 'owner': 'D06 T02 §17', 'reason': 'a test', **change}


def test_an_exception_is_held_to_its_value():
    assert said(disc(r=14), accepted=[record()]) == []
    line, = said(disc(r=12), accepted=[record()])
    assert 'fill 0.6' in line and 'worse than icons/exceptions.json accepts' in line
    line, = said(accepted=[record()])
    assert 'keeps the rule now, so remove its record' in line


@pytest.mark.parametrize('rule, value, now, faults', [
    ('margin', {'left': 80}, {'left': 80, 'right': 9}, ['right']),  # a new part under an old worst one
    ('margin', {'left': 80, 'right': 9}, {'left': 0, 'right': 9}, []),  # one of two repaired
    ('margin', {'left': 80}, {'left': 90, 'right': 0}, ['left']),
    ('colour', {'red': 44}, {'red': 44, 'green': 0, 'blue': -31}, ['blue']),
    ('colour', {'red': 44}, {'red': -40, 'green': 0, 'blue': 0}, ['red']),  # the other direction is another fault
    ('shape', {'ratio': 1.4}, {'ratio': .7}, ['ratio']),
    ('centre', {'across': 1.5}, {'across': 1.5, 'down': 1.5}, ['down'])])
def test_an_exception_covers_only_the_parts_it_names(rule, value, now, faults):
    accepted = consistency.exceptions(json.dumps([record(rule=rule, size=16, value=value)]))
    found = list(consistency.problems('demo', {(rule, 16): now}, accepted))
    assert [line.split(': ')[3].split()[0] for line in found] == faults


@pytest.mark.parametrize('records, message', [
    ({}, 'one list'), ([{'icon': 'demo'}], 'exactly'), ([record(note='x')], 'exactly'), ([record(rule='taste')], 'unknown rule'),
    ([record(rule='margin', size=20)], 'unknown rule or size'), ([record(size=16)], 'unknown rule or size'),
    ([record(icon=7)], 'unknown rule or size'), ([record(value=0.7)], 'names each part'), ([record(value={})], 'names each part'),
    ([record(value={'fill': '0.7'})], 'names each part'), ([record(value={'fill': True})], 'names each part'),
    ([record(value={'fill': 0.9})], 'names each part'), ([record(value={'left': 80})], 'names each part'),
    ([record(owner='later')], 'owner is a section'), ([record(owner=None)], 'owner is a section'),
    ([record(reason=' ')], 'reason is empty'), ([record(), record()], 'named twice')])
def test_a_malformed_exception_is_refused(records, message):
    with pytest.raises(ValueError, match=message):
        consistency.exceptions(json.dumps(records))


def test_an_exception_for_no_icon_is_refused():
    accepted = consistency.exceptions(json.dumps([record(icon='gone')]))
    assert consistency.strays(['demo'], accepted) == ['icons/exceptions.json: gone: no such icon']


def test_every_owner_is_a_section_of_the_plan():
    for accepted in consistency.exceptions((ROOT / consistency.EXCEPTIONS).read_bytes()).values():
        domain, file, section = accepted['owner'].replace('§', '').split()
        plan, = (ROOT / 'todo').glob(f'{domain[1:]}-*/TODO-{file[1:]}-*.md')
        assert f'\n## {section}. ' in plan.read_text(encoding='utf-8'), accepted


@pytest.fixture
def checkout(tmp_path):
    for name in ('app_demo', 'other'):
        folder = tmp_path / ('icons/apps' if name.startswith('app_') else 'icons/src')
        folder.mkdir(parents=True)
        for suffix in ('', '.16', '.24'):
            (folder / f"{name.removeprefix('app_')}{suffix}.svg").write_text(disc())
    (tmp_path / 'icons/status.json').write_text(json.dumps({'app_demo': {}, 'other': {}}))
    (tmp_path / consistency.EXCEPTIONS).write_text('[]')
    return tmp_path


def test_the_command(checkout, capsys):
    assert consistency.main([], checkout) == 0
    assert '2 icons, 0 exceptions, 0 problems' in capsys.readouterr().out
    assert consistency.main(['--table'], checkout) == 0
    assert '| size | at least 0.88 | 0 | none | none | other, fill 1' in capsys.readouterr().out
    (checkout / 'icons/apps/demo.svg').write_text(disc(r=14))
    assert consistency.main([], checkout) == 1
    assert 'consistency: app_demo: size: fill 0.7' in capsys.readouterr().out
    (checkout / 'icons/src/other.svg').write_text(disc(r=13))
    assert consistency.main(['--table'], checkout) == 0
    assert '| size | at least 0.88 | 2 | other, fill 0.65' in (out := capsys.readouterr().out) and out.rstrip().endswith('| none |')
    (checkout / consistency.EXCEPTIONS).write_text('[')
    assert consistency.main([], checkout) == 1


@pytest.mark.parametrize('name', ['apps/demo.16.svg', 'src/other.24.svg', 'src/other.svg'])
def test_a_family_without_a_drawing_and_a_drawing_without_a_family_are_named(name, checkout, capsys):
    (checkout / 'icons' / name).rename(checkout / 'icons/src/orphan.svg')
    assert consistency.main([], checkout) == 1
    assert capsys.readouterr().out.splitlines() == sorted([
        f'consistency: icons/{name}: missing', 'consistency: icons/src/orphan.svg: belongs to no icon of icons/status.json'])


def test_the_sheet_shows_each_drawing_over_its_own_outline(checkout, capsys):
    from PIL import Image
    bars = {'.16': ('#C02020', 8), '.24': ('#20A040', 20), '': ('#2040C0', 32)}  # each at a height of its own
    for end, (fill, y) in bars.items():
        (checkout / f'icons/apps/demo{end}.svg').write_text(svg(f'<rect x="4" y="{y}" width="40" height="8" fill="{fill}"/>'))
    target = checkout / 'build/icons/app_demo.shapes.png'
    assert consistency.main(['--sheet', 'app_demo'], checkout) == 0
    with Image.open(target) as picture:
        for column, (fill, y) in enumerate(bars.values()):
            x, colour = 24 + column * 408 + 192, tuple(bytes.fromhex(fill[1:]))
            for _, other in bars.values():
                own = other == y
                assert picture.getpixel((x, 24 + (other + 4) * 8)) == (colour if own else (0xF3, 0xF3, 0xF3))
                assert picture.getpixel((x, 432 + (other + 4) * 8)) == ((32, 32, 32) if own else (0xF3, 0xF3, 0xF3))


@pytest.mark.parametrize('step', ['save', 'replace'])
def test_a_picture_that_cannot_be_written_keeps_the_old_one(step, checkout, capsys, monkeypatch):
    from PIL import Image

    def full(*args):
        raise OSError(28, 'No space left on device')
    target = checkout / 'build/icons/app_demo.shapes.png'
    assert consistency.main(['--sheet', 'app_demo'], checkout) == 0
    before = target.read_bytes()
    (checkout / 'icons/apps/demo.svg').write_text(disc(r=14))
    with monkeypatch.context() as patch:
        patch.setattr(*((Image.Image, 'save', full) if step == 'save' else (os, 'replace', full)))
        assert consistency.main(['--sheet', 'app_demo'], checkout) == 1
    assert str(target) in (error := capsys.readouterr().err) and 'No space left' in error
    assert target.read_bytes() == before and [path.name for path in target.parent.iterdir()] == [target.name]
    assert consistency.main(['--sheet', 'app_demo'], checkout) == 0 and target.read_bytes() != before


def test_a_picture_of_no_icon_writes_nothing(checkout, capsys):
    assert consistency.main(['--sheet', '../../demo'], checkout) == 1
    assert '../../demo: no such icon' in capsys.readouterr().err and not (checkout / 'build').exists()


@pytest.fixture
def small_pack(tmp_path):
    """A repository of its own with the tools and the clock, enough for the drawings to be judged from the index."""
    root = tmp_path / 'pack'
    for folder in ('tools', 'parts', 'contract'):
        shutil.copytree(ROOT / folder, root / folder, ignore=shutil.ignore_patterns('__pycache__'))
    shutil.copyfile(ROOT / 'palette.json', root / 'palette.json')
    (root / 'icons/apps').mkdir(parents=True)
    for end in ('', '.16', '.24'):
        shutil.copyfile(ROOT / f'icons/apps/clock{end}.svg', root / f'icons/apps/clock{end}.svg')
    (root / consistency.EXCEPTIONS).write_text('[]\n')
    git(root, 'init', '-q', '-b', 'main')
    git(root, 'add', '.')
    git(root, 'commit', '-q', '-m', 'start')
    return root


def staged(root, tool='tools/check.py', *args):
    _, out, err = run_tree([sys.executable, tool, *(args or ('--staged',))], cwd=root, timeout=600)
    assert 'Traceback' not in out + err, err
    return [line for line in (out + err).splitlines() if 'consistency' in line or 'exceptions.json' in line]


def shift(root):
    path = root / 'icons/apps/clock.24.svg'
    sound = path.read_text(encoding='utf-8')
    start = sound.index('>', sound.index('<svg')) + 1
    path.write_text(f"{sound[:start]}<g transform=\"translate(4 0)\">{sound[start:].replace('</svg>', '</g></svg>')}", encoding='utf-8')
    return path, sound


def test_the_hook_judges_the_staged_drawing_not_the_working_copy(small_pack):
    path, sound = shift(small_pack)
    git(small_pack, 'add', '.')
    path.write_text(sound, encoding='utf-8')
    assert any('app_clock: centre at 24 px: across 1.5,' in line for line in staged(small_pack))
    git(small_pack, 'reset', '-q', '--hard')
    with (small_pack / consistency.EXCEPTIONS).open('a') as stream:
        stream.write('\n')  # a sound change to stage, beside a faulty drawing that is not staged
    git(small_pack, 'add', '.')
    shift(small_pack)
    assert staged(small_pack) == []


def test_the_hook_judges_the_staged_exceptions(small_pack):
    path = small_pack / consistency.EXCEPTIONS
    path.write_text(json.dumps([record(icon='app_clock')]))
    git(small_pack, 'add', '.')
    path.write_text('[]\n')
    assert any('app_clock: size: keeps the rule now' in line for line in staged(small_pack))
    path.unlink()
    git(small_pack, 'add', '.')
    assert any('No such file' in line and 'exceptions.json' in line for line in staged(small_pack))


def test_a_tree_without_git_is_judged_and_a_consumer_archive_is_not(small_pack):
    shift(small_pack)
    shutil.rmtree(small_pack / '.git')
    assert any('app_clock: centre at 24 px' in line for line in staged(small_pack, 'tools/check.py', '--require-asset', 'icon', 'clock'))
    (small_pack / consistency.EXCEPTIONS).unlink()
    command = f"import sys; sys.path.insert(0, {str(ROOT / 'tools')!r}); import check; from pathlib import Path; check.main(Path('.'))"
    assert staged(small_pack, '-c', command) == []


def test_the_limits_and_the_measured_rows_are_in_the_record_and_in_the_rules():
    icons = json.loads((ROOT / 'icons/status.json').read_text(encoding='utf-8'))
    record = (ROOT / 'docs/quality/consistency.md').read_text(encoding='utf-8')
    for row in consistency.table({icon: consistency.family(icon, consistency.source(icon)) for icon in icons}):
        assert row in record
    rules = (ROOT / 'docs/icons.md').read_text(encoding='utf-8').partition('### Do the three drawings look like one icon?')[2]
    low, high = consistency.SHAPE
    for text in (f'at least {consistency.OVERLAP} of what', f'{low} to {high} times', f'within {consistency.COLOUR} of 255',
                 f'at most {consistency.CENTRE} px', f'at least {consistency.SIZE} of the live area'):
        assert text in rules
