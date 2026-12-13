"""Exercise the renderer in isolated Brand trees with real librsvg output."""
from collections import Counter
import json
import os
from pathlib import Path
import shutil
import sys
import tarfile

from PIL import Image
import pytest

from gitfixtures import REPO, git, run_tree

SEED = '0a43272787bbcd741f3743672e7ad1a49146dc74'
SIZES = (16, 24, 32, 48, 64, 72, 96, 128, 256)
COLOR = 'icons/color'
LIST = 'SOURCES.sha256'


def tooling(root):
    shutil.copytree(REPO / 'tools', root / 'tools', ignore=shutil.ignore_patterns('__pycache__'))


def invoke(root, *args, ok=True, path=None):
    env = dict(os.environ)
    if path is not None:
        env['PATH'] = str(path)
    code, out, err = run_tree([sys.executable, '-B', 'tools/render.py', *args], cwd=root,
                              env=env, timeout=240)
    assert code == (0 if ok else 1), (out, err)
    assert 'Traceback' not in err
    return out+err


def snapshot(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob('*') if p.is_file()}


@pytest.mark.parametrize('revision,count', [(SEED, 234), ('HEAD', 1152)])
def test_cold_inventory(tmp_path, revision, count):
    root = tmp_path / 'repo'
    archive = tmp_path / 'icons.tar'
    git(REPO, 'archive', '-o', str(archive), revision, 'icons')
    with tarfile.open(archive) as tree:
        tree.extractall(root, filter='data')
    tooling(root)
    if revision != SEED:
        shutil.copy2(REPO / 'palette.json', root)
        shutil.copytree(REPO / 'contract', root / 'contract')
    expected = {name: data for name, data in snapshot(root / COLOR).items()
                if name.endswith('.png') or name == LIST}
    assert len(expected) == count + 1
    invoke(root, '--out', 'empty')
    actual = snapshot(root / 'empty')
    assert actual.keys() == expected.keys()
    for name in expected:
        assert actual[name] == expected[name], name


def drawing(paint):
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">'
            f'<rect width="48" height="48" fill="{paint}"/></svg>')


def triple(root, name, paint, folder='src'):
    source = root / 'icons' / folder
    source.mkdir(parents=True, exist_ok=True)
    for suffix in ('', '.16', '.24'):
        (source / f'{name}{suffix}.svg').write_text(drawing(paint))


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / 'brand'
    tooling(root)
    triple(root, 'a', 'palette:accent.amber')
    triple(root, 'b', 'palette:accent.amber')
    triple(root, 'c', 'var(--accent)')
    shutil.copy2(REPO / 'palette.json', root)
    shutil.copytree(REPO / 'contract', root / 'contract')
    real = shutil.which('rsvg-convert')
    tools = root / 'bin'
    tools.mkdir()
    renderer = tools / 'rsvg-convert'
    renderer.write_text(f"""#!{sys.executable}
import os, sys
from pathlib import Path
if '-w' in sys.argv:
    size = sys.argv[sys.argv.index('-w') + 1]
    with open('calls', 'a') as stream:
        print(size, file=stream)
    if size == '24' and Path('fail').exists():
        sys.exit(1)
os.execv({real!r}, [{real!r}, *sys.argv[1:]])
""")
    renderer.chmod(0o755)
    return root


def build(root, *args, ok=True):
    (root / 'calls').write_text('')
    result = invoke(root, *args, ok=ok, path=root / 'bin')
    return Counter(map(int, (root / 'calls').read_text().split())), result


def test_incremental(repo):
    assert build(repo)[0] == Counter(SIZES*3)
    out = repo / COLOR
    before = snapshot(out)
    assert not build(repo)[0]
    assert snapshot(out) == before
    data = json.loads((repo / 'palette.json').read_bytes())
    for role, count in [('accent.gold', 0), ('accent.amber', 2)]:
        data['roles'][role]['light'] = '#123456'
        (repo / 'palette.json').write_text(json.dumps(data))
        assert build(repo)[0] == Counter(SIZES*count)
    assert Image.open(out / '16/a.png').getpixel((1, 1))[:3] == (18, 52, 86)
    (repo / 'icons/src/a.16.svg').write_text(drawing('palette:accent.green.dark'))
    assert build(repo)[0] == Counter(SIZES)
    assert (out / '16/a.png').read_bytes() != (out / '16/b.png').read_bytes()
    (out / '24/a.png').unlink()
    (out / '32/b.png').write_bytes(b'stale')
    assert build(repo)[0] == Counter(SIZES*2)
    assert not build(repo)[0]


