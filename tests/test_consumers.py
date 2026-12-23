"""Regenerate the registry offline from committed refs, then consume it from Brand HEAD."""

import json
import shutil
import sys

import pytest
from gitfixtures import (
    REPO,
    RULE_BRAND,
    RULE_OS,
    commit_files,
    git,
    run_probe,
    run_tree,
    sdk_generator,
)

PROGRAMS = [
    'Browser',
    'Calculator',
    'Calendar',
    'CharacterMap',
    'Chat',
    'Chess',
    'Clock',
    'Colophon',
    'ColorPicker',
    'Command',
    'Compare',
    'DiskMap',
    'FTP',
    'Heliograph',
    'IconEditor',
    'Imprint',
    'Magnifier',
    'Mail',
    'MediaPlayer',
    'Minesweeper',
    'Music',
    'NewsReader',
    'Nibble',
    'Notepad',
    'OnScreenKeyboard',
    'Paint',
    'Perihelion',
    'Photos',
    'RemoteDesktop',
    'Rename',
    'SSH',
    'Screensavers',
    'Solitaire',
    'SoundRecorder',
    'StickyNotes',
    'Stillframe',
    'Sudoku',
    'Weather',
    'WordPad',
    'Zip',
]


def record(name, kind='program'):
    repo = {'sdk': 'ImpossibleSDK', 'os': 'impossible-os'}.get(kind, name)
    return {
        'name': name,
        'remote': f'rizonesoft/{repo}',
        'kind': kind,
        'requests': 'docs/design/brand-requests.json' if kind == 'os' else 'brand.json',
    }


def sibling(brand, name, kind='program', prompt=RULE_BRAND, app=None):
    folder = brand.parent / name
    git(brand, 'init', '-q', '-b', 'main', str(folder))
    git(folder, 'remote', 'add', 'origin', 'https://github.com/' + record(name, kind)['remote'] + '.git')
    files = {'docs/unattended-prompt.md': prompt}
    if kind == 'sdk':
        files['tools/new_app.py'] = sdk_generator(prompt)
    if kind == 'program':
        files['app.json'] = (
            json.dumps({'name': name, 'label': name, 'version': '0.0.0', 'tier': 1, 'opens': [], 'needs': []})
            if app is None
            else app
        )
    commit_files(folder, files)
    git(folder, 'update-ref', 'refs/remotes/origin/main', 'HEAD')
    return folder


@pytest.fixture
def brand(tmp_path):
    root = tmp_path / 'repos/Brand'
    root.mkdir(parents=True)
    git(root, 'init', '-q', '-b', 'main')
    for name in ('os_probe', 'consumers', 'reconcile', 'reconcile_paths', 'sdk_manifest'):
        (root / 'tools').mkdir(exist_ok=True)
        shutil.copy2(REPO / f'tools/{name}.py', root / 'tools')
    commit_files(root, {'README.md': 'Brand'})
    sibling(root, 'OS', 'os')
    sibling(root, 'SDK', 'sdk')
    return root


def refresh(root, error=None):
    code, out, err = run_tree([sys.executable, '-B', 'tools/consumers.py', 'refresh'], cwd=root)
    assert code == int(bool(error)) and 'Traceback' not in err, (out, err)
    if error:
        assert error in err, err
    return (root / 'consumers.json').read_bytes()


def expected(names):
    entries = [record('OS', 'os'), record('SDK', 'sdk'), *map(record, names)]
    return {'schema': 1, 'consumers': sorted(entries, key=lambda item: item['name'])}


def test_membership(brand):
    assert len(PROGRAMS) == 40
    for name in PROGRAMS:
        sibling(brand, name)
    (brand.parent / 'Browser/app.json').unlink()
    extra = sibling(brand, 'Unpublished', 'other')
    (extra / 'app.json').write_text('{}')
    data = refresh(brand)
    assert json.loads(data) == expected(PROGRAMS)
    assert refresh(brand) == data
    commit_files(brand, {})
    assert run_probe(brand, 'app-pulls')[0] == run_probe(brand, 'sdk-pulls')[0] == 0
    sibling(brand, 'NewApp', prompt=RULE_OS)
    new = refresh(brand)
    assert json.loads(new) == expected([*PROGRAMS, 'NewApp'])
    assert refresh(brand) == new
    assert run_probe(brand, 'app-pulls')[0] == 0
    commit_files(brand, {})
    code, message = run_probe(brand, 'app-pulls')
    assert code == 1 and 'NewApp (' in message
    (brand / 'consumers.json').unlink()
    assert refresh(brand) == new


