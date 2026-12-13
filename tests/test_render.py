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


@pytest.mark.parametrize('revision,count', [(SEED, 234), ('working', None)])
def test_cold_inventory(tmp_path, revision, count):
    root = tmp_path / 'repo'
    if revision == SEED:
        archive = tmp_path / 'icons.tar'
        git(REPO, 'archive', '-o', str(archive), revision, 'icons')
        with tarfile.open(archive) as tree:
            tree.extractall(root, filter='data')
    else:
        shutil.copytree(REPO / 'icons', root / 'icons')
        shutil.copy2(REPO / 'palette.json', root)
        shutil.copytree(REPO / 'contract', root / 'contract')
    tooling(root)
    expected = {name: data for name, data in snapshot(root / COLOR).items()
                if name.endswith('.png') or name == LIST}
    if count is None:
        count = len(SIZES) * sum(p.name.count('.') == 1 for p in (root / 'icons').glob('*/*.svg'))
    assert len(expected) == count + 1
    invoke(root, '--out', 'empty')
    canonical = snapshot(root / COLOR)
    invoke(root)
    assert snapshot(root / COLOR) == canonical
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
    (root / 'icons/apps').mkdir()
    (root / 'build').mkdir()
    (root / 'build/contract.lock').touch()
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
    code = '''
import sys
from pathlib import Path
sys.path.insert(0, 'tools')
import render
launch = render.supervised
def record(command, source, timeout):
    if '-w' in command:
        size = command[command.index('-w') + 1]
        with open('calls', 'a') as stream:
            print(size, file=stream)
        if size == '24' and Path('fail').exists():
            source = b'invalid'
    return launch(command, source, timeout)
render.supervised = record
sys.exit(render.main())
'''
    status, out, err = run_tree([sys.executable, '-B', '-c', code, *args], cwd=root, timeout=240)
    assert status == (0 if ok else 1) and 'Traceback' not in err, (out, err)
    result = out + err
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
    for size in SIZES:
        for name in ('a', 'b'):
            assert Image.open(out / f'{size}/{name}.png').getpixel((1, 1))[:3] == (18, 52, 86)
        assert (out / f'{size}/c.png').read_bytes() == before[f'{size}/c.png']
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
    repin(repo)
    build(repo, '--theme', 'dark', '--out', 'build/dark')
    assert Image.open(repo / 'build/dark/16/c.png').getpixel((1, 1))[:3] == (18, 52, 86)
    assert snapshot(repo / COLOR) == before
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
    assert calls[16] and calls[24] and 'rsvg-convert' in error and 'd.24.svg' in error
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
    import select
    try:
        fd = os.pidfd_open(int(child.read_text()))
    except ProcessLookupError:
        return  # Already reaped.
    try:
        exited = select.poll()
        exited.register(fd, select.POLLIN)
        assert exited.poll(500), 'converter descendant still running'
    finally:
        os.close(fd)


def test_contract_size_drift(repo):
    contract = repo / 'contract/os.json'
    data = json.loads(contract.read_bytes())
    data['sizes'].append(512)
    contract.write_text(json.dumps(data))
    repin(repo)
    before = snapshot(repo)
    assert 'sizes' in invoke(repo, ok=False)
    assert snapshot(repo) == before


def repin(root):
    from hashlib import sha256
    path = root / 'contract/source.json'
    record = json.loads(path.read_bytes())
    record['sha256'] = sha256((root / 'contract/os.json').read_bytes()).hexdigest()
    path.write_text(json.dumps(record))


@pytest.mark.parametrize('case', ['missing', 'style', 'name', 'pin'])
def test_bad_inputs_preserve_outputs(repo, case):
    triple(repo, 'app', '#abcdef', 'apps')
    build(repo)
    before = snapshot(repo / COLOR)
    if case == 'missing':
        (repo / 'icons/apps').rename(repo / 'hidden')
    elif case == 'name':
        triple(repo, 'New-Icon', 'palette:accent.gold')
    elif case == 'style':
        (repo / 'icons/src/a.svg').write_text(drawing('palette:accent.gold').replace(
            'fill="palette:accent.gold"', 'style="fill:#abcdef"'))
    else:
        (repo / 'contract/os.json').write_bytes((repo / 'contract/os.json').read_bytes() + b' ')
    error = invoke(repo, ok=False)
    assert {'missing': 'icons/apps', 'name': 'New-Icon', 'style': 'style',
            'pin': 'contract/os.json'}[case] in error
    assert snapshot(repo / COLOR) == before


def test_subset_sizes(repo):
    path = repo / 'contract/os.json'
    spec = json.loads(path.read_bytes())
    spec['sizes'].pop()
    path.write_text(json.dumps(spec))
    repin(repo)
    invoke(repo)
    assert (repo / COLOR / '256/a.png').is_file()


