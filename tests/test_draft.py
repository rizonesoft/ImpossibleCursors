"""Exercise the archived command from independent program and OS roots."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tarfile
from concurrent.futures import ThreadPoolExecutor

import pytest

from gitfixtures import REPO, commit_files, git, run_tree
import palette
import render
from parts import Part, compose

PRINTER = ('printer', '--metaphor', 'document,badge')
REQUEST = ('--needed-by', 'T1')


def snapshot(root):
    return {p.relative_to(root): (p.read_bytes(), p.stat().st_mtime_ns)
            for p in root.rglob('*') if p.is_file() and '.git' not in p.parts}


@pytest.fixture(scope='module')
def archives(tmp_path_factory):
    root = tmp_path_factory.mktemp('sources')
    source = root / 'Brand'
    source.mkdir()
    git(source, 'init', '-q')
    for folder in ('tools', 'parts', 'contract'):
        shutil.copytree(REPO / folder, source / folder, ignore=shutil.ignore_patterns('__pycache__'))
    for name in ('palette.json', '.gitattributes', 'icons/status.json', 'pack/manifest.json'):
        (source / name).parent.mkdir(exist_ok=True)
        shutil.copy2(REPO / name, source / name)
    # Both pinned fixtures predate the sample printer part.
    (source / 'parts/registry.json').write_text(json.dumps(['badge', 'document', 'tile']))
    result = []
    for version in ('first', 'second'):
        commit_files(source, {'README.md': version})
        revision = git(source, 'rev-parse', 'HEAD').strip()
        target = root / version
        git(source, 'archive', '-o', str(root / 'pack.tar'), revision)
        with tarfile.open(root / 'pack.tar') as archive:
            archive.extractall(target, filter='data')
        result.append((target, revision))
    (source / 'parts/document.py').write_text('raise RuntimeError("mutable sibling")')
    return result


@pytest.fixture
def program(archives, tmp_path):
    git(tmp_path, 'init', '-q')
    commit_files(tmp_path, {'brand.json': json.dumps(dict(commit=archives[0][1], note='keep', requests=[]))})
    return tmp_path


def run(root, pack, *args, error=None, env=None, script=None):
    cmd = [sys.executable, str(script or pack / 'tools/icon_engine.py'), 'draft', *args]
    code, out, err = run_tree(cmd, cwd=root, timeout=60, env=env)
    assert 'Traceback' not in err, err
    if error:
        assert code and error in err, (code, out, err)
    else:
        assert code == 0, (out, err)
    return out + err


def request(root, name, file='brand.json'):
    records = json.loads((root / file).read_bytes())['requests']
    found, = [r for r in records if r['name'] == name]
    return found


def test_printer(archives, program):
    pack, revision = archives[0]
    before = snapshot(pack)
    for p in [*pack.rglob('*'), pack]:
        p.chmod(0o555 if p.is_dir() else 0o444)
    try:
        run(program, pack, *PRINTER, *REQUEST)
        saved = snapshot(program)
        run(program, pack, *PRINTER, *REQUEST)
        assert snapshot(program) == saved and snapshot(pack) == before
    finally:
        for p in [pack, *pack.rglob('*')]:
            if p.is_dir():
                p.chmod(0o755)
    raw = compose('printer', Part('document', strong_edge=True), Part('badge')).encode()
    entry = request(program, 'printer')
    assert entry == dict(name='printer', kind='icon', what='printer', metaphor='document,badge',
                         needed_by='T1', draft_sha256=hashlib.sha256(raw).hexdigest(),
                         draft_path='brand-drafts/printer.svg',
                         png_sha256={str(n): hashlib.sha256((program / f'brand-drafts/{n}/printer.png').read_bytes()).hexdigest()
                                     for n in render.SIZES})
    assert json.loads((program / 'brand.json').read_bytes()) == dict(commit=revision, note='keep', requests=[entry])
    svg = program / entry['draft_path']
    assert svg.read_bytes() == raw
    resolved = palette.transform(raw, palette.theme_lookup(), token_theme='light')
    for size in render.SIZES:
        path = svg.parent / str(size) / 'printer.png'
        assert path.read_bytes() == render.convert(shutil.which('rsvg-convert'), resolved, size)
    assert len(saved) == 11


def test_os(archives, program):
    pack, pin = archives[0]
    path = 'docs/design/brand-requests.json'
    args = ('media_device', '--into', 'resources/brand-drafts', '--requests', path, '--floor',
            '--category', 'media', '--what', 'Media device', *REQUEST)
    (program / 'brand.json').unlink()
    commit_files(program, {'todo/imports.json': json.dumps(dict(sources=dict(art=dict(kind='brand', commit=pin))))})
    run(program, pack, *args)
    entry = request(program, 'media_device', path)
    assert entry['draft_path'] == 'resources/brand-drafts/media_device.svg'
    assert entry['what'] == 'Media device' and entry['metaphor'] == 'tile:media'
    assert (program / entry['draft_path']).read_text() == compose('media_device', Part('tile', category='media'))
    before = snapshot(program)
    run(program, pack, *args)
    assert before == snapshot(program)


@pytest.mark.parametrize('args,error', [
    (('add',), 'font-drawn'), (('computer',), 'finished'), (('../bad',), 'invalid'),
    (('test', '--category', 'bad'), 'category'), (('test', '--metaphor', 'printer'), 'available'),
    (('test', '--into', 'icons/src'), 'unsafe'), (('test', '--into', '../outside'), 'unsafe'),
    (('test', '--requests', '.git/config'), 'unsafe'), (('test', '--into', 'linked'), 'unsafe'),
    (('test', '--metaphor', 'document,badge,glyph'), 'metaphor'),
    (('test', '--metaphor', 'document', '--floor'), 'floor'),
])
def test_refusal(program, archives, args, error):
    (program / 'linked').symlink_to(archives[0][0])
    def inventory():
        return [(p.relative_to(root), p.read_bytes() if p.is_file() else None)
                for root in (program, archives[0][0]) for p in sorted(root.rglob('*'))]
    before = inventory()
    output = run(program, archives[0][0], *args, *REQUEST, error=error)
    if error == 'available':
        assert 'badge' in output and 'document' in output
    assert inventory() == before


def test_pin(program, archives):
    before = snapshot(program)
    run(program, archives[1][0], 'printer', *REQUEST, error='pin')
    assert snapshot(program) == before
    (program / 'brand.json').write_text('{')
    run(program, archives[0][0], 'printer', *REQUEST, error='brand.json')
    assert (program / 'brand.json').read_text() == '{'


def test_conflict(program, archives):
    pack = archives[0][0]
    run(program, pack, 'printer', *REQUEST)
    draft = program / request(program, 'printer')['draft_path']
    assert draft.read_text() == compose('printer', Part('tile'))
    before = snapshot(program)
    run(program, pack, 'printer', '--into', 'second', *REQUEST, error='conflict')
    assert snapshot(program) == before
    draft.write_text('edit')
    before = snapshot(program)
    run(program, pack, 'printer', *REQUEST, error='conflict')
    assert snapshot(program) == before


def test_failed_conversion(program, archives):
    fake = program / 'rsvg-convert'
    fake.write_text(f'#!/bin/sh\nif [ "$2" = 96 ]; then exit 4; fi\nexec "{shutil.which("rsvg-convert")}" "$@"\n')
    fake.chmod(0o755)
    before = snapshot(program)
    run(program, archives[0][0], 'printer', *REQUEST, error='rsvg-convert',
        env=dict(os.environ, PATH=f"{program}:{os.environ['PATH']}"))
    assert snapshot(program) == before


def test_concurrent(program, archives):
    names = ('speaker_draft', 'printer')
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda name: run(program, archives[0][0], name, *REQUEST), names))
    for name in names:
        assert (program / request(program, name)['draft_path']).is_file()


@pytest.mark.parametrize('stop', ['printer.svg', 'brand.json'])
@pytest.mark.parametrize('edited', [False, True])
def test_resume(program, archives, stop, edited):
    pack = archives[0][0]
    script = program / 'interrupt.py'
    script.write_text(f"""import sys, runpy, os
