"""tools/limits.py: what the pack and its checks may weigh and cost, and one planted fault for each limit."""
import copy
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import check  # noqa: E402
import limits  # noqa: E402
import pack_inputs  # noqa: E402
import release  # noqa: E402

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
    assert not list(limits.verdict(LIMITS, script, used, ON_GITHUB))


def test_no_drawing_takes_long_to_render():
    drawings = sorted(path.relative_to(ROOT) for path in (ROOT / 'icons').glob('*/*.svg'))
    took = cli('--render', *(drawings if ON_GITHUB else FILE['exceptions']))  # elsewhere the largest show that it works
    assert len(took) == (len(drawings) if ON_GITHUB else 2)
    assert not ON_GITHUB or not list(limits.slow(LIMITS, took))


def test_the_pack_keeps_its_limits():
    before = time.process_time()
    assert not list(limits.problems(ROOT))
    assert time.process_time() - before < 5


def test_a_release_holds_what_is_weighed_and_nothing_else(monkeypatch):
    """The archive that a release makes and the files that count are compared as sets, in both directions."""
    packed = []

    def git(*arguments):
        if arguments[0] == 'archive':
            packed.extend(arguments[arguments.index(HEAD) + 1:])
            raise InterruptedError
        return real(*arguments)
    real, HEAD = release.git, release.git('rev-parse', 'HEAD').decode().strip()
    monkeypatch.setattr(release, 'git', git)
    with pytest.raises(InterruptedError):
        release.verify_archive(HEAD, HEAD)
    assert sorted(packed) == sorted(release.contents()) == sorted(pack_inputs.shipped()) and len(set(packed)) == len(packed)
    assert not [(a, b) for a in packed for b in packed if a.startswith(b + '/')]  # so each path counts once
    assert all((ROOT / name).exists() for name in packed)


def test_the_staged_snapshot_holds_what_a_release_holds(tmp_path):
    check.materialize(ROOT, tmp_path)
    assert not [name for name in pack_inputs.shipped() if not (tmp_path / name).exists()]


@pytest.fixture
def tree(tmp_path):
    """A small pack that stands right at its limits, and a way to write its limits file."""
    for name in limits.FOLDERS:
        (tmp_path / name).mkdir()
        (tmp_path / name / 'file').write_bytes(b'x' * 1000)
    for name in ('contract', 'icons/src'):
        (tmp_path / name).mkdir(exist_ok=True)
    for name in pack_inputs.shipped():
        if not (tmp_path / name).is_dir():
            (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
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
    ('design/apps.json', 45000, 'shipped.all: '),
    ('docs/quality/mac.csv', 45000, 'shipped.all: '),
])
def test_a_large_file_is_named_for_its_folder(tree, place, size, said):
    root, write = tree
    path = root / place / 'large' if (root / place).is_dir() else root / place
    path.write_bytes(b'x' * size)
    found = list(limits.problems(root))
    assert len(found) == 1 and said in found[0] and 'where the limit is' in found[0]
    path.write_bytes(b'')
    assert not list(limits.problems(root))


def test_what_has_no_limit_is_an_error(tree):
    root, write = tree
    (root / 'pack/manifest.json').write_text(json.dumps(dict(assets=[dict(source='sounds/a.wav')])))
    assert list(limits.problems(root)) == ['limits: sounds/ holds assets and has no limit']
    (root / 'pack/manifest.json').write_text('{')
    assert [line.startswith('limits: pack/manifest.json: ') for line in limits.problems(root)] == [True]


def test_a_file_that_is_gone_weighs_nothing(tree):
    """tools/release.py refuses a release without it. The size only has to be right for what is there."""
    root, write = tree
    (root / 'LICENSE').unlink()
    assert write() == []
    assert write(lambda file: file['shipped'].update(all=1))[0].startswith('limits: shipped.all: ')