def test_late_save_and_cache_failure(repo, monkeypatch):
    import render
    root = repo
    out = root / COLOR
    build(root)
    note = out / 'note'
    note.write_text('old')
    original = render.rename_atomic
    monkeypatch.setattr(render, 'ROOT', root)
    monkeypatch.setattr(render, 'CANONICAL', out)
    monkeypatch.setattr(render, 'CACHE', root / 'build/render-cache')
    triple(root, 'a', 'palette:accent.gold')

    def save(stage, folder, flags):
        if note.read_text() == 'old' and not (root / 'saved').exists():
            (root / 'saved').touch()
            temporary = root / 'replacement'
            temporary.write_text('changed')
            temporary.replace(note)
        original(stage, folder, flags)

    monkeypatch.setattr(render, 'rename_atomic', save)
    before = (out / LIST).read_bytes()
    with pytest.raises(ValueError, match='changed'):
        render.render(out, 'light', shutil.which('rsvg-convert'))
    assert note.read_text() == 'changed' and (out / LIST).read_bytes() == before
    original_save = render.palette.save

    def full(path, data):
        if path.parent.samefile(render.CACHE):
            raise OSError('cache full')
        original_save(path, data)

    monkeypatch.setattr(render.palette, 'save', full)
    render.render(out, 'light', shutil.which('rsvg-convert'))
    assert (out / LIST).read_bytes() != before
    assert note.read_text() == 'changed'


def test_renderer_cancellation(tmp_path):
    import signal
    import subprocess
    import time
    fake = tmp_path / 'slow'
    started = tmp_path / 'started'
    escaped = tmp_path / 'escaped'
    fake.write_text(f"""#!{sys.executable}
import os, time
from pathlib import Path
if not os.fork():
    Path({str(started)!r}).write_text(str(os.getpgrp()))
    time.sleep(1)
    Path({str(escaped)!r}).touch()
time.sleep(3)
""")
    fake.chmod(0o755)
    with subprocess.Popen([sys.executable, '-B', '-c',
                           "import render,sys;render.convert(sys.argv[1],b'',16)", str(fake)],
                          cwd=REPO / 'tools', start_new_session=True) as proc:
        try:
            end = time.monotonic() + 5
            while not started.exists() and time.monotonic() < end:
                time.sleep(0.02)
            assert started.exists()
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait(timeout=3)
            time.sleep(1.2)
            assert not escaped.exists()
        finally:
            for group in {proc.pid, int(started.read_text()) if started.exists() else proc.pid}:
                try:
                    os.killpg(group, signal.SIGKILL)
                except ProcessLookupError:
                    pass


def test_renderer_identity_includes_linked_libraries(tmp_path, monkeypatch):
    import render
    library = tmp_path / 'library.so'
    converter = tmp_path / 'rsvg-convert'
    converter.write_bytes(b'\x7fELF')
    monkeypatch.setattr(render, 'supervised',
                        lambda *args: f'library.so => {library} (0x1)\n'.encode())
    library.write_bytes(b'first')
    read = Path.read_bytes
    reads = []

    def track(path):
        if path == converter:
            reads.append(path)
        return read(path)

    monkeypatch.setattr(Path, 'read_bytes', track)
    initial = render.renderer_key(converter)
    assert reads == [converter]
    library.write_bytes(b'second')
    assert render.renderer_key(converter) != initial


@pytest.mark.parametrize('name', ['16/a.png', LIST])
def test_unowned_collision(repo, name):
    out = repo / 'preview'
    path = out / name
    path.parent.mkdir(parents=True)
    path.write_bytes(b'hand export')
    before = snapshot(out)
    error = invoke(repo, '--out', 'preview', ok=False)
    assert name in error and snapshot(out) == before


@pytest.mark.parametrize('edit', ['drawing', 'light', 'dark'])
def test_mid_render_edit(repo, monkeypatch, edit):
    import render
    out = repo / COLOR
    build(repo)
    before = snapshot(out)
    monkeypatch.setattr(render, 'ROOT', repo)
    monkeypatch.setattr(render, 'CANONICAL', out)
    monkeypatch.setattr(render, 'CACHE', repo / 'build/render-cache')
    original = render.convert
    source = repo / 'icons/src/a.svg'
    source.write_text(drawing('palette:accent.gold'))

    def convert(*args):
        png = original(*args)
        if edit == 'drawing':
            source.write_text(drawing('palette:accent.green.dark'))
        else:
            contract = repo / 'contract/os.json'
            data = json.loads(contract.read_bytes())
            data['tokens']['values']['accent'][edit] = '#654321'
            contract.write_text(json.dumps(data))
            repin(repo)
        return png

    monkeypatch.setattr(render, 'convert', convert)
    with pytest.raises(ValueError, match='input changed'):
        render.render(out, 'light', shutil.which('rsvg-convert'))
    assert snapshot(out) == before


def test_copied_manifest_is_not_ownership(repo):
    build(repo)
    out = repo / 'preview'
    (out / '16').mkdir(parents=True)
    shutil.copy2(repo / COLOR / LIST, out)
    (out / '16/a.png').write_bytes(b'hand export')
    before = snapshot(out)
    assert 'unowned' in invoke(repo, '--out', 'preview', ok=False)
    assert snapshot(out) == before


