"""Exercise the check command against the real pack and isolated failures."""
import hashlib
import json
import os
import shutil
import sys

import palette
import pytest
import svg_profile
from gitfixtures import PACK_TIMEOUT, REPO, git, run_tree

FIX = REPO / 'tests/fixtures/check'
SVG = '<svg xmlns="http://www.w3.org/2000/svg">{}</svg>'


def profile(data, spec):
    """Every refusal of a drawing by the pinned SVG profile."""
    try:
        svg_profile.validate_svg(data.decode() if isinstance(data, bytes) else data, spec, paints=palette.theme_lookup())
    except svg_profile.ProfileErrors as error:
        return error.errors
    except ValueError as error:
        return [str(error)]
    return []


def pinned():
    return json.loads((REPO / 'contract/os.json').read_bytes())


def test_command():
    code, out, err = run_tree([sys.executable, 'tools/check.py'], cwd=REPO, timeout=PACK_TIMEOUT)
    count = len(json.loads((REPO / 'pack/manifest.json').read_bytes())['assets'])
    assert code == 0 and out.endswith(f': 4 themes, {count} cursors\n'), (out, err)


def copy_pack(tmp_path):
    for folder in ('tools', 'design', 'contract', 'pack', 'cursors'):
        shutil.copytree(REPO / folder, tmp_path / folder, ignore=shutil.ignore_patterns('__pycache__'))
    for file in ('CREDITS.md', 'LICENSE', 'catalogue.json', 'defaults.json', 'palette.json'):
        shutil.copyfile(REPO / file, tmp_path / file)


def test_simultaneous_failures_and_recovery(tmp_path):
    copy_pack(tmp_path)
    manifest = tmp_path / 'pack/manifest.json'
    data = json.loads(manifest.read_bytes())
    data['assets'] = [a for a in data['assets'] if (a['theme'], a['name']) != ('mac', 'text')]
    manifest.write_text(json.dumps(data))
    with (tmp_path / 'cursors/names.json').open('ab') as stream:
        stream.write(b' ')
    (tmp_path / 'palette.json').write_text('{"roles":null}')
    pin = (tmp_path / 'contract/os.json').read_bytes()
    (tmp_path / 'contract').rename(tmp_path / 'contract.prev')
    changed = ['pack/manifest.json', 'cursors/names.json', 'palette.json']
    before = {p: (tmp_path / p).read_bytes() for p in changed}
    code, out, err = run_tree([sys.executable, 'tools/check.py'], cwd=tmp_path, timeout=PACK_TIMEOUT)
    assert code == 1 and 'Traceback' not in out + err, (out, err)
    lines = (out + err).splitlines()
    for diagnostic in ['missing: cursor mac/text', 'cursors: cursors/names.json: cursor alias map changed',
                       'palette: expected a role map']:
        assert lines.count(diagnostic) == 1, lines
    assert (tmp_path / 'contract/os.json').read_bytes() == pin
    assert before == {p: (tmp_path / p).read_bytes() for p in changed}


def test_coverage():
    import check
    spec = json.loads((FIX / 'missing.json').read_bytes())
    pack = {'themes': [{'name': 'linux'}, {'name': 'mac'}], 'assets': [
        {'kind': 'cursor', 'theme': 'mac', 'name': 'arrow'}]}
    assert list(check.missing(spec, pack)) == ['missing: cursor linux/arrow']


@pytest.mark.parametrize('bad', json.loads((FIX / 'profile.json').read_bytes()).values())
def test_profile(bad):
    spec = pinned()
    with pytest.raises(ValueError):
        svg_profile.validate_svg(bad, spec)


@pytest.mark.parametrize('key,limit', [('elements', 6), ('nesting', 3), ('path_commands', 6), ('use_depth', 1)])
def test_pinned_budget(key, limit):
    spec = pinned()
    data = (FIX / 'budget.svg').read_text()
    spec['profile']['limits'][key] = limit
    svg_profile.validate_svg(data, spec)
    spec['profile']['limits'][key] -= 1
    with pytest.raises(ValueError):
        svg_profile.validate_svg(data, spec)