def test_preview(repo):
    build(repo)
    before = snapshot(repo / COLOR)
    options = ('--theme', 'contrast', '--out', 'preview')
    build(repo, *options)
    out = repo / 'preview'
    assert Image.open(out / '16/a.png').getpixel((1, 1))[:3] == (255, 255, 255)
    assert Image.open(out / '16/c.png').getpixel((1, 1))[:3] == (96, 205, 255)
    contract = repo / 'contract/os.json'
    data = json.loads(contract.read_bytes())
    data['tokens']['values']['accent']['dark'] = '#123456'
    contract.write_text(json.dumps(data))
    assert build(repo, *options)[0] == Counter(SIZES)
    assert Image.open(out / '16/c.png').getpixel((1, 1))[:3] == (18, 52, 86)
    assert (out / LIST).is_file() and snapshot(repo / COLOR) == before


@pytest.mark.parametrize('case', ['escape', 'link', 'nested', 'theme', 'duplicate', 'missing', 'paint', 'tool'])
def test_refusal(repo, case):
    out = repo / COLOR
    out.mkdir()
    (out / 'keep').write_text('keep')
    args = []
    error = 'output'
    path = repo / 'bin'
    if case == 'escape':
        args = ['--out', '../outside']
    if case == 'link':
        (repo / 'link').symlink_to(repo.parent)
        args = ['--out', 'link/outside']
    if case == 'nested':
        (out / '16').symlink_to(repo.parent)
    if case == 'theme':
        args = ['--theme', 'dark']
    if case == 'duplicate':
        triple(repo, 'b', '#abcdef', 'apps')
        error = 'duplicate'
    if case == 'missing':
        (repo / 'icons/src/a.24.svg').unlink()
        error = 'a.24.svg'
    if case == 'paint':
        triple(repo, 'a', '#abcdef')
        error = 'unknown paint'
    if case == 'tool':
        path = repo / 'absent'
        error = 'sudo apt install librsvg2-bin'
    before = snapshot(repo)
    assert error in invoke(repo, *args, ok=False, path=path)
    assert snapshot(repo) == before
    assert not (repo.parent / 'outside').exists() and not (repo.parent / 'a.png').exists()


def test_recover_and_prune(repo):
    build(repo)
    out = repo / COLOR
    (out / 'note').write_text('keep')
    before = snapshot(out)
    for p in (repo / 'icons/src').glob('a.*'):
        p.rename(p.with_name('d'+p.name[1:]))
    (repo / 'fail').touch()
    calls, error = build(repo, ok=False)
    assert calls[16] and calls[24] and 'rsvg-convert' in error
    assert snapshot(out) == before
    (repo / 'fail').unlink()
    assert build(repo)[0] == Counter(SIZES)
    build(repo, '--out', 'clean')
    assert snapshot(out) == snapshot(repo / 'clean') | {'note': b'keep'}
    assert not build(repo)[0]


def test_timeout_stops_converter_group(tmp_path):
    import subprocess
    import time
    import render

    child = tmp_path / 'child'
    fake = tmp_path / 'slow'
    fake.write_text(f"""#!{sys.executable}
import os, time
from pathlib import Path
if not os.fork():
    Path({str(child)!r}).write_text(str(os.getpid()))
time.sleep(3)
""")
    fake.chmod(0o755)
    start = time.monotonic()
    with pytest.raises(subprocess.TimeoutExpired):
        render.convert(fake, b'', 16, timeout=0.75)
    assert time.monotonic() - start < 2.5
    stat = Path('/proc') / child.read_text() / 'stat'
    if stat.exists():
        assert stat.read_text().split()[2] == 'Z'


def test_contract_size_drift(repo):
    contract = repo / 'contract/os.json'
    data = json.loads(contract.read_bytes())
    data['sizes'].append(512)
    contract.write_text(json.dumps(data))
    before = snapshot(repo)
    assert 'sizes' in invoke(repo, ok=False)
    assert snapshot(repo) == before
