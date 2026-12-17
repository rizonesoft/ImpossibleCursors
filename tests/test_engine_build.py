"""Run definition builds in isolated checkouts against the real renderer."""
import hashlib
import io
import json
from pathlib import Path
import shutil
import sys

from PIL import Image
import pytest

from gitfixtures import PACK_TIMEOUT, REPO, git, run_tree
import palette
import render
from tools.parts import Part, compose

EDIT = 'move this change into the definition, or mark the icon hand-authored'
BIN = 'recycle_bin_full'
PIN = '659271c9f2f3e404006fe46f9c5caf54c35de2dc85959b84c7d410ddf10d5ac6'


def save(path, value):
    path.write_text(json.dumps(value))


def load(path):
    return json.loads(path.read_bytes())


def drawing(color):
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">'
            f'<rect width="48" height="48" fill="palette:{color}"/></svg>').encode()


def invoke(root, *args, error=None):
    command = args or ('tools/icon_engine.py', 'build')
    code, out, err = run_tree([sys.executable, '-B', *command], cwd=root, timeout=PACK_TIMEOUT if command[0] == 'tools/check.py' else 120)
    assert code == int(error is not None), (out, err)
    if error:
        assert error in err and 'Traceback' not in err, err
    return out


def snapshot(root):
    return {p.relative_to(root): (p.read_bytes(), p.stat().st_mtime_ns)
            for p in (root / 'icons').rglob('*') if p.is_file()}


def fixture(root):
    for folder in ('parts', 'tools', 'contract'):
        shutil.copytree(REPO / folder, root / folder, ignore=shutil.ignore_patterns('__pycache__'))
    shutil.copyfile(REPO / 'palette.json', root / 'palette.json')
    icons = root / 'icons'
    for folder in ('src', 'defs', 'apps'):
        (icons / folder).mkdir(parents=True)
    status = {}
    for name in ('computer', 'network', 'disk', 'manual', 'browser'):
        folder = 'apps' if name == 'browser' else 'src'
        path = icons / folder
        (path / f'{name}.16.svg').write_bytes(drawing('accent.amber'))
        (path / f'{name}.24.svg').write_bytes(drawing('paper.white'))
        hand = name in ('manual', 'browser')
        key = 'app_browser' if name == 'browser' else name
        status[key] = dict(status='hand-authored' if hand else 'generated', category='app' if folder == 'apps' else 'system',
                           requested_by=['desktop'])
        if hand:
            (path / f'{name}.svg').write_bytes(drawing('blue.050'))
        else:
            part = dict(name='drive' if name == 'disk' else 'monitor')
            definition = dict(status='generated', parts=[part])
            if name == 'network':
                part['params'] = dict(network=True)
                definition['overlays'] = [dict(name='badge', params=dict(corner='bottom_left'))]
            save(icons / f'defs/{name}.json', definition)
    save(icons / 'status.json', status)
    return root


@pytest.fixture
def repo(tmp_path):
    return fixture(tmp_path / 'brand')


def pixels(root, name, main, small):
    for size in render.SIZES:
        svg = palette.resolve(small.get(size, main))
        expected = render.convert(shutil.which('rsvg-convert'), svg, size)
        with Image.open(io.BytesIO(expected)) as ref, Image.open(root / f'icons/color/{size}/{name}.png') as got:
            assert (got.size, got.convert('RGBA').tobytes()) == (ref.size, ref.convert('RGBA').tobytes())


def test_build(repo, tmp_path):
    icons = repo / 'icons'
    before = snapshot(repo)
    assert '45 PNGs rendered' in invoke(repo)
    after = snapshot(repo)
    assert before.items() <= after.items()
    other = fixture(tmp_path / 'other')
    invoke(other)
    assert {p: v[0] for p, v in after.items()} == {p: v[0] for p, v in snapshot(other).items()}
    assert '0 PNGs rendered' in invoke(repo)
    assert after == snapshot(repo)
    small = {16: drawing('accent.amber'), 24: drawing('paper.white')}
    for name, parts in [('network', [Part('monitor', network=True), Part('badge', corner='bottom_left')]),
                        ('computer', [Part('monitor')]), ('disk', [Part('drive')])]:
        expected = compose(name, *parts, generated=True).encode()
        assert (icons / f'src/{name}.svg').read_bytes() == expected
        pixels(repo, name, expected, small)
    small[16] = drawing('logo.blue.dark')
    (icons / 'apps/browser.16.svg').write_bytes(small[16])
    assert '9 PNGs rendered' in invoke(repo)
    pixels(repo, 'browser', drawing('blue.050'), small)
    assert (icons / 'apps/browser.16.svg').read_bytes() == small[16]


