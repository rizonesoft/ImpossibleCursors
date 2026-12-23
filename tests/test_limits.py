"""tools/limits.py: what the pack and its checks may weigh and cost, and one planted fault for each limit."""
import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import check  # noqa: E402
import limits  # noqa: E402

LIMITS, FILE = limits.parse((ROOT / limits.FILE).read_bytes())
ON_GITHUB = os.environ.get('GITHUB_ACTIONS') == 'true'  # the same kind of computer each time, so time and memory are judged there
SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">{}</svg>'
SMALL = dict(bytes=300, elements=3, paths=2, gradients=1)


def cli(*arguments):
    done = subprocess.run([sys.executable, 'tools/limits.py', *map(str, arguments)], cwd=ROOT, capture_output=True, text=True)
    assert not done.returncode, done.stderr
    return json.loads(done.stdout)


@pytest.mark.parametrize('script', limits.CHECKS)
def test_a_check_keeps_its_limits(script):
    used = cli('--measure', script)
    assert used['renders'] <= LIMITS[f'renders.{script}'], used
    if ON_GITHUB:
        assert used['processor'] <= LIMITS[f'processor.{script}'] and used['memory'] <= LIMITS[f'memory.{script}'], used


def test_no_drawing_takes_long_to_render():
    drawings = sorted(path.relative_to(ROOT) for path in (ROOT / 'icons').glob('*/*.svg'))
    took = cli('--render', *drawings)
    assert len(took) == len(drawings) and all(took.values())
    if ON_GITHUB:
        assert not {name: ms for name, ms in took.items() if ms > LIMITS['processor.one render']}


def test_the_pack_keeps_its_limits():
    before = time.process_time()
    assert not list(limits.problems(ROOT))
    assert time.process_time() - before < 5


def test_the_shipped_files_are_those_of_a_release():
    text = (ROOT / 'tools/release.py').read_text()
    assert all(f"'{name}'" in text for name in limits.SHIPPED)


@pytest.fixture
def tree(tmp_path):
    """A small pack that stands right at its limits, and a way to write its limits file."""
    for name in limits.FOLDERS:
        (tmp_path / name).mkdir()
        (tmp_path / name / 'file').write_bytes(b'x' * 1000)
    for name in ('contract', 'pack', 'icons/src'):
        (tmp_path / name).mkdir(exist_ok=True)
    for name in limits.SHIPPED:
        if '.' in name or name.isupper():
            (tmp_path / name).write_text('{}')
    (tmp_path / 'pack/manifest.json').write_text(json.dumps(dict(assets=[dict(source='icons/src/a.svg')])))
    for name in ('a.svg', 'a.16.svg', 'a.24.svg', 'large.svg', 'large.16.svg'):
        (tmp_path / 'icons/src' / name).write_text(SVG.format('<path d="M0 0h9"/>' * (20 if name == 'large.svg' else 1)))
    file = copy.deepcopy(FILE)
    file.update(shipped={**dict.fromkeys(limits.FOLDERS, 9000), 'all': 40000}, main=dict(SMALL), small=dict(SMALL),
                exceptions={'icons/src/large.svg': dict(bytes=2000, elements=21, paths=20, gradients=0, reason='It is large.')}, raised=[])

    def write(change=lambda file: None):
        change(file)
        (tmp_path / limits.FILE).write_text(json.dumps(file))
        return list(limits.problems(tmp_path))
    assert write() == []
    return tmp_path, write


def draw(root, name, inside):
    path = root / 'icons/src' / name
    before = path.read_bytes() if path.exists() else None
    path.write_text(SVG.format(inside))
    return lambda: path.write_bytes(before) if before else path.unlink()