@pytest.mark.parametrize('existing', [True, False])
def test_publication_input_race(repo, monkeypatch, existing):
    import render
    out = repo / 'preview'
    monkeypatch.setattr(render, 'ROOT', repo)
    monkeypatch.setattr(render, 'CANONICAL', repo / COLOR)
    monkeypatch.setattr(render, 'CACHE', repo / 'build/render-cache')
    if existing:
        build(repo, '--out', 'preview')
        triple(repo, 'b', 'palette:accent.green.dark')
    before = snapshot(out)
    original = render.rename_atomic
    edited = False

    def exchange(stage, target, flags):
        nonlocal edited
        if edited:
            original(stage, target, flags)
            return
        edited = True
        (repo / 'icons/src/a.svg').write_text(drawing('palette:accent.gold'))
        original(stage, target, flags)
        if existing:
            (target / 'note').write_text('concurrent save')

    monkeypatch.setattr(render, 'rename_atomic', exchange)
    with pytest.raises(ValueError, match='input changed') as error:
        render.render(out, 'light', shutil.which('rsvg-convert'))
    assert snapshot(out) == before
    if existing:
        saved, = repo.rglob('note')
        assert saved.read_text() == 'concurrent save'
        assert str(saved.parent) in str(error.value)
    else:
        assert not out.exists()


def test_repair_owned_preview(repo):
    options = ('--out', 'preview')
    build(repo, *options)
    out = repo / 'preview'
    before = snapshot(out)
    (out / '16/a.png').write_bytes(b'truncated')
    assert build(repo, *options)[0] == Counter(SIZES)
    assert snapshot(out) == before


def test_lost_initial_publication(repo, monkeypatch):
    import render
    out = repo / 'preview'
    monkeypatch.setattr(render, 'ROOT', repo)
    monkeypatch.setattr(render, 'CANONICAL', repo / COLOR)
    monkeypatch.setattr(render, 'CACHE', repo / 'build/render-cache')
    original = render.rename_atomic

    def race(stage, target, flags):
        target.mkdir()
        (target / 'note').write_text('winner')
        original(stage, target, flags)

    monkeypatch.setattr(render, 'rename_atomic', race)
    with pytest.raises(FileExistsError):
        render.render(out, 'light', shutil.which('rsvg-convert'))
    assert snapshot(out) == {'note': b'winner'}
    assert not list(repo.glob('.renders-*'))


def test_overlapping_publication(repo, monkeypatch):
    import render
    monkeypatch.setattr(render, 'ROOT', repo)
    monkeypatch.setattr(render, 'CANONICAL', repo / COLOR)
    monkeypatch.setattr(render, 'CACHE', repo / 'build/render-cache')
    out = repo / 'preview'
    build(repo, '--out', 'preview')
    original = render.rename_atomic
    observed = []

    def concurrent(stage, dest, flags):
        original(stage, dest, flags)
        monkeypatch.setattr(render, 'rename_atomic', original)
        with pytest.raises(ValueError, match='render.*running'):
            render.render(out, 'light', shutil.which('rsvg-convert'))
        observed.append(True)

    monkeypatch.setattr(render, 'rename_atomic', concurrent)
    render.render(out, 'contrast', shutil.which('rsvg-convert'))
    assert observed == [True]
    assert Image.open(out / '16/a.png').getpixel((1, 1))[:3] == (255, 255, 255)


def test_link_during_copy(repo, monkeypatch):
    import render
    monkeypatch.setattr(render, 'ROOT', repo)
    monkeypatch.setattr(render, 'CANONICAL', repo / COLOR)
    monkeypatch.setattr(render, 'CACHE', repo / 'build/render-cache')
    out = repo / COLOR
    build(repo)
    triple(repo, 'a', 'palette:accent.gold')
    outside = repo.parent / 'outside'
    outside.mkdir()
    target = outside / 'a.png'
    target.write_bytes(b'keep')
    original = shutil.copytree

    def link(folder, stage, **kwargs):
        monkeypatch.setattr(shutil, 'copytree', original)
        (out / '16').rename(repo / 'saved')
        (out / '16').symlink_to(outside)
        return original(folder, stage, **kwargs)

    monkeypatch.setattr(shutil, 'copytree', link)
    with pytest.raises(ValueError, match='output'):
        render.render(out, 'light', shutil.which('rsvg-convert'))
    assert snapshot(outside) == {'a.png': b'keep'}


@pytest.mark.parametrize('when', ['conversion', 'publication'])
def test_parent_replaced(repo, monkeypatch, when):
    import render
    monkeypatch.setattr(render, 'ROOT', repo)
    monkeypatch.setattr(render, 'CANONICAL', repo / COLOR)
    monkeypatch.setattr(render, 'CACHE', repo / 'build/render-cache')
    parent = repo / 'nested'
    parent.mkdir()
    outside = repo.parent / 'outside'
    outside.mkdir()
    out = parent / 'preview'
    phase = 'rename_atomic' if when == 'publication' else 'convert'
    original = getattr(render, phase)

    def relocate(*args):
        monkeypatch.setattr(render, phase, original)
        parent.rename(repo / 'saved')
        parent.symlink_to(outside)
        return original(*args)

    monkeypatch.setattr(render, phase, relocate)
    with pytest.raises(ValueError, match='output'):
        render.render(out, 'light', shutil.which('rsvg-convert'))
    assert not list(outside.iterdir()) and not list((repo / 'saved').iterdir())


