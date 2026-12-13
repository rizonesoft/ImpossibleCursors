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
    for item in (*(f'identity/{path}' for path in qa.inputs()), 'tools/os_identity_quality.py','tools/palette.py','tools/os_probe.py','palette.json',
                 'docs/quality/os-readme-dark.png','docs/quality/os-readme-light.png','docs/quality/os-identity.json','docs/quality/os-identity.md'):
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
    palette = tmp_path/'palette.json'
    old = palette.read_bytes()
    roles = json.loads(old)
    roles['roles']['logo.top.start']['light'] = '#010203'
    palette.write_text(json.dumps(roles))
    code, _, err = check()
    assert code and 'logo' in err
    palette.write_bytes(old)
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
    light, dark = [path.with_name(f'os-readme-{mode}.png') for mode in qa.GROUNDS]
    a, b = light.read_bytes(), dark.read_bytes()
    for change in ('missing', 'altered', 'swapped'):
        if change == 'missing':
            light.unlink()
        elif change == 'altered':
            dark.write_bytes(b+b'changed')
        else:
            light.write_bytes(b)
            dark.write_bytes(a)
        code, _, err = check()
        assert code and 'os-readme-' in err
        light.write_bytes(a)
        dark.write_bytes(b)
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
        assets = {f'resources/logo/{p.name}': p.read_bytes() for p in (tmp_path/'png').iterdir()}
        qa.compiled(tmp_path/'tree', assets, {}, images, 'staged')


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


@pytest.mark.parametrize('stale', ['src/kernel/os_logo.c', 'include/kernel/os_logo.h',
                                   'resources/brand/logo.svg', 'resources/brand/wordmark-light-bg.png'])
def test_restored(tmp_path, stale):
    expected = {stale: b'original'}
    file = tmp_path/stale
    file.parent.mkdir(parents=True)
    for value in (None, b'staged'):
        if value:
            file.write_bytes(value)
        with pytest.raises(ValueError, match=stale):
            qa.verify_files(tmp_path, expected)
    file.write_bytes(b'original')
    qa.verify_files(tmp_path, expected)


@pytest.mark.parametrize('damage', ['truncated', 'oversized', 'link'])
def test_capture_input(tmp_path, monkeypatch, damage):
    name = 'os-readme-light.png'
    path = tmp_path/name
    original = qa.REPORT.with_name(name)
    monkeypatch.setattr(qa, 'REPORT', tmp_path/'os-identity.md')
    if damage == 'link':
        path.symlink_to(original)
    else:
        data = original.read_bytes()
        path.write_bytes(data[:12] if damage == 'truncated' else data + bytes(262144))
    with pytest.raises(ValueError, match=name):
        qa.captures()


@pytest.mark.parametrize('failure', [None, 'staged src/kernel/os_logo.c',
                                    'restored src/kernel/os_logo.c', 'restored include/kernel/os_logo.h'])
def test_round_trip(monkeypatch, failure):
    c, h = 'src/kernel/os_logo.c', 'include/kernel/os_logo.h'
    outputs = {c: b'old', h: b'header'}
    path = 'resources/logo/os_logo_16.png'
    calls = []
    def converter(command, cwd, **kwargs):
        assert not (cwd/c).exists() and not (cwd/h).exists()
        data = (cwd/path).read_bytes()
        calls.append(data)
        (cwd/c).write_bytes(data)
        (cwd/h).write_bytes(outputs[h])
        if failure:
            stage, file = failure.split()
            if (stage == 'staged' and len(calls) == 2) or (stage == 'restored' and len(calls) == 3):
                (cwd/file).write_bytes(b'old' if stage == 'staged' else b'stale')
    monkeypatch.setattr(qa.subprocess, 'run', converter)
    monkeypatch.setattr(qa, 'check_library', lambda *args: None, raising=False)
    def run():
        qa.rehearse(b'converter', outputs, {path:b'old'}, {path:b'new'}, {}, {})
    if failure:
        with pytest.raises(ValueError, match=failure):
            run()
    else:
        run()
        assert calls == [b'old', b'new', b'old']


def test_wordmark_refresh(tmp_path, monkeypatch):
    import base64
    monkeypatch.setattr(qa,'ART',tmp_path)
    shutil.copytree(REPO/'identity/src',tmp_path/'src')
    logo = tmp_path/'logo.svg'
    logo.write_bytes(b'<svg fill="palette:terminal.prompt"/>')
    monkeypatch.setattr(sys,'argv',['qa','--refresh-wordmarks'])
    qa.main()
    for mode in qa.GROUNDS:
        page=tmp_path/'src'/f'wordmark-{mode}-bg.html'
        assert base64.b64encode(b'<svg fill="#40DAF2"/>') in page.read_bytes()
