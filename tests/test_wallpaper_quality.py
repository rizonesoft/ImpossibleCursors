"""Exercise the wallpaper inspection against genuine selected masters."""
import sys

import pytest
from gitfixtures import REPO, run_tree
from tools import wallpaper_quality as qa


def test_board_swapped_modes():
    board = (REPO / 'README.md').read_text()
    qa.check_board(board)
    swapped = board.replace('silk-light', 'swap').replace('silk-dark', 'silk-light').replace('swap.jpg', 'silk-dark.jpg')
    with pytest.raises(ValueError, match='silk'):
        qa.check_board(swapped)


@pytest.mark.parametrize('mode, options', [('RGB', {'progressive': True}), ('L', {}), ('RGB', {'exif': None})])
def test_jpeg_profile(tmp_path, mode, options):
    from PIL import Image
    path = tmp_path / 'wrong.jpg'
    if 'exif' in options:
        options['exif'] = Image.Exif()
        options['exif'][274] = 6
    Image.new(mode, (2560, 1440)).save(path, **options)
    with pytest.raises(ValueError, match='JPEG'):
        qa.check_jpeg(path)


def test_reference_views():
    code, _, err = run_tree([sys.executable, 'tools/wallpaper_quality.py', '--check'], cwd=REPO)
    assert code == 0, err


@pytest.mark.parametrize('mutation', ['missing', 'stale', 'swapped', 'contradiction'])
def test_reject_wrong_decision(tmp_path, mutation):
    report = REPO / 'docs/quality/wallpapers.md'
    original = report.read_text()
    row = next(line for line in original.splitlines() if line.startswith('| silk-light/native |'))
    values = row.split('|')
    if mutation == 'missing':
        bad = ''
    elif mutation == 'stale':
        bad = row.replace(values[2], ' 0000000000000000 ')
    elif mutation == 'swapped':
        bad = row.replace('silk-light/native', 'silk-dark/native')
    else:
        values[-2] = ' pass ' if values[-2].strip() != 'pass' else ' pending '
        bad = '|'.join(values)
    copy = tmp_path / 'wallpapers.md'
    copy.write_text(original.replace(row, bad))
    code, _, err = run_tree([sys.executable, 'tools/wallpaper_quality.py', '--check', '--report', copy],
                            cwd=REPO, timeout=120)
    assert code != 0 and 'silk-light/native' in err