@pytest.mark.parametrize('name, inside, said', [
    ('a.svg', f'<desc>{"x" * 300}</desc>', 'bytes, where the limit is 330'),
    ('a.svg', '<g/>' * 5, 'elements, where the limit is 4'),
    ('a.svg', '<path/>' * 3, 'paths, where the limit is 2'),
    ('a.svg', '<linearGradient/><radialGradient/>' * 2, 'gradients, where the limit is 2'),
    ('a.16.svg', '<g/>' * 5, 'elements, where the limit is 4'),
    ('large.16.svg', '<g/>' * 5, 'elements, where the limit is 4'),  # the exception is for the main drawing alone
    ('large.svg', '<g/>' * 30, 'elements, where the limit is 24'),
    ('large.svg', '<path/>', 'needs no exception, or may have none'),
    ('a.20.svg', '<path/>', 'a drawing for 20 px has no limit'),
    ('a.24.svg', '<path>', 'mismatched tag'),
])
def test_a_drawing_over_one_limit_is_named_for_that_limit(tree, name, inside, said):
    root, write = tree
    if said.startswith('paths'):
        write(lambda file: [file[kind].update(paths=1, elements=9) for kind in ('main', 'small')])
    if said.startswith('gradients'):
        write(lambda file: [file[kind].update(elements=9) for kind in ('main', 'small')])
    undo = draw(root, name, inside)
    found = list(limits.problems(root))
    assert len(found) == 1 and f'icons/src/{name}' in found[0] and said in found[0]
    undo()
    assert not list(limits.problems(root))


@pytest.mark.parametrize('place, size, said', [
    *((folder, 9500, f'shipped.{folder}: 1') for folder in limits.FOLDERS),
    ('contract', 45000, 'shipped.all: '),  # outside pack/ and outside the four folders
])
def test_a_large_file_is_named_for_its_folder(tree, place, size, said):
    root, write = tree
    path = root / place / 'large'
    path.write_bytes(b'x' * size)
    found = list(limits.problems(root))
    assert len(found) == 1 and said in found[0] and 'where the limit is' in found[0]
    path.unlink()
    assert not list(limits.problems(root))


def test_what_has_no_limit_is_an_error(tree):
    root, write = tree
    (root / 'pack/manifest.json').write_text(json.dumps(dict(assets=[dict(source='sounds/a.wav')])))
    assert list(limits.problems(root)) == ['limits: sounds/ holds assets and has no limit']
    (root / 'pack/manifest.json').write_text('{')
    assert [line.startswith('limits: pack/manifest.json: ') for line in limits.problems(root)] == [True]
    (root / 'LICENSE').unlink()
    assert ['LICENSE' in line for line in limits.problems(root)] == [True]


def test_an_exception_without_its_drawing_is_an_error(tree):
    root, _ = tree
    (root / 'icons/src/large.svg').unlink()
    assert list(limits.problems(root)) == ['limits: icons/src/large.svg has an exception and is no drawing']


@pytest.mark.parametrize('change', [
    lambda file: file.pop('raised'),
    lambda file: file.update(more=1),
    lambda file: file.update(commit=''),
    lambda file: file['shipped'].pop('icons'),
    lambda file: file['renders'].update({'tools/other.py': 1}),
    lambda file: file['main'].update(bytes=0),
    lambda file: file['main'].update(bytes=1.5),
    lambda file: file['main'].update(bytes=True),
    lambda file: file['main'].update(bytes='300'),
    lambda file: file['processor'].update({'one render': [1, 2]}),
    lambda file: file['memory'].update({'tools/pack.py': 9}),
    lambda file: file['exceptions']['icons/src/large.svg'].update(reason=' '),
    lambda file: file['exceptions']['icons/src/large.svg'].pop('paths'),
    lambda file: file.update(raised=[dict(limit='main.bytes')]),
    lambda file: file.update(shipped=[]),
])
def test_a_misshapen_file_is_an_error_that_names_it(tree, change):
    _, write = tree
    found = write(change)
    assert len(found) == 1 and found[0].startswith('contract/limits.json: ')


