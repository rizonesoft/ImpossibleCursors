"""Read back the cursor CLI's exports and compare with independent Xcursor pixels."""
import hashlib
import json
import shutil
import struct
import sys
from pathlib import Path

import pytest
from gitfixtures import REPO, run_tree
from PIL import Image
from test_os_pack import small as pack_fixture

small = pack_fixture
SIZES = (24, 32, 48, 64, 96)


def cli(root, *args, error=None, env=None):
    code, out, err = run_tree([sys.executable, 'tools/preview.py', *args],
                              cwd=root, timeout=90, env=env)
    if error:
        assert code and error in err and 'Traceback' not in err, (out, err)
    else:
        assert not code, (out, err)
    return out


def read(path):
    return json.loads(path.read_bytes())


def tree(path):
    return {str(p.relative_to(path)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in path.rglob('*') if p.is_file()}


def drawing(colour):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" width="32" height="32">'
            f'<rect width="32" height="32" fill="{colour}"/></svg>')


def test_pack_preview_palette(small):
    import pack

    source = small / 'cursors/extra/src'
    target = small / 'build/cursors/extra'
    path = small / 'palette.json'
    roles = read(REPO / 'palette.json')
    for i, colour in enumerate(('palette:logo.blue.mid', '#FFFFFF')):
        (source / f'wait/{i:02}.svg').write_text(drawing(colour))
    for colour in ('#1455DD', '#229944'):
        roles['roles']['logo.blue.mid']['light'] = colour
        path.write_text(json.dumps(roles))
        cli(small, '--theme', 'extra')
        pack.pack(small, True)
        data = (small / 'cursors/extra/xcursor/wait').read_bytes()
        for group, size in enumerate(SIZES):
            folder = target / str(size)
            entry = read(folder / 'frames.json')['wait']
            assert entry['hotspot'] == [(2 * size + 16) // 32] * 2
            assert [frame['delay_ms'] for frame in entry['frames']] == [40, 70]
            for index, frame in enumerate(entry['frames']):
                pos = struct.unpack_from('<I', data, 24 + 12*(group*2+index))[0]
                with Image.open(folder / frame['file']) as image:
                    assert image.size == (size, size)
                    rgb = bytes.fromhex(colour[1:] if not index else 'FFFFFF')
                    assert image.convert('RGB').tobytes() == rgb * size**2
                    assert data[pos+36:pos+36+4*size**2] == (rgb[::-1] + b'\xff') * size**2
        pack.pack(small)
    assert cli(small, '--theme', 'extra').strip() == '25 cursor drawings, 0 PNGs rendered'


def test_refusals_and_recovery(small):
    import pack

    src = small / 'cursors/extra/src'
    target = small / 'build/cursors/extra'
    sibling = target.parent / 'mac'
    sibling.mkdir(parents=True)
    (sibling / 'other').write_bytes(b'sibling')
    target.symlink_to(sibling)
    cli(small, '--theme', 'extra', error='unsafe')
    assert (sibling / 'other').read_bytes() == b'sibling'
    target.unlink()
    target.mkdir()
    (target / 'unrelated').write_bytes(b'keep')
    cli(small, '--theme', 'extra', error='unowned')
    assert (target / 'unrelated').read_bytes() == b'keep'
    (target / 'unrelated').unlink()
    cli(small, '--theme', 'extra')
    before = tree(target.parent)
    for args, message in [((), 'theme'), (('--theme', 'linux'), 'linux'), (('--theme', 'absent'), 'absent'),
                          (('--theme', 'extra', '--out', 'build/other'), '--out'),
                          (('--theme', 'extra', '--adopt-preview'), '--adopt-preview')]:
        cli(small, *args, error=message)
    assert not (small / 'build/other').exists()
    info = read(src / 'hotspots.json')
    for file, invalid, message in [
        ('hotspots.json', json.dumps({**info, 'hotspots': {k: v for k, v in info['hotspots'].items() if k != 'wait'}}), 'wait'),
        ('hotspots.json', json.dumps({**info, 'hotspots': dict(info['hotspots'], wait=[True, 1])}), 'wait'),
        ('hotspots.json', json.dumps({**info, 'hotspots': dict(info['hotspots'], wait=[0, 32])}), 'wait'),
        ('wait/frames.json', '{"delays_ms":[1]}', 'wait'),
        ('wait/frames.json', '{"delays_ms":[1,false]}', 'wait'),
        ('wait/frames.json', '{"delays_ms":[1,0]}', 'wait'),
        ('wait/01.svg', drawing('palette:missing.role'), 'missing.role'),
        ('wait/01.svg', drawing('#0B5FD9'), '0B5FD9'),
        ('wait/01.svg', drawing('#FFF').replace('rect', 'foreignObject'), 'foreignObject'),
        ('wait/01.svg', drawing('#FFF').replace('32 32', '48 48'), '32'),
    ]:
        p = src / file
        saved = p.read_bytes()
        p.write_text(invalid)
        cli(small, '--theme', 'extra', error=message)
        with pytest.raises(ValueError) as caught:
            pack.pack(small, True)
        assert message in str(caught.value)
        p.write_bytes(saved)
        assert tree(target.parent) == before
    last = src / 'wait/01.svg'
    last.rename(src / 'wait/03.svg')
    cli(small, '--theme', 'extra', error='wait')
    (src / 'wait/03.svg').rename(last)
    (src / 'wait/00.svg').write_text(drawing('#FFF'))
    last.write_text(drawing('none'))
    cli(small, '--theme', 'extra', error='blank')
    assert tree(target.parent) == before
    last.write_text(drawing('#000000'))
    for name in ('LICENSE', 'palette.json', 'catalogue.json'):
        path, there = small / name, small / 'build' / name
        path.rename(there)
        path.symlink_to(there)
        cli(small, '--theme', 'extra', error='unsafe')
        path.unlink()
        there.rename(path)
    (target / '24/arrow.png').unlink()
    (target / '24/arrow.png').symlink_to(sibling / 'other')
    cli(small, '--theme', 'extra', error='unsafe')
    assert (sibling / 'other').read_bytes() == b'sibling'


@pytest.mark.parametrize('theme', ['windows-11', 'mac', 'desktop'])
def test_native_frames(tmp_path, theme):
    for folder in ('contract', 'tools', 'cursors'):
        shutil.copytree(REPO / folder, tmp_path / folder, ignore=shutil.ignore_patterns('__pycache__'))
    for path in ('palette.json', 'LICENSE', 'catalogue.json'):
        shutil.copy(REPO / path, tmp_path)
    cli(tmp_path, '--theme', theme)
    target = tmp_path / 'build/cursors' / theme
    aliases = {v: k for k, v in {**read(tmp_path / 'cursors/names.json'), **read(REPO / 'catalogue.json')['more']['names']}.items()}
    tables = {size: read(target / str(size) / 'frames.json') for size in SIZES}
    for table in tables.values():
        assert table.keys() == aliases.keys()
    files = set()
    for name, alias in aliases.items():
        code, data, _ = run_tree(['git', 'show', f'HEAD:cursors/{theme}/xcursor/{alias}'], cwd=REPO, text=False)
        assert code == 0
        count = struct.unpack_from('<I', data, 12)[0]
        index = 0
        for size, table in tables.items():
            for frame in table[name]['frames']:
                kind, nominal, pos = struct.unpack_from('<III', data, 16 + 12 * index)
                assert kind == 0xfffd0002 and nominal == size
                x, y, delay = struct.unpack_from('<III', data, pos + 24)
                assert table[name]['hotspot'] == [x, y] and frame['delay_ms'] == delay
                path = target / str(size) / frame['file']
                assert path not in files and path.parent == target / str(size)
                files.add(path)
                with Image.open(path) as image:
                    assert image.format == 'PNG' and image.size == (size, size)
                    assert image.convert('RGBA').convert('RGBa').tobytes('raw', 'BGRa') == data[pos+36:pos+36+4*size**2]
                index += 1
        assert index == count
    assert set(target.rglob('*.png')) == files and len(files) == 5 * (71 + 7)     # the frames of the 25, and the seven


def test_no_palette_fallback(small):
    import pack

    (small / 'palette.json').write_text('{"roles":null}')
    with pytest.raises(TypeError, match='palette'):
        pack.pack(small, True)
    cli(small, '--theme', 'mac', error='palette')


@pytest.fixture
def preview(small, monkeypatch):
    import safe_files
    monkeypatch.setattr(safe_files, 'ROOT', small)
    cli(small, '--theme', 'extra')
    return small / 'build/cursors/extra'


def test_warm_parent_move(preview, monkeypatch):
    import preview as renderer
    original = renderer.cursor_inputs
    reads = 0

    def move(theme):
        nonlocal reads
        drawings = original(theme)
        reads += 1
        if reads == 2:
            preview.parent.rename(preview.parent.with_name('moved'))
        return drawings

    monkeypatch.setattr(renderer, 'cursor_inputs', move)
    with pytest.raises((OSError, ValueError)):
        renderer.render_cursors('extra', shutil.which('rsvg-convert'))
    assert preview.parent.with_name('moved').is_dir()


def test_shared_export(preview, small):
    link = small / 'held.png'
    link.hardlink_to(preview / '24/arrow.png')
    original = link.read_bytes()
    cli(small, '--theme', 'extra', error='linked')
    assert link.read_bytes() == original


def test_delay_only(preview, small):
    def pixels():
        return {path: (path.stat().st_ino, path.stat().st_mtime_ns) for path in preview.rglob('*.png')}
    before = pixels()
    assert len(before) == 130
    (small / 'cursors/extra/src/wait/frames.json').write_text('{"delays_ms":[50,80]}')
    assert cli(small, '--theme', 'extra').strip() == '25 cursor drawings, 0 PNGs rendered'
    assert pixels() == before
    for size in SIZES:
        meta = read(preview / str(size) / 'frames.json')
        assert [entry['delay_ms'] for entry in meta['wait']['frames']] == [50, 80]


def test_converter_failure(preview, small, monkeypatch):
    import preview as renderer
    original = renderer.convert
    before = tree(preview)
    (small / 'cursors/extra/src/wait/01.svg').write_text(drawing('#FFF'))

    def fail_late(exe, data, size):
        if size == 96:
            raise ValueError('conversion stopped')
        return original(exe, data, size)

    monkeypatch.setattr(renderer, 'convert', fail_late)
    with pytest.raises(ValueError, match=r'wait/01.svg.*96.*conversion stopped'):
        renderer.render_cursors('extra', shutil.which('rsvg-convert'))
    assert tree(preview) == before


@pytest.mark.parametrize('operation', ['link', 'exchange', 'mkdir', 'capture', 'cleanup'])
def test_interrupted_publication(small, preview, operation):
    (small / 'cursors/extra/src/wait/frames.json').write_text('{"delays_ms":[51,81]}')
    script = """import os, preview, preview_stage, sys
from pathlib import Path
operation = sys.argv.pop()
if operation == 'cleanup':
    original = Path.unlink
    def interrupt(path, *args, **kwargs):
        original(path, *args, **kwargs)
        if path.name == preview_stage.LIST:
            os._exit(77)
    Path.unlink = interrupt
elif operation == 'mkdir':
    original = os.mkdir
    def interrupt(path, *args, **kwargs):
        original(path, *args, **kwargs)
        if Path(path).name.startswith('.retire-'):
            os._exit(77)
    os.mkdir = interrupt
elif operation == 'link':
    original = os.link
    def interrupt(*args, **kwargs):
        original(*args, **kwargs)
        if Path(args[0]).stat().st_nlink == 2:
            os._exit(77)
    os.link = interrupt
else:
    original = preview_stage.rename_atomic
    def interrupt(*args, **kwargs):
        original(*args, **kwargs)
        if operation == 'exchange' or args[1].parent.name.startswith('.retire-'):
            os._exit(77)
    preview_stage.rename_atomic = interrupt
sys.argv = ['preview.py', '--theme', 'extra']
sys.exit(preview.main())
"""
    code, out, err = run_tree([sys.executable, '-c', script, operation], cwd=small / 'tools')
    assert code == 77, (out, err)
    if operation == 'mkdir':
        private, = preview.parent.rglob('.retire-*')
        identity = private.stat()
    if operation != 'cleanup':
        assert any(p.stat().st_nlink == 2 for p in preview.rglob('*.png'))
    assert cli(small, '--theme', 'extra').strip() == '25 cursor drawings, 0 PNGs rendered'
    for size in SIZES:
        table = read(preview / str(size) / 'frames.json')
        assert [row['delay_ms'] for row in table['wait']['frames']] == [51, 81]
    assert all(p.stat().st_nlink == 1 for p in preview.rglob('*.png'))
    if operation == 'mkdir':
        import os
        assert os.path.samestat(identity, private.stat()) and not any(private.iterdir())
        assert not list(preview.parent.glob('.renders-*/**/*.png'))
        cli(small, '--theme', 'extra')
        assert os.path.samestat(identity, private.stat())
    else:
        assert not list(preview.parent.glob('.renders-*'))
    external = small / 'external'
    external.hardlink_to(preview / '24/arrow.png')
    cli(small, '--theme', 'extra', error='linked')
    assert external.samefile(preview / '24/arrow.png')


def test_external_link_during_staging(preview, small, monkeypatch):
    import os

    import preview as renderer
    (small / 'cursors/extra/src/wait/frames.json').write_text('{"delays_ms":[52,82]}')
    original = os.link
    held = small / 'held.png'

    def add_link(src, dst, **options):
        original(src, dst, **options)
        if not held.exists() and Path(src).stat().st_nlink == 2:
            original(src, held)

    monkeypatch.setattr(os, 'link', add_link)
    before = tree(preview)
    with pytest.raises(ValueError, match='linked'):
        renderer.render_cursors('extra', shutil.which('rsvg-convert'))
    assert held.exists() and tree(preview) == before


@pytest.mark.parametrize('replacement', [False, True])
def test_retirement_keeps_concurrent_file(preview, small, monkeypatch, replacement):
    import preview as renderer
    import preview_stage
    original = preview_stage.retire_cursor_stage
    saved = []
    (small / 'cursors/extra/src/wait/frames.json').write_text('{"delays_ms":[52,82]}')

    def edit(stage, *args, **kwargs):
        path = stage / ('24/frames.json' if replacement else 'note')
        path.write_bytes(b'concurrent edit')
        saved.append(path.resolve())
        original(stage, *args, **kwargs)

    monkeypatch.setattr(preview_stage, 'retire_cursor_stage', edit)
    with pytest.raises(ValueError, match='changed'):
        renderer.render_cursors('extra', shutil.which('rsvg-convert'))
    assert saved[0].read_bytes() == b'concurrent edit'


def test_content_change_during_retirement(preview, small, monkeypatch):

    import preview as renderer
    original = Path.unlink
    saved = []
    (small / 'cursors/extra/src/wait/frames.json').write_text('{"delays_ms":[52,82]}')

    def edit(path, *args, **kwargs):
        original(path, *args, **kwargs)
        if not saved and path.name.endswith('.png'):
            folder, = preview.parent.glob('.renders-*')
            target = folder / '24/frames.json'
            target.write_bytes(b'concurrent edit')
            saved.append(target)

    monkeypatch.setattr(Path, 'unlink', edit)
    with pytest.raises(ValueError, match='changed'):
        renderer.render_cursors('extra', shutil.which('rsvg-convert'))
    assert saved[0].read_bytes() == b'concurrent edit'


def test_replacement_at_retirement(preview, small, monkeypatch):
    import preview as renderer
    import preview_stage
    (small / 'cursors/extra/src/wait/frames.json').write_text('{"delays_ms":[52,82]}')
    saved = []
    unlink, rename = Path.unlink, preview_stage.rename_atomic

    def replace(path):
        target = path.resolve()
        if (not saved and target.name == 'frames.json' and target.parent.name == '24'
                and target.parent.parent.name.startswith('.renders-')):
            replacement = small / 'edit'
            replacement.write_bytes(b'concurrent save')
            replacement.replace(target)
            saved.append(target)

    def remove(path, *args, **kwargs):
        replace(path)
        return unlink(path, *args, **kwargs)

    def move(path, *args, **kwargs):
        replace(path)
        return rename(path, *args, **kwargs)

    monkeypatch.setattr(Path, 'unlink', remove)
    monkeypatch.setattr(preview_stage, 'rename_atomic', move)
    with pytest.raises(ValueError, match='changed'):
        renderer.render_cursors('extra', shutil.which('rsvg-convert'))
    assert saved[0].read_bytes() == b'concurrent save'


def test_failed_first_write(small, monkeypatch):
    import errno

    import preview as renderer
    import preview_stage
    import safe_files
    monkeypatch.setattr(safe_files, 'ROOT', small)
    save = preview_stage.save_cursor
    preview = small / 'build/cursors/extra'

    def fail(path, data):
        if path.suffix == '.png' and any(path.parent.glob('*.png')):
            raise OSError(errno.ENOSPC, 'full')
        save(path, data)

    monkeypatch.setattr(preview_stage, 'save_cursor', fail)
    with pytest.raises(OSError, match='full'):
        renderer.render_cursors('extra', shutil.which('rsvg-convert'))
    assert not preview.exists() and not list(preview.parent.glob('.renders-*'))
    cli(small, '--theme', 'extra')
    assert len(list(preview.rglob('*.png'))) == 130


def test_interrupted_first_write(small):
    script = """import os, preview, preview_stage, sys
save = preview_stage.save_cursor
def interrupt(path, data):
    save(path, data)
    if path.suffix == '.png':
        os._exit(77)
preview_stage.save_cursor = interrupt
sys.argv = ['preview.py', '--theme', 'extra']
sys.exit(preview.main())
"""
    code, out, err = run_tree([sys.executable, '-c', script], cwd=small / 'tools')
    assert code == 77, (out, err)
    preview = small / 'build/cursors/extra'
    stage, = preview.parent.glob('.renders-*')
    assert not preview.exists() and len(list(stage.rglob('*.png'))) == 1
    cli(small, '--theme', 'extra')
    assert not list(preview.parent.glob('.renders-*'))
    assert len(list(preview.rglob('*.png'))) == 130


def test_exit_during_png_sync(small):
    script = """import os, preview, sys
sync = os.fsync
def interrupt(fd):
    if os.path.isfile(f'/proc/self/fd/{fd}') and os.pread(fd, 4, 0) == bytes.fromhex('89504e47'):
        os._exit(77)
    sync(fd)
os.fsync = interrupt
sys.argv = ['preview.py', '--theme', 'extra']
sys.exit(preview.main())
"""
    code, out, err = run_tree([sys.executable, '-c', script], cwd=small / 'tools')
    assert code == 77, (out, err)
    preview = small / 'build/cursors/extra'
    assert not preview.exists()
    cli(small, '--theme', 'extra')
    assert not list(preview.parent.glob('.renders-*'))
    assert len(list(preview.rglob('*.png'))) == 130


def test_inode_exhaustion(small, monkeypatch):
    import errno
    import os

    import preview as renderer
    import safe_files
    monkeypatch.setattr(safe_files, 'ROOT', small)
    preview = small / 'build/cursors/extra'
    allocate, mkdir, close = os.open, os.mkdir, os.close
    full = False

    def limited(path, flags, *args, **kwargs):
        nonlocal full
        if flags & os.O_TMPFILE == os.O_TMPFILE and list(preview.parent.glob('.renders-*/24/*.png')):
            full = True
            raise OSError(errno.ENOSPC, 'no inodes')
        return allocate(path, flags, *args, **kwargs)

    def release(fd):
        nonlocal full
        if full and os.fstat(fd).st_nlink == 0 and os.path.isfile(f'/proc/self/fd/{fd}'):
            full = False
        close(fd)

    def create(path, *args, **kwargs):
        if full:
            raise OSError(errno.ENOSPC, 'no inodes for cleanup')
        mkdir(path, *args, **kwargs)

    monkeypatch.setattr(os, 'open', limited)
    monkeypatch.setattr(os, 'close', release)
    monkeypatch.setattr(os, 'mkdir', create)
    with pytest.raises(OSError, match='no inodes'):
        renderer.render_cursors('extra', shutil.which('rsvg-convert'))
    assert not preview.exists() and not list(preview.parent.glob('.renders-*'))
    cli(small, '--theme', 'extra')


@pytest.mark.parametrize("replace", [False, True])
def test_exit_before_stage_mark(small, replace):
    script = """import os, preview, sys
from pathlib import Path
mkdir = os.mkdir
def interrupt(path, *args, **kwargs):
    mkdir(path, *args, **kwargs)
    if Path(path).name.startswith('.renders-'):
        os._exit(77)
os.mkdir = interrupt
sys.argv = ['preview.py', '--theme', 'extra']
sys.exit(preview.main())
"""
    code, out, err = run_tree([sys.executable, '-c', script], cwd=small / 'tools')
    assert code == 77, (out, err)
    parent = small / 'build/cursors'
    stage, = parent.glob('.renders-*')
    assert not any(stage.iterdir())
    if replace:
        stage.rmdir()
        stage.mkdir(mode=0o700)
    unrelated = parent / '.renders-unrelated'
    unrelated.mkdir()
    cli(small, '--theme', 'extra')
    assert set(parent.glob('.renders-*')) == {unrelated, stage}
    assert not any(stage.iterdir())


def test_block_exhaustion(small, monkeypatch):
    import errno
    import os

    import preview as renderer
    import safe_files
    monkeypatch.setattr(safe_files, 'ROOT', small)
    preview = small / 'build/cursors/extra'
    sync, mkdir, close = os.fsync, os.mkdir, os.close
    full = False

    def flush(fd):
        nonlocal full
        if list(preview.parent.glob('.renders-*/24/*.png')) and os.path.isfile(f'/proc/self/fd/{fd}'):
            full = True
            raise OSError(errno.ENOSPC, 'no blocks')
        sync(fd)

    def release(fd):
        nonlocal full
        if full and os.fstat(fd).st_nlink == 0 and os.fstat(fd).st_blocks * 512 >= os.fstatvfs(fd).f_frsize:
            full = False
        close(fd)

    def create(path, *args, **kwargs):
        if full:
            raise OSError(errno.ENOSPC, 'no blocks for cleanup')
        mkdir(path, *args, **kwargs)

    monkeypatch.setattr(os, 'fsync', flush)
    monkeypatch.setattr(os, 'close', release)
    monkeypatch.setattr(os, 'mkdir', create)
    with pytest.raises(OSError, match='no blocks'):
        renderer.render_cursors('extra', shutil.which('rsvg-convert'))
    assert not preview.exists() and not list(preview.parent.glob('.renders-*'))
    cli(small, '--theme', 'extra')


@pytest.mark.parametrize('failure', ['none', 'mkdir', 'exchange'])
def test_retired_stage_name(preview, small, monkeypatch, failure):
    import preview as renderer
    import os

    import preview_stage

    names = []
    mkdir = os.mkdir
    before = tree(preview)
    source = small / 'cursors/extra/src/wait/frames.json'
    source.write_text('{"delays_ms":[52,82]}')

    def record(path, *args, **kwargs):
        if Path(path).name.startswith('.renders-'):
            names.append(preview.parent / Path(path).name)
            if failure == 'mkdir':
                raise OSError('creation failed')
        mkdir(path, *args, **kwargs)

    rename = preview_stage.rename_atomic

    def refuse(*args):
        if args[2] == preview_stage.RENAME_EXCHANGE:
            raise OSError("exchange failed")
        rename(*args)

    with monkeypatch.context() as patch:
        patch.setattr(os, 'mkdir', record)
        if failure == 'exchange':
            patch.setattr(preview_stage, 'rename_atomic', refuse)
        if failure == 'none':
            renderer.render_cursors('extra', shutil.which('rsvg-convert'))
        else:
            with pytest.raises(OSError, match='failed'):
                renderer.render_cursors('extra', shutil.which('rsvg-convert'))
            assert tree(preview) == before
    assert preview_stage.cursor_intent(preview) not in os.listxattr(preview.parent)
    sibling, = names
    sibling.mkdir()
    cli(small, '--theme', 'extra')
    assert sibling.is_dir()
    source.write_text('{"delays_ms":[53,83]}')
    cli(small, '--theme', 'extra')
    assert sibling.is_dir()
    assert preview_stage.cursor_intent(preview) not in os.listxattr(preview.parent)


@pytest.mark.parametrize('exists', [True, False])
def test_legacy_stage(preview, small, exists):
    import os

    import preview_stage
    import safe_files

    sibling = preview.parent / ('.renders-' + 'f' * 32)
    key = 'user.impossible-cursors.cursor-intent-' + safe_files.digest(os.fsencode(preview))
    os.setxattr(preview.parent, key, preview_stage.preview_digest(preview.parent, sibling.name, b''))
    if exists:
        sibling.mkdir()
    cli(small, '--theme', 'extra')
    assert sibling.is_dir() == exists
    assert key not in os.listxattr(preview.parent)


def test_capture_reuse(tmp_path, monkeypatch):
    import os

    import preview_stage

    target = tmp_path / 'original'
    target.write_bytes(b'data')
    names = []
    mkdir = os.mkdir

    def record(path, *args, **kwargs):
        names.append(path)
        mkdir(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(os, 'mkdir', record)
        preview_stage.capture_cursor_file(target, preview_stage.snapshot(tmp_path)[Path(target.name)])
    private, = names
    private.mkdir()
    preview_stage.resume_captures(tmp_path)
    assert private.is_dir()
    os.setxattr(tmp_path, preview_stage.CURSOR_CAPTURE, preview_stage.preview_digest(tmp_path, private.name, b''))
    preview_stage.resume_captures(tmp_path)
    assert private.is_dir() and preview_stage.CURSOR_CAPTURE not in os.listxattr(tmp_path)


def test_transfer_before_inventory(small):
    import os

    import preview_stage

    script = """import os, preview, preview_stage, sys
preview_stage.save_cursor = lambda *args: os._exit(77)
sys.argv = ['preview.py', '--theme', 'extra']
sys.exit(preview.main())
"""
    code, out, err = run_tree([sys.executable, '-c', script], cwd=small / 'tools')
    assert code == 77, (out, err)
    preview = small / 'build/cursors/extra'
    stage, = preview.parent.glob('.renders-*')
    assert os.getxattr(stage, preview_stage.CURSOR_STAGE) == preview_stage.preview_digest(stage, preview, stage.name.encode())
    assert preview_stage.cursor_intent(preview) not in os.listxattr(preview.parent)
    cli(small, '--theme', 'extra')
    assert not stage.exists()


@pytest.mark.parametrize('incoming', [False, True])
def test_replaced_during_creation(tmp_path, monkeypatch, incoming):
    import os

    import preview_stage
    mkdir = os.mkdir
    child = tmp_path / '.renders-reused'
    selected = tmp_path / 'extra'

    other = tmp_path / 'other/replacement'
    other.mkdir(mode=0o700, parents=True)

    def replace(path, *args, **kwargs):
        mkdir(path, *args, **kwargs)
        if incoming:
            other.rename(path)
            return
        path.rename(tmp_path / 'moved')
        mkdir(path, mode=0o700)

    monkeypatch.setattr(os, 'mkdir', replace)
    with pytest.raises(ValueError, match='changed'):
        preview_stage.create_cursor_directory(child, selected)
    assert child.is_dir() and not os.listxattr(child)
    assert preview_stage.cursor_intent(selected) not in os.listxattr(tmp_path)


@pytest.mark.parametrize('invalid', [False, True])
def test_stale_exchange_pair(preview, small, invalid):
    import os

    import preview_stage

    sibling = preview.parent / ('.renders-' + 'a' * 32)
    sibling.mkdir()
    if invalid:
        (sibling / preview_stage.LIST).write_bytes(b'{"files":{}}')
        os.setxattr(sibling, preview_stage.PREVIEW_MARK, b'invalid')
    os.setxattr(preview, preview_stage.CURSOR_PEER, preview_stage.cursor_pair(preview, preview, sibling))
    cli(small, '--theme', 'extra')
    assert sibling.is_dir()
    assert not {preview_stage.CURSOR_PEER, preview_stage.CURSOR_STAGE}.intersection(os.listxattr(preview))


@pytest.mark.parametrize('metadata', [False, True])
def test_pending_name_with_replaced_inode(tmp_path, monkeypatch, metadata):
    import os

    import preview_stage

    child = tmp_path / '.renders-reused'
    selected = tmp_path / 'extra'
    mkdir = os.mkdir

    def interrupt(path, *args, **kwargs):
        mkdir(path, *args, **kwargs)
        raise RuntimeError('interrupted')

    with monkeypatch.context() as patch:
        patch.setattr(os, 'mkdir', interrupt)
        with pytest.raises(RuntimeError, match='interrupted'):
            preview_stage.create_cursor_directory(child, selected)
    key = preview_stage.cursor_intent(selected)
    assert key not in os.listxattr(tmp_path)
    os.setxattr(tmp_path, key, preview_stage.preview_digest(tmp_path, child.name, b'mkdir-v2'))
    child.rename(tmp_path / 'moved')
    child.mkdir(mode=(tmp_path / 'moved').stat().st_mode & 0o7777)
    assert not child.samefile(tmp_path / 'moved')
    if metadata:
        os.setxattr(child, 'user.note', b'preserve')
    preview_stage.recover_cursor_links(selected, selected)
    assert child.is_dir() and key not in os.listxattr(tmp_path)
    if metadata:
        assert os.getxattr(child, 'user.note') == b'preserve'


def test_legacy_captured_inventory(tmp_path, monkeypatch):
    import os

    import preview_stage
    import safe_files

    monkeypatch.setattr(safe_files, 'ROOT', tmp_path)
    out = tmp_path / 'extra'
    out.mkdir()
    stage = tmp_path / '.renders-legacy'
    stage.mkdir()
    private = stage / '.retire-legacy'
    private.mkdir()
    listing = b'{"files":{}}'
    (private / preview_stage.LIST).write_bytes(listing)
    os.setxattr(private, preview_stage.CURSOR_STAGE, preview_stage.cursor_pair(private.name, stage, private))
    os.setxattr(stage, preview_stage.PREVIEW_MARK, preview_stage.preview_digest(stage, out, listing))
    os.setxattr(out, preview_stage.CURSOR_PEER, preview_stage.cursor_pair(out, out, stage))
    preview_stage.recover_cursor_links(out, out)
    assert not stage.exists()


@pytest.mark.parametrize('capture', [True, False])
def test_replace_at_directory_removal(tmp_path, monkeypatch, capture):
    import preview_stage

    child = tmp_path / ('.retire-original' if capture else '.renders-original')
    selected = tmp_path / 'extra'
    preview_stage.create_cursor_directory(child, None if capture else selected)
    remove = Path.rmdir
    rename = preview_stage.rename_atomic

    def replace(path):
        if path == child:
            child.rename(tmp_path / 'saved')
            child.mkdir()

    def move(path, *args):
        replace(path)
        rename(path, *args)

    def discard(path):
        replace(path)
        remove(path)

    monkeypatch.setattr(preview_stage, 'rename_atomic', move)
    monkeypatch.setattr(Path, 'rmdir', discard)
    with pytest.raises(ValueError, match='changed'):
        if capture:
            preview_stage.resume_captures(tmp_path)
        else:
            preview_stage.recover_cursor_links(selected, selected)
    assert child.is_dir() and (tmp_path / 'saved').is_dir()


@pytest.mark.parametrize('replacement', [False, True])
def test_legacy_after_inventory_unlink(preview, small, replacement):
    import os

    import preview_stage

    before = tree(preview)
    stage = preview.parent / '.renders-legacy'
    stage.mkdir()
    private = stage / '.retire-legacy'
    private.mkdir()
    os.setxattr(private, preview_stage.CURSOR_STAGE, preview_stage.cursor_pair(private.name, stage, private))
    os.setxattr(stage, preview_stage.CURSOR_CAPTURE, preview_stage.preview_digest(stage, private.name, b''))
    os.setxattr(stage, preview_stage.PREVIEW_MARK, preview_stage.preview_digest(stage, preview, b'{"files":{}}'))
    os.setxattr(preview, preview_stage.CURSOR_PEER, preview_stage.cursor_pair(preview, preview, stage))
    if replacement:
        private.rename(small / 'moved')
        private.mkdir()
    identity = private.stat()
    assert cli(small, '--theme', 'extra').strip() == '25 cursor drawings, 0 PNGs rendered'
    assert tree(preview) == before and stage.is_dir()
    assert private.exists() == replacement
    if replacement:
        assert os.path.samestat(identity, private.stat())
    assert preview_stage.CURSOR_CAPTURE not in os.listxattr(stage)