sys.dont_write_bytecode = True
sys.path.insert(0, {str(pack / 'tools')!r})
import reconcile
original = reconcile.publish
def interrupt(path, *args, **kwargs):
    if {stop!r} == 'brand.json' and path.name.startswith('.brand.json.brand-swap-'):
        os._exit(73)
    original(path, *args, **kwargs)
    if path.name == {stop!r}:
        os._exit(73)
reconcile.publish = interrupt
runpy.run_path({str(pack / 'tools/icon_engine.py')!r}, run_name='__main__')
""")
    code, out, err = run_tree([sys.executable, str(script), 'draft', *PRINTER, *REQUEST], cwd=program)
    assert code == 73, (out, err)
    partial = program / 'brand-drafts/printer.svg'
    assert partial.is_file() and not json.loads((program / 'brand.json').read_bytes())['requests']
    if edited:
        partial.write_bytes(partial.read_bytes() + b'<!-- consumer edit -->')
        before = snapshot(program)
        run(program, pack, *PRINTER, *REQUEST, error='conflict')
        assert snapshot(program) == before
        assert json.loads((program / 'brand.json').read_bytes())['requests'] == []
        return
    old = partial.stat().st_mtime_ns
    run(program, pack, *PRINTER, *REQUEST)
    assert partial.stat().st_mtime_ns == old and request(program, 'printer')
    assert len(list((program / 'brand-drafts').rglob('*.png'))) == 9


@pytest.mark.parametrize('entry', [{'name': 'other'}, {'name': 'other', 'kind': 'icon', 'what': 'thing',
    'needed_by': 'T2', 'metaphor': 'document', 'draft_sha256': 'bad'}])
def test_corrupt_request(program, archives, entry):
    file = program / 'brand.json'
    doc = json.loads(file.read_bytes())
    doc['requests'].append(entry)
    file.write_text(json.dumps(doc))
    before = snapshot(program)
    run(program, archives[0][0], *PRINTER, *REQUEST, error='requests')
    assert snapshot(program) == before


def test_protected_png(program, archives):
    path = program / 'brand-drafts/256/printer.png'
    path.parent.mkdir(parents=True)
    path.write_bytes(b'edited')
    before = snapshot(program)
    run(program, archives[0][0], *PRINTER, *REQUEST, error='conflict')
    assert snapshot(program) == before


def test_request_save(program, archives):
    pack = archives[0][0]
    script = program / 'save.py'
    script.write_text(f"""import sys, runpy
