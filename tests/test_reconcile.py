"""Drive the reconciliation CLI against disposable Git repositories."""
import hashlib
import json
import os
import re
import shutil
import sys

import pytest
from gitfixtures import GIT_ENV, REPO, commit_files, git, run_tree

ART = 'resources/backgrounds/'
LOCAL = 'wallpapers/'
DOC = 'docs/design/icons.md'
RULES = 'docs/icons.md'
LOGO = 'resources/brand/logo.svg'
BASE = ('# Art\n\n## Palette\n\nOriginal\n\n## How are icons rendered?\n\n'
        '- **Rendering.** Local.\n- **The icon engine.** Draw.\n\n## Adding or changing an icon\n\nOS steps.\n')
A = 'one\n' * 100


def invoke(world, *args):
    return run_tree([sys.executable, 'tools/reconcile.py', 'run', *args], cwd=world['brand'],
                    env=os.environ | GIT_ENV, timeout=45)


def run(world, *args, ok=True):
    code, out, err = invoke(world, *args)
    assert code == (0 if ok else 1), (out, err)
    return out + err


def push(world, files):
    commit_files(world['os_work'], files)
    git(world['os_work'], 'push', '-q', 'origin', 'main')
    git(world['os'], 'fetch', '-q', 'origin')


def snapshot(root):
    paths = {str(p.relative_to(root)): (os.readlink(p) if p.is_symlink() else p.read_bytes())
             for p in root.rglob('*') if '.git' not in p.relative_to(root).parts and (p.is_file() or p.is_symlink())}
    return paths, git(root, 'write-tree')


@pytest.fixture
def pair(world):
    brand = world['brand']
    push(world, {ART+'a': A, ART+'b': 'two', ART+'c': 'three', DOC: BASE, LOGO: 'logo',
                 'resources/logo.svg': 'logo', 'gh-pages/logo.svg': 'logo'})
    data = json.loads((REPO / 'reconcile/paths.json').read_text())
    data['os_seed'] = git(world['os'], 'rev-parse', 'origin/main').strip()
    for tool in ('reconcile', 'reconcile_paths', 'icon_quality'):
        shutil.copy2(REPO / f'tools/{tool}.py', brand / 'tools')
    commit_files(brand, {LOCAL+'a': A, LOCAL+'b': 'two', LOCAL+'c': 'three', RULES: BASE,
                         'identity/logo.svg': 'logo', 'reconcile/paths.json': json.dumps(data),
                         '.conclave/local.toml': f'[paths]\nimpossible_os = "{world["os"]}"\n',
                         '.gitignore': 'build/\n__pycache__/\n'})
    return world


def test_commit_only_and_rerun(pair):
    root = pair['brand']
    (pair['os_work'] / (ART+'c')).unlink()
    push(pair, {ART+'b': 'changed', ART+'new asset': 'added'})
    (pair['os'] / ART).mkdir(parents=True, exist_ok=True)
    (pair['os'] / (ART+'b')).write_text('dirty')
    (root / (LOCAL+'a')).write_text('local only')
    index = git(root, 'write-tree')
    for _ in range(2):
        run(pair)
        assert (root / (LOCAL+'new asset')).read_bytes() == b'added'
        assert (root / (LOCAL+'b')).read_bytes() == b'changed'
        assert not (root / (LOCAL+'c')).exists()
        assert (root / (LOCAL+'a')).read_bytes() == b'local only'
        assert git(root, 'write-tree') == index


def rename(pair, edited=False):
    (pair['os_work'] / (ART+'a')).rename(pair['os_work'] / (ART+'moved'))
    push(pair, {ART+'moved': A + ('new\n' if edited else '')})


@pytest.mark.parametrize('edited', [False, True])
def test_rename(pair, edited):
    root = pair['brand']
    if not edited:
        (root / (LOCAL+'a')).write_text('local edit')
    inode = (root / (LOCAL+'a')).stat().st_ino
    rename(pair, edited)
    for _ in range(2):
        run(pair)
        assert not (root / (LOCAL+'a')).exists()
        if not edited:
            assert (root / (LOCAL+'moved')).stat().st_ino == inode
        assert (root / (LOCAL+'moved')).read_text() == (A + 'new\n' if edited else 'local edit')


def test_conflicts_block_entire_batch(pair):
    root = pair['brand']
    for name in ('a', 'b'):
        (root / (LOCAL+name)).write_text('brand')
    (pair['os_work'] / (ART+'b')).unlink()
    push(pair, {ART+'a': 'os', ART+'clean': 'addition'})
    before = snapshot(root)
    out = run(pair, ok=False)
    assert all(f'conflict: {LOCAL}{name}' in out for name in ('a', 'b'))
    assert snapshot(root) == before


