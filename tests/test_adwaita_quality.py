"""Adwaita pack, installed selection and visual evidence regressions."""
import shutil

import pytest
from gitfixtures import REPO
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
    assert len(before) == 11 and before['progress'][:3] == (24, 3, 1)
    (tmp_path / 'progress').write_bytes((tmp_path / 'progress').read_bytes()[:100])
    assert qa.selected(tmp_path) == {**before, 'progress': (11, 5, 8, 'fb_wait')}


@pytest.mark.parametrize('failure', ['missing', 'swapped', 'notice'])
def test_archive(tmp_path, failure):
    shutil.copytree(REPO / 'cursors', tmp_path / 'cursors', ignore=shutil.ignore_patterns('mac', 'windows-11'))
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
        assert [qa.geometry(f)[0] for f in qa.frames(name, (REPO / 'cursors' / name).read_bytes())] == [2, 3, 4, 5, 6]
