"""Rebuild without approved mains or exports and compare the full approved tree."""
import json
import shutil
import sys
import tarfile
from pathlib import Path

import pytest
from gitfixtures import APPROVED_ART, PACK_TIMEOUT, REPO, git, run_tree

MONITORS = {'computer', 'network'}
DRIVES = {'drive_system', 'drive_removable'}
FOLDERS = {'folder_' + name for name in ['closed', 'open', 'desktop', 'documents', 'downloads', 'music', 'pictures', 'videos']}
PAGES = {'file_default', 'file_image', 'file_archive', 'dll_default', 'text_file'}
BIN = 'recycle_bin_full'
MIGRATION = 'd8d8338'  # the commit whose icons/status.json first named all 128 families
NAMES = MONITORS | DRIVES | FOLDERS | PAGES | {BIN, 'exe_default'}


def read(path):
    return json.loads(path.read_bytes())


def invoke(root, *args, error=None):
    code, out, err = run_tree([sys.executable, '-B', *(args or ('tools/icon_engine.py', 'build'))],
                              cwd=root, timeout=PACK_TIMEOUT)
    assert code == int(error is not None), (out, err)
    if error:
        assert error in err and 'Traceback' not in err, err
    return out


def assets(root):
    return {file.relative_to(root): file.read_bytes() for folder in ('src', 'apps', 'color')
            for file in (root / 'icons' / folder).rglob('*') if file.is_file()}


def baseline(root):
    """The 128 families of the migration, with the art of the last approved change. A family that came later is no part
    of it: its files, its records and its hashes are left out."""
    archive = root / 'approved.tar'
    git(REPO, 'archive', '-o', str(archive), APPROVED_ART, 'icons', 'pack/manifest.json')
    with tarfile.open(archive) as files:
        files.extractall(root, filter='data')
    status, manifest, hashes = root / 'icons/status.json', root / 'pack/manifest.json', root / 'icons/color/SOURCES.sha256'
    first = json.loads(git(REPO, 'show', f'{MIGRATION}:icons/status.json'))
    records, pack = read(status), read(manifest)
    later = records.keys() - first.keys()
    assert first.keys() <= records.keys()
    status.write_text(json.dumps({name: records[name] for name in records if name not in later}))
    pack['assets'] = [a for a in pack['assets'] if a['kind'] != 'icon' or a['name'] not in later]
    manifest.write_text(json.dumps(pack))
    hashes.write_text(''.join(line for line in hashes.read_text().splitlines(keepends=True)
                              if Path(line.split()[1]).name.split('.')[0] not in later))
    for name in later:
        for file in [*(root / 'icons/src').glob(f'{name}.*'), *(root / 'icons/color').glob(f'*/{name}.png')]:
            file.unlink()


@pytest.fixture(scope='module', params=['live', 'extended'])
def inventory_root(request, tmp_path_factory):
    if request.param == 'live':
        return REPO
    from test_check import copy_pack

    root = tmp_path_factory.mktemp('extended')
    copy_pack(root)
    # Exercise a later generated family using existing art only in this fixture.
    icons = root / 'icons'
    records = read(icons / 'status.json')
    for name, mode, layer in [('folder_fixture', 'generated', 'all'), ('front_fixture', 'draft', 'front')]:
        definition = read(icons / 'defs/folder_closed.json')
        definition['parts'][0]['params'] = {'layer': layer}
        (icons / f'defs/{name}.json').write_text(json.dumps(definition))
        for size in (16, 24):
            shutil.copy2(icons / f'src/folder_closed.{size}.svg', icons / f'src/{name}.{size}.svg')
        records[name] = {'status': mode, 'category': 'folder', 'requested_by': ['fixture']}
    (icons / 'status.json').write_text(json.dumps(records))
    assert invoke(root).splitlines()[0] == 'generated: folder_fixture, front_fixture'
    invoke(root, 'tools/pack.py', 'build')
    return root


