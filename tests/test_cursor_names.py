"""Shipped alias contract and cursor catalogue."""
import json
import re
import shutil
import struct
from pathlib import Path
from xml.etree import ElementTree

import adwaita_quality
import check
import cursor_quality
import pack_inputs
import pytest

import pack
import wincursor
import xcursor

ROOT = Path(__file__).resolve().parents[1]
SPEC = pack.read(ROOT / 'contract/os.json')
# Written here by hand a second time: what is lost from catalogue.json is a fault, and not a smaller set.
DRAWN = ('windows-11', 'mac', 'desktop')
SEVEN = {'pencil', 'brush', 'eraser', 'fill', 'color-picker', 'rotate', 'dot'}
MORE = {**{name: name for name in SEVEN}, 'draft': 'pencil', 'exchange': 'rotate'}
POINTS = {'pencil': [2, 22], 'brush': [2, 22], 'eraser': [5, 20], 'fill': [4, 23], 'color-picker': [2, 23], 'rotate': [13, 14], 'dot': [16, 16]}


def test_approved_map():
    names = check.cursor_names(ROOT, SPEC)
    assert len(names) == 59 and len(set(names.values())) == 25
    assert pack_inputs.more(ROOT) == (MORE, list(DRAWN))
    assert pack_inputs.own_names(ROOT, 'linux', names) == names and not pack_inputs.loose(ROOT, 'linux')
    for theme in DRAWN:
        base, own = ROOT / 'cursors' / theme, pack_inputs.own_names(ROOT, theme, names)
        assert own == names | MORE and set(pack_inputs.loose(ROOT, theme)) == SEVEN
        pack.cursor_sources(base / 'src', set(own.values()))
        assert set(own.values()) == pack.read(base / 'src/hotspots.json')['hotspots'].keys()
        assert own.keys() == {p.name for p in (base / 'xcursor').iterdir()}


def copied(root, theme):
    shutil.copytree(ROOT / 'cursors' / theme, root / 'cursors' / theme)
    shutil.copy(ROOT / 'cursors/names.json', root / 'cursors')
    shutil.copy(ROOT / 'catalogue.json', root)
    return root / 'cursors' / theme


def read_set(root, theme):
    names = pack_inputs.own_names(root, theme, pack.read(root / 'cursors/names.json'))
    pack.cursor_sources(root / 'cursors' / theme / 'src', set(names.values()))
    cursor_quality.inspect(root, theme, None)


@pytest.mark.parametrize('theme', DRAWN)
def test_what_is_lost_from_a_set_is_noticed(tmp_path, theme):
    folder = copied(tmp_path, theme)
    (folder / 'src/brush.svg').rename(tmp_path / 'kept')
    with pytest.raises(ValueError, match='brush.svg'):
        read_set(tmp_path, theme)
    (tmp_path / 'kept').rename(folder / 'src/brush.svg')
    shutil.copy(folder / 'src/dot.svg', folder / 'src/needle.svg')
    with pytest.raises(ValueError, match='needle.svg'):
        read_set(tmp_path, theme)
    (folder / 'src/needle.svg').unlink()
    (folder / 'xcursor/exchange').rename(tmp_path / 'kept')
    with pytest.raises((ValueError, FileNotFoundError), match='exchange'):
        read_set(tmp_path, theme)
    (tmp_path / 'kept').rename(folder / 'xcursor/exchange')
    listed = pack.read(tmp_path / 'catalogue.json')
    listed['more']['sets'].remove(theme)
    (tmp_path / 'catalogue.json').write_text(json.dumps(listed))
    with pytest.raises(ValueError, match='pencil.svg'):
        read_set(tmp_path, theme)


@pytest.mark.parametrize(('change', 'why'), [
    (lambda m: m['names'].update(quill='feather'), 'quill leads to feather'), (lambda m: m['names'].update(draft='exchange'), 'draft leads to exchange'),
    (lambda m: m['names'].update(arrow='arrow'), 'every set has already'), (lambda m: m['names'].update(default='default'), 'every set has already'),
    (lambda m: m['sets'].append('linux'), 'drawn here'), (lambda m: m['sets'].append('mac'), 'once each'), (lambda m: m.pop('sets'), 'names its sets')])
def test_a_wrong_list_of_the_seven(tmp_path, change, why):
    listed = pack.read(ROOT / 'catalogue.json')
    change(listed['more'])
    (tmp_path / 'catalogue.json').write_text(json.dumps(listed))
    with pytest.raises(ValueError, match=why):
        pack_inputs.own_names(tmp_path, 'mac', pack.read(ROOT / 'cursors/names.json'))


