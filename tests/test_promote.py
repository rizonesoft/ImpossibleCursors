"""Exercise promotion at the command boundary and through the staged pack guard."""

import json

import part_new
import pytest
from gitfixtures import REPO, git
from test_brand_hooks import make_repo
from test_polish import GUIDE, polish, prepare
from test_polish import draft as sample_draft
from test_validate import CHECK, ENGINE, command, square
from test_validate import repo as source_repo

draft = sample_draft
repo = source_repo

STATUS = 'icons/status.json'
PACK = 'pack/manifest.json'
TARGETS = (STATUS, GUIDE, PACK)


def promote(root, key='sample', error=None):
    return command(root, ENGINE, 'promote', key, error=error)


def snapshot(root):
    return [(root / path).read_bytes() if (root / path).exists() else None for path in TARGETS]


@pytest.mark.parametrize('point', ['pending', 'recognition', 'distance'])
def test_refuse(draft, point):
    if point == 'distance':
        (draft / 'icons/src/sample.16.svg').write_bytes(square('palette:logo.blue.dark'))
    prepare(
        draft,
        fail='recognition' if point == 'recognition' else None,
        mechanical='distance' if point == 'distance' else None,
    )
    if point != 'pending':
        polish(draft)
    before = snapshot(draft)
    out = promote(draft, error=point)
    if point == 'pending':
        assert 'light' in out
    assert snapshot(draft) == before


def test_supersede(draft):
    prepare(draft, fail=None)
    polish(draft)
    path = draft / 'icons/polish/sample.json'
    old = json.loads(path.read_bytes())['rounds']
    status = draft / STATUS
    records = json.loads(status.read_bytes())
    records['other']['requested_by'].append('tools')
    status.write_text(json.dumps(records))
    promote(draft, error='stale')
    prepare(draft, fail=None)
    polish(draft)
    first, second = json.loads(path.read_bytes())['rounds']
    assert [first] == old and second['attempt'] == 2 and second['round'] == 1
    polish(draft, 'already passed')


def test_generated_draft(tmp_path):
    root = make_repo(tmp_path, REPO)
    status = root / STATUS
    records = json.loads(status.read_bytes())
    records['folder_closed']['status'] = 'draft'
    status.write_text(json.dumps(records))
    command(root, ENGINE, 'validate', 'folder_closed')


def add_row(root, key, file):
    guide = root / GUIDE
    row = f'| {key} | `{file}.svg` | T1 | 2026-12-14 |\n'
    guide.write_text(guide.read_text().replace(part_new.HEADER, part_new.HEADER + row))


def test_staged_tables(tmp_path):
    root = make_repo(tmp_path, REPO)
    guide = root / GUIDE
    clean = guide.read_bytes()
    add_row(root, 'computer', 'computer')
    bad = guide.read_bytes()
    git(root, 'add', GUIDE)
    guide.write_bytes(clean)
    command(root, CHECK, '--staged', error='non-draft: computer')
    guide.write_bytes(bad)
    command(root, CHECK, error='non-draft: computer')
    guide.write_bytes(clean + b'\n')
    git(root, 'add', GUIDE)
    assert 'Brand pack verified' in command(root, CHECK, '--staged')
    unpack(root, 'folder_closed', 'folder_closed')
    command(root, 'tools/gallery.py')
    git(root, 'add', STATUS, PACK, GUIDE, 'site')
    git(root, 'commit', '-m', 'Valid draft')
    valid = guide.read_bytes()
    guide.write_bytes(clean)
    git(root, 'add', GUIDE)
    guide.write_bytes(valid)
    command(root, CHECK, '--staged', error='missing draft row: folder_closed')
    guide.write_bytes(clean)
    command(root, CHECK, error='missing draft row: folder_closed')
    guide.write_bytes(valid + b'\n')
    git(root, 'add', GUIDE)
    assert 'Brand pack verified' in command(root, CHECK, '--staged')


