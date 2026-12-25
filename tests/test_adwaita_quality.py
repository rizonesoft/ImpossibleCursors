"""Adwaita pack, installed selection and visual evidence regressions."""
import shutil

import pytest
from gitfixtures import REPO, run_tree
from tools import adwaita_quality as qa


def test_default_edge():
    frame = next(qa.frames('default', (REPO / 'cursors/default').read_bytes()))
    assert frame.image.getpixel((3, 1)) == (65, 65, 65, 73)
    for ground, expected, actual in [(0, 65, 18), (32, 87, 41), (243, 238, 192)]:
        assert qa.blend(frame.image, ground, False).getpixel((3, 1))[0] == expected
        assert qa.blend(frame.image, ground, True).getpixel((3, 1))[0] == actual


def test_guest_fallback(tmp_path):
    for name in qa.GUEST:
        shutil.copyfile(REPO / 'cursors' / name, tmp_path / name)
    before = qa.selected(tmp_path)
    assert len(before) == 11 and before['progress'][:4] == (24, 24, 3, 1)
    (tmp_path / 'progress').write_bytes((tmp_path / 'progress').read_bytes()[:100])
    assert qa.selected(tmp_path) == {**before, 'progress': (11, 16, 5, 8, 'fb_wait')}


@pytest.mark.parametrize('failure', ['missing', 'swapped', 'notice'])
def test_archive(tmp_path, failure):
    shutil.copytree(REPO / 'cursors', tmp_path / 'cursors', ignore=shutil.ignore_patterns('mac', 'windows-11', 'desktop'))
    shutil.copytree(REPO / 'pack', tmp_path / 'pack')
    shutil.copyfile(REPO / 'CREDITS.md', tmp_path / 'CREDITS.md')
    target = tmp_path / 'cursors' / ('COPYING' if failure == 'notice' else 'default')
    if failure == 'missing':
        target.unlink()
    else:
        target.write_bytes((REPO / 'cursors/text').read_bytes())
    with pytest.raises(ValueError, match=target.name):
        qa.inventory(tmp_path)


def test_bad_last_frame():
    data = (REPO / 'cursors/progress').read_bytes()
    with pytest.raises(ValueError, match='progress'):
        list(qa.frames('progress', data[:-1]))


def test_stale_view():
    report = (REPO / 'docs/quality/linux.md').read_text()
    data = (REPO / 'docs/quality/linux.csv').read_text()
    qa.verify(report, data)
    with pytest.raises(ValueError):
        qa.verify(report, data[:-120])


def test_unknown_visual_decision():
    report = (REPO / 'docs/quality/linux.md').read_text()
    data = (REPO / 'docs/quality/linux.csv').read_text()
    with pytest.raises(ValueError):
        qa.verify(report.replace(' | Reviewed | ', ' | Hidden | ', 1), data)


def test_tip_distances():
    for name in ['copy', 'no-drop']:
        for frame in qa.frames(name, (REPO / 'cursors' / name).read_bytes()):
            alpha = frame.image.getchannel('A')
            tip = next(i for i, value in enumerate(alpha.tobytes()) if value >= 128)
            assert (frame.x, frame.y) == (tip % frame.size, tip // frame.size)


def test_missing_installed_shapes(tmp_path):
    result = qa.selected(tmp_path)
    assert result['default'] == (12, 19, 0, 0, 'fb_arrow')
    assert result['text'] == (7, 15, 3, 7, 'fb_text')
    assert result['progress'] == (11, 16, 5, 8, 'fb_wait')
    assert len(result) == 11


def test_make_isolation(tmp_path, monkeypatch):
    monkeypatch.setenv('MAKEFLAGS', 'SYSROOT=/other')
    monkeypatch.setenv('MAKEFILES', 'foreign.mk')
    monkeypatch.setenv('SYSROOT', '/other')
    assert not {'MAKEFLAGS', 'MAKEFILES', 'SYSROOT'} & qa.make_env().keys()


def test_gnome_attribution(tmp_path):
    for name in ('cursors', 'pack'):
        (tmp_path / name).symlink_to(REPO / name)
    (tmp_path / 'CREDITS.md').write_text((REPO/'CREDITS.md').read_text().replace('GNOME', 'Unknown'))
    with pytest.raises(ValueError, match='CREDITS'):
        qa.inventory(tmp_path)


def test_empty_observation():
    data = (REPO/'docs/quality/linux.csv').read_text()
    report = (REPO/'docs/quality/linux.md').read_text()
    row = next(line for line in report.splitlines() if line.startswith('| alias |'))
    with pytest.raises(ValueError, match='alias'):
        qa.verify(report.replace(row, '| alias | Reviewed | |'), data)


def test_sheets(tmp_path):
    from PIL import Image
    folder = tmp_path/'previews/new'
    data = qa.inspect(REPO, folder)
    assert len(list(folder.glob('*.png'))) == 15
    with Image.open(folder/'still-24.png') as sheet:
        sheet.paste(sheet.crop((0, 0, 28, 28)), (28, 0))
        with pytest.raises(ValueError, match='alias'):
            qa.verify_sheet(sheet, 24, 'still', data)


def test_read_representative_once(monkeypatch):
    from pathlib import Path
    saved = Path.read_bytes
    opened = []
    def read(path):
        if path == REPO/'cursors/arrow':
            opened.append(path)
        return saved(path)
    monkeypatch.setattr(Path, 'read_bytes', read)
    qa.inspect(REPO)
    assert len(opened) == 1


def test_portable_exception_report(tmp_path):
    import os
    import sys
    for name in ('pack', 'cursors', 'CREDITS.md'):
        (tmp_path/name).symlink_to(REPO/name)
    quality = tmp_path/'docs/quality'
    quality.mkdir(parents=True)
    (tmp_path/'tools').mkdir()
    shutil.copyfile(REPO/'tools/adwaita_quality.py', tmp_path/'tools/adwaita_quality.py')
    for ext in ('md', 'csv'):
        shutil.copyfile(REPO/f'docs/quality/linux.{ext}', quality/f'linux.{ext}')
    cmd = [sys.executable, 'tools/adwaita_quality.py', '--check']
    env = dict(os.environ, GIT_DIR=os.devnull)
    code, _, err = run_tree(cmd, cwd=tmp_path, env=env)
    assert code == 0, err
    report = quality/'linux.md'
    report.write_text(report.read_text().replace('| copy | Reviewed |', '| copy | Upstream |'))
    code, _, err = run_tree(cmd, cwd=tmp_path, env=env)
    assert code != 0 and 'copy: contradictory visual decision' in err


@pytest.mark.parametrize('change', ['changed', 'append', 'duplicate', 'missing', 'moved', 'unknown'])
def test_stale_frame_location(change):
    data = (REPO/'docs/quality/linux.csv').read_text()
    row = next(line for line in data.splitlines() if line.startswith('progress,48,37,') and ',16,32,' in line)
    stored = {
        'changed': data.replace(row, row[:-5]+'wrong'),
        'append': data + row + '\n',
        'duplicate': data.replace(row, row+'\n'+row),
        'missing': data.replace(row+'\n', ''),
        'moved': data.replace(row+'\n', '') + row+'\n',
        'unknown': data + row.replace('progress,', 'extra,')+'\n',
    }
    name = 'extra' if change == 'unknown' else 'progress'
    with pytest.raises(ValueError, match=f'cursors/{name} 48 frame 37 ground 32'):
        qa.check_rows(stored[change], data)