def test_committed_inventory():
    check_inventory(json.loads((REPO / 'consumers.json').read_bytes()))


def check_inventory(data):
    assert list(data) == ['schema', 'consumers'] and data['schema'] == 1
    names = [entry['name'] for entry in data['consumers']]
    programs = [entry for entry in data['consumers'] if entry['kind'] == 'program']
    assert {'fonts', 'fontmanager'}.isdisjoint(entry['name'].lower() for entry in programs)
    retired = {'rizonesoft/fonts', 'rizonesoft/impossiblefonts', 'rizonesoft/fontmanager'}
    assert retired.isdisjoint(entry['remote'].lower() for entry in data['consumers'])
    assert names == sorted(names) and len(names) == len({name.lower() for name in names})
    assert len({entry['remote'].lower() for entry in data['consumers']}) == len(names)
    for kind in ('os', 'sdk'):
        entry, = [row for row in data['consumers'] if row['kind'] == kind]
        assert entry == record(entry['name'], kind)
    assert all(record(name) in programs for name in PROGRAMS)


@pytest.mark.parametrize('name', ['OS', 'SDK', 'Browser'])
def test_missing(brand, name):
    sibling(brand, 'Browser')
    before = refresh(brand)
    commit_files(brand, {})
    (brand.parent / name).rename(brand.parent.parent / name)
    assert refresh(brand, name) == before


def test_bad_source(brand):
    before = refresh(brand)
    app = sibling(brand, 'Broken', app='{')
    assert refresh(brand, 'Broken') == before
    git(app, 'update-ref', '-d', 'refs/remotes/origin/main')
    assert refresh(brand, 'Broken') == before


def test_duplicate(brand):
    app = sibling(brand, 'Browser')
    before = refresh(brand)
    shutil.copytree(app, brand.parent / 'Copy')
    assert refresh(brand, 'duplicate') == before


def test_replacement(brand, monkeypatch):
    import consumers

    before = refresh(brand)
    sibling(brand, 'Browser')

    def refuse(*args):
        raise OSError('replacement refused')

    monkeypatch.setattr(consumers.reconcile, 'rename_atomic', refuse)
    with pytest.raises(OSError, match='replacement refused'):
        consumers.refresh(brand)
    assert (brand / 'consumers.json').read_bytes() == before


@pytest.mark.parametrize('name', ['OS', 'SDK'])
def test_missing_ref(brand, name):
    before = refresh(brand)
    git(brand.parent / name, 'update-ref', '-d', 'refs/remotes/origin/main')
    assert refresh(brand, name) == before


def test_wrong_host(brand):
    before = refresh(brand)
    git(brand.parent / 'OS', 'remote', 'set-url', 'origin', 'https://example.invalid/rizonesoft/impossible-os')
    assert refresh(brand, 'OS') == before


def test_linked_program(brand):
    app = sibling(brand, 'Browser')
    before = refresh(brand)
    git(app, 'worktree', 'add', '--detach', str(brand.parent / 'lane'))
    try:
        assert refresh(brand) == before
    finally:
        git(app, 'worktree', 'remove', str(brand.parent / 'lane'))


def test_missing_checkout_without_working_registry(brand):
    sibling(brand, 'Browser')
    refresh(brand)
    commit_files(brand, {})
    (brand / 'consumers.json').unlink()
    (brand.parent / 'Browser').rename(brand.parent.parent / 'Browser')
    code, _, err = run_tree([sys.executable, 'tools/consumers.py', 'refresh'], cwd=brand)
    assert code == 1 and 'Browser' in err and not (brand / 'consumers.json').exists()


def test_unrelated(brand):
    before = refresh(brand)
    git(brand, 'init', '-q', str(brand.parent / 'Scratch'))
    assert refresh(brand) == before


def test_case(brand):
    app = sibling(brand, 'Browser')
    before = refresh(brand)
    git(app, 'remote', 'set-url', 'origin', 'git@github.com:rizonesoft/browser.git')
    assert refresh(brand) == before