def test_inventory(tmp_path, inventory_root):
    baseline(tmp_path)
    names = {Path(p).stem for p in git(REPO, 'ls-tree', '--name-only', '0a43272:icons/src').splitlines()}
    assert names - {'control_panel', 'file_explorer', 'recycle_bin_empty', 'settings',
                    'start', 'terminal', 'user_folder'} == NAMES
    assert len(NAMES) == 19
    expected = read(tmp_path / 'icons/status.json')
    assert len(expected) == 128
    for name, item in expected.items():
        item['status'] = 'generated' if name in NAMES else 'hand-authored'
        groups = {
            'folder': FOLDERS | {'folder_libraries', 'folder_screenshots', 'network_share', 'user_folder',
                                 'obbrowse', 'file_explorer', 'windows_tools'},
            'drive': DRIVES | {'drive_fixed', 'drive_network', 'drive_optical',
                               'disk_management', 'optimize_drives', 'snapshot_manager'},
            'file': PAGES | {'file_audio', 'file_calendar', 'file_code', 'file_disk_image', 'file_document',
                             'file_email', 'file_font', 'file_package', 'file_pdf', 'file_video', 'exe_default'},
        }
        item['category'] = 'app' if name.startswith('app_') else next(
            (category for category, members in groups.items() if name in members), 'system')
    current = read(inventory_root / 'icons/status.json')
    assert {key: current[key] for key in expected} == expected
    manifest = read(tmp_path / 'pack/manifest.json')
    for item in manifest['assets']:
        if item['kind'] == 'icon':
            item['status'] = expected[item['name']]['status']
            assert item['requested_by'] == expected[item['name']]['requested_by']

    import pack

    published = [a for a in read(inventory_root / 'pack/manifest.json')['assets'] if a['kind'] == 'icon']
    assert [a for a in published if a['name'] in expected] == [a for a in manifest['assets'] if a['kind'] == 'icon']
    sizes = read(inventory_root / 'contract/os.json')['sizes']
    rebuilt = [a for a in pack.inventory(inventory_root, sizes) if a['kind'] == 'icon']
    assert published == sorted(rebuilt, key=lambda a: a['name'])
    generated = {key for key, record in current.items() if record['status'] == 'generated'}
    assert generated & expected.keys() == NAMES
    drafts = {key for key, record in current.items() if record['status'] == 'draft'}
    definitions = {p.stem for p in (inventory_root / 'icons/defs').glob('*.json')}
    assert generated <= definitions <= generated | drafts
    assert set(read(inventory_root / 'icons/fingerprints.json')) == definitions


def copy_inputs(root, inventory_root=REPO):
    for folder in ('tools', 'parts', 'contract', 'icons/defs'):
        shutil.copytree(inventory_root / folder, root / folder, ignore=shutil.ignore_patterns('__pycache__'))
    for file in ('palette.json', 'icons/status.json'):
        shutil.copy2(inventory_root / file, root / file)
    generated = set(read(inventory_root / 'icons/fingerprints.json'))
    for folder in ('src', 'apps'):
        path = Path('icons') / folder
        (root / path).mkdir()
        for file in (inventory_root / path).glob('*.svg'):
            key = ('app_' if folder == 'apps' else '') + file.stem
            if key not in generated:
                shutil.copy2(file, root / path)