def test_nested_preview_rebuild(repo):
    outer = ('--out', 'previews')
    inner = ('--out', 'previews/contrast', '--theme', 'contrast')
    build(repo, *outer)
    build(repo, *inner)
    old = snapshot(repo / 'previews/contrast')
    triple(repo, 'a', 'palette:accent.gold')
    assert build(repo, *outer)[0] == Counter(SIZES)
    assert snapshot(repo / 'previews/contrast') == old
    assert build(repo, *inner)[0] == Counter(SIZES)
    assert not build(repo, *inner)[0]
    assert not build(repo, *outer)[0]


def refuse_unmarked(repo, *options):
    import render
    cache = repo / 'build/render-cache'
    before = snapshot(cache)
    error = invoke(repo, *options, ok=False)
    assert '--adopt-preview' in error and 'fresh' in error
    assert snapshot(cache) == before
    assert render.PREVIEW_MARK not in os.listxattr(repo / 'preview')


def test_upgrade_preownership_preview(repo):
    import render
    options = ('--out', 'preview')
    build(repo, *options)
    out = repo / 'preview'
    os.removexattr(out, render.PREVIEW_MARK)
    before = snapshot(out)
    refuse_unmarked(repo, *options)
    assert snapshot(out) == before
    assert render.PREVIEW_MARK not in os.listxattr(out)
    assert not build(repo, *options, '--adopt-preview')[0]
    assert snapshot(out) == before
    assert os.getxattr(out, render.PREVIEW_MARK)
    triple(repo, 'b', 'palette:accent.gold')
    assert build(repo, *options)[0] == Counter(SIZES)
    shutil.rmtree(repo / 'build/render-cache')
    triple(repo, 'a', 'palette:accent.gold')
    assert build(repo, *options)[0] == Counter(SIZES*3)
    assert not build(repo, *options)[0]
    os.removexattr(out, render.PREVIEW_MARK)
    (out / '16/a.png').write_bytes(b'hand export')
    edited = snapshot(out)
    assert 'unowned' in invoke(repo, *options, ok=False)
    assert snapshot(out) == edited


def test_upgrade_partial_preview(repo):
    import render
    options = ('--out', 'preview')
    build(repo, *options)
    out = repo / 'preview'
    before = snapshot(out)
    os.removexattr(out, render.PREVIEW_MARK)
    for size in SIZES:
        (out / str(size) / 'a.png').unlink()
    (out / '16/b.png').unlink()
    partial = snapshot(out)
    refuse_unmarked(repo, *options)
    assert snapshot(out) == partial
    assert build(repo, *options, '--adopt-preview')[0] == Counter(SIZES*2)
    assert snapshot(out) == before
    assert not build(repo, *options)[0]


def test_cold_legacy_preview(repo):
    import render
    options = ('--out', 'preview')
    build(repo, *options)
    out = repo / 'preview'
    before = snapshot(out)
    os.removexattr(out, render.PREVIEW_MARK)
    shutil.rmtree(repo / 'build/render-cache')
    (out / '16/b.png').unlink()
    partial = snapshot(out)
    refuse_unmarked(repo, *options)
    assert snapshot(out) == partial
    assert build(repo, *options, '--adopt-preview')[0] == Counter(SIZES*3)
    assert snapshot(out) == before
    assert not build(repo, *options)[0]


def test_comparison_manifest_without_exports(repo):
    build(repo)
    out = repo / 'comparison'
    out.mkdir()
    shutil.copy2(repo / COLOR / LIST, out)
    before = snapshot(out)
    error = invoke(repo, '--out', 'comparison', '--theme', 'contrast', ok=False)
    assert 'unowned' in error and LIST in error
    assert snapshot(out) == before


def test_legacy_all_exports_missing_with_receipt(repo):
    import render
    options = ('--out', 'preview')
    build(repo, *options)
    out = repo / 'preview'
    before = snapshot(out)
    os.removexattr(out, render.PREVIEW_MARK)
    for path in out.rglob('*.png'):
        path.unlink()
    partial = snapshot(out)
    refuse_unmarked(repo, *options)
    assert snapshot(out) == partial
    assert build(repo, *options, '--adopt-preview')[0] == Counter(SIZES*3)
    assert snapshot(out) == before


@pytest.mark.parametrize('copies', [1, 9, 27])
def test_comparison_bytes_never_grant_ownership(repo, copies):
    import render
    build(repo)
    out = repo / 'comparison'
    out.mkdir()
    shutil.copy2(repo / COLOR / LIST, out)
    for png in sorted((repo / COLOR).rglob('*.png'))[:copies]:
        target = out / png.relative_to(repo / COLOR)
        target.parent.mkdir(exist_ok=True)
        shutil.copy2(png, target)
    options = ('--out', 'comparison')
    before = snapshot(out)
    assert 'unowned' in invoke(repo, *options, '--theme', 'contrast', ok=False)
    assert snapshot(out) == before
    assert 'unowned' in invoke(repo, *options, ok=False)
    assert render.PREVIEW_MARK not in os.listxattr(out)
    assert snapshot(out) == before