def test_ownership(repo):
    invoke(repo)
    icons = repo / 'icons'
    main = icons / 'src/computer.svg'
    main.write_bytes(drawing('accent.amber'))
    invoke(repo, 'tools/render.py')
    before = snapshot(repo)
    invoke(repo, error=EDIT)
    assert before == snapshot(repo)
    status = load(icons / 'status.json')
    status['computer']['status'] = 'hand-authored'
    save(icons / 'status.json', status)
    invoke(repo, error='computer.json')
    (icons / 'defs/computer.json').unlink()
    invoke(repo)
    assert 'computer' not in load(icons / 'fingerprints.json')
    monitor = repo / 'parts/monitor.py'
    monitor.write_text(monitor.read_text().replace('logo.blue.mid', 'paper.white'))
    invoke(repo)
    assert status == load(icons / 'status.json')
    for path in main.parent.glob('computer*.svg'):
        assert snapshot(repo)[path.relative_to(repo)] == before[path.relative_to(repo)]


@pytest.mark.parametrize('bad', ['{', '{"extra": 0}', '{"status":"generated","status":"generated"}',
                                 '{"status":"draft","parts":[{"name":"drive"}]}',
                                 '{"status":"generated","parts":[{"name":"nope"}]}',
                                 '{"status":"generated","parts":[{"name":"monitor","params":{"network":1}}]}',
                                 '{"status":"generated","parts":[{"name":"monitor","params":{"extra":1}}]}'])
def test_bad_definition(repo, bad):
    (repo / 'icons/defs/network.json').write_text(bad)
    before = snapshot(repo)
    invoke(repo, error='extra' if 'extra' in bad else 'network.json')
    assert before == snapshot(repo)


@pytest.mark.parametrize('case', ['main', 'src', 'defs', 'fingerprints.json', 'name', 'missing', 'invalid'])
def test_unsafe(repo, case):
    icons = repo / 'icons'
    outside = repo / 'outside'
    outside.write_bytes(b'untouched')
    error = 'unsafe'
    if case in ('src', 'defs'):
        target = repo / case
        (icons / case).rename(target)
        (icons / case).symlink_to(target)
    elif case == 'name':
        (icons / 'defs/not-safe.json').write_text('{}')
        error = 'not-safe'
    elif case in ('missing', 'invalid'):
        path = icons / 'apps/browser.16.svg'
        if case == 'missing':
            path.unlink()
        else:
            path.write_text('bad')
        error = path.name
    else:
        (icons / ('src/computer.svg' if case == 'main' else case)).symlink_to(outside)
    before = snapshot(repo)
    invoke(repo, error=error)
    assert snapshot(repo) == before and outside.read_bytes() == b'untouched'
    assert not (repo / 'src/computer.svg').exists()


def test_dependencies(repo):
    icons = repo / 'icons'
    ledger = icons / 'fingerprints.json'
    invoke(repo)

    def change(path, old, new, names, renders):
        before = load(ledger)
        file = repo / path
        assert old in file.read_text()
        file.write_text(file.read_text().replace(old, new))
        if path == 'contract/os.json':
            pin = repo / 'contract/source.json'
            save(pin, dict(load(pin), sha256=hashlib.sha256(file.read_bytes()).hexdigest()))
        out = invoke(repo)
        assert f', {renders} PNGs rendered' in out
        assert {n for n, record in load(ledger).items() if record != before[n]} == set(names)
        assert out.splitlines()[0] == 'generated: ' + ', '.join(names)
        assert invoke(repo).splitlines()[0] == 'generated: '

    monitors = ['computer', 'network']
    change('icons/defs/disk.json', '"drive"', '"drive", "params":{"kind":"removable"}', ['disk'], 9)
    change('parts/monitor.py', 'palette:logo.blue.light', 'var(--accent)', monitors, 18)
    change('contract/os.json', '#005FB8', '#005FB7', monitors, 18)
    tokens = load(repo / 'contract/os.json')['tokens']['values']
    key = next(k for k in tokens if k != 'accent' and tokens[k]['light'] != '#005FB7')
    change('contract/os.json', tokens[key]['light'], '#112233', [], 0)
    roles = load(repo / 'palette.json')['roles']
    for role, names in [('logo.blue.mid', monitors), ('logo.blue.light', [])]:
        old = json.dumps(roles[role], indent=2).replace('\n', '\n    ')
        change('palette.json', f'"{role}": {old}', f'"{role}": ' + old.replace(roles[role]['light'], '#123456'), names, len(names)*9)
    change('tools/icon_engine.py', 'VERSION = 1', 'VERSION = 2', ['computer', 'disk', 'network'], 0)