@pytest.mark.parametrize('spoil', [Path.unlink, lambda path: path.write_text('{'), lambda path: path.write_bytes(b'\xff'), lambda path: path.write_text('[]'),
                                   lambda path: (path.unlink(), path.mkdir())])
def test_a_file_that_cannot_be_read_is_an_error_that_names_it(tree, spoil):
    root, _ = tree
    spoil(root / limits.FILE)
    found = list(limits.problems(root))
    assert len(found) == 1 and found[0].startswith('contract/limits.json: ')


def test_the_formula():
    file = json.loads(json.dumps(FILE))
    file['main']['bytes'], file['renders']['tools/pack.py'], file['processor']['one render'] = 101, 7, [10, 30, 20]
    found, _ = limits.parse(json.dumps(file))
    assert (found['main.bytes'], found['renders.tools/pack.py'], found['processor.one render']) == (112, 7, 60)


def told(limit, old, new, reason='It grew.'):
    return {'limit': limit, 'from': old, 'to': new, 'reason': reason, 'commit': 'a' * 40}


def changed(*changes):
    file = copy.deepcopy(FILE)
    for change in changes:
        change(file)
    return json.dumps(file)


UP = [
    ('renders.tools/pack.py', lambda file: file['renders'].update({'tools/pack.py': FILE['renders']['tools/pack.py'] + 1})),
    ('main.bytes', lambda file: file['main'].update(bytes=2 * FILE['main']['bytes'])),
    ('memory.tools/check.py', lambda file: file['memory'].update({'tools/check.py': [9 ** 9] * 3})),
]


@pytest.mark.parametrize('name, change', UP)
def test_a_raised_limit_needs_a_line_of_its_own(name, change):
    old = json.dumps(FILE)
    new = changed(change)
    said = list(limits.unexplained(old, new))
    assert len(said) == 1 and f'{name} goes from' in said[0]
    values = limits.parse(old)[0][name], limits.parse(new)[0][name]
    explained = changed(change, lambda file: file['raised'].append(told(name, *values)))
    assert not list(limits.unexplained(old, explained))
    # The same line does not explain the same change a second time, nor a larger one.
    line = lambda file: file['raised'].append(told(name, *values))
    assert list(limits.unexplained(changed(line), changed(line, change)))
    assert list(limits.unexplained(old, changed(change, lambda file: file['raised'].append(told(name, values[0], values[1] - 1)))))
    assert not list(limits.unexplained(new, old))  # lower again


def test_a_new_exception_needs_a_line_for_each_of_its_limits():
    new = changed(lambda file: file['exceptions'].update({'icons/src/new.svg': dict(bytes=9999, elements=1, paths=1, gradients=1, reason='x')}))
    assert len(list(limits.unexplained(json.dumps(FILE), new))) == 4
    assert not list(limits.unexplained(new, json.dumps(FILE)))


def test_the_staged_file_is_judged_and_not_the_one_on_disk(tmp_path):
    git = lambda *arguments: subprocess.run(['git', '-c', 'user.name=a', '-c', 'user.email=a@b', *arguments], cwd=tmp_path, check=True, capture_output=True)
    git('init', '-q')
    path = tmp_path / limits.FILE
    path.parent.mkdir()
    path.write_text(json.dumps(FILE))
    index = tmp_path / 'index.json'
    git('add', '.')
    assert check.raised(tmp_path, path) == []  # the first version has none before it
    git('commit', '-qm', 'a')
    name, change = UP[0]
    index.write_text(changed(change))
    values = LIMITS[name], limits.parse(index.read_bytes())[0][name]
    path.write_text(changed(change, lambda file: file['raised'].append(told(name, *values))))
    assert [name in line for line in check.raised(tmp_path, index)] == [True]
    shutil.copyfile(path, index)
    assert check.raised(tmp_path, index) == []