def unpack(root, key, file):
    status = root / STATUS
    records = json.loads(status.read_bytes())
    records[key].update(status='draft', requested_by=['T1'])
    status.write_text(json.dumps(records))
    add_row(root, key, file)
    command(root, 'tools/pack.py', 'build')


def test_promotion(tmp_path, monkeypatch):
    from hashlib import sha256

    from draft import check_requests
    from test_draft import request
    from test_sheet import floor

    root = make_repo(tmp_path, REPO)
    key = 'app_nibble'
    status = root / STATUS
    records = json.loads(status.read_bytes())
    original = records.pop(key)
    status.write_text(json.dumps(records))
    folder = root / 'icons/apps'
    drawings = {path: path.read_bytes() for path in folder.glob('nibble*.svg')}
    for path in drawings:
        path.unlink()
    floor(root, key)
    metadata = root / f'icons/drafts/{key}.json'
    record = json.loads(metadata.read_bytes())
    record['category'] = original['category']
    metadata.write_text(json.dumps(record))
    add_row(root, key, key)
    prepare(root, key=key, fail='recognition')
    polish(root, key=key)
    promote(root, key, 'native drawings')
    for path, data in drawings.items():
        path.write_bytes(data)
    requesters = []
    for consumer, ref in [('editor', 'T1'), ('shell', 'T2')]:
        project = tmp_path / consumer
        project.mkdir()
        issue = {
            'name': key,
            'kind': 'icon',
            'what': 'Hex editor',
            'metaphor': 'tile',
            'draft_sha256': sha256(metadata.with_suffix('.svg').read_bytes()).hexdigest(),
            'draft_path': f'brand-drafts/{key}.svg',
            'needed_by': ref,
        }
        (project / 'brand.json').write_text(json.dumps({'requests': [issue]}))
        saved = request(project, key)
        (project / 'brand-drafts').mkdir()
        (project / saved['draft_path']).write_bytes(metadata.with_suffix('.svg').read_bytes())
        with monkeypatch.context() as patch:
            patch.chdir(project)
            check_requests([saved], 'brand.json')
        requesters.append(f'{project.name} {saved["needed_by"]}')
    metadata.unlink()
    metadata.with_suffix('.svg').unlink()
    records[key] = {'status': 'draft', 'category': record['category'], 'requested_by': requesters}
    status.write_text(json.dumps(records))
    guide = root / GUIDE
    guide.write_text(guide.read_text().replace('app_nibble.svg', 'nibble.svg'))
    unpack(root, 'folder_closed', 'folder_closed')
    command(root, ENGINE, 'build')

    def artwork():
        return {
            p: sha256(p.read_bytes()).digest()
            for p in (root / 'icons').rglob('*')
            if p.suffix in ('.svg', '.png')
        }

    assets = artwork()
    generated = 'folder_closed'
    prepare(root, fail=None, key=generated)
    polish(root, key=generated)
    prepare(root, 2, fail=None, key=key)
    polish(root, key=key)
    valid = guide.read_text()
    row = next(line for line in valid.splitlines() if '| Nibble |' in line)
    for replacement in ('', row + '\n' + row):
        guide.write_text(valid.replace(row + '\n', replacement + '\n'))
        before = snapshot(root)
        promote(root, key, 'expected one catalogue entry')
        assert snapshot(root) == before
    guide.write_text(valid)
    interrupt = root / 'tools/interrupt.py'
    interrupt.write_text("""import icon_engine, promote
original = icon_engine.publish
def stop(path, before, after):
    original(path, before, after)
    if path == promote.PACK:
        raise SystemExit('simulated interruption')
icon_engine.publish = stop
promote.run('app_nibble')
""")
    before = snapshot(root)
    command(root, 'tools/interrupt.py', error='simulated interruption')
    assert (root / 'build/promotion.json').is_file()
    partial = snapshot(root)
    assert partial[0] == before[0] and partial[1] != before[1] and partial[2] != before[2]
    guide.write_bytes(partial[1] + b'editor save')
    promote(root, key, 'conflict')
    assert guide.read_bytes() == partial[1] + b'editor save'
    guide.write_bytes(partial[1])
    promote(root, key)
    assert not (root / 'build/promotion.json').exists()
    assert row + '\n| + | app_nibble | Score 13/13 in 2 round' in guide.read_text()
    before = snapshot(root)
    promote(root, generated, 'stale')
    assert snapshot(root) == before
    prepare(root, fail=None, key=generated)
    polish(root, key=generated)
    promote(root, generated)
    assert '| + | folder_closed | Score 13/13 in 1 round, attempt 2 |' in guide.read_text()
    manifest = json.loads((root / PACK).read_bytes())
    for name, category, mode in [(key, 'app', 'hand-authored'), (generated, 'folder', 'generated')]:
        (entry,) = [a for a in manifest['assets'] if a['kind'] == 'icon' and a['name'] == name]
        expected = ['editor T1', 'shell T2'] if name == key else ['T1']
        assert entry['status'] == mode and entry['requested_by'] == expected
        assert json.loads(status.read_bytes())[name] == {
            'category': category,
            'requested_by': expected,
            'status': mode,
        }
        assert (name, False) not in part_new.draft_rows(guide.read_bytes())[2]
    # A stop between the promotion and the rebuild: the check refuses the tree, and the builds alone repair it.
    history = {p: p.read_bytes() for p in (root / 'icons/polish').glob('*.json')}
    command(root, CHECK, error='stale icon gallery')
    command(root, ENGINE, 'build')
    command(root, 'tools/pack.py', 'build')
    command(root, 'tools/gallery.py')
    command(root, CHECK)
    assert artwork() == assets
    assert history and {p: p.read_bytes() for p in (root / 'icons/polish').glob('*.json')} == history