def test_recovery(repo, tmp_path):
    invoke(repo)
    other = fixture(tmp_path / 'clean')
    for root in (repo, other):
        part = root / 'parts/monitor.py'
        part.write_text(part.read_text().replace('logo.blue.mid', 'paper.white'))
    invoke(other)
    # Terminate the writer between two main publications.
    fault = repo / 'tools/interrupt.py'
    fault.write_text("""import os, reconcile, icon_engine
save = reconcile.publish
def stop(path, *args, **kwargs):
    save(path, *args, **kwargs)
    if path.name == 'computer.svg':
        os._exit(39)
reconcile.publish = stop
icon_engine.build()
""")
    assert run_tree([sys.executable, str(fault)], cwd=repo)[0] == 39
    main = repo / 'icons/src/computer.svg'
    current = main.read_bytes()
    assert current == (other / 'icons/src/computer.svg').read_bytes()
    main.write_bytes(current + b' ')
    invoke(repo, error=EDIT)
    assert main.read_bytes() == current + b' '
    main.write_bytes(current)
    invoke(repo)
    assert {p: v[0] for p, v in snapshot(other).items()} == {p: v[0] for p, v in snapshot(repo).items()}


def test_check(repo):
    invoke(repo)
    git(repo, 'init', '-q')
    git(repo, 'add', 'icons', 'parts', 'contract', 'palette.json', 'tools')
    main = repo / 'icons/src/computer.svg'
    good = main.read_bytes()
    main.write_bytes(good + b' ')
    git(repo, 'add', 'icons')
    main.write_bytes(good)
    before = snapshot(repo)
    invoke(repo, 'tools/check.py', '--staged', error=EDIT)
    assert snapshot(repo) == before
    path = repo / 'icons/defs/computer.json'
    path.write_text(path.read_text() + ' ')
    invoke(repo, 'tools/check.py', error='stale generation')


def test_approved_bin(tmp_path):
    for directory in ('tools', 'icons', 'parts', 'contract', 'pack', 'identity', 'design', 'wallpapers', 'cursors'):
        shutil.copytree(REPO / directory, tmp_path / directory, ignore=shutil.ignore_patterns('__pycache__'))
    for name in ('palette.json', 'defaults.json', 'LICENSE', 'CREDITS.md'):
        shutil.copyfile(REPO / name, tmp_path / name)
    main = tmp_path / f'icons/src/{BIN}.svg'
    assert hashlib.sha256(main.read_bytes()).hexdigest() == PIN
    invoke(tmp_path)
    main.write_bytes(main.read_bytes() + b'\n')
    invoke(tmp_path, 'tools/render.py')
    invoke(tmp_path, 'tools/pack.py', 'build')
    before = snapshot(tmp_path)
    invoke(tmp_path, 'tools/check.py', error=EDIT)
    invoke(tmp_path, error=EDIT)
    assert snapshot(tmp_path) == before


def test_palette_refuses_generated_main(repo):
    invoke(repo)
    main = repo / 'icons/src/computer.svg'
    before = main.read_bytes()
    invoke(repo, 'tools/palette.py', 'resolve', '--theme', 'light', 'icons/src/manual.svg', '--out', str(main),
           error='edit the generator instead')
    assert main.read_bytes() == before


def test_missing_evidence(repo):
    invoke(repo)
    (repo / 'icons/fingerprints.json').unlink()
    before = snapshot(repo)
    invoke(repo, error=EDIT)
    assert before == snapshot(repo)


def test_concurrent_save(repo):
    invoke(repo)
    part = repo / 'parts/monitor.py'
    part.write_text(part.read_text().replace('logo.blue.mid', 'paper.white'))
    script = repo / 'tools/concurrent_save.py'
    script.write_text("""import reconcile, icon_engine
save = reconcile.publish
def intervene(path, *args, **kwargs):
    if path.name == 'computer.svg':
        path.write_bytes(b'author save')
    save(path, *args, **kwargs)
reconcile.publish = intervene
try:
    icon_engine.build()
except ValueError as exc:
    raise SystemExit(str(exc))
""")
    invoke(repo, str(script), error='conflict')
    invoke(repo, error=EDIT)
    assert (repo / 'icons/src/computer.svg').read_bytes() == b'author save'