def test_reused_path_with_stale_cache(repo):
    options = ('--out', 'preview')
    build(repo, *options)
    out = repo / 'preview'
    copies = {name: (out / name).read_bytes() for name in [LIST, '16/a.png']}
    shutil.rmtree(out)
    (out / '16').mkdir(parents=True)
    for name, data in copies.items():
        (out / name).write_bytes(data)
    assert 'unowned' in invoke(repo, *options, '--theme', 'contrast', ok=False)
    assert snapshot(out) == copies
    assert 'unowned' in invoke(repo, *options, ok=False)
    assert snapshot(out) == copies


def test_explicit_legacy_update_after_source_edit(repo):
    import render
    options = ('--out', 'preview')
    build(repo, *options)
    out = repo / 'preview'
    os.removexattr(out, render.PREVIEW_MARK)
    shutil.rmtree(repo / 'build/render-cache')
    triple(repo, 'b', 'palette:accent.gold')
    before = snapshot(out)
    refuse_unmarked(repo, *options)
    assert snapshot(out) == before
    assert build(repo, *options, '--adopt-preview')[0] == Counter(SIZES*3)
    assert snapshot(out) != before
    assert not build(repo, *options)[0]
    os.removexattr(out, render.PREVIEW_MARK)
    (out / '16/a.png').write_bytes(b'hand export')
    edited = snapshot(out)
    assert 'unowned' in invoke(repo, *options, '--adopt-preview', ok=False)
    assert snapshot(out) == edited


def test_adoption_requires_complete_sources(repo):
    import render
    build(repo, '--out', 'preview')
    out = repo / 'preview'
    os.removexattr(out, render.PREVIEW_MARK)
    listing = out / LIST
    listing.write_text(''.join(line for line in listing.read_text().splitlines(True)
                               if 'src/a.16.svg' not in line))
    before = snapshot(out)
    assert 'inventory' in invoke(repo, '--out', 'preview', '--adopt-preview', ok=False)
    assert snapshot(out) == before


def test_preview_mark_removed_during_render(repo, monkeypatch):
    import render
    out = repo / 'preview'
    build(repo, '--out', 'preview')
    before = snapshot(out)
    monkeypatch.setattr(render, 'ROOT', repo)
    monkeypatch.setattr(render, 'CANONICAL', repo / COLOR)
    monkeypatch.setattr(render, 'CACHE', repo / 'build/render-cache')
    triple(repo, 'b', 'palette:accent.gold')
    original = render.convert

    def convert(*args):
        if render.PREVIEW_MARK in os.listxattr(out):
            os.removexattr(out, render.PREVIEW_MARK)
        return original(*args)

    monkeypatch.setattr(render, 'convert', convert)
    with pytest.raises(ValueError, match='output changed'):
        render.render(out, 'light', shutil.which('rsvg-convert'))
    assert snapshot(out) == before
    assert render.PREVIEW_MARK not in os.listxattr(out)


@pytest.mark.parametrize('folder', ['contract.tmp', 'contract.prev/sub', 'contract.old', 'contract/sub'])
def test_reserved_contract_destinations(repo, folder):
    out = repo / folder
    out.mkdir(parents=True)
    (out / LIST).write_bytes(b'comparison')
    before = snapshot(repo)
    assert 'unsafe' in invoke(repo, '--out', folder, ok=False)
    assert snapshot(repo) == before


def test_unmarked_refusal_before_contract_load(repo):
    build(repo, '--out', 'preview')
    import render
    os.removexattr(repo / 'preview', render.PREVIEW_MARK)
    shutil.rmtree(repo / 'build')
    before = snapshot(repo)
    refuse_unmarked(repo, '--out', 'preview')
    assert snapshot(repo) == before


def produce_preview(repo, legacy):
    converter = Path(shutil.which('rsvg-convert'))
    assert converter.read_bytes().startswith(b'\x7fELF')
    tool = repo / 'tools/render.py'
    if legacy:
        original = 'e3d28d5127f3d00387581580bc5f3d0aff058d0b'
        tool.write_text(git(REPO, 'show', original + ':tools/render.py'))
    assert '27 PNGs rendered' in invoke(repo, '--out', 'preview')
    if legacy:
        shutil.copy2(REPO / 'tools/render.py', tool)
    else:
        import render
        os.removexattr(repo / 'preview', render.PREVIEW_MARK)


@pytest.mark.parametrize('legacy', [True, False])
@pytest.mark.parametrize('partial', [True, False])
@pytest.mark.parametrize('old', [True, False])
def test_elf_preview_adoption(repo, legacy, partial, old, monkeypatch, capsys):
    import render
    triple(repo, 'b', 'palette:accent.green.dark')
    produce_preview(repo, legacy)
    options = ('--out', 'preview')
    before = snapshot(repo / 'preview')
    if partial:
        (repo / 'preview/24/a.png').unlink()
    for png in (repo / 'preview').rglob('*.png'):
        os.utime(png, (1, 1) if old else None)
    refuse_unmarked(repo, *options)
    calls = observe_calls(repo, monkeypatch)
    render.render(repo / 'preview', 'light', shutil.which('rsvg-convert'), adopt=True)
    result = capsys.readouterr().out
    names = 'abc' if legacy else ('a' if partial else '')
    assert calls == expected_calls(names)
    count = 27 if legacy else (9 if partial else 0)
    assert result.strip() == f'3 families, {count} PNGs rendered'
    assert snapshot(repo / 'preview') == before
    calls.clear()
    render.render(repo / 'preview', 'light', shutil.which('rsvg-convert'))
    assert not calls
    assert capsys.readouterr().out.strip() == '3 families, 0 PNGs rendered'


