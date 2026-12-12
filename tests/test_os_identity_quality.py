"""Negative checks against the selected logo and wordmark evidence."""
import json
import os
import shutil
import sys

from PIL import Image
import pytest

from gitfixtures import REPO, run_tree
from tools import os_identity_quality as qa


def test_readme():
    board = qa.PICTURE
    qa.check_readme(board)
    for changed in (board.replace('dark-bg', 'TEMP').replace('light-bg', 'dark-bg').replace('TEMP', 'light-bg'),
                    board.replace('src="resources/brand/wordmark-light', 'src="resources/brand/wordmark-dark'),
                    board.replace('420', '480')):
        with pytest.raises(ValueError, match='README'):
            qa.check_readme(changed)


def test_compiled():
    im = Image.new('RGBA', (1, 1), (1, 2, 3, 4))
    qa.check_array(1, im, bytes([3, 2, 1, 4]))
    with pytest.raises(ValueError, match='os_logo_1'):
        qa.check_array(1, im, bytes([3, 2, 0, 4]))


@pytest.mark.parametrize('weight', ['700', '800'])
def test_missing_font(weight):
    with pytest.raises(ValueError, match=weight):
        qa.check_faces(set(['700', '800']) - {weight})


def test_portable(tmp_path):
    for item in (*(f'identity/{path}' for path in qa.inputs()), 'tools/os_identity_quality.py','docs/quality/os-identity.json','docs/quality/os-identity.md'):
        src, dst = REPO/item, tmp_path/item
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
    path = tmp_path/'docs/quality/os-identity.json'
    original = path.read_bytes()
    def check():
        return run_tree([sys.executable, 'tools/os_identity_quality.py', '--check'], cwd=tmp_path,
                        env=dict(os.environ, PATH='', GIT_DIR=os.devnull))
    code, _, err = check()
    assert code == 0, err
    assert path.read_bytes() == original
    for change in ('missing', 'measurement', 'decision'):
        evidence = json.loads(original)
        views = evidence['views']
        name = 'wordmark-light-bg/light'
        if change == 'missing':
            del views[name]
        elif change == 'measurement':
            views[name]['peak'] = 0
        else:
            views[name]['decision'] = views['wordmark-dark-bg/light']['decision']
        path.write_text(json.dumps(evidence))
        code, _, err = check()
        assert code and name in err
    path.write_bytes(original)
    logo = tmp_path/'identity/png/os_logo_16.png'
    Image.new('RGBA', (16, 16)).save(logo)
    code, _, err = check()
    assert code and logo.name in err


@pytest.mark.parametrize('name', [f'png/os_logo_{n}.png' for n in qa.SIZES] +
                         ['wordmark-light-bg.png', 'wordmark-dark-bg.png'])
def test_ribbon_joins(name):
    logo = Image.open(qa.ART/name).convert('RGBA')
    n = logo.height
    assert qa.gaps(logo) == 0
    alpha = logo.getchannel('A')
    assert alpha.getpixel((n//2, n//2)) == 0
    for i in range(4):
        for x in range(n//3, 2*n//3):
            assert alpha.getpixel((x, n*64//368)) == 255, (name, i, x)
        alpha = alpha.crop((0, 0, n, n)).transpose(Image.Transpose.ROTATE_90)


def test_hidden_picture():
    for wrap in ['<!--{}-->', '```html\n{}\n```']:
        with pytest.raises(ValueError, match='README'):
            qa.check_readme(wrap.format(qa.PICTURE))


def test_preview_retry(monkeypatch, tmp_path):
    dest = tmp_path/'result'
    monkeypatch.setattr(sys, 'argv', ['qa', '--render', '--previews', str(dest)])
    def fail(*args):
        raise ValueError('font unavailable')
    monkeypatch.setattr(qa, 'render', fail)
    with pytest.raises(ValueError, match='font unavailable'):
        qa.main()
    assert not dest.exists()
    monkeypatch.setattr(qa, 'render', lambda *args: None)
    qa.main()
    assert (dest/'start_open.png').is_file()


def test_png_transport(tmp_path, monkeypatch):
    monkeypatch.setattr(qa, 'ART', tmp_path)
    (tmp_path/'png').mkdir()
    images = {}
    for n in qa.SIZES:
        name = f'os_logo_{n}'
        indexed = Image.new('P', (n,n))
        indexed.save(tmp_path/f'png/{name}.png')
        images[name] = indexed.convert('RGBA')
    class Staged(Exception):
        pass
    def inspect_command(command, cwd, **kwargs):
        for path in (tmp_path/'png').iterdir():
            assert (cwd/'resources/logo'/path.name).read_bytes() == path.read_bytes()
        raise Staged
    monkeypatch.setattr(qa.subprocess, 'run', inspect_command)
    with pytest.raises(Staged):
        qa.compiled(lambda path: b'', images, True)


def test_pin_isolation(monkeypatch):
    monkeypatch.setenv('GIT_DIR', os.devnull)
    assert qa.pinned(REPO, qa.BASE, 'identity/src/wordmark-light-bg.html').startswith(b'<!doctype')


@pytest.mark.parametrize('mode', qa.GROUNDS)
def test_readme_selection(mode):
    source = f'resources/brand/wordmark-{mode}-bg.png'
    qa.selection(mode, source, 420)
    with pytest.raises(ValueError, match=mode):
        qa.selection(mode, source, 419)
    with pytest.raises(ValueError, match=mode):
        qa.selection(mode, 'fallback.png', 420)