def test_cold_identity(tmp_path, inventory_root):
    baseline(tmp_path)
    expected = assets(tmp_path)
    assert len([p for p in expected if p.suffix == '.png']) == 1152
    # Preserve every historical byte and fingerprint. Compare the entire
    # expanded inventory, including new hashes and their order, to a cold build.
    hashes = Path('icons/color/SOURCES.sha256')
    original = expected.pop(hashes).splitlines(keepends=True)
    current = assets(inventory_root)
    assert {p: current[p] for p in expected} == expected
    pinned = set(original)
    assert [line for line in current[hashes].splitlines(keepends=True) if line in pinned] == original
    count = len(read(inventory_root / 'icons/status.json'))
    root = tmp_path / 'cold'
    copy_inputs(root, inventory_root)
    assert invoke(root).splitlines()[-1] == f'{count} families, {count * 9} PNGs rendered'
    # The renderer owns drawings, exports and their inventory. The pack also
    # ships a license and empty-directory markers, checked against Git above.
    for path in [Path('icons/color/LICENSE.md'), *(Path(f'icons/color/{size}/.gitkeep')
                 for size in (16, 24, 32, 48, 64, 72, 96, 128, 256))]:
        current.pop(path)
    assert assets(root) == current
    assert (root / 'icons/fingerprints.json').read_bytes() == (inventory_root / 'icons/fingerprints.json').read_bytes()
    before = {p: p.stat().st_mtime_ns for p in (root / 'icons').rglob('*') if p.is_file()}
    assert '0 PNGs rendered' in invoke(root)
    assert before == {p: p.stat().st_mtime_ns for p in (root / 'icons').rglob('*') if p.is_file()}
    check_family_edits(root)


def check_family_edits(root):
    count = len(read(root / 'icons/status.json'))
    ledger = read(root / 'icons/fingerprints.json')
    for file, old, new, names in [
        ('monitor.py', 'logo.blue.mid', 'paper.white', MONITORS),
        ('drive.py', 'stroke-opacity=".28"', 'stroke-opacity=".6"', DRIVES),
        ('folder.py', 'manila.highlight', 'paper.white', FOLDERS),
        ('glyph.py', 'folder.glyph.top', 'paper.white', FOLDERS - {'folder_open', 'folder_closed'}),
        ('document.py', 'stroke-opacity=".7"', 'stroke-opacity=".1"', PAGES),
        ('mark.py', ' fill="', ' fill-opacity=".4" fill="', PAGES - {'file_default'}),
        ('paper.json', 'paper.facet.210', 'paper.white', {BIN}),
    ]:
        before = assets(root)
        dependents = {name for name, record in ledger.items() if f'parts/{file}' in record['inputs']['code']}
        assert dependents & NAMES == names
        assert sum(p.suffix == '.svg' for p in before) == 3 * count
        assert sum(p.suffix == '.png' for p in before) == 9 * count
        path = root / 'parts' / file
        assert old in path.read_text()
        path.write_text(path.read_text().replace(old, new))
        output = invoke(root)
        assert output.splitlines()[0] == 'generated: ' + ', '.join(sorted(dependents))
        after = assets(root)
        assert after.keys() == before.keys()
        changed = {p for p, data in before.items() if after[p] != data}
        # A changed dependency requires recomposition. Its changed layer
        # need not occur in every drawing that uses the part.
        expected = {Path(f'icons/src/{name}.svg') for name in names}
        expected.update(Path(f'icons/color/{size}/{name}.png')
                        for name in names for size in (32, 48, 64, 72, 96, 128, 256))
        later = dependents - NAMES
        if later:
            clean = root.parent / f'replay-{file}'
            copy_inputs(clean, root)
            invoke(clean)
            replay = assets(clean)
            assert replay == after
            assert read(clean / 'icons/fingerprints.json') == read(root / 'icons/fingerprints.json')
            for name in later:
                paths = [Path(f'icons/src/{name}.svg')]
                paths.extend(Path(f'icons/color/{size}/{name}.png') for size in (32, 48, 64, 72, 96, 128, 256))
                expected.update(p for p in paths if replay[p] != before[p])
        assert {p for p in changed if p.suffix in ('.svg', '.png')} == expected


@pytest.fixture
def small(tmp_path):
    copy_inputs(tmp_path)
    for definition in (tmp_path / 'icons/defs').glob('*.json'):
        if definition.stem not in NAMES:
            definition.unlink()
    path = tmp_path / 'icons/status.json'
    path.write_text(json.dumps({k: v for k, v in read(path).items() if k in NAMES}))
    for folder in ('src', 'apps'):
        for file in (tmp_path / 'icons' / folder).glob('*.svg'):
            if file.name.split('.')[0] not in NAMES:
                file.unlink()
    return tmp_path