@pytest.mark.parametrize('existing', [True, False])
def test_os_name(brand, existing):
    if existing:
        for name in PROGRAMS:
            sibling(brand, name)
        assert json.loads(refresh(brand)) == expected(PROGRAMS)
        commit_files(brand, {})
    path = brand.parent / 'impossible-os'
    (brand.parent / 'OS').rename(path)
    (brand / '.conclave').mkdir()
    (brand / '.conclave/local.toml').write_text(f'[paths]\nimpossible_os = "{path}"\n')
    data = refresh(brand)
    entries = json.loads(data)['consumers']
    wanted = expected(PROGRAMS if existing else [])['consumers']
    wanted.remove(record('OS', 'os'))
    wanted.append(record('impossible-os', 'os'))
    assert entries == sorted(wanted, key=lambda row: row['name'])
    if existing:
        check_inventory(json.loads(data))
    assert refresh(brand) == data
    path.rename(brand.parent.parent / 'absent')
    assert refresh(brand, 'impossible_os') == data
    (entry,) = [row for row in entries if row['kind'] == 'os']
    assert entry == record('impossible-os', 'os')


@pytest.mark.parametrize(
    'content,reason',
    [(' ' * 1048577, 'too large'), ('{"name":"Broken","label":"Broken"}', 'invalid app.json')],
    ids=['oversize', 'incomplete'],
)
def test_limits(brand, content, reason):
    before = refresh(brand)
    sibling(brand, 'Broken', app=content)
    assert refresh(brand, reason) == before


@pytest.mark.parametrize('name,repository', [
    ('Fonts', 'Fonts'), ('Fonts', 'ImpossibleFonts'), ('FontManager', 'FontManager'),
    ('OldCheckout', 'Fonts'), ('OldCheckout', 'IMPOSSIBLEFONTS'), ('OldCheckout', 'FontManager'),
    ('Fonts', 'FontsArchive'), ('FontManager', 'OldManager'),
])
def test_retired_programs(brand, name, repository):
    sibling(brand, 'Browser')
    before = refresh(brand)
    commit_files(brand, {})
    stale = sibling(brand, name)
    git(stale, 'remote', 'set-url', 'origin', f'git@github.com:rizonesoft/{repository}.git')
    assert refresh(brand) == before


@pytest.fixture
def art(tmp_path, monkeypatch):
    """Brand and two programs, each with a remote, as real Git repositories."""
    import consumers

    def repository(name, files):
        git(tmp_path, 'init', '-q', '--bare', '-b', 'main', f'{name}.git')
        folder = tmp_path / name
        git(tmp_path, 'init', '-q', '-b', 'main', name)
        git(folder, 'remote', 'add', 'origin', str(tmp_path / f'{name}.git'))
        push(folder, files)
        return folder

    def push(folder, files):
        commit_files(folder, files)
        git(folder, 'push', '-q', 'origin', 'HEAD:main')
        git(folder, 'fetch', '-q', 'origin', '+main:refs/remotes/origin/main')
        return git(folder, 'rev-parse', 'HEAD').strip()
    monkeypatch.setattr(consumers.probe, 'consumer_checkout', lambda root, entry: ((root.parent / entry['name'], ''), None) if (root.parent / entry['name']).is_dir() else (None, 'no checkout'))
    names = ['Chess', 'Sudoku']
    brand = repository('Brand', {'consumers.json': json.dumps(expected(names))} | {f'icons/color/{n}/{name.lower()}.png': f'old {n} {name}' for n in (64, 256) for name in names})
    for name in names:
        repository(name, {f'identity/icon-{n}.png': f'old {n} {name}' for n in (64, 256)} | {'helio.conf': f'project: impossible\nlane: {name.lower()}\n'})
    return brand, push, lambda **options: consumers.report(brand, **options)


def test_a_copy_is_in_step_behind_changed_missing_or_not_taken(art, capsys):
    brand, push, report = art
    old = git(brand, 'rev-parse', 'HEAD').strip()
    assert report() == 0 and capsys.readouterr().out == 'every copy that a program took is in step\n'
    push(brand, {'icons/color/64/chess.png': 'new 64 Chess', 'identity/programs/sudoku/banner-light.png': 'banner'})
    assert report() == 1
    assert capsys.readouterr().out.splitlines() == [f'behind: Chess identity/icon-64.png from {old[:8]}', 'not taken yet: Sudoku identity/banner-light.png identity/programs/sudoku/banner-light.png']
    push(brand.parent / 'Chess', {'identity/icon-64.png': 'new 64 Chess'})
    assert report() == 0
    push(brand.parent / 'Chess', {'identity/icon-64.png': 'its own'})
    git(brand.parent / 'Sudoku', 'rm', '-q', 'identity/icon-256.png')
    push(brand.parent / 'Sudoku', {'other': ''})
    capsys.readouterr()
    assert report() == 1
    said = capsys.readouterr().out
    assert 'changed there: Chess identity/icon-64.png icons/color/64/chess.png' in said and 'missing: Sudoku identity/icon-256.png' in said