def test_changed_pin(tmp_path):
    import contract
    shutil.copytree(REPO / 'contract', tmp_path / 'contract')
    source = SVG.format('<rect width="1" height="1"/>')
    spec, receipt = contract.load(tmp_path)
    assert not profile(source, spec)
    spec['profile']['elements']['rect']['attributes'].remove('width')
    raw = json.dumps(spec).encode()
    receipt.update(commit='1'*40, sha256=hashlib.sha256(raw).hexdigest())
    (tmp_path / 'contract/os.json').write_bytes(raw)
    (tmp_path / 'contract/source.json').write_text(json.dumps(receipt))
    changed, _ = contract.load(tmp_path)
    assert any('width' in line for line in profile(source, changed))


def test_single_pin(monkeypatch, capsys):
    import check

    import contract
    original = contract._load
    timeout = contract.LOCK_SECONDS
    reads = []

    def load(root):
        assert contract.LOCK_SECONDS == timeout
        reads.append(root)
        return original(root)

    def inspect(*args):
        with monkeypatch.context() as probe:
            probe.setattr(contract, 'LOCK_SECONDS', 0)
            with pytest.raises(contract.ContractError, match='contract lock'), contract.locked(REPO):
                pytest.fail('checker released the pin early')
        return []

    monkeypatch.setattr(contract, '_load', load)
    monkeypatch.setattr(check, 'missing', inspect)
    assert check.main() == 0, capsys.readouterr()
    assert reads == [REPO]


def test_external_palette(tmp_path):
    for folder in ('tools', 'design', 'contract', 'pack', 'cursors'):
        shutil.copytree(REPO / folder, tmp_path / folder, ignore=shutil.ignore_patterns('__pycache__'))
    for file in ('CREDITS.md', 'LICENSE', 'catalogue.json', 'defaults.json'):
        shutil.copyfile(REPO / file, tmp_path / file)
    (tmp_path / 'palette.json').symlink_to(REPO / 'palette.json')
    code, _out, err = run_tree([sys.executable, 'tools/check.py'], cwd=tmp_path, timeout=PACK_TIMEOUT)
    assert code == 1 and 'palette.json' in err


@pytest.mark.parametrize('paint', ['palette:no.such', 'var(--absent)'])
def test_independent_geometry_and_paint(paint):
    spec = pinned()
    raw = (FIX / 'geometry-and-paint.svg').read_bytes().replace(b'#fff', paint.encode())
    errors = profile(raw, spec)
    assert any('stroke' in e for e in errors)
    assert 'path data: M with 1 numbers' in errors


def test_multiple_profile_errors():
    spec = pinned()
    data = (FIX / 'multiple.svg').read_bytes()
    lines = profile(data, spec)
    for expected in ['filter', 'script', "attribute 'class'", "attribute 'data-absent'",
                     'path data:', 'polygon', '#absent', '#lost', '#missing']:
        assert sum(expected in line for line in lines) == 1, lines


def test_independent_reference_components():
    spec = pinned()
    spec['profile']['limits']['elements'] = 6
    data = (FIX / 'cycles.svg').read_bytes()
    lines = profile(data, spec)
    cycles = [line for line in lines if 'reference cycle' in line]
    assert len(cycles) == 3, lines
    for target in ('#x', '#y', '#clip'):
        assert sum(target in line for line in cycles) == 1
    assert any('exceeds 6 elements' in line for line in lines)


@pytest.mark.parametrize('body', [
    '<g id="x"><use href="ax"/></g>',
    '<g id="x" clip-path="url(#x)"/>',
    '<use id="x" href="#x"/>',
])
def test_invalid_reference_is_not_an_edge(body):
    spec = pinned()
    lines = profile(SVG.format(body), spec)
    assert lines and not any('cycle' in line for line in lines), lines