def test_handover_refusal(small):
    target = small / 'icons/src/computer.svg'
    data = (REPO / 'icons/src/computer.svg').read_bytes() + b' '
    target.write_bytes(data)
    before = assets(small)
    invoke(small, error='move this change into the definition')
    assert assets(small) == before and not (small / 'icons/fingerprints.json').exists()


def test_publication_protection(small):
    invoke(small)
    before = assets(small)
    invoke(small, 'tools/palette.py', 'resolve', '--theme', 'light', 'icons/src/network.svg',
           '--out', 'icons/src/computer.svg', error='edit the generator')
    assert before == assets(small)


def test_staged_paper(small):
    # Git materializes directories only when a file is staged.
    for source in (REPO / 'icons/apps').glob('browser*.svg'):
        shutil.copy2(source, small / 'icons/apps')
    path = small / 'icons/status.json'
    status = read(path)
    status['app_browser'] = read(REPO / 'icons/status.json')['app_browser']
    path.write_text(json.dumps(status))
    invoke(small)
    git(small, 'init', '-q')
    git(small, 'add', 'parts', 'icons', 'tools', 'palette.json', 'contract')
    path = small / 'parts/paper.json'
    good = path.read_bytes()
    path.write_bytes(good.replace(b'paper.facet.210', b'paper.white'))
    git(small, 'add', 'parts/paper.json')
    path.write_bytes(good)
    invoke(small, 'tools/check.py', '--staged', error='stale generation')
    assert path.read_bytes() == good


def test_paper_save(small):
    script = small / 'tools/save_paper.py'
    script.write_text("""import icon_engine, reconcile
save = reconcile.publish
def intervene(path, *args, **kwargs):
    save(path, *args, **kwargs)
    if path.name == 'fingerprints.json':
        paper = icon_engine.ROOT / 'parts/paper.json'
        paper.write_bytes(paper.read_bytes() + b' ')
reconcile.publish = intervene
try:
    icon_engine.build()
except ValueError as exc:
    raise SystemExit(str(exc))
""")
    invoke(small, str(script), error='parts/paper.json changed')
    assert not (small / 'icons/src/recycle_bin_full.svg').exists()


def test_duplicate_ids(small):
    path = small / 'icons/defs/computer.json'
    spec = read(path)
    spec['parts'] *= 2
    path.write_text(json.dumps(spec))
    invoke(small, error='duplicate ID')


@pytest.mark.parametrize('status', [None, 'generatd', 'hand-authored'])
def test_inconsistent_ownership(small, status):
    invoke(small)
    path = small / 'icons/status.json'
    metadata = read(path)
    if status != 'hand-authored':
        (small / 'icons/defs/computer.json').unlink()
        (small / 'icons/fingerprints.json').unlink()
    if status is None:
        del metadata['computer']
    else:
        metadata['computer']['status'] = status
    path.write_text(json.dumps(metadata))
    before = assets(small)
    invoke(small, 'tools/palette.py', 'resolve', '--theme', 'light', 'icons/src/network.svg',
           '--out', 'icons/src/computer.svg', error='edit the generator')
    assert before == assets(small)


def test_take_over_bin(small):
    invoke(small)
    path = small / 'icons/status.json'
    metadata = read(path)
    metadata[BIN]['status'] = 'hand-authored'
    path.write_text(json.dumps(metadata))
    (small / f'icons/defs/{BIN}.json').unlink()
    main = small / f'icons/src/{BIN}.svg'
    main.write_bytes((small / 'icons/src/computer.svg').read_bytes().replace(b'computer-', b'recycle_bin_full-'))
    invoke(small)
    assert BIN not in read(small / 'icons/fingerprints.json')
    approved = main.read_bytes()
    invoke(small, 'tools/palette.py', 'resolve', '--theme', 'light', str(main), '--out', 'literal.svg')
    invoke(small, 'tools/palette.py', 'migrate', 'literal.svg', '--out', str(main))
    assert main.read_bytes() == approved