def test_restore_during_adoption(repo, monkeypatch):
    import render
    produce_preview(repo, True)
    out = repo / 'preview'
    before = snapshot(out)
    png = out / '24/a.png'
    cache = snapshot(repo / 'build/render-cache')
    png.unlink()
    monkeypatch.setattr(render, 'ROOT', repo)
    monkeypatch.setattr(render, 'CANONICAL', repo / COLOR)
    monkeypatch.setattr(render, 'CACHE', repo / 'build/render-cache')
    original = render.previous_outputs

    def restore(*args):
        result = original(*args)
        png.write_bytes(before['24/a.png'])
        return result

    monkeypatch.setattr(render, 'previous_outputs', restore)
    with pytest.raises(ValueError, match='output changed'):
        render.render(out, 'light', shutil.which('rsvg-convert'), adopt=True)
    assert snapshot(out) == before
    assert render.PREVIEW_MARK not in os.listxattr(out)
    assert snapshot(repo / 'build/render-cache') == cache


def test_recover_committed_inventory(repo):
    build(repo)
    git(repo, 'init', '-q')
    git(repo, 'add', COLOR)
    git(repo, 'commit', '-qm', 'original exports')
    before = snapshot(repo / COLOR)
    (repo / COLOR / LIST).unlink()
    assert not build(repo)[0]
    assert snapshot(repo / COLOR) == before


@pytest.mark.parametrize('options', [(), ('--adopt-preview',)])
def test_missing_preview_inventory(repo, options):
    build(repo, '--out', 'preview')
    (repo / 'preview' / LIST).unlink()
    before = snapshot(repo)
    error = invoke(repo, '--out', 'preview', *options, ok=False)
    assert LIST in error and 'fresh' in error
    assert snapshot(repo) == before


def test_renderer_changed_between_conversions(repo, monkeypatch):
    monkeypatch.chdir(repo)
    import render
    build(repo)
    observe_root(repo, monkeypatch)
    triple(repo, 'b', 'palette:accent.gold')
    exports = snapshot(repo / COLOR)
    cache = snapshot(repo / 'build')
    executable = repo / 'bin/rsvg-convert'
    convert = render.convert

    def update(*args):
        data = convert(*args)
        with executable.open('a') as stream:
            stream.write('# update\\n')
        return data

    monkeypatch.setattr(render, 'convert', update)
    with pytest.raises(ValueError, match='renderer changed'):
        render.render(repo / COLOR, 'light', str(executable))
    assert snapshot(repo / COLOR) == exports
    assert snapshot(repo / 'build') == cache


def observe_root(repo, monkeypatch):
    import render
    monkeypatch.setattr(render, 'ROOT', repo)
    monkeypatch.setattr(render, 'CANONICAL', repo / COLOR)
    monkeypatch.setattr(render, 'CACHE', repo / 'build/render-cache')


def test_missing_elf_identity(repo, monkeypatch):
    import render
    converter = shutil.which('rsvg-convert')
    monkeypatch.setattr(shutil, 'which', lambda *args, **kwargs: None)
    assert render.renderer_key(converter) is None


def observe_calls(repo, monkeypatch):
    import render
    observe_root(repo, monkeypatch)
    calls = Counter()
    launch = render.supervised

    def observe(command, source, timeout):
        if '-w' in command:
            calls[(source, int(command[command.index('-w') + 1]))] += 1
        return launch(command, source, timeout)

    monkeypatch.setattr(render, 'supervised', observe)
    return calls


def expected_calls(names):
    import render
    _, families, _ = render.inventory('light')
    return Counter((family.get(size, family[0])[1], size)
                   for name in names for family in [families[name]] for size in SIZES)


def test_native_edit_calls(repo, monkeypatch):
    import render
    triple(repo, 'b', 'palette:accent.green.dark')
    invoke(repo)
    (repo / 'icons/src/a.16.svg').write_text(drawing('palette:accent.gold'))
    calls = observe_calls(repo, monkeypatch)
    render.render(repo / COLOR, 'light', shutil.which('rsvg-convert'))
    assert calls == expected_calls('a')