sys.dont_write_bytecode = True
sys.path.insert(0, {str(pack / 'tools')!r})
import reconcile
original = reconcile.rename_atomic
def save(first, second, flags):
    if second.name == 'brand.json':
        second.write_text('concurrent edit')
    return original(first, second, flags)
reconcile.rename_atomic = save
runpy.run_path({str(pack / 'tools/icon_engine.py')!r}, run_name='__main__')
""")
    run(program, pack, *PRINTER, *REQUEST, script=script, error='conflict')
    assert (program / 'brand.json').read_text() == 'concurrent edit'


def test_os_default_does_not_create_program_pin(program, archives):
    pack, pin = archives[0]
    (program / 'brand.json').unlink()
    commit_files(program, {'todo/imports.json': json.dumps(dict(sources=dict(art=dict(kind='brand', commit=pin))))})
    run(program, pack, *PRINTER, *REQUEST)
    assert not (program / 'brand.json').exists()
    assert request(program, 'printer', 'docs/design/brand-requests.json')
    saved = snapshot(program)
    run(program, pack, *PRINTER, *REQUEST)
    assert saved == snapshot(program)


def test_interrupted_save(program, archives):
    pack = archives[0][0]
    script = program / 'edit_crash.py'
    script.write_text(f"""import sys, runpy, os
sys.dont_write_bytecode = True
sys.path.insert(0, {str(pack / 'tools')!r})
import reconcile
original = reconcile.rename_atomic
def save(first, second, flags):
    if second.name == 'brand.json':
        second.write_text('concurrent edit')
        original(first, second, flags)
        os._exit(73)
    return original(first, second, flags)
reconcile.rename_atomic = save
runpy.run_path({str(pack / 'tools/icon_engine.py')!r}, run_name='__main__')
""")
    code, _, err = run_tree([sys.executable, str(script), 'draft', *PRINTER, *REQUEST], cwd=program)
    assert code == 73, err
    run(program, pack, *PRINTER, *REQUEST, error='conflict')
    assert (program / 'brand.json').read_text() == 'concurrent edit'


def test_changed_pin(program, archives):
    pack = archives[0][0]
    script = program / 'move_pin.py'
    script.write_text(f"""import sys, runpy
sys.dont_write_bytecode = True
sys.path.insert(0, {str(pack / 'tools')!r})
import draft
from pathlib import Path
original = draft.publish
def save(root, path, *args, **kwargs):
    if path.name == 'separate.json':
        Path('brand.json').write_text('new pin')
    return original(root, path, *args, **kwargs)
draft.publish = save
runpy.run_path({str(pack / 'tools/icon_engine.py')!r}, run_name='__main__')
""")
    run(program, pack, *PRINTER, *REQUEST, '--requests', 'separate.json', script=script, error='pin')
    assert (program / 'brand.json').read_text() == 'new pin'
    assert not (program / 'separate.json').exists()


@pytest.mark.parametrize('bad', ['../other.svg', '/other.svg', 'icons/other.svg', 'wrong.svg'])
def test_bad_record_path(program, archives, bad):
    file = program / 'brand.json'
    data = json.loads(file.read_bytes())
    data['requests'].append(dict(name='other', kind='icon', what='thing', needed_by='T1',
                                 metaphor='tile:system', draft_sha256='1'*64, draft_path=bad))
    file.write_text(json.dumps(data))
    before = snapshot(program)
    run(program, archives[0][0], *PRINTER, *REQUEST, error='draft_path')
    assert snapshot(program) == before


def test_render_counts(program, archives):
    tool = program / 'rsvg-convert'
    tool.write_text(f'#!/bin/sh\necho "$2" >> sizes\nexec "{shutil.which("rsvg-convert")}" "$@"\n')
    tool.chmod(0o755)
    run(program, archives[0][0], *PRINTER, *REQUEST, env=dict(os.environ, PATH=f"{program}:{os.environ['PATH']}"))
    sizes = [int(v) for v in (program / 'sizes').read_text().split()]
    assert sorted(sizes) == list(render.SIZES)


@pytest.mark.parametrize('change', [dict(kind='typo'), dict(name='../other'), dict(name='bad.name')])
def test_corrupt_identity(program, archives, change):
    file = program / 'brand.json'
    data = json.loads(file.read_bytes())
    entry = dict(name='other', kind='icon', what='thing', needed_by='T1',
                 metaphor='tile:system', draft_sha256='1'*64)
    data['requests'].append(entry | change)
    file.write_text(json.dumps(data))
    before = snapshot(program)
    run(program, archives[0][0], *PRINTER, *REQUEST, error='requests')
    assert snapshot(program) == before