def test_passed_floor_and_live_edit(draft):
    from test_sheet import floor

    floor(draft, 'unpacked')
    add_row(draft, 'unpacked', 'unpacked')
    prepare(draft, fail=None, key='unpacked')
    assert 'pass' in polish(draft, key='unpacked')
    promote(draft, 'unpacked', 'native drawings')
    prepare(draft, fail=None)
    polish(draft)
    (draft / 'icons/src/sample.svg').write_bytes(square().replace(b'36', b'33'))
    before = snapshot(draft)
    promote(draft, error='stale')
    assert snapshot(draft) == before


def test_lost_definition(tmp_path):
    root = make_repo(tmp_path, REPO)
    status = root / STATUS
    records = json.loads(status.read_bytes())
    records['folder_closed']['status'] = 'draft'
    status.write_text(json.dumps(records))
    (root / 'icons/defs/folder_closed.json').unlink()
    before = (root / 'icons/fingerprints.json').read_bytes()
    command(root, ENGINE, 'build', error='missing draft definition')
    assert (root / 'icons/fingerprints.json').read_bytes() == before


def test_pending_point(draft):
    import polish as recorder

    prepare(draft, fail=None)
    polish(draft)
    path = draft / 'icons/polish/sample.json'
    rounds = json.loads(path.read_bytes())['rounds']
    rounds[-1]['judged']['recognition']['status'] = 'pending'
    path.write_bytes(recorder.encode('sample', rounds))
    before = snapshot(draft)
    promote(draft, error='recognition')
    assert snapshot(draft) == before


def test_damaged_journal(draft):
    import icon_engine
    import render

    (draft / PACK).parent.mkdir()
    (draft / PACK).write_bytes(b'published')
    original = snapshot(draft)
    pending = draft / 'build/promotion.json'
    pending.parent.mkdir(exist_ok=True)
    marker = {
        'key': 'sample',
        'before': {k: 'damaged' for k in TARGETS},
        'after': {k: render.digest(data) for k, data in zip(TARGETS, original, strict=True)},
        'checksum': '0' * 64,
    }
    pending.write_bytes(icon_engine.encode(marker))
    promote(draft, error='damaged promotion')
    assert snapshot(draft) == original and pending.read_bytes() == icon_engine.encode(marker)


