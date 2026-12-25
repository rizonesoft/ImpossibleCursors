"""The pack manifest's refusals and its default, read independently from the staged archive."""
import hashlib
import io
import json
import shutil
import sys
import tarfile

import pytest
from gitfixtures import git
from test_os_pack import ROOT, read, run
from test_os_pack import small as pack_fixture

small = pack_fixture

MANIFEST = 'pack/manifest.json'


def archive(root, dest):
    tree = git(root, 'write-tree').strip()
    data = run(root, 'git', 'archive', tree, MANIFEST, 'contract', 'cursors', 'defaults.json')
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        tar.extractall(dest, filter='data')
    return read(dest / MANIFEST)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def command(root, action, ok=True):
    return run(root, sys.executable, 'tools/pack.py', action, ok=ok)


def test_shipped_bytes():
    data = (ROOT / MANIFEST).read_bytes()
    assert data == (json.dumps(json.loads(data), indent=2, sort_keys=True) + '\n').encode()
    sources = [a['source'] for a in json.loads(data)['assets']]
    assert len(set(sources)) == len(sources)


def test_metadata(small, tmp_path):
    before = (small / MANIFEST).read_bytes()
    command(small, 'build')
    assert before == (small / MANIFEST).read_bytes()
    git(small, 'init', '-b', 'main')
    defaults = read(small / 'defaults.json')
    value = 'windows-11' if defaults['cursor_theme'] == 'mac' else 'mac'
    setting = (small / 'defaults.json').read_bytes()
    cursors = {p: digest(p) for p in (small / 'cursors').rglob('*') if p.is_file()}
    defaults['cursor_theme'] = value
    (small / 'defaults.json').write_text(json.dumps(defaults))
    command(small, 'check', False)
    command(small, 'build')
    git(small, 'add', '.')
    extracted = tmp_path / 'archive'
    selected = archive(small, extracted)
    assert selected['defaults'] == defaults
    folder = next(row['folder'] for row in selected['themes']
                  if row['name'] == selected['defaults']['cursor_theme'])
    assert (extracted / folder / 'wait').read_bytes() == (small / folder / 'wait').read_bytes()
    assert read(extracted / 'cursors/themes.json') == read(small / 'cursors/themes.json')
    assert cursors == {p: digest(p) for p in (small / 'cursors').rglob('*') if p.is_file()}
    (small / 'defaults.json').write_bytes(setting)
    command(small, 'check', False)
    command(small, 'build')
    command(small, 'check')
    assert (small / MANIFEST).read_bytes() == before
    assert cursors == {p: digest(p) for p in (small / 'cursors').rglob('*') if p.is_file()}


def test_pin(small):
    file = small / 'contract/source.json'
    data = read(file)
    data['commit'] = 'a' * 40
    file.write_text(json.dumps(data))
    command(small, 'check', False)
    command(small, 'build')
    assert read(small / MANIFEST)['contract'] == data['commit']
    data['pulled'] = '2026-10-01T00:00:00Z'
    file.write_text(json.dumps(data))
    command(small, 'check')
    before = (small / MANIFEST).read_bytes()
    os_file = small / 'contract/os.json'
    os_file.write_bytes(os_file.read_bytes() + b' ')
    for _ in range(2):
        command(small, 'build', False)
        assert (small / MANIFEST).read_bytes() == before
        os_file.unlink(missing_ok=True)


def test_invalid_commit(small):
    file = small / 'contract/source.json'
    data = read(file)
    data['commit'] = 'main'
    file.write_text(json.dumps(data))
    assert b'commit' in command(small, 'build', False)


@pytest.mark.parametrize('problem', ['truncated', 'missing', 'link', 'wrong_bytes', 'stale_source'])
def test_refuse_bad_rebuild(small, problem):
    before = (small / MANIFEST).read_bytes()
    exports = small / 'cursors/mac/windows'
    said = 'arrow.cur'
    if problem == 'truncated':
        (exports / 'arrow.cur').write_bytes((exports / 'arrow.cur').read_bytes()[:64])
    elif problem == 'missing':
        (small / 'cursors/mac/src/arrow.svg').unlink()
        said = 'arrow.svg'
    elif problem == 'link':
        path = small / 'cursors/mac/src/wait/01.svg'
        path.unlink()
        path.symlink_to('00.svg')
        said = '01.svg'
    elif problem == 'wrong_bytes':
        shutil.copyfile(ROOT / 'cursors/mac/windows/help.cur', exports / 'arrow.cur')
    else:
        # A visibly different drawing leaves the Windows export behind its source.
        shutil.copyfile(ROOT / 'cursors/mac/src/help.svg', small / 'cursors/mac/src/arrow.svg')
    assert said.encode() in command(small, 'build', False)
    assert before == (small / MANIFEST).read_bytes()


def test_a_killed_build_is_built_again(small):
    """Killed while it wrote a pointer, it leaves a file that the strict folder would refuse for ever."""
    left, frame = small / 'cursors/mac/xcursor/.pack-killed', small / 'build/cursor-frames/.pack-killed'
    frame.parent.mkdir(parents=True, exist_ok=True)
    for path in (left, frame):
        path.write_bytes(b'half')
    command(small, 'check', False)
    command(small, 'build')
    assert not left.exists() and not frame.exists()
    command(small, 'check')


@pytest.mark.parametrize('folder', ['pack', 'build/cursor-frames', 'cursors/mac/xcursor'])
def test_the_clean_up_stays_inside_the_repository(small, tmp_path, folder):
    outside = tmp_path / 'outside'
    outside.mkdir()
    (outside / '.pack-backup').write_bytes(b'of somebody else')
    linked = small / folder
    if linked.exists():
        shutil.rmtree(linked)
    linked.parent.mkdir(parents=True, exist_ok=True)
    linked.symlink_to(outside, target_is_directory=True)
    command(small, 'build', False)
    assert (outside / '.pack-backup').read_bytes() == b'of somebody else'


def test_a_name_that_the_system_asks_for_and_nobody_draws_stops_the_pack(small):
    """tools/release.py verifies an archive through the same function."""
    code = ("import sys; sys.path.insert(0, 'tools'); import contract, pack; from pathlib import Path; "
            "spec, pin = contract.load(Path.cwd()); spec['cursors']['files'].append({'name': 'nobody-draws-this'}); "
            "pack.outputs(Path.cwd(), snapshot=(spec, pin))")
    assert b"missing contract cursor names ['nobody-draws-this']" in run(small, sys.executable, '-c', code, ok=False)