@pytest.mark.skipif(os.geteuid() == 0, reason='nothing is closed to root')
def test_a_folder_that_cannot_be_read_is_an_error(tree):
    root, _ = tree
    folder = root / 'wallpapers/closed'
    folder.mkdir()
    (folder / 'large').write_bytes(b'x' * 90000)
    folder.chmod(0)
    try:
        found = list(limits.problems(root))
    finally:
        folder.chmod(0o700)
    assert len(found) == 1 and 'Permission denied' in found[0] and 'wallpapers/closed' in found[0]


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
    lambda file: file.update(raised={}),
    lambda file: file.update(exceptions=[]),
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
    commits = subprocess.run(['git', '--no-replace-objects', 'log', '--format=%H', '--', limits.FILE], cwd=ROOT, check=True, capture_output=True, text=True).stdout.split()
    assert commits
    for commit in commits:
        old, new = limits.committed(ROOT, f'{commit}^'), limits.committed(ROOT, commit)
        assert new, f'{commit} drops {limits.FILE}'
        assert old is None or not list(limits.unexplained(old, new)), commit
    assert not list(limits.unexplained(limits.committed(ROOT, 'HEAD'), (ROOT / limits.FILE).read_bytes()))


def test_only_a_file_that_was_never_there_needs_no_reason(tmp_path):
    git = lambda *arguments: subprocess.run(['git', '-c', 'user.name=a', '-c', 'user.email=a@b', *arguments], cwd=tmp_path, check=True, capture_output=True, text=True).stdout.strip()
    git('init', '-q')
    assert limits.committed(tmp_path, 'HEAD') is None
    git('commit', '-q', '--allow-empty', '-m', 'a')
    assert limits.committed(tmp_path, 'HEAD') is None and limits.committed(tmp_path, 'HEAD^') is None
    path = tmp_path / limits.FILE
    path.parent.mkdir()
    path.write_text(json.dumps(FILE))
    git('add', '.')
    git('commit', '-qm', 'b')
    assert json.loads(limits.committed(tmp_path, 'HEAD')) == FILE
    blob = git('rev-parse', f'HEAD:{limits.FILE}')
    (tmp_path / '.git/objects' / blob[:2] / blob[2:]).unlink()
    path.write_text(changed(UP[0][1]))
    with pytest.raises(ValueError, match='contract/limits.json: git cannot read it at HEAD'):
        check.raised(tmp_path, path)


def program(tmp_path, text):
    path = tmp_path / 'program.py'
    path.write_text(text)
    return str(path)


def over(script, used, timed=True, **most):
    """The verdict on a planted program whose limits are those of a harmless run of it."""
    return [line.split(': ')[1] for line in limits.verdict({f'{name}.{script}': value for name, value in most.items()}, script, used, timed)]


def test_a_check_that_renders_twice_is_named_for_its_renders(tmp_path):
    (tmp_path / 'icons/src').mkdir(parents=True)
    draw(tmp_path, 'a.svg', '<path/>')
    once = 'import subprocess; subprocess.run(["rsvg-convert", "icons/src/a.svg"], check=True, capture_output=True)\n'
    runs = [limits.measure(program(tmp_path, once * times), root=tmp_path) for times in (0, 1, 2)]
    assert [used['renders'] for used in runs] == [0, 1, 2]
    most = dict(renders=1, processor=60000, memory=10 ** 7)
    assert [over('a', used, timed, **most) for used in runs for timed in (True, False)] == [[], [], [], [], ['renders.a'], ['renders.a']]


def test_time_and_memory_of_a_child_count(tmp_path):
    run = 'import subprocess, sys; subprocess.run([sys.executable, "-c", {!r}], check=True)\n'
    cost = lambda child: json.loads(subprocess.run([sys.executable, '-c', f'''import sys, json
sys.path.insert(0, {str(ROOT / "tools")!r})
import limits
print(json.dumps(limits.measure({program(tmp_path, run.format(child))!r})))'''], check=True, capture_output=True).stdout)
    idle, busy, large = cost('pass'), cost('import time\nwhile time.process_time() < 1: pass'), cost('x = b"x" * 200_000_000')
    most = dict(renders=0, processor=idle['processor'] + 800, memory=idle['memory'] + 150_000)
    assert [over('a', used, **most) for used in (idle, busy, large)] == [[], ['processor.a'], ['memory.a']]
    assert over('a', busy, False, **most) == over('a', large, False, **most) == []