def test_writer_lock(tmp_path):
    import fcntl
    import os

    root = make_repo(tmp_path, REPO)
    fd = os.open(root, os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        command(root, 'tools/pack.py', 'build', error='another render')
    finally:
        os.close(fd)
    assert (root / PACK).read_bytes() == (REPO / PACK).read_bytes()


def test_catalogue_section():
    from pathlib import Path

    import promote

    for heading, key, relative in [
        ('The set', 'folder_closed', 'src/folder_closed.svg'),
        ('App icons', 'app_nibble', 'apps/nibble.svg'),
    ]:
        source = Path(relative)
        guide = (REPO / GUIDE).read_text().replace('## ' + heading, '## Archive')
        guide = guide.replace(
            part_new.HEADER, part_new.HEADER + f'| {key} | {source.name} | T1 | 2026-12-14 |\n'
        )
        with pytest.raises(ValueError, match=heading):
            promote.catalogue(guide.encode(), key, source, {'round': 1, 'attempt': 1})


def test_definition_guidance(tmp_path):
    root = make_repo(tmp_path, REPO)
    status = root / STATUS
    records = json.loads(status.read_bytes())
    records['folder_closed']['status'] = 'hand-authored'
    status.write_text(json.dumps(records))
    command(root, ENGINE, 'validate', 'folder_closed', error='generated or draft')


def test_pack_race(tmp_path):
    root = make_repo(tmp_path, REPO)
    key = 'folder_closed'
    unpack(root, key, key)
    prepare(root, key=key, fail=None)
    polish(root, key=key)
    before = snapshot(root)
    race = root / 'tools/race.py'
    race.write_text("""import icon_engine, promote, xcursor
from pathlib import Path
original = icon_engine.publish
call = xcursor.subprocess.check_output
def count(args, *a, **kw):
    if args[:2] == ['rsvg-convert', '-w']:
        Path('build/missed').touch()
    return call(args, *a, **kw)
def change(path, before, after):
    original(path, before, after)
    if path == promote.STATUS:
        jpg = next(Path('wallpapers').glob('*.jpg'))
        jpg.write_bytes(jpg.read_bytes() + b'editor save')
xcursor.subprocess.check_output = count
icon_engine.publish = change
try:
    promote.run('folder_closed')
except ValueError as error:
    raise SystemExit(str(error))
""")
    command(root, 'tools/race.py', error='pack inputs changed')
    assert not (root / 'build/missed').exists()
    assert snapshot(root) == before
    assert any(p.read_bytes().endswith(b'editor save') for p in (root / 'wallpapers').glob('*.jpg'))


def test_concurrent_floor_handoff(tmp_path):
    from test_sheet import floor

    root = make_repo(tmp_path, REPO)
    key = 'folder_closed'
    unpack(root, key, key)
    floor(root, 'other_tile')
    add_row(root, 'other_tile', 'other_tile')
    pair = {p.name: p.read_bytes() for p in (root / 'icons/drafts').iterdir()}
    prepare(root, key=key, fail=None)
    polish(root, key=key)
    before = snapshot(root)
    script = root / 'tools/handoff.py'
    script.write_text("""import promote
original = promote.check_table
def move(root):
    original(root)
    for path in (root / 'icons/drafts').glob('other_tile.*'):
        path.rename(root / path.name)
promote.check_table = move
try:
    promote.run('folder_closed')
except ValueError as error:
    raise SystemExit(str(error))
""")
    command(root, 'tools/handoff.py', error='pack inputs changed')
    assert snapshot(root) == before
    assert not list((root / 'icons/drafts').iterdir())
    assert pair == {name: (root / name).read_bytes() for name in pair}