def test_an_old_main_and_a_missing_program_are_not_called_in_step(art, capsys):
    brand, push, report = art
    chess = brand.parent / 'Chess'
    before = git(chess, 'rev-parse', 'refs/remotes/origin/main').strip()
    push(chess, {'other': ''})
    git(chess, 'update-ref', 'refs/remotes/origin/main', before)
    shutil.rmtree(brand.parent / 'Sudoku')
    assert report() == 3
    assert capsys.readouterr().out.splitlines() == ['unreachable: Chess identity its origin/main is not the newest commit, run git fetch there', 'unreachable: Sudoku identity no checkout']
    assert git(chess, 'rev-parse', 'refs/remotes/origin/main').strip() == before
    push(brand, {'icons/color/64/chess.png': 'new'})
    git(chess, 'fetch', '-q', 'origin', '+main:refs/remotes/origin/main')
    assert report() == 1


def test_each_program_that_is_behind_is_asked_once_for_one_drawing(art, capsys, monkeypatch, tmp_path):
    brand, push, report = art
    store = tmp_path / 'asked'
    store.mkdir()
    helio = tmp_path / 'bin/helio'
    helio.parent.mkdir()
    # As the real one: a message with a key that was sent before is dropped, and that is no failure.
    helio.write_text(f"""#!{sys.executable}
import pathlib, sys
key = sys.argv[sys.argv.index('--key') + 1]
if (pathlib.Path({str(store)!r}) / 'stop').exists() and 'sudoku' in key: sys.exit('no store')
path = pathlib.Path({str(store)!r}) / key
if not path.exists(): path.write_text(sys.argv[4] + chr(10) + sys.stdin.read())
""")
    helio.chmod(0o755)
    monkeypatch.setenv('PATH', f"{helio.parent}:{__import__('os').environ['PATH']}")
    target = push(brand, {'icons/color/64/chess.png': 'new', 'icons/color/64/sudoku.png': 'new'})
    (store / 'stop').touch()
    assert report(asking=True) == 1 and 'Sudoku: not asked: no store' in capsys.readouterr().out
    (store / 'stop').unlink()
    report(asking=True)
    first = {path.name: path.read_text() for path in store.iterdir()}
    assert {key.rsplit('-', 1)[0] for key in first} == {f'art-chess-{target}', f'art-sudoku-{target}'} and len(first) == 2
    for key, text in first.items():
        name = key.split('-')[1]
        assert text.startswith(f'impossible/{name}\n') and f'at {target}' in text and f'- icons/color/64/{name}.png to identity/icon-64.png' in text and '256' not in text
    # Another file that falls behind the same commit is a request of its own.
    with monkeypatch.context() as other:
        other.setattr(sys.modules['consumers'], 'behind', lambda root: [(dict(name='Chess'), f'icon-{n}.png', 'behind', target) for n in (64, 256)])
        report(asking=True)
    (more,) = {path.name for path in store.iterdir()} - set(first)
    assert more.startswith(f'art-chess-{target}-') and 'identity/icon-256.png' in (store / more).read_text()
    (store / more).unlink()
    newer = push(brand, {'icons/color/64/chess.png': 'newer'})
    push(brand.parent / 'Sudoku', {'helio.conf': 'project: impossible\n'})
    report(asking=True)
    (key,) = {path.name for path in store.iterdir()} - set(first)
    assert key.startswith(f'art-chess-{newer}-')
    assert 'Sudoku: no lane in helio.conf' in capsys.readouterr().out


def test_one_program_that_does_not_answer_hides_no_other(art, capsys, monkeypatch):
    brand, push, report = art
    push(brand, {'icons/color/64/sudoku.png': 'new'})
    probe, real = sys.modules['consumers'].probe, sys.modules['consumers'].probe.run_git

    def slow(args, folder, *rest, **more):
        if args[0] == 'ls-remote' and folder.name == slow.name:
            raise probe.NotMet('git fetch failed: timeout')
        return real(args, folder, *rest, **more)
    monkeypatch.setattr(probe, 'run_git', slow)
    slow.name = 'Chess'
    assert report() == 1
    said = capsys.readouterr().out
    assert 'unreachable: Chess identity its remote does not answer' in said and 'behind: Sudoku identity/icon-64.png' in said
    slow.name = 'Brand'
    assert report() == 3 and capsys.readouterr().out == 'unreachable: Brand origin/main its remote does not answer\n'