def test_failed_conversion(repo, tmp_path):
    invoke(repo)
    before = snapshot(repo)
    part = repo / 'parts/monitor.py'
    part.write_text(part.read_text().replace('logo.blue.mid', 'paper.white'))
    script = repo / 'tools/conversion_failure.py'
    script.write_text("""import icon_engine, render
def fail(*args):
    raise ValueError('conversion failed')
render.convert = fail
try:
    icon_engine.build()
except ValueError as exc:
    raise SystemExit(str(exc))
""")
    invoke(repo, str(script), error='conversion failed')
    failed = snapshot(repo)
    for path, value in before.items():
        if path.parts[1] == 'color':
            assert failed[path] == value
    assert '18 PNGs rendered' in invoke(repo)
    other = fixture(tmp_path / 'fresh')
    shutil.copyfile(part, other / 'parts/monitor.py')
    invoke(other)
    assert {p: v[0] for p, v in snapshot(other).items()} == {p: v[0] for p, v in snapshot(repo).items()}
    assert '0 PNGs rendered' in invoke(repo)


def test_ownership_changes_during_build(repo):
    invoke(repo)
    part = repo / 'parts/monitor.py'
    part.write_text(part.read_text().replace('logo.blue.mid', 'paper.white'))
    script = repo / 'tools/change_owner.py'
    script.write_text("""import json, reconcile, icon_engine
save = reconcile.publish
def intervene(path, *args, **kwargs):
    save(path, *args, **kwargs)
    if path.name == 'fingerprints.json':
        status = icon_engine.ROOT / 'icons/status.json'
        records = json.loads(status.read_bytes())
        records['computer']['status'] = 'hand-authored'
        status.write_text(json.dumps(records))
reconcile.publish = intervene
try:
    icon_engine.build()
except ValueError as exc:
    raise SystemExit(str(exc))
""")
    main = repo / 'icons/src/computer.svg'
    before = main.read_bytes()
    invoke(repo, str(script), error='status.json changed')
    assert main.read_bytes() == before


def test_ownership_collision(repo):
    # The pack maps apps/browser.svg to app_browser, not browser.
    icons = repo / 'icons'
    for suffix in ('', '.16', '.24'):
        (icons / f'src/app_browser{suffix}.svg').write_bytes(drawing('paper.white'))
    before = snapshot(repo)
    invoke(repo, error='app_browser')
    assert before == snapshot(repo)


def test_interrupted_swap(repo):
    invoke(repo)
    part = repo / 'parts/monitor.py'
    part.write_text(part.read_text().replace('logo.blue.mid', 'paper.white'))
    script = repo / 'tools/kill_swap.py'
    script.write_text("""import os, reconcile, icon_engine
swap = reconcile.rename_atomic
def stop(tmp, path, flags):
    swap(tmp, path, flags)
    if path.name == 'computer.svg':
        os._exit(39)
reconcile.rename_atomic = stop
icon_engine.build()
""")
    assert run_tree([sys.executable, str(script)], cwd=repo)[0] == 39
    assert '18 PNGs rendered' in invoke(repo)
    assert '0 PNGs rendered' in invoke(repo)


def test_definition_change(repo):
    script = repo / 'tools/save_definition.py'
    script.write_text("""import json, reconcile, icon_engine
save = reconcile.publish
def intervene(path, *args, **kwargs):
    save(path, *args, **kwargs)
    if path.name == 'fingerprints.json':
        drawing = icon_engine.ROOT / 'icons/defs/computer.json'
        spec = json.loads(drawing.read_bytes())
        spec['parts'][0]['params'] = {'network': True}
        drawing.write_text(json.dumps(spec))
reconcile.publish = intervene
try:
    icon_engine.build()
except ValueError as exc:
    raise SystemExit(str(exc))
""")
    invoke(repo, str(script), error='computer.json changed')
    assert not (repo / 'icons/src/computer.svg').exists()
    invoke(repo)
    assert (repo / 'icons/src/computer.svg').read_text() == compose(
        'computer', Part('monitor', network=True), generated=True)


