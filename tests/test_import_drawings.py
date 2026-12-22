"""A batch is bound to its archive and to exact drawings, and an interrupted copy resumes."""
import hashlib
import io
import json
import re
import zipfile

import import_drawings as batch
import pytest
from gitfixtures import commit_files, git

FILES = {'icons/src/bin.svg': 'main', 'icons/src/bin.16.svg': 'small', 'icons/src/bin.24.svg': 'middle',
         'icons/apps/pen.16.svg': 'pen'}
ITEMS = [('bin.main', 'icons/src/bin.svg'), ('bin.16', 'icons/src/bin.16.svg'),
         ('bin.24', 'icons/src/bin.24.svg'), ('pen.16', 'icons/apps/pen.16.svg')]


@pytest.fixture
def root(tmp_path):
    tree = tmp_path / 'brand'
    tree.mkdir()
    git(tree, 'init', '-q')
    commit_files(tree, FILES)
    return tree


def archive(tmp_path, items=ITEMS, body='<svg>{}</svg>'):
    data = io.BytesIO()
    with zipfile.ZipFile(data, 'w', zipfile.ZIP_DEFLATED) as files:
        files.writestr('improved/items.json', json.dumps([{'id': i, 'repo': r} for i, r in items]))
        for ident in {i for i, _ in items}:
            files.writestr(f'improved/{ident}.svg', body if isinstance(body, bytes) else body.format(ident))
    path = tmp_path / 'batch.zip'
    path.write_bytes(data.getvalue())
    return path, hashlib.sha256(data.getvalue()).hexdigest()


def run(root, path, digest, *extra):
    return batch.main([str(path), '--sha256', digest, *extra], root)


def drawings(root):
    return {p: (root / p).read_text() for p in FILES}


def test_verify_then_copy(root, tmp_path, capsys):
    path, digest = archive(tmp_path)
    assert run(root, path, digest) == 0 and drawings(root) == FILES
    assert '4 to replace' in capsys.readouterr().out
    assert run(root, path, digest, '--copy') == 0
    assert drawings(root) == {r: f'<svg>{i}</svg>' for i, r in ITEMS}


@pytest.mark.parametrize('items, reason', [
    ([('bin.16', 'icons/src/bin.24.svg'), ('bin.24', 'icons/src/bin.16.svg')], 'is not its drawing'),
    ([('bin.16', '../OS/bin.16.svg')], 'is not its drawing'),
    ([('bin.16', 'icons/src/bin.16.svg'), ('bin.16', 'icons/src/bin.16.svg')], 'named twice'),
    ([('new.16', 'icons/src/new.16.svg')], 'not a tracked drawing'),
    ([('../bin.16', 'icons/src/bin.16.svg')], 'not a drawing id'),
    ([], 'the batch is empty'),
])
def test_refused_before_any_write(root, tmp_path, capsys, items, reason):
    path, digest = archive(tmp_path, items)
    assert run(root, path, digest, '--copy') == 1
    assert reason in capsys.readouterr().err and drawings(root) == FILES


def test_other_bytes_are_not_the_batch(root, tmp_path, capsys):
    _, digest = archive(tmp_path)
    path, _ = archive(tmp_path, body='<svg>other {}</svg>')
    assert run(root, path, digest, '--copy') == 1
    assert 'digest differs' in capsys.readouterr().err and drawings(root) == FILES


@pytest.mark.parametrize('body', [
    '<svg><metadata/>{}</svg>',
    '<svg xmlns:c2pa="http://c2pa.org/manifest">{}</svg>',
    '<svg xmlns:s="http://www.w3.org/2000/svg"><s:metadata/>{}</svg>',
    '<?xml version="1.0" encoding="utf-16"?><svg><metadata/>{}</svg>'.encode('utf-16'),
])
def test_download_metadata_is_refused(root, tmp_path, capsys, body):
    path, digest = archive(tmp_path, body=body)
    assert run(root, path, digest, '--copy') == 1
    assert re.search('download metadata|not a UTF-8 drawing', capsys.readouterr().err) and drawings(root) == FILES