@pytest.mark.parametrize('after', [False, True])
def test_interrupted_stage_recovery(repo, after):
    import signal
    invoke(repo)
    before = snapshot(repo / COLOR)
    triple(repo, 'b', 'palette:accent.gold')
    code = f"""
import os, signal, render, shutil
rename = render.rename_atomic
def interrupt(*args):
    if {after}:
        rename(*args)
    os.kill(os.getpid(), signal.SIGKILL)
render.rename_atomic = interrupt
render.render(render.CANONICAL, 'light', shutil.which('rsvg-convert'))
"""
    status, _, _ = run_tree([sys.executable, '-B', '-c', code], cwd=repo / 'tools')
    assert status == -signal.SIGKILL
    stage, = (repo / 'icons').glob('.renders-*')
    recovery = repo / 'build/recovery'
    stage.rename(recovery)
    retained = snapshot(recovery)
    assert (retained if after else snapshot(repo / COLOR)) == before
    invoke(repo)
    assert snapshot(recovery) == retained
    assert snapshot(repo / COLOR) != before
    assert not list((repo / 'icons').glob('.renders-*'))


def test_same_size_restore(repo, monkeypatch):
    import render
    invoke(repo)
    observe_root(repo, monkeypatch)
    triple(repo, 'b', 'palette:accent.gold')
    out = repo / COLOR
    png = out / '16/a.png'
    original = render.convert
    changed = bytes(len(png.read_bytes()))
    cache = snapshot(repo / 'build/render-cache')

    def restore(*args):
        monkeypatch.setattr(render, 'convert', original)
        stat = png.stat()
        png.write_bytes(changed)
        os.utime(png, ns=(stat.st_atime_ns, stat.st_mtime_ns))
        return original(*args)

    monkeypatch.setattr(render, 'convert', restore)
    with pytest.raises(ValueError, match='output changed'):
        render.render(out, 'light', shutil.which('rsvg-convert'))
    assert png.read_bytes() == changed
    assert snapshot(repo / 'build/render-cache') == cache


@pytest.mark.parametrize('status', [0, 1])
def test_helper_after_launcher_exit(tmp_path, status):
    import render
    import time
    import signal
    escaped = tmp_path / 'escaped'
    started = tmp_path / 'group'
    script = f"""
import os, time
from pathlib import Path
Path({str(started)!r}).write_text(str(os.getpgrp()))
if os.fork():
    os._exit({status})
time.sleep(0.4)
Path({str(escaped)!r}).touch()
"""
    try:
        if status:
            with pytest.raises(ValueError):
                render.supervised([sys.executable, '-c', script], b'', 3)
        else:
            render.supervised([sys.executable, '-c', script], b'', 3)
        time.sleep(0.6)
        assert not escaped.exists()
    finally:
        if started.exists():
            try:
                os.killpg(int(started.read_text()), signal.SIGKILL)
            except ProcessLookupError:
                pass


def test_wrapper_is_uncacheable(repo):
    for _ in range(2):
        assert '27 PNGs rendered' in invoke(repo, path=repo / 'bin')


def test_unavailable_dependency_scan(repo, monkeypatch):
    import render
    observe_root(repo, monkeypatch)
    launch = render.supervised

    def unavailable(command, *args):
        if Path(command[0]).name == 'ldd':
            raise ValueError('ldd failed')
        return launch(command, *args)

    monkeypatch.setattr(render, 'supervised', unavailable)
    calls = observe_calls(repo, monkeypatch)
    for _ in range(2):
        calls.clear()
        render.render(repo / COLOR, 'light', shutil.which('rsvg-convert'))
        assert calls == expected_calls('abc')


def test_cold_skip_existing_hashes(repo, monkeypatch):
    import render
    triple(repo, 'b', 'palette:accent.green.dark')
    invoke(repo)
    out = repo / COLOR
    before = snapshot(out)
    calls = observe_calls(repo, monkeypatch)
    shutil.rmtree(repo / 'build/render-cache')

    def guard(read):
        def checked(path):
            assert not (path.is_relative_to(out) and path.suffix == '.png'), path
            return read(path)
        return checked

    with monkeypatch.context() as cold:
        cold.setattr(Path, 'read_bytes', guard(Path.read_bytes))
        cold.setattr(render, 'regular_output', guard(render.regular_output))
        render.render(out, 'light', shutil.which('rsvg-convert'))

    assert calls == expected_calls('abc')
    assert snapshot(out) == before


@pytest.mark.parametrize('relative', ['notes', '16/hand.png', 'scratch/notes'])
def test_open_unrelated_file_survives_publication(repo, monkeypatch, relative):
    import render
    invoke(repo, '--out', 'preview')
    observe_root(repo, monkeypatch)
    out = repo / 'preview'
    note = out / relative
    note.parent.mkdir(exist_ok=True)
    note.write_bytes(b'first')
    triple(repo, 'a', 'palette:accent.gold')
    remove = shutil.rmtree
    previous = out.stat()
    with note.open('r+b') as stream:
        def late_save(path, *args, **kwargs):
            if os.path.samestat(Path(path).stat(), previous):
                stream.write(b'saved')
                stream.flush()
            return remove(path, *args, **kwargs)

        monkeypatch.setattr(shutil, 'rmtree', late_save)
        render.render(out, 'light', shutil.which('rsvg-convert'))
        assert note.read_bytes() == b'saved'
        stream.write(b' again')
        stream.flush()
        assert note.read_bytes() == b'saved again'