def test_resolution_is_exact(pair):
    root = pair['brand']
    path = root / (LOCAL+'b')
    push(pair, {ART+'b': 'theirs'})
    path.write_text('ours')
    old = token(run(pair, ok=False))
    path.write_text('merged')
    fresh = token(run(pair, '--accept', old, ok=False))
    assert old != fresh
    run(pair, '--accept', fresh)
    assert path.read_text() == 'merged'
    push(pair, {ART+'b': 'later'})
    assert 'conflict: wallpapers/b' in run(pair, '--accept', fresh, ok=False)


def token(out):
    return re.search(r'--accept ([0-9a-f]{64})', out)[1]


@pytest.mark.parametrize('case', ['occupied', 'removed', 'edited', 'staged', 'link', 'os-link', 'bad-map', 'unmapped'])
def test_refuses_unsafe_batch(pair, case, tmp_path):
    root = pair['brand']
    old = root / (LOCAL+'a')
    if case == 'occupied':
        (root / (LOCAL+'moved')).write_text('unrelated')
    if case == 'removed':
        old.unlink()
        (root / (LOCAL+'moved')).write_text('unrelated')
    if case == 'edited':
        old.write_text('local')
    if case == 'staged':
        old.write_text('staged')
        git(root, 'add', LOCAL+'a')
        old.write_text(A)
    if case == 'link':
        old.unlink()
        old.symlink_to(tmp_path / 'outside')
    if case == 'os-link':
        (pair['os_work'] / (ART+'link')).symlink_to(tmp_path / 'outside')
    if case == 'bad-map':
        mapping = root / 'reconcile/paths.json'
        data = json.loads(mapping.read_text())
        data['files']['identity/new'] = 'resources/brand/logo.svg'
        mapping.write_text(json.dumps(data))
    if case == 'unmapped':
        (pair['os_work'] / 'resources/brand/new').write_text('art')
    rename(pair, case == 'edited')
    before = snapshot(root)
    out = run(pair, ok=False)
    assert 'Traceback' not in out and ('resources/' in out or 'wallpapers/' in out)
    assert snapshot(root) == before and not (tmp_path / 'outside').exists()


@pytest.mark.parametrize('case', ['checkout', 'origin/main', 'base', 'ancestor'])
def test_missing_inputs(pair, case):
    root = pair['brand']
    if case == 'checkout':
        (root / '.conclave/local.toml').write_text('[paths]\nimpossible_os = "missing"')
    elif case == 'origin/main':
        git(pair['os'], 'update-ref', '-d', 'refs/remotes/origin/main')
    else:
        data = json.loads((root / 'reconcile/paths.json').read_text())
        if case == 'ancestor':
            git(pair['os'], 'update-ref', 'refs/remotes/origin/main', git(pair['os'], 'commit-tree', 'origin/main^{tree}', '-m', 'unrelated').strip())
        else:
            data['os_seed'] = '0' * 40
            (root / 'reconcile/paths.json').write_text(json.dumps(data))
    before = snapshot(root)
    assert case in run(pair, ok=False)
    assert snapshot(root) == before


def test_document(pair):
    path = pair['brand'] / RULES
    local = BASE.replace('OS steps.', 'Local steps.\r\n').replace('# Art', '# Local')
    path.write_bytes(local.encode())
    push(pair, {DOC: BASE.replace('Original', 'New').replace('Local.', 'OS renderer.')})
    for _ in range(2):
        run(pair)
        assert path.read_bytes() == local.replace('Original', 'New').encode()


@pytest.mark.parametrize('before,heading', [('Draw.', 'How are icons rendered?'), ('OS steps.', 'Adding or changing an icon')])
def test_manual(pair, before, heading):
    push(pair, {DOC: BASE.replace(before, 'different')})
    out = run(pair, ok=False)
    assert heading in out and 'docs/icons.md' in out
    run(pair, '--accept', token(out))
    assert (pair['brand'] / RULES).read_text() == BASE


def test_notice(pair):
    commit_files(pair['brand'], {'cursors/COPYING': 'notice'})
    push(pair, {'resources/cursors/COPYING': 'notice'})
    run(pair)
    push(pair, {'resources/cursors/COPYING': 'other'})
    assert 'conflict: cursors/COPYING' in run(pair, ok=False)


def test_fingerprint(pair):
    src, render = 'icons/src/item.svg', 'icons/color/16/item.png'
    digest = hashlib.sha256(b'art').hexdigest()
    push(pair, {'resources/'+src: 'art', 'resources/'+render: 'wrong',
                'resources/icons/color/SOURCES.sha256': f'{digest}  src/item.svg\n{digest}  16/item.png\n'})
    assert 'item.png' in run(pair, ok=False)
    assert 'item.png' in run(pair, ok=False)


