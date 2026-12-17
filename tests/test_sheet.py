"""Decode real command output, including native pixel and peer choices."""
import json
import os
import shutil

import pytest
from PIL import Image
from test_draft import archives as archive_fixture
from test_draft import program as program_fixture
from test_draft import run as draft_command
from test_validate import ENGINE, command, square
from test_validate import repo as repo_fixture

archives = archive_fixture
program = program_fixture
repo = repo_fixture


def write_family(root, name, colour, category='system', status='hand-authored'):
    file = root / 'icons/status.json'
    records = json.loads(file.read_bytes())
    records[name] = {'category': category, 'status': status, 'requested_by': []}
    file.write_text(json.dumps(records))
    for suffix in ('', '.16', '.24'):
        (root / f'icons/src/{name}{suffix}.svg').write_bytes(square(colour))


def run(root, name='sample', **options):
    return command(root, ENGINE, 'sheet', name, **options)


def path(root, key='sample'):
    return root / f'build/icons/{key}.sheet.png'


def test_sheet(repo):
    write_family(repo, 'other', 'palette:logo.blue.dark')
    assert 'other' in run(repo)
    with Image.open(path(repo)) as image:
        assert image.size == (1120, 864)
        assert image.getpixel((32, 152)) == (33, 133, 230)


@pytest.mark.parametrize('value', [None, 'typo'])
def test_category(repo, value):
    file = repo / 'icons/status.json'
    data = json.loads(file.read_bytes())
    if value:
        data['sample']['category'] = value
    else:
        data['sample'].pop('category', None)
    file.write_text(json.dumps(data))
    command(repo, ENGINE, 'validate', 'sample', error='category')
    run(repo, error='category')