def test_paper_snapshot(small):
    script = small / 'tools/transient.py'
    script.write_text("""import icon_engine, runpy
paper = icon_engine.ROOT / 'parts/paper.json'
original = paper.read_bytes()
load = runpy.run_path
def intervene(path, *args, **kwargs):
    module = load(path, *args, **kwargs)
    if 'compose' in module:
        compose = module['compose']
        def temporary(*items, **options):
            paper.write_bytes(original.replace(b'paper.facet.210', b'paper.white'))
            try:
                return compose(*items, **options)
            finally:
                paper.write_bytes(original)
        module['compose'] = temporary
    return module
runpy.run_path = intervene
icon_engine.build()
""")
    invoke(small, str(script))
    main = Path('icons/src/recycle_bin_full.svg')
    assert (small / main).read_bytes() == (REPO / main).read_bytes()


@pytest.mark.parametrize('problem', ['omit', 'blank', 'repeat', 'unknown', 'label', 'use', 'continuation', 'detached', 'bad_score'])
def test_system_catalogue(tmp_path, problem):
    import promote

    guide = tmp_path / 'docs/icons.md'
    guide.parent.mkdir()
    shutil.copytree(REPO / 'icons/polish', tmp_path / 'icons/polish')  # the scores of the later families
    original = (REPO / 'docs/icons.md').read_text()
    row = next(line for line in original.splitlines() if '| `computer.svg` |' in line)
    sources = {p.name for p in (REPO / 'icons/src').glob('*.svg') if p.name.count('.') == 1}
    note = '| + | computer | Score 13/13 in 1 round, attempt 1 |'
    changed = {
        'blank': '', 'repeat': row + '\n' + row,
        'bad_score': row + '\n' + note.replace('13/13', '1/13'),
        'detached': row,
        'unknown': row + '\n| Missing | `missing.svg` | Extra row |',
        'label': '| | `computer.svg` | Explorer |', 'use': '| PC | `computer.svg` | |',
        'continuation': row + '\n' + note.replace('computer', 'unknown'),
    }
    broken = original.replace(row + '\n', '') if problem == 'omit' else original.replace(row, changed[problem])
    if problem == 'detached':
        start = broken.index('\n## ', broken.index('## The set\n'))
        broken = broken[:start] + '| Ghost | ghost.svg | Unused |\n' + broken[start:]
    guide.write_text(broken)
    with pytest.raises(ValueError, match={'unknown': 'missing.svg', 'continuation': 'unknown', 'detached': 'ghost.svg'}.get(problem, 'computer')):
        promote.check_system_catalogue(tmp_path, sources)
    guide.write_text(original)
    promote.check_system_catalogue(tmp_path, sources)


@pytest.mark.parametrize('case', ['before', 'separator', 'false_pass', 'invented'])
def test_catalogue_boundaries(tmp_path, case):
    import promote

    guide = tmp_path / 'docs/icons.md'
    guide.parent.mkdir()
    shutil.copytree(REPO / 'icons/polish', tmp_path / 'icons/polish')  # the scores of the later families
    text = (REPO / 'docs/icons.md').read_text()
    header = '| Icon | File | Used for |\n'
    ghost = '| Ghost | ghost.svg | unused |\n'
    if case == 'before':
        text = text.replace(header, ghost + header)
    elif case == 'separator':
        text = text.replace(header + '| --- | --- | --- |\n', header + ghost)
    else:
        key = 'registry_editor' if case == 'false_pass' else 'computer'
        row = next(line for line in text.splitlines() if f'`{key}.svg`' in line)
        count = 13 if case == 'false_pass' else 99
        text = text.replace(row, row + f'\n| + | {key} | Score {count}/{count} in 1 round, attempt 1 |')
    guide.write_text(text)
    with pytest.raises(ValueError, match='ghost.svg|registry_editor|computer'):
        promote.check_system_catalogue(tmp_path, {p.name for p in (REPO / 'icons/src').glob('*.svg')
                                                 if p.name.count('.') == 1})