def test_retry_after_write_error(pair, monkeypatch):
    import reconcile
    root = pair['brand']
    push(pair, {ART+'b': 'new b', ART+'c': 'new c'})
    original = reconcile.publish
    index = git(root, 'write-tree')

    def fail(dest, *args):
        if str(dest).endswith('wallpapers/c'):
            raise OSError('full')
        original(dest, *args)

    with monkeypatch.context() as patch:
        patch.setattr(reconcile, 'publish', fail)
        assert reconcile.main(['run'], root=root) == 1
    assert (root / (LOCAL+'b')).read_text() == 'new b'
    assert (root / (LOCAL+'c')).read_text() == 'three'
    assert git(root, 'write-tree') == index and not (root / 'reconcile/state.json').exists()
    run(pair)
    assert (root / (LOCAL+'c')).read_text() == 'new c'


def test_regular_executable_art(pair):
    (pair['os_work'] / (ART+'b')).chmod(0o755)
    local = pair['brand'] / (LOCAL+'b')
    local.chmod(0o755)
    push(pair, {ART+'b': 'new'})
    run(pair)
    assert local.read_text() == 'new'
    assert local.stat().st_mode & 0o777 == 0o755


def test_document_cannot_target_other_brand_files(pair):
    mapping = pair['brand'] / 'reconcile/paths.json'
    data = json.loads(mapping.read_text())
    data['document']['brand'] = 'README.md'
    mapping.write_text(json.dumps(data))
    (pair['brand'] / 'README.md').write_text(BASE)
    push(pair, {DOC: BASE.replace('Original', 'New')})
    before = snapshot(pair['brand'])
    assert 'document' in run(pair, ok=False)
    assert snapshot(pair['brand']) == before


def test_matching_family(pair):
    digest = hashlib.sha256(b'art').hexdigest()
    push(pair, {'resources/icons/src/item.svg': 'art', 'resources/icons/color/16/item.png': 'art',
                'resources/icons/color/SOURCES.sha256': f'{digest}  src/item.svg\n{digest}  16/item.png\n'})
    source = pair['brand'] / 'icons/src/item.svg'
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_text('new art')
    out = run(pair, ok=False)
    assert 'item.svg' in run(pair, '--accept', token(out), ok=False)


def test_late_stage(pair):
    import reconcile
    root = pair['brand']
    push(pair, {ART+'b': 'incoming'})
    batch = reconcile.Batch(root, [])
    batch.plan()
    path = root / (LOCAL+'b')
    path.write_text('staged')
    git(root, 'add', LOCAL+'b')
    path.write_text('two')
    with pytest.raises(ValueError, match='staged'):
        batch.apply()
    assert path.read_text() == 'two'


@pytest.mark.parametrize('operation', ['replace', 'delete', 'move'])
def test_late_save(pair, monkeypatch, operation):
    import reconcile
    root = pair['brand']
    name = LOCAL + ('moved' if operation == 'move' else 'b')
    if operation == 'move':
        rename(pair)
    elif operation == 'delete':
        (pair['os_work'] / (ART+'b')).unlink()
        push(pair, {})
    else:
        push(pair, {ART+'b': 'incoming'})
    batch = reconcile.Batch(root, [])
    batch.plan()
    original = reconcile.read
    reads = 0

    def save(directory, relative):
        nonlocal reads
        value = original(directory, relative)
        if directory == root and relative == name:
            reads += 1
            if reads == 1:  # Preflight. Inject after the final read before publication.
                return value
            monkeypatch.setattr(reconcile, 'read', original)
            (root / name).write_text('late save')
        return value

    monkeypatch.setattr(reconcile, 'read', save)
    with pytest.raises((ValueError, OSError)):
        batch.apply()
    assert (root / name).read_text() == 'late save'
    assert not list(root.rglob('.reconcile-*'))


def test_heading_retry(pair):
    push(pair, {DOC: BASE.replace('Original', 'New').replace('OS steps.', 'Updated')})
    accepted = token(run(pair, ok=False))
    run(pair, '--accept', accepted)
    assert 'stale' in run(pair, '--accept', accepted, ok=False)
    run(pair)
    assert (pair['brand'] / RULES).read_text() == BASE.replace('Original', 'New')


def test_removed_engine(pair):
    push(pair, {DOC: BASE.replace('- **The icon engine.** Draw.', '')})
    out = run(pair, ok=False)
    assert 'How are icons rendered?' in out
    run(pair, '--accept', token(out))


def test_manual_rename(pair):
    rename(pair, True)
    root = pair['brand']
    (root / (LOCAL+'a')).unlink()
    dest = root / (LOCAL+'moved')
    dest.write_text('merged')
    accepted = token(run(pair, ok=False))
    run(pair, '--accept', accepted)
    assert dest.read_text() == 'merged'