def gone(pid):
    """Whether a process ends within ten seconds. One that nobody has waited for yet has ended too."""
    end = time.monotonic() + 10
    while time.monotonic() < end:
        try:
            if Path(f'/proc/{pid}/stat').read_text().split()[2] == 'Z':
                return True
        except OSError:
            return True
        time.sleep(.05)
    return False


def test_a_check_that_hangs_is_stopped_with_its_children(tmp_path):
    note = tmp_path / 'child'
    text = f'import subprocess\nchild = subprocess.Popen(["sleep", "300"])\nopen({str(note)!r}, "w").write(str(child.pid))\nchild.wait()'
    before = time.monotonic()
    with pytest.raises(ValueError, match='was stopped after 2 s'):
        limits.measure(program(tmp_path, text), timeout=2)
    assert time.monotonic() - before < 30
    assert gone(int(note.read_text()))


def test_a_check_that_fails_is_no_measurement(tmp_path):
    with pytest.raises(ValueError, match='ended with 3: no room'):
        limits.measure(program(tmp_path, 'import sys; print("no room"); sys.exit(3)'))


def test_a_small_drawing_that_renders_slowly_is_found(tmp_path):
    slow = tmp_path / 'slow.svg'
    slow.write_text(SVG.format('<filter id="f"><feTurbulence baseFrequency="9" numOctaves="200"/></filter><rect width="48" height="48" filter="url(#f)"/>'))
    plain = tmp_path / 'plain.svg'
    plain.write_text(SVG.format('<rect width="48" height="48"/>'))
    assert limits.drawing(slow)['bytes'] < FILE['main']['bytes']
    most = {'processor.one render': 5 * limits.one_render(plain)}
    took = {path.name: limits.one_render(path) for path in (slow, plain)}
    assert [line.split(': ')[1] for line in limits.slow(most, took)] == ['slow.svg']


def test_a_check_that_says_much_keeps_only_the_end(tmp_path):
    text = 'import sys\nfor _ in range(300): sys.stdout.write("x" * 1_000_000)\nprint("the end"); sys.exit(1)'
    code = f"""import resource, sys
sys.path.insert(0, {str(ROOT / 'tools')!r})
import limits
try: limits.measure({program(tmp_path, text)!r})
except ValueError as error: print(str(error)[-7:], resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)"""
    said, memory = subprocess.run([sys.executable, '-c', code], check=True, capture_output=True, text=True).stdout.rsplit(' ', 1)
    assert said == 'the end' and int(memory) < 100_000


@pytest.mark.parametrize('number', [signal.SIGTERM, signal.SIGHUP])
def test_a_stopped_measurement_leaves_nothing_running(tmp_path, number):
    note = tmp_path / 'child'
    text = f'import subprocess\nchild = subprocess.Popen(["sleep", "300"])\nopen({str(note)!r}, "w").write(str(child.pid) + " ")\nchild.wait()'
    driver = subprocess.Popen([sys.executable, 'tools/limits.py', '--measure', program(tmp_path, text)], cwd=ROOT, start_new_session=True)
    try:
        end = time.monotonic() + 30
        while not (note.exists() and note.read_text().endswith(' ')) and time.monotonic() < end:
            time.sleep(.05)
        driver.send_signal(number)
        assert driver.wait(30) == 128 + number and gone(int(note.read_text()))
    finally:
        if driver.poll() is None:
            driver.kill()


def test_one_busy_moment_accuses_no_drawing(monkeypatch):
    readings = [90, 80, 10, 5]
    monkeypatch.setattr(limits, 'spend', lambda *_, **__: dict(processor=readings.pop(0)))
    assert limits.one_render('a', 50) == 10 and readings == [5]