@pytest.mark.parametrize('theme', DRAWN)
@pytest.mark.parametrize('name', sorted(SEVEN))
def test_the_point_that_clicks_is_on_the_drawing(theme, name):
    """In every size of the file for Windows and of the one for Linux: on the tip, and for the rotating arrow the free middle."""
    info = pack.read(ROOT / f'cursors/{theme}/src/hotspots.json')
    assert info['hotspots'][name] == POINTS[name] and name in info['pixel_centres']
    data = (ROOT / f'cursors/{theme}/windows/{name}.cur').read_bytes()
    held = wincursor.held(data)
    assert list(held) == list(xcursor.rendered(ROOT, theme)) and len(held) == 17
    linux = {i.nominal: (i.x, i.y) for i in xcursor.decode((ROOT / f'cursors/{theme}/xcursor/{name}').read_bytes(), name)}
    assert linux.keys() == {24, 32, 48, 64, 96}
    for size, frame in zip(held, wincursor.read_cur(data, held), strict=True):
        at = tuple(int(((v + .5) * size - .5) // 32) for v in POINTS[name])
        assert (frame.x, frame.y) == at == linux.get(size, at)
        alpha = frame.image.getchannel('A')
        assert (alpha.getpixel((frame.x, frame.y)) == 0) if name == 'rotate' else (alpha.getpixel((frame.x, frame.y)) > 90)
        if name in ('pencil', 'brush', 'color-picker'):     # the tip is the end, but for its edge
            seen, edge = alpha.point(lambda a: 255 * (a > 90)), 2 if theme == 'desktop' else 1
            left, _, _, bottom = seen.getbbox()
            assert frame.x - left <= size * edge / 32 + 2 and bottom - frame.y <= size * (edge + 1) / 32 + 2
        if name == 'dot':       # small enough to see beside it
            box = alpha.point(lambda a: 255 * (a > 25)).getbbox()
            assert box[0] <= frame.x < box[2] and max(box[2] - box[0], box[3] - box[1]) <= size * (6 if theme == 'desktop' else 5) / 32 + 2


def test_contract_name():
    files = SPEC['cursors']['files'] + [{'name': 'new_shape'}]
    with pytest.raises(ValueError, match=r'cursors/names\.json: missing contract cursor names .*new_shape'):
        check.cursor_names(ROOT, {'cursors': {'files': files}})


@pytest.mark.parametrize('theme', ['windows-11', 'mac', 'desktop'])
def test_every_file_shows_the_drawing_of_its_name(theme, tmp_path):
    """Two files exchanged while all 59 names and the map stay: also two whose points are the same, which only the pictures tell."""
    cursor_quality.verify(ROOT, theme, cursor_quality.inspect(ROOT, theme, None))
    names, info = pack.read(ROOT / 'cursors/names.json'), pack.read(ROOT / f'cursors/{theme}/src/hotspots.json')['hotspots']
    assert info['zoom-in'] == info['zoom-out']
    (tmp_path / 'docs').mkdir()
    shutil.copytree(ROOT / 'docs/quality', tmp_path / 'docs/quality')
    for one, other in (('text', 'default'), ('zoom-in', 'zoom-out')):
        shutil.rmtree(tmp_path / 'cursors', ignore_errors=True)
        shutil.copytree(ROOT / 'cursors' / theme, tmp_path / 'cursors' / theme)
        shutil.copy(ROOT / 'cursors/names.json', tmp_path / 'cursors')
        shutil.copy(ROOT / 'catalogue.json', tmp_path)
        folder = tmp_path / 'cursors' / theme / 'xcursor'
        first, second = ((folder / next(k for k, v in names.items() if v == names[n])).read_bytes() for n in (one, other))
        for alias, drawing in names.items():
            if drawing in (names[one], names[other]):
                (folder / alias).write_bytes(second if drawing == names[one] else first)
        with pytest.raises(ValueError, match='stale frame measurements|table|frame 0'):
            cursor_quality.verify(tmp_path, theme, cursor_quality.inspect(tmp_path, theme, None))


def test_the_command_gives_no_verdict_on_a_set_that_is_half_written(tmp_path):
    import sys

    from gitfixtures import run_tree
    for folder in ('tools', 'contract', 'docs/quality', 'docs/reviews', 'cursors/desktop'):
        shutil.copytree(ROOT / folder, tmp_path / folder, ignore=shutil.ignore_patterns('__pycache__', 'node_modules'))
    shutil.copy(ROOT / 'cursors/names.json', tmp_path / 'cursors')
    shutil.copy(ROOT / 'catalogue.json', tmp_path)
    command = [sys.executable, 'tools/cursor_quality.py', 'desktop', '--check']
    code, out, err = run_tree(command, cwd=tmp_path)
    assert (code, err) == (0, '') and '780 views verified' in out
    record = tmp_path / 'cursors/desktop/windows/outputs.json'
    record.write_bytes(record.read_bytes().replace(b'"pending": false', b'"pending": true'))
    code, out, err = run_tree(command, cwd=tmp_path)
    assert code == 1 and out == '' and 'cursors/desktop: its build has not ended' in err


@pytest.mark.parametrize('change', ['remove', 'swap'])
def test_wrong_alias(tmp_path, change):
    path = tmp_path / 'cursors/names.json'
    path.parent.mkdir()
    names = pack.read(ROOT / 'cursors/names.json')
    if change == 'remove':
        del names['default']
    else:
        a, b = 'bd_double_arrow', 'fd_double_arrow'
        names[a], names[b] = names[b], names[a]
        assert len(names) == 59 and len(set(names.values())) == 25
    path.write_text(json.dumps(names, sort_keys=True, indent=2) + '\n')
    with pytest.raises(ValueError, match='default' if change == 'remove' else 'alias map'):
        check.cursor_names(tmp_path, SPEC)


@pytest.mark.parametrize('theme', ['windows-11', 'mac', 'desktop'])
@pytest.mark.parametrize('drawing', ['arrow', 'crosshair'])
def test_target(theme, drawing):
    base = ROOT / 'cursors' / theme
    info = pack.read(base / 'src/hotspots.json')
    xy = info['hotspots'][drawing]
    centre = drawing in info['pixel_centres']
    assert centre == (drawing == 'crosshair')
    data = bytearray((base / 'xcursor' / drawing).read_bytes())
    for size, _, x, y, _, _ in cursor_quality.frames(bytes(data), drawing, xy, centre):
        assert [x, y] == [int(((v + .5) * size - .5) // 32) if centre else int(v * size / 32 + .5) for v in xy]
    offset = struct.unpack_from('<I', data, 24)[0]
    data[offset + 24] += 1
    with pytest.raises(ValueError, match='24 frame 0'):
        list(cursor_quality.frames(bytes(data), drawing, xy, centre))


@pytest.fixture
def catalogue(tmp_path):
    base = tmp_path / 'cursors'
    base.mkdir()
    for file in ('names.json', 'COPYING', 'themes.json'):
        shutil.copy(ROOT / 'cursors' / file, base)
    for alias in pack.read(base / 'names.json'):
        (base / alias).touch()
    for key in ('mac', 'windows-11', 'desktop'):
        (base / key).mkdir()
    shutil.copy(ROOT / 'LICENSE', tmp_path)
    return tmp_path


@pytest.mark.parametrize('problem', ['folder', 'licence', 'missing', 'duplicate', 'unregistered', 'absent'])
def test_catalogue(catalogue, problem):
    tmp_path = catalogue
    path = tmp_path / 'cursors/themes.json'
    registry = pack.read(path)
    rows = registry['themes']
    if problem == 'folder':
        next(t for t in rows if t['name'] == 'mac')['folder'] = 'cursors'
    elif problem == 'licence':
        next(t for t in rows if t['name'] == 'linux')['licence'] = 'LICENSE'
    elif problem == 'missing':
        rows[:] = [t for t in rows if t['name'] != 'windows-11']
    elif problem == 'duplicate':
        rows.append(rows[-1])
    elif problem == 'unregistered':
        (tmp_path / 'cursors/extra').mkdir()
    else:
        shutil.rmtree(tmp_path / 'cursors/mac')
    path.write_text(json.dumps(registry))
    with pytest.raises(ValueError, match='theme'):
        pack.cursor_catalogue(tmp_path)


def test_production_check_refuses_relabelled_diagonals(tmp_path):
    import hashlib
    import sys

    from gitfixtures import PACK_TIMEOUT, run_tree

    for folder in ('tools', 'design', 'contract', 'pack', 'cursors'):
        shutil.copytree(ROOT / folder, tmp_path / folder, ignore=shutil.ignore_patterns('__pycache__'))
    for file in ('CREDITS.md', 'LICENSE', 'catalogue.json', 'defaults.json', 'palette.json'):
        shutil.copyfile(ROOT / file, tmp_path / file)
    path = tmp_path / 'cursors/names.json'
    names = pack.read(path)
    a, b = 'bd_double_arrow', 'fd_double_arrow'
    names[a], names[b] = names[b], names[a]
    path.write_text(json.dumps(names, sort_keys=True, indent=2) + '\n')
    catalogue = tmp_path / 'cursors/themes.json'
    registry = pack.read(catalogue)
    registry['names_sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
    catalogue.write_text(json.dumps(registry))
    with pytest.raises(ValueError, match='alias map'):
        pack.cursor_catalogue(tmp_path)
    code, out, err = run_tree([sys.executable, 'tools/check.py'], cwd=tmp_path, timeout=PACK_TIMEOUT)
    assert code == 1 and 'cursors/names.json: cursor alias map changed' in err and 'Traceback' not in out + err, (out, err)


def test_linked_names(catalogue):
    path = catalogue / 'cursors/names.json'
    path.rename(catalogue / 'outside')
    path.symlink_to(catalogue / 'outside')
    with pytest.raises(ValueError, match='names.json'):
        check.cursor_names(catalogue, SPEC)


def test_duplicate_alias(catalogue):
    path = catalogue / 'cursors/names.json'
    path.write_text('{"arrow":"arrow","arrow":"wait"}')
    with pytest.raises(ValueError, match='duplicate.*names.json'):
        pack.cursor_catalogue(catalogue)


def test_historical_digest(catalogue, monkeypatch):
    approved = pack_inputs.CURSOR_ALIASES
    monkeypatch.setattr(pack_inputs, 'CURSOR_ALIASES', '0' * 64)
    names, _ = pack.cursor_catalogue(catalogue, archive_aliases=approved)
    assert len(names) == 59


def test_linux_exports(catalogue):
    folder = catalogue / 'cursors/linux/windows'
    folder.mkdir(parents=True)
    _, themes = pack.cursor_catalogue(catalogue)
    assert themes['linux']['folder'] == 'cursors'
    (folder.parent / 'xcursor').mkdir()
    with pytest.raises(ValueError, match='linux'):
        pack.cursor_catalogue(catalogue)


def test_source_inventory(tmp_path):
    source = tmp_path / 'src'
    shutil.copytree(ROOT / 'cursors/mac/src', source)
    names = pack.read(ROOT / 'cursors/names.json') | MORE
    pack.cursor_sources(source, set(names.values()))
    shutil.copy(source / 'arrow.svg', source / 'arrow-old.svg')
    with pytest.raises(ValueError, match='arrow-old.svg'):
        pack.cursor_sources(source, set(names.values()))


def test_adwaita_with_fourth_theme(tmp_path):
    base = tmp_path / 'cursors'
    shutil.copytree(ROOT / 'cursors', base, ignore=shutil.ignore_patterns('mac', 'windows-11', 'desktop'))
    shutil.copytree(ROOT / 'pack', tmp_path / 'pack')
    shutil.copy(ROOT / 'CREDITS.md', tmp_path)
    (base / 'extra').mkdir()
    assert (base / 'linux/windows').is_dir()
    path = base / 'themes.json'
    registry = pack.read(path)
    registry['themes'].append(pack.cursor_entry('extra'))
    path.write_text(json.dumps(registry))
    assert len(adwaita_quality.inventory(tmp_path)) == 34
    (base / 'unknown').mkdir()
    with pytest.raises(ValueError, match='unknown'):
        adwaita_quality.inventory(tmp_path)


def test_native_extremes():
    from PIL import Image, ImageChops

    for theme, expected in [('windows-11', 780), ('mac', 780), ('desktop', 780), ('linux', 1520)]:
        base = ROOT / 'cursors' / theme
        if theme == 'linux':
            groups = {names[0]: adwaita_quality.frames(names[0], data)
                      for names, data in adwaita_quality.inventory(ROOT)}
        else:
            info = pack.read(base / 'src/hotspots.json')
            aliases = {v: k for k, v in (pack.read(ROOT / 'cursors/names.json') | MORE).items()}
            groups = {key: cursor_quality.frames((base / 'xcursor' / aliases[key]).read_bytes(), key,
                                                 point, key in info['pixel_centres'])
                      for key, point in info['hotspots'].items()}
        views = 0
        for name, frames in groups.items():
            for size, index, _, _, _, image in frames:
                for level in (0, 255):
                    ground = Image.new('RGB', (size, size), (level,) * 3)
                    if theme == 'linux':
                        flat = adwaita_quality.blend(image, level, False)
                    else:
                        flat = Image.composite(image.convert('RGB'), ground, image.getchannel('A'))
                    assert ImageChops.difference(flat, ground).convert('L').getbbox(), (theme, name, size, index, level)
                    views += 1
        assert views == expected
        print(theme, views, 'native frame views on pure black and pure white')


def test_windows_verdicts():
    evidence = (ROOT / 'docs/quality/windows-11.csv').read_text()
    report = (ROOT / 'docs/quality/windows-11.md').read_text()
    incomplete = '\n'.join(line for line in report.splitlines() if not line.startswith('| progress |'))
    with pytest.raises(ValueError, match='visual results'):
        cursor_quality.verify_record('windows-11', evidence, incomplete)
    cursor_quality.verify_record('windows-11', evidence, report)


@pytest.mark.parametrize('name', ['progress', 'wait'])
@pytest.mark.parametrize('conflict', [False, True])
def test_loop_seam(name, conflict):
    evidence = (ROOT / 'docs/quality/windows-11.csv').read_text()
    report = (ROOT / 'docs/quality/windows-11.md').read_text()
    row = next(line for line in report.splitlines() if line.startswith(f'| {name} |'))
    changed = row + f'\n| {name} | Fail | Ring jumps. |' if conflict else f'| {name} | Pass | Visible. |'
    with pytest.raises(ValueError, match='visual'):
        cursor_quality.verify_record('windows-11', evidence, report.replace(row, changed))


def approval_block(drawing, decision):
    return (f'## Approved cursor exception for {drawing}\n\n```cursor-approval\n'
            + decision.replace(' / ', '\n') + '\n```\n')


def test_exception_verdict():
    evidence = (ROOT / 'docs/quality/windows-11.csv').read_text()
    report = (ROOT / 'docs/quality/windows-11.md').read_text()
    accepted = report.replace('| arrow | Pass |', '| arrow | Owner-approved exception |')
    with pytest.raises(ValueError, match='exception'):
        cursor_quality.verify_record('windows-11', evidence, accepted)
    decision = ('Rule=outline / Revision=66fffbe8039892ddaea1ca4e2e372c61e0c3dfa1 / '
                'Impact=soft tail at 24 px / Decision=Owner approved retaining the tail')
    section = approval_block('arrow', decision)
    accepted = section + '\n' + accepted
    for missing in ('', 'Rejected proposal\n\n' + section, section + '\n' + section,
                    '<details><summary>Rejected</summary>\n\n' + section + '\n</details>',
                    '<!-- ' + section + ' -->', section.replace('soft tail', 'sharp tail')):
        with pytest.raises(ValueError, match='section'):
            cursor_quality.verify_record('windows-11', evidence, accepted, section=missing)
    cursor_quality.verify_record('windows-11', evidence, accepted, section=section)
    compact = section.replace('\n\n```', '\n```').rstrip()
    cursor_quality.verify_record('windows-11', evidence, compact + '\n\n' + report.replace(
        '| arrow | Pass |', '| arrow | Owner-approved exception |'), section=compact)
    cursor_quality.verify_record('windows-11', evidence, accepted, section=section.rstrip())
    for field in decision.split(' / '):
        with pytest.raises(ValueError, match='exception'):
            cursor_quality.verify_record('windows-11', evidence, accepted.replace(field, ''))


def test_extreme_sheets(tmp_path):
    from PIL import Image

    evidence = cursor_quality.inspect(ROOT, 'windows-11', tmp_path, extremes=True)
    assert evidence == (ROOT / 'docs/quality/windows-11.csv').read_text()
    for n in cursor_quality.SIZES:
        with Image.open(tmp_path / f'windows-11-{n}.png') as sheet:
            assert sheet.getpixel((0, 0)) == (255, 255, 255)
            assert sheet.getpixel((624, 0)) == (0, 0, 0)


@pytest.mark.parametrize('wrapper', ['> ', '- ', '    ', '<!-- ', ''])
def test_decision_context(wrapper):
    evidence = (ROOT / 'docs/quality/windows-11.csv').read_text()
    report = (ROOT / 'docs/quality/windows-11.md').read_text().replace('| arrow | Pass |', '| arrow | Owner-approved exception |')
    note = ('Exception for arrow. Rule=outline / Revision=66fffbe8039892ddaea1ca4e2e372c61e0c3dfa1 / '
            'Impact=soft tail at 24 px / Decision=Owner approved retaining the tail')
    block = approval_block('arrow', note.split('. ', 1)[1])
    proposal = '\n'.join(wrapper + line for line in block.splitlines()) if wrapper else note
    with pytest.raises(ValueError, match='exception|section'):
        cursor_quality.verify_record('windows-11', evidence, block + '\n' + report, section=proposal)


def test_mac_decision(tmp_path):
    directory = tmp_path / 'docs/quality'
    directory.mkdir(parents=True)
    evidence = (ROOT / 'docs/quality/mac.csv').read_text()
    (directory / 'mac.csv').write_text(evidence)
    report = (ROOT / 'docs/quality/mac.md').read_text().replace('| alias | Fixed |', '| alias | Owner-approved exception |')
    note = ('Exception for alias. Rule=outline / Revision=66fffbe8039892ddaea1ca4e2e372c61e0c3dfa1 / '
            'Impact=soft tail at 24 px / Decision=Owner approved retaining the tail')
    note = approval_block('alias', note.split('. ', 1)[1])
    (directory / 'mac.md').write_text(note + '\n' + report)
    review = tmp_path / 'docs/reviews/05-cursors/D05-T01-s7.md'
    review.parent.mkdir(parents=True)
    review.write_text(note)
    assert 'alias' in cursor_quality.verify(tmp_path, 'mac', evidence)


@pytest.mark.parametrize('loop', ['wait', 'progress'])
def test_mac_seam(loop):
    import cursor_quality
    evidence = (ROOT / 'docs/quality/mac.csv').read_text()
    report = (ROOT / 'docs/quality/mac.md').read_text()
    row = next(line for line in report.splitlines() if line.startswith(f'| {loop} |'))
    with pytest.raises(ValueError, match=f'seam result for {loop}'):
        cursor_quality.verify_record('mac', evidence, report.replace(row, row.replace('23 to 00', 'wrap')))


def test_mac_extremes_record():
    import cursor_quality
    evidence = (ROOT / 'docs/quality/mac.csv').read_text()
    report = (ROOT / 'docs/quality/mac.md').read_text()
    before, rest = report.split('## Windows export review')
    shortened = before + '## Views and coverage' + rest.split('## Views and coverage')[1]
    with pytest.raises(ValueError, match='backgrounds'):
        cursor_quality.verify_record('mac', evidence, shortened)


@pytest.mark.parametrize('theme', ['mac', 'windows-11', 'desktop'])
def test_the_diagonals_are_the_turned_straight_arrow(theme):
    """One arrow at three angles: the sources differ in the angle alone, and each shipped picture points its own way."""
    base = ROOT / 'cursors' / theme
    hotspots = pack.read(base / 'src/hotspots.json')
    aliases = {drawing: alias for alias, drawing in pack.read(ROOT / 'cursors/names.json').items()}
    for name, way in (('nesw-resize', -1), ('nwse-resize', 1)):
        shown = cursor_quality.frames((base / 'xcursor' / aliases[name]).read_bytes(), name, hotspots['hotspots'][name],
                                      name in hotspots.get('pixel_centres', []))
        for size, _, x, y, _, image in shown:
            solid = [(i % size, i // size) for i, alpha in enumerate(image.getchannel('A').tobytes()) if alpha > 128]  # without the shadow
            across, down = (sum(p[k] for p in solid) / len(solid) for k in (0, 1))
            assert abs(across - x) <= 1 and abs(down - y) <= 1, f'{name} at {size} px is not on its point'
            lean = sum((a - across) * (b - down) for a, b in solid) / len(solid)
            assert lean * way > size**2 / 100, f'{name} at {size} px points the wrong way'
    drawn = {}
    for name, angle in (('ew', 90), ('nesw', 45), ('nwse', -45)):
        tags = [(e.tag, dict(e.attrib)) for e in ElementTree.parse(base / f'src/{name}-resize.svg').iter()]
        turns = [a['transform'] for _, a in tags if a.get('transform', '').startswith('rotate(')]
        assert turns and all(float(re.match(r'rotate\(([-.\d]+)', t)[1]) == angle for t in turns), name
        drawn[name] = [(tag, {k: re.sub(r'^rotate\([-.\d]+', 'rotate(', v) for k, v in a.items()}) for tag, a in tags]
    assert drawn['nwse'] == drawn['nesw'] == drawn['ew']  # one arrow: the same shapes and paints, turned