def test_cycle_diagnostics_are_local():
    spec = pinned()
    groups = ''.join(f'<g id="part{i}"><use href="#part{i+1}"/></g>' for i in range(80))
    body = groups + '<g id="part80">' + '<use href="#part0"/>' * 100 + '</g>'
    lines = profile(SVG.format(body), spec)
    cycles = [line for line in lines if 'cycle' in line]
    assert len(cycles) == 100
    assert all('#part0' in line and len(line) < 180 for line in cycles)
    assert len(set(cycles)) == 100


@pytest.mark.parametrize('omission', ['asset', 'theme', 'file', 'combined'])
def test_cursor_coverage(tmp_path, capsys, omission):
    import check

    copy_pack(tmp_path)
    manifest = tmp_path / 'pack/manifest.json'
    data = json.loads(manifest.read_bytes())
    assert data['defaults'] == json.loads((tmp_path / 'defaults.json').read_bytes())
    registry = json.loads((tmp_path / 'cursors/themes.json').read_bytes())
    other = next(row for row in registry['themes'] if row['source'] == 'hand-authored'
                 and row['name'] != data['defaults']['cursor_theme'])
    theme = other['name']
    wait = tmp_path / other['folder'] / 'wait'
    diagnostic = {
        'asset': f'missing: cursor {theme}/wait',
        'theme': f'missing: cursor theme {theme}',
        'combined': f'missing: cursor theme {theme}',
        'file': f'{wait.relative_to(tmp_path)}: missing or stale, run python3 tools/pack.py build',
    }[omission]
    if omission == 'file':
        wait.unlink()
    else:
        if omission in ('theme', 'combined'):
            data['themes'] = [row for row in data['themes'] if row['name'] != theme]
        data['assets'] = [a for a in data['assets'] if not (
            a.get('theme') == theme and (omission in ('theme', 'combined') or a['name'] == 'wait'))]
        manifest.write_text(json.dumps(data, sort_keys=True, indent=2) + '\n')

    aliases = tmp_path / 'cursors/names.json'
    if omission == 'combined':
        aliases.write_bytes(aliases.read_bytes() + b' ')

    if omission == 'file':
        legacy = tmp_path / 'build/contract.lock'
        legacy.parent.mkdir()
        legacy.touch(mode=0o444)

    def snapshot():
        return {path.relative_to(tmp_path): (path.stat().st_ino, path.stat().st_mtime_ns,
                hashlib.sha256(path.read_bytes()).digest() if path.is_file() else None)
                for path in [tmp_path, *tmp_path.rglob('*')]}

    def refused(*args):
        env = os.environ.copy()
        for name in ('PYTHONDONTWRITEBYTECODE', 'PYTHONPYCACHEPREFIX'):
            env.pop(name, None)
        code, out, err = run_tree([sys.executable, 'tools/check.py', *args], cwd=tmp_path, env=env, timeout=PACK_TIMEOUT)
        assert code == 1 and 'Traceback' not in err, (out, err)
        return err.splitlines()

    before = snapshot()
    if omission in ('asset', 'file'):
        diagnostics = refused()
    else:
        assert check.main(tmp_path) == 1
        diagnostics = capsys.readouterr().err.splitlines()
    assert diagnostics.count(diagnostic) == 1
    if omission == 'combined':
        assert 'cursors: cursors/names.json: cursor alias map changed' in diagnostics
    assert snapshot() == before
    if omission == 'combined':
        shutil.copyfile(REPO / 'cursors/names.json', aliases)
    if omission == 'asset':
        git(tmp_path, 'init', '-b', 'main')
        git(tmp_path, 'add', '.')
    path = wait if omission == 'file' else manifest
    shutil.copyfile(REPO / path.relative_to(tmp_path), path)
    if omission == 'asset':
        before = snapshot()
        assert refused('--staged').count(diagnostic) == 1
        assert snapshot() == before
    assert check.main(tmp_path) == 0, capsys.readouterr()