@pytest.mark.parametrize('managed', [False, True])
def test_existing_hard_links(repo, monkeypatch, managed):
    import render
    import time
    invoke(repo, '--out', 'preview')
    observe_root(repo, monkeypatch)
    out = repo / 'preview'
    note = out / ('16/a.png' if managed else 'notes')
    if not managed:
        note.write_bytes(b'saved')
    backup = out / 'notes-backup'
    os.link(note, backup)
    data = note.read_bytes()
    triple(repo, 'b', 'palette:accent.gold')
    link = os.link

    def slow_link(*args, **kwargs):
        time.sleep(0.02)
        link(*args, **kwargs)

    monkeypatch.setattr(os, 'link', slow_link)
    render.render(out, 'light', shutil.which('rsvg-convert'))
    assert note.read_bytes() == backup.read_bytes() == data
    assert note.samefile(backup) == (not managed)
    assert '0 PNGs rendered' in invoke(repo, '--out', 'preview')


def test_protected_note_preserves_original(repo, monkeypatch, capsys):
    import errno
    import render
    invoke(repo, '--out', 'preview')
    observe_root(repo, monkeypatch)
    out = repo / 'preview'
    note = out / 'notes'
    note.write_bytes(b'saved')
    note.chmod(0o644)
    triple(repo, 'a', 'palette:accent.gold')
    original = os.link

    def protected(source, target, **kwargs):
        if Path(source).name == 'notes':
            raise PermissionError(errno.EPERM, 'protected hardlink')
        return original(source, target, **kwargs)

    monkeypatch.setattr(os, 'link', protected)
    with note.open('ab') as stream:
        render.render(out, 'light', shutil.which('rsvg-convert'))
        assert note.read_bytes() == b'saved'
        retained, = repo.glob('.renders-*')
        assert str(retained) in capsys.readouterr().err
        stream.write(b' again')
    assert (retained / 'notes').read_bytes() == b'saved again'
    assert '0 PNGs rendered' in invoke(repo, '--out', 'preview')
    assert (retained / 'notes').read_bytes() == b'saved again'


@pytest.mark.parametrize('slots', [0, 1, 2])
def test_protected_alias_set(repo, monkeypatch, capsys, slots):
    import errno
    import render
    invoke(repo, '--out', 'preview')
    observe_root(repo, monkeypatch)
    out = repo / 'preview'
    note = out / 'notes'
    note.write_bytes(b'original')
    backup = out / 'backup/notes'
    backup.parent.mkdir()
    os.link(note, backup)
    alias = out / 'alias'
    os.link(note, alias)
    triple(repo, 'a', 'palette:accent.gold')
    original = os.link
    protected_id = note.stat()

    def protected(source, target, **kwargs):
        current = Path(source).stat()
        if os.path.samestat(protected_id, current):
            if slots:
                if current.st_nlink >= protected_id.st_nlink + slots:
                    raise OSError(errno.EMLINK, 'link limit')
                return original(source, target, **kwargs)
            raise PermissionError(errno.EPERM, 'protected hardlink')
        return original(source, target, **kwargs)

    monkeypatch.setattr(os, 'link', protected)
    with note.open('ab') as stream:
        render.render(out, 'light', shutil.which('rsvg-convert'))
        retained, = repo.glob('.renders-*')
        assert str(retained) in capsys.readouterr().err
        assert note.samefile(backup) and note.samefile(alias)
        backup.write_bytes(b'new')
        assert note.read_bytes() == alias.read_bytes() == b'new'
        stream.write(b' saved')
    assert (retained / 'alias').read_bytes() == b'original saved'
    assert '0 PNGs rendered' in invoke(repo, '--out', 'preview')


@pytest.mark.parametrize('change', [False, True])
def test_unreadable_unrelated_links(repo, monkeypatch, change):
    import render
    invoke(repo, '--out', 'preview')
    observe_root(repo, monkeypatch)
    out = repo / 'preview'
    note = out / 'private'
    note.write_bytes(b'private')
    backup = out / 'private-backup'
    os.link(note, backup)
    identity = note.stat()
    original = os.open

    def protect(path, *args, **kwargs):
        if isinstance(path, Path) and path.name in ('private', 'private-backup'):
            raise PermissionError('private file')
        return original(path, *args, **kwargs)

    monkeypatch.setattr(os, 'open', protect)
    if change:
        triple(repo, 'a', 'palette:accent.gold')
    render.render(out, 'light', shutil.which('rsvg-convert'))
    assert note.samefile(backup) and os.path.samestat(note.stat(), identity)
    assert note.read_bytes() == b'private'


def test_nonregular_replacement_during_snapshot(repo, monkeypatch):
    import render
    note = repo / 'private'
    note.write_bytes(b'note')
    os.link(note, repo / 'backup')
    original = os.open

    def replace(path, flags, **kwargs):
        if isinstance(path, Path) and path.name == 'private':
            path.unlink()
            os.mkfifo(path)
            # Fail before entering a blocking syscall on the old implementation.
            assert flags & os.O_NONBLOCK
        return original(path, flags, **kwargs)

    monkeypatch.setattr(os, 'open', replace)
    with pytest.raises(ValueError, match='unsafe output'):
        render.snapshot(repo)
    assert note.is_fifo() and (repo / 'backup').read_bytes() == b'note'