def test_every_commit_explained_what_it_raised():
    git = lambda *arguments: subprocess.run(['git', '--no-replace-objects', *arguments], cwd=ROOT, capture_output=True)
    for commit in git('log', '--format=%H', '--', limits.FILE).stdout.decode().split():
        old, new = (git('show', f'{rev}:{limits.FILE}') for rev in (f'{commit}^', commit))
        if not old.returncode:
            assert not new.returncode, f'{commit} drops {limits.FILE}'
            assert not list(limits.unexplained(old.stdout, new.stdout)), commit
    old = git('show', f'HEAD:{limits.FILE}')
    assert old.returncode or not list(limits.unexplained(old.stdout, (ROOT / limits.FILE).read_bytes()))


def program(tmp_path, text):
    path = tmp_path / 'program.py'
    path.write_text(text)
    return str(path)


def test_a_check_that_renders_twice_is_counted_twice(tmp_path):
    (tmp_path / 'icons/src').mkdir(parents=True)
    draw(tmp_path, 'a.svg', '<path/>')
    once = 'import subprocess; subprocess.run(["rsvg-convert", "icons/src/a.svg"], check=True, capture_output=True)\n'
    count = lambda times: limits.measure(program(tmp_path, once * times), root=tmp_path)['renders']
    assert (count(0), count(1), count(2)) == (0, 1, 2)


def test_time_and_memory_of_a_child_count(tmp_path):
    run = 'import subprocess, sys; subprocess.run([sys.executable, "-c", {!r}], check=True)\n'
    cost = lambda child: json.loads(subprocess.run([sys.executable, '-c', f'''import sys, json
sys.path.insert(0, {str(ROOT / "tools")!r})
import limits
print(json.dumps(limits.measure({program(tmp_path, run.format(child))!r})))'''], check=True, capture_output=True).stdout)
    idle, busy, large = cost('pass'), cost('import time\nwhile time.process_time() < 1: pass'), cost('x = b"x" * 200_000_000')
    assert busy['processor'] - idle['processor'] > 800 and busy['memory'] < 2 * idle['memory']
    assert large['memory'] - idle['memory'] > 150_000


def test_a_check_that_hangs_is_stopped_with_its_children(tmp_path):
    note = tmp_path / 'child'
    text = f'import subprocess\nchild = subprocess.Popen(["sleep", "300"])\nopen({str(note)!r}, "w").write(str(child.pid))\nchild.wait()'
    before = time.monotonic()
    with pytest.raises(ValueError, match='was stopped after 2 s'):
        limits.measure(program(tmp_path, text), timeout=2)
    assert time.monotonic() - before < 30
    state = Path(f'/proc/{note.read_text()}/stat')
    end = time.monotonic() + 10
    while state.exists() and state.read_text().split()[2] != 'Z' and time.monotonic() < end:
        time.sleep(.05)
    assert not state.exists() or state.read_text().split()[2] == 'Z'


def test_a_check_that_fails_is_no_measurement(tmp_path):
    with pytest.raises(ValueError, match='ended with 3: no room'):
        limits.measure(program(tmp_path, 'import sys; print("no room"); sys.exit(3)'))


def test_a_small_drawing_that_renders_slowly_is_found(tmp_path):
    slow = tmp_path / 'slow.svg'
    slow.write_text(SVG.format('<filter id="f"><feTurbulence baseFrequency="9" numOctaves="200"/></filter><rect width="48" height="48" filter="url(#f)"/>'))
    plain = tmp_path / 'plain.svg'
    plain.write_text(SVG.format('<rect width="48" height="48"/>'))
    assert limits.drawing(slow)['bytes'] < FILE['main']['bytes']
    assert limits.one_render(slow) > 5 * limits.one_render(plain)


def test_one_busy_moment_accuses_no_drawing(monkeypatch):
    readings = [90, 80, 10, 5]
    monkeypatch.setattr(limits, 'spend', lambda *_, **__: dict(processor=readings.pop(0)))
    assert limits.one_render('a', 50) == 10 and readings == [5]