def crop(image, x, y, size):
    return image.crop((x-size//2, y-size//2, x+size//2, y+size//2)).tobytes()


def reference(size, width, colour, ground, edge=False):
    # Render the literal fixture directly, independent of source selection and sheet layout.
    import check_icons
    svg = square('#{:02X}{:02X}{:02X}'.format(*colour)).replace(b'36', str(width).encode())
    rows = check_icons.render(svg.decode(), size)
    art = Image.frombytes('RGBA', (size, size), b''.join(rows))
    canvas = Image.new('RGBA', (size, size), (ground,)*3)
    if edge:
        canvas.paste('white', (size//2, 0, size, size))
    return Image.alpha_composite(canvas, art).convert('RGB').tobytes()


def test_all_views_and_revision(repo):
    from test_validate import BLUE
    file = repo / 'palette.json'
    data = json.loads(file.read_bytes())
    data['roles'][BLUE.split(':')[1]]['dark'] = '#FFAA11'
    file.write_text(json.dumps(data))
    stale = repo / 'icons/color/16/sample.png'
    stale.parent.mkdir(parents=True)
    stale.write_bytes(b'old')
    for size, width in [(16, 30), (24, 24)]:
        (repo / f'icons/src/sample.{size}.svg').write_bytes(square().replace(b'36', str(width).encode()))
    assert 'neighbours: none' in run(repo)
    first = path(repo).stat()
    run(repo)
    assert path(repo).stat().st_mtime_ns == first.st_mtime_ns
    with Image.open(path(repo)) as sheet:
        before = sheet.copy()
        for offset, ground, colour in [(0, 243, (33, 133, 230)), (432, 32, (255, 170, 17))]:
            for x, size, side in [(32,16,10), (96,20,10), (160,24,12), (228,32,24), (304,48,36),
                                  (392,64,48), (492,72,54), (608,96,72), (752,128,96), (976,256,192)]:
                y = 152+offset
                assert sheet.getpixel((x, y)) == colour
                assert sheet.getpixel((x-size//2, y)) == (ground,)*3
                if size != 20:
                    expected = Image.new('RGB', (size, size), (ground,)*3)
                    start = size//8
                    expected.paste(colour, (start,start,start+side,start+side))
                    assert crop(sheet,x,y,size) == expected.tobytes()
                else:
                    assert crop(sheet,x,y,20) == reference(20,24,colour,ground)
                    assert sheet.getpixel((x+3,y)) == (ground,)*3
                    assert sheet.getpixel((x+1,y)) == colour
            for i, size in enumerate((16,20,24,32,48)):
                x = 849+i*58
                width = {16:30, 20:24, 24:24}.get(size, 36)
                assert crop(sheet,x,368+offset,size) == reference(size,width,colour,ground,edge=True)
                assert sheet.getpixel((x-1, 341+offset)) == (ground,)*3
                assert sheet.getpixel((x, 341+offset)) == (255,)*3
                assert sheet.getpixel((x, 368+offset)) == colour
    (repo / 'icons/src/sample.16.svg').write_bytes(square('palette:logo.blue.dark'))
    run(repo)
    with Image.open(path(repo)) as sheet:
        assert sheet.getpixel((32,152)) == (21,92,222)
        assert crop(sheet,32,152,16) != crop(before,32,152,16)
        assert crop(sheet,96,152,20) == crop(before,96,152,20)


def test_neighbours_and_closest(repo):
    write_family(repo, 'aaa', 'palette:logo.blue.mid', status='draft')
    file = repo / 'palette.json'
    data = json.loads(file.read_bytes())
    for i, name in reversed(list(enumerate('bcdefgh', 1))):
        colour = f'#FF{i*30:02X}00'
        data['roles']['test.' + name] = {'light': colour, 'dark': colour}
        write_family(repo, name, 'palette:test.' + name)
    data['roles']['test.light'] = {'light': '#2285E6', 'dark': '#FF0000'}
    data['roles']['test.dark'] = {'light': '#FF0000', 'dark': '#2385E6'}
    file.write_text(json.dumps(data))
    for theme in ('light', 'dark'):
        write_family(repo, 'outside_' + theme, 'palette:test.' + theme, category='file')
    result = run(repo)
    assert 'neighbours: b, c, d, e, f, g  ' in result
    assert "'light': 'outside_light', 'dark': 'outside_dark'" in result
    with Image.open(path(repo)) as image:
        for y in (368,800):
            for i in range(7):
                for x, size in ((18,24),(59,48)):
                    tile = Image.new('RGB', (size,size), (243 if y==368 else 32,)*3)
                    tile.paste((255,30*i,0) if i else (33,133,230), (size//8,)*2 + (7*size//8,)*2)
                    assert crop(image,x+92*i,y,size) == tile.tobytes()
            assert crop(image,703,y,16) == crop(image,32,y-216,16)
            colour = (34 if y == 368 else 35, 133, 230)
            assert image.getpixel((751,y)) == colour
            assert crop(image,751,y,16) == reference(16,36,colour,243 if y == 368 else 32)


def test_errors(repo):
    run(repo)
    old = path(repo).read_bytes()
    source = repo / 'icons/src/sample.24.svg'
    source.unlink()
    run(repo, error='missing')
    source.symlink_to(repo / 'icons/src/sample.svg')
    run(repo, error='unsafe')
    source.unlink()
    source.write_bytes(square('#FFFFFF'))
    run(repo, error='palette')
    run(repo, '../sample', error='invalid icon')
    assert path(repo).read_bytes() == old


def test_encoder_retry(repo):
    run(repo)
    old = path(repo).read_bytes()
    (repo / 'icons/src/sample.16.svg').write_bytes(square('palette:logo.blue.dark'))
    folder = repo / 'bin'
    folder.mkdir()
    (folder / 'rsvg-convert').symlink_to(shutil.which('rsvg-convert'))
    env = dict(os.environ, PATH=str(folder))
    run(repo, error='ImageMagick', env=env)
    assert path(repo).read_bytes() == old
    encoder = folder / 'magick'
    encoder.write_text('#!/bin/sh\n/bin/sleep 60 &\nwait\n')
    encoder.chmod(0o755)
    run(repo, error='timed out', env=env)
    assert path(repo).read_bytes() == old
    run(repo)
    assert path(repo).read_bytes() != old


def test_single_draft(repo, archives, program):
    draft_command(program, archives[0][0], 'first_tile', '--floor', '--needed-by', 'T1')
    root = repo / 'icons/drafts'
    root.mkdir()
    source = root / 'first_tile.svg'
    shutil.copyfile(program / 'brand-drafts/first_tile.svg', source)
    entry = {'category': 'system', 'definition': {'status': 'draft', 'parts': [{'name': 'tile'}]}}
    source.with_suffix('.json').write_text(json.dumps(entry))
    assert 'sample' in run(repo, 'first_tile')
    with Image.open(path(repo, 'first_tile')) as sheet:
        for x, size in ((32,16), (96,20), (160,24), (976,256)):
            assert len(set(crop(sheet, x, 152, size))) > 2
    source.write_bytes(square())
    run(repo, 'first_tile', error='differs from its parts')
    write_family(repo, 'first_tile', 'palette:logo.blue.mid')
    run(repo, 'first_tile', error='ambiguous')


def test_changed_during_layout(repo, monkeypatch):
    import icon_engine
    import render
    import sheet
    run(repo)
    old = path(repo).read_bytes()
    monkeypatch.setattr(icon_engine, 'ROOT', repo)
    monkeypatch.setattr(render, 'ROOT', repo)
    encode = sheet.encode

    def replace(*args):
        (repo / 'icons/src/sample.svg').write_bytes(square('palette:logo.blue.dark'))
        return encode(*args)

    monkeypatch.setattr(sheet, 'encode', replace)
    with pytest.raises(ValueError, match='inputs changed'):
        sheet.run('sample')
    assert path(repo).read_bytes() == old


def test_published_count_excludes_draft(repo, monkeypatch, capsys):
    import check
    import part_new
    from gitfixtures import REPO

    import pack
    (repo / 'pack').mkdir()
    shutil.copyfile(REPO / 'pack/manifest.json', repo / 'pack/manifest.json')
    (repo / 'identity').mkdir()
    shutil.copyfile(REPO / 'identity/logo.svg', repo / 'identity/logo.svg')
    floor(repo, "new")
    (repo / "docs").mkdir()
    (repo / 'cursors').mkdir()
    for name in ('names.json', 'themes.json'):
        shutil.copyfile(REPO / 'cursors' / name, repo / 'cursors' / name)
    guide = repo / 'docs/icons.md'
    header = ('## The set\n\n| Icon | File | Used for |\n| --- | --- | --- |\n')
    drafts = '\n## How is an icon polished?\n\n' + part_new.HEADER + "| new | new.svg | T1 | 2026-12-14 |\n\n## End\n"
    guide.write_text(header + drafts)
    draft = repo / 'icons/drafts/new.svg'
    draft.write_bytes(square())
    monkeypatch.setattr(pack, 'pack', lambda *args, **kwargs: None)
    assert check.main(repo) == 1
    assert 'missing system icon rows: sample.svg' in capsys.readouterr().err
    guide.write_text(header + '| Sample | `sample.svg` | Published test icon |\n' + drafts)
    assert check.main(repo) == 0
    assert ': 3 icon drawings' in capsys.readouterr().out
    draft.write_bytes(square('palette:absent'))
    assert check.main(repo) == 1
    assert 'palette:absent' in capsys.readouterr().err


def floor(repo, key):
    from parts import Part, compose
    root = repo / 'icons/drafts'
    root.mkdir()
    (root / f'{key}.svg').write_text(compose(key, Part('tile')))
    record = {'category': 'system', 'definition': {'status': 'draft', 'parts': [{'name': 'tile'}]}}
    (root / f'{key}.json').write_text(json.dumps(record))


def test_glyph(repo):
    floor(repo, 'add')
    run(repo, 'add', error='font-drawn glyph')
    assert not path(repo, 'add').exists()


def test_draft_converters(repo, monkeypatch):
    import check_icons
    import icon_engine
    import render
    import sheet
    import supervised
    floor(repo, 'first_tile')
    monkeypatch.setattr(icon_engine, 'ROOT', repo)
    monkeypatch.setattr(render, 'ROOT', repo)
    launches, checks = [], []
    supervise, raster = supervised.supervised, check_icons.render

    def trace(command, source, timeout):
        launches.append(command)
        return supervise(command, source, timeout)

    def inspect(svg, size, **options):
        checks.append(size)
        before = len(launches)
        result = raster(svg, size, **options)
        assert len(launches) == before + 1
        return result

    monkeypatch.setattr(supervised, 'supervised', trace)
    monkeypatch.setattr(check_icons, 'render', inspect)
    sheet.run('first_tile')
    assert checks == [256, 16, 24]


def test_app_category(repo):
    write_family(repo, 'app_new', 'palette:logo.blue.dark', category='folder')
    run(repo, 'app_new', error='category')


def test_missing_renderer(repo, monkeypatch):
    import sheet

    import contract
    run(repo)
    old = path(repo).read_bytes()
    (repo / 'icons/src/sample.16.svg').write_bytes(square('palette:logo.blue.dark'))
    folder = repo / 'bin'
    folder.mkdir()
    (folder / 'magick').symlink_to(shutil.which('magick') or shutil.which('convert'))
    run(repo, error='rsvg-convert', env=dict(os.environ, PATH=str(folder)))
    assert path(repo).read_bytes() == old
    run(repo)
    assert path(repo).read_bytes() != old

    import icon_engine
    import render
    monkeypatch.setattr(icon_engine, 'ROOT', repo)
    monkeypatch.setattr(render, 'ROOT', repo)
    spec, _ = contract.load(repo)
    inputs = sheet.sources(repo, 'sample', spec)
    monkeypatch.setenv('PATH', str(folder))
    with pytest.raises(ValueError, match='rsvg-convert'):
        sheet.layout('sample', spec, inputs)