def test_interrupted_copy_resumes(root, tmp_path, capsys, monkeypatch):
    path, digest = archive(tmp_path)
    publish, written = batch.reconcile.publish, []

    def full_disk(*args, **kwargs):
        if len(written) == 2:
            raise OSError('No space left on device')
        written.append(args[0])
        publish(*args, **kwargs)

    monkeypatch.setattr(batch.reconcile, 'publish', full_disk)
    assert run(root, path, digest, '--copy') == 1
    monkeypatch.undo()
    assert run(root, path, digest, '--copy') == 0
    assert '2 replaced' in capsys.readouterr().out
    assert drawings(root) == {r: f'<svg>{i}</svg>' for i, r in ITEMS}


def test_an_independent_edit_stops_the_batch(root, tmp_path, capsys):
    path, digest = archive(tmp_path)
    (root / 'icons/src/bin.24.svg').write_text('my edit')
    assert run(root, path, digest, '--copy') == 1
    assert 'uncommitted edits: icons/src/bin.24.svg' in capsys.readouterr().err
    assert drawings(root) == FILES | {'icons/src/bin.24.svg': 'my edit'}


def test_an_oversized_file_is_not_read_whole(root, tmp_path, capsys):
    import tracemalloc

    path = tmp_path / 'other.zip'
    with path.open('wb') as stream:
        stream.truncate(1 << 32)
    tracemalloc.start()
    try:
        assert run(root, path, '0' * 64) == 1
        assert tracemalloc.get_traced_memory()[1] < 3 * batch.ARCHIVE_LIMIT
    finally:
        tracemalloc.stop()
    assert 'over 64 MiB' in capsys.readouterr().err


def test_an_edit_during_the_copy_survives(root, tmp_path, capsys, monkeypatch):
    path, digest = archive(tmp_path)
    publish = batch.reconcile.publish

    def edited(target, data, before):
        if target.name == 'bin.24.svg':
            target.write_text('saved meanwhile')
        publish(target, data, before)

    monkeypatch.setattr(batch.reconcile, 'publish', edited)
    assert run(root, path, digest, '--copy') == 1
    assert (root / 'icons/src/bin.24.svg').read_text() == 'saved meanwhile'
    monkeypatch.undo()
    assert run(root, path, digest, '--copy') == 1
    assert 'uncommitted edits: icons/src/bin.24.svg' in capsys.readouterr().err


def test_a_failed_write_keeps_the_old_drawing_whole(root, tmp_path, monkeypatch):
    path, digest = archive(tmp_path)
    write, calls = batch.Path.write_bytes, []

    def full_disk(target, data):
        calls.append(target)
        if len(calls) == 2:
            write(target, data[:3])
            raise OSError('No space left on device')
        return write(target, data)

    monkeypatch.setattr(batch.Path, 'write_bytes', full_disk)
    assert run(root, path, digest, '--copy') == 1
    monkeypatch.undo()
    whole = {r: f'<svg>{i}</svg>' for i, r in ITEMS}
    first, *rest = [r for _, r in ITEMS]
    assert drawings(root) == {first: whole[first], **{p: FILES[p] for p in rest}}
    assert run(root, path, digest, '--copy') == 0 and drawings(root) == whole


def test_a_batch_has_one_total_size(root, tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(batch, 'ARCHIVE_LIMIT', 1500)
    path, digest = archive(tmp_path, body='<svg>{}' + ' ' * 600 + '</svg>')
    assert path.stat().st_size < 1500
    assert run(root, path, digest) == 1
    assert 'unpacks to more than' in capsys.readouterr().err


def test_a_stalled_git_is_reported(root, tmp_path, capsys, monkeypatch):
    path, digest = archive(tmp_path)

    def stalled(*args):
        raise batch.NotMet('git status ran out of time')

    monkeypatch.setattr(batch, 'run_git', stalled)
    assert run(root, path, digest) == 1
    assert 'refused: git status ran out of time' in capsys.readouterr().err