def test_collect_link_and_edit(pair, tmp_path):
    root = pair['brand']
    (root / (LOCAL+'a')).write_text('local')
    path = root / (LOCAL+'b')
    path.unlink()
    path.symlink_to(tmp_path / 'missing')
    push(pair, {ART+'a': 'incoming', ART+'b': 'incoming'})
    out = run(pair, ok=False)
    assert all('conflict: '+LOCAL+key in out for key in ('a', 'b'))


def test_derived_drift(pair):
    push(pair, {'gh-pages/logo.svg': 'different'})
    assert 'gh-pages/logo.svg' in run(pair, ok=False)


def test_unrelated_icon(pair):
    (pair['brand'] / 'icons/apps').mkdir(parents=True, exist_ok=True)
    (pair['brand'] / 'icons/apps/unfinished.svg').write_text('draft')
    digest = hashlib.sha256(b'art').hexdigest()
    push(pair, {'resources/icons/src/item.svg': 'art', 'resources/icons/color/16/item.png': 'art',
                'resources/icons/color/SOURCES.sha256': f'{digest}  src/item.svg\n{digest}  16/item.png\n'})
    run(pair)


def test_missing_document_and_edit(pair):
    root = pair['brand']
    (root / RULES).unlink()
    (root / (LOCAL+'a')).write_text('local')
    push(pair, {DOC: BASE.replace('Original', 'New'), ART+'a': 'incoming'})
    before = snapshot(root)
    out = run(pair, ok=False)
    assert 'conflict: docs/icons.md' in out and 'conflict: wallpapers/a' in out
    assert snapshot(root) == before


def test_manual_diff(pair):
    push(pair, {DOC: BASE.replace('Draw.', 'Revised drawing.')})
    out = run(pair, ok=False)
    assert '-- **The icon engine.** Draw.' in out
    assert '+- **The icon engine.** Revised drawing.' in out


def test_late_resolution(pair, monkeypatch):
    import reconcile
    root = pair['brand']
    path = root / (LOCAL+'a')
    path.write_text('merge')
    push(pair, {ART+'a': 'incoming', ART+'b': 'other'})
    batch = reconcile.Batch(root, [token(run(pair, ok=False))])
    batch.plan()
    original = reconcile.publish

    def save(*args, **kwargs):
        original(*args, **kwargs)
        path.write_text('changed')

    monkeypatch.setattr(reconcile, 'publish', save)
    with pytest.raises(ValueError, match='wallpapers/a'):
        batch.apply()
    assert path.read_text() == 'changed'


def test_partial_file_cleanup(pair, monkeypatch):
    from pathlib import Path
    import reconcile
    root = pair['brand']
    push(pair, {ART+'b': 'incoming'})
    original = Path.write_bytes

    def fail(path, data):
        original(path, data[:2])
        raise OSError('disk full')

    with monkeypatch.context() as patch:
        patch.setattr(Path, 'write_bytes', fail)
        assert reconcile.main(['run'], root=root) == 1
    assert (root / (LOCAL+'b')).read_text() == 'two'
    run(pair)
    assert not list(root.rglob('.reconcile-*'))


def test_accepted_manifest_only(pair):
    root = pair['brand']
    manifest = 'icons/color/SOURCES.sha256'
    bad = '0' * 64 + '  src/item.svg\n'
    good = hashlib.sha256(b'art').hexdigest() + '  src/item.svg\n'
    push(pair, {'resources/'+manifest: bad, 'resources/icons/src/item.svg': 'art'})
    commit_files(root, {'reconcile/state.json': json.dumps({
        'base': git(pair['os'], 'rev-parse', 'origin/main').strip(), 'reconciled': '2026-12-13'}),
        'icons/src/item.svg': 'art', manifest: bad + '1'*64 + '  apps/local.svg\n'})
    push(pair, {'resources/'+manifest: good})
    out = run(pair, '--accept', token(run(pair, ok=False)), ok=False)
    assert 'regenerate' in out and 'item.svg' in out


def test_merge_affects_another_family(pair):
    root = pair['brand']
    manifest = 'icons/color/SOURCES.sha256'
    digest = hashlib.sha256(b'art').hexdigest()
    a, b = (f'{digest}  src/{name}.svg\n' for name in ('a', 'b'))
    bad = '0' * 64
    push(pair, {'resources/'+manifest: a.replace(digest, bad)+b,
                'resources/icons/src/a.svg': 'art', 'resources/icons/src/b.svg': 'art'})
    commit_files(root, {'reconcile/state.json': json.dumps({
        'base': git(pair['os'], 'rev-parse', 'origin/main').strip(), 'reconciled': '2026-12-13'}),
        'icons/src/a.svg': 'art', 'icons/src/b.svg': 'art', manifest: a+b.replace(digest, bad)})
    push(pair, {'resources/'+manifest: a+b})
    out = run(pair, '--accept', token(run(pair, ok=False)), ok=False)
    assert 'regenerate' in out and 'b.svg' in out