@pytest.mark.parametrize('name', ['monitor', 'glyph'])
def test_linked_part(repo, name):
    path = repo / f'parts/{name}.py'
    other = repo / 'other.py'
    other.write_text("open('loaded', 'w').close()\n" + path.read_text())
    path.unlink()
    path.symlink_to(other)
    invoke(repo, error='unsafe')
    assert not (repo / 'loaded').exists()


def test_index_independence(repo):
    invoke(repo)
    git(repo, 'init', '-q')
    git(repo, 'add', 'icons', 'parts', 'contract', 'palette.json', 'tools')
    module = repo / 'parts/monitor.py'
    module.write_text(module.read_text().replace('logo.blue.mid', 'paper.white'))
    # This small checkout deliberately has no pack. Check the staged generation separately.
    code, out, err = run_tree([sys.executable, 'tools/check.py', '--staged'], cwd=repo)
    assert code == 1 and 'manifest:' in err and 'generation:' not in err, (out, err)
    git(repo, 'add', 'parts')
    invoke(repo, 'tools/check.py', '--staged', error='stale generation')


def test_definition_bin(repo):
    path = repo / 'icons/status.json'
    state = load(path)
    state[BIN] = dict(status='generated', category='system', requested_by=[])
    save(path, state)
    for suffix in ('.16', '.24'):
        drawing_path = f'icons/src/{BIN}{suffix}.svg'
        shutil.copy2(REPO / drawing_path, repo / drawing_path)
    invoke(repo, error='missing definition')
    definition = f'icons/defs/{BIN}.json'
    shutil.copy2(REPO / definition, repo / definition)
    invoke(repo)
    main = repo / f'icons/src/{BIN}.svg'
    expected = main.read_bytes()
    assert hashlib.sha256(expected).hexdigest() == PIN
    main.write_bytes(expected + b' ')
    before = snapshot(repo)
    invoke(repo, error=EDIT)
    assert snapshot(repo) == before
    main.write_bytes(expected)
    paper = repo / 'parts/paper.json'
    paper.write_text(paper.read_text().replace('paper.facet.210', 'paper.white'))
    assert '9 PNGs rendered' in invoke(repo)
    assert main.read_bytes() != expected


def test_requesters(repo):
    path = repo / 'icons/status.json'
    state = load(path)
    state['computer']['requested_by'] = 'desktop'
    save(path, state)
    before = snapshot(repo)
    invoke(repo, error='requested_by')
    assert before == snapshot(repo)


def test_late_save_before_render(repo):
    invoke(repo)
    before = snapshot(repo)
    part = repo / 'parts/monitor.py'
    part.write_text(part.read_text().replace('logo.blue.mid', 'paper.white'))
    script = repo / 'tools/late_save.py'
    script.write_text("""import render, icon_engine
inventory = render.inventory
def intervene(*args, **kwargs):
    root = icon_engine.ROOT / 'icons/src'
    if not kwargs and len(args) == 1:
        (root / 'computer.svg').write_bytes((root / 'manual.svg').read_bytes())
    return inventory(*args, **kwargs)
render.inventory = intervene
try:
    icon_engine.build()
except ValueError as exc:
    raise SystemExit(str(exc))
""")
    invoke(repo, str(script), error=EDIT)
    after = snapshot(repo)
    assert (repo / 'icons/src/computer.svg').read_bytes() == drawing('blue.050')
    for path, value in before.items():
        if path.parts[1] == 'color':
            assert after[path] == value


@pytest.mark.parametrize('file,content', [('status.json', '{'), ('status.json', '{"computer":{}}'),
                                          ('fingerprints.json', '{')])
def test_metadata_path(repo, file, content):
    (repo / 'icons' / file).write_text(content)
    before = snapshot(repo)
    invoke(repo, error='icons/' + file)
    assert snapshot(repo) == before


@pytest.mark.parametrize('path', ['defs/computer.json', 'src/computer.svg', 'fingerprints.json'])
def test_save_during_cache_write(repo, path):
    script = repo / 'tools/late_cache.py'
    script.write_text("""import icon_engine, palette, sys
save = palette.save
def intervene(path, data):
    save(path, data)
    if path.suffix == '.json':
        target = icon_engine.ROOT / 'icons' / sys.argv[1]
        target.write_bytes(target.read_bytes() + b'  ')
palette.save = intervene
try:
    icon_engine.build()
except ValueError as exc:
    raise SystemExit(str(exc))
""")
    invoke(repo, str(script), path, error=Path(path).name)
    assert (repo / 'icons' / path).read_bytes().endswith(b'  ')
