"""Exercise the Brand command against the real pack and isolated failures."""
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

import palette
import pytest
from gitfixtures import PACK_TIMEOUT, REPO, git, run_tree

FIX = REPO / 'tests/fixtures/check'
SVG = '<svg xmlns="http://www.w3.org/2000/svg">{}</svg>'


def test_registry_paint():
    for source in (REPO / 'icons/src').glob('registry_editor*.svg'):
        for el in palette.ET.fromstring(source.read_bytes()).iter():
            for attr in ('fill', 'stroke'):
                paint = el.get(attr, '')
                if paint.startswith('url('):
                    assert paint.endswith(')'), (source, paint)


def test_shared_tokens(tmp_path):
    data = SVG.format('<path fill="var(--accent)" stroke="palette:paper.white" d="M0 0"/>')
    assert palette.transform(data.encode(), palette.theme_lookup()) == data.replace('palette:paper.white', '#FFFFFF').encode()
    with pytest.raises(ValueError, match='fill.*absent'):
        palette.resolve(data.replace('accent', 'absent').encode())


def test_staged_token(tmp_path):
    git(tmp_path, 'init', '-b', 'main')
    for path in ('contract/os.json', 'palette.json'):
        (tmp_path / path).parent.mkdir(exist_ok=True)
        shutil.copy(REPO / path, tmp_path / path)
    folder = tmp_path / 'icons/src'
    folder.mkdir(parents=True)
    for suffix in ('', '.16', '.24'):
        path = folder / f'x{suffix}.svg'
        path.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48" width="48" height="48">'
                        '<path d="M6 6H42V42H6Z" fill="var(--accent)"/></svg>')
    git(tmp_path, 'add', '.')
    args = [sys.executable, REPO / 'tools/check_icons.py', '--staged', '--root', tmp_path]
    path.write_text(path.read_text().replace('accent', 'absent'))
    code, out, err = run_tree(args)
    assert code == 0, (out, err)
    git(tmp_path, 'add', '.')
    code, out, err = run_tree(args)
    assert code == 1 and 'fill' in out + err and 'absent' in out + err


def test_command():
    code, out, err = run_tree([sys.executable, 'tools/check.py'], cwd=REPO, timeout=PACK_TIMEOUT)
    count = sum(1 for folder in ('apps', 'src') for _ in (REPO / 'icons' / folder).glob('*.svg'))
    assert code == 0 and out.endswith(f': {count} icon drawings\n'), (out, err)


def copy_pack(tmp_path):
    for folder in ('tools', 'parts', 'design', 'identity', 'icons', 'wallpapers', 'contract', 'pack', 'cursors'):
        shutil.copytree(REPO / folder, tmp_path / folder, ignore=shutil.ignore_patterns('__pycache__'))
    for file in ('CREDITS.md', 'LICENSE', 'defaults.json', 'palette.json'):
        shutil.copyfile(REPO / file, tmp_path / file)
    (tmp_path / 'docs').mkdir()
    shutil.copyfile(REPO / 'docs/icons.md', tmp_path / 'docs/icons.md')


def test_simultaneous_failures_and_recovery(tmp_path):
    copy_pack(tmp_path)
    manifest = tmp_path / 'pack/manifest.json'
    data = json.loads(manifest.read_bytes())
    data['assets'] = [a for a in data['assets'] if a['name'] != 'settings'
                      and (a.get('theme'), a['name']) != ('mac', 'text')]
    manifest.write_text(json.dumps(data))
    case = json.loads((FIX / 'recovery.json').read_bytes())
    changed = list(case['stale'])
    for file in changed:
        with (tmp_path / file).open('ab') as stream:
            stream.write(b' ')
    folder = tmp_path / 'icons/src'
    for source, basename in [('paint', 'camera.24'), ('filter', 'camera'), ('prefix', 'x.16')]:
        shutil.copyfile(FIX / f'{source}.svg', folder / f'{basename}.svg')
    (folder / 'computer.svg').write_text('<svg')
    pin = (tmp_path / 'contract/os.json').read_bytes()
    (tmp_path / 'contract').rename(tmp_path / 'contract.prev')
    changed.extend(['icons/src/camera.svg', 'icons/color/SOURCES.sha256'])
    before = {p: (tmp_path / p).read_bytes() for p in changed}
    code, out, err = run_tree([sys.executable, 'tools/check.py'], cwd=tmp_path, timeout=PACK_TIMEOUT)
    assert code == 1 and 'Traceback' not in out + err, (out, err)
    lines = (out + err).splitlines()
    for expected in ['profile: filter in icons/src/camera.svg', 'camera.24.svg', 'absent.role', 'stroke',
                     'computer.svg', 'x-24-clip', *changed[:3]]:
        assert any(expected in line for line in lines), lines
    for diagnostic in case['expected']:
        assert lines.count(diagnostic) == 1, lines
    assert (tmp_path / 'contract/os.json').read_bytes() == pin
    assert before == {p: (tmp_path / p).read_bytes() for p in changed}


def test_coverage():
    import check
    spec = json.loads((FIX / 'missing.json').read_bytes())
    pack = {'themes': [{'name': 'linux'}, {'name': 'mac'}], 'assets': [
        {'kind': 'cursor', 'theme': 'mac', 'name': 'arrow'}]}
    assert list(check.missing(spec, pack)) == [
        'missing: icon settings', 'missing: icon printer (needed for printing)', 'missing: cursor linux/arrow']


@pytest.mark.parametrize('source,body,needle', [
    ('icons/src/x.svg', '<filter/>', 'profile: filter in icons/src/x.svg'),
    ('icons/src/x.16.svg', '<linearGradient id="x-g"/><path fill="url(#x-g)"/>', 'x-g'),
    ('icons/apps/x.svg', '<clipPath id="x-24-g"/>', 'x-24-g'),
    ('icons/apps/x.24.svg', '<rect fill="var(--absent)"/>', 'fill'),
    ('identity/logo.svg', '<path stroke="#fff"/>', 'stroke'),
    ('identity/shortcuts/boot.svg', '<stop stop-color="#fff"/>', 'stop-color'),
    ('icons/src/x.svg', '<rect stroke="palette:bad.paint"/>', 'stroke'),
    ('icons/src/x.svg', '<rect fill="url(#x-g) palette:paper.white"/>', 'fill'),
    ('icons/apps/x.svg', '<path fill="#fff"/>', None),
    ('icons/src/recycle_bin_full.svg', '<path fill="#FFFFFF"/>', 'literal fill=#FFFFFF'),
    ('icons/src/x.svg', '<path fill="var(--accent)"/>', None),
])
def test_source(source, body, needle):
    import check
    spec = json.loads((REPO / 'contract/os.json').read_bytes())
    result = list(check.drawing(Path(source), SVG.format(body).encode(), spec, palette.theme_lookup()))
    if needle:
        assert any(needle in line and source in line for line in result), result
    else:
        assert not result


@pytest.mark.parametrize('bad', json.loads((FIX / 'profile.json').read_bytes()).values())
def test_profile(bad):
    import svg_profile
    spec = json.loads((REPO / 'contract/os.json').read_bytes())
    with pytest.raises(ValueError):
        svg_profile.validate_svg(bad, spec)


@pytest.mark.parametrize('key,limit', [('elements', 6), ('nesting', 3), ('path_commands', 6), ('use_depth', 1)])
def test_pinned_budget(key, limit):
    import svg_profile
    spec = json.loads((REPO / 'contract/os.json').read_bytes())
    data = (FIX / 'budget.svg').read_text()
    spec['profile']['limits'][key] = limit
    svg_profile.validate_svg(data, spec)
    spec['profile']['limits'][key] -= 1
    with pytest.raises(ValueError):
        svg_profile.validate_svg(data, spec)


def test_token_pixels():
    from check_icons import render
    source = '<svg xmlns="http://www.w3.org/2000/svg" width="1" height="1"><rect width="1" height="1" fill="var(--accent)"/></svg>'
    spec = json.loads((REPO / 'contract/os.json').read_bytes())
    expected = bytes.fromhex(spec['tokens']['values']['accent']['light'][1:] + 'ff')
    assert b''.join(render(source, 1)) == expected


def test_mixed_app():
    import check
    spec = json.loads((REPO / 'contract/os.json').read_bytes())
    data = SVG.format('<rect fill="#123" stroke="palette:paper.white"/>').encode()
    assert not list(check.drawing(Path('icons/apps/x.svg'), data, spec, palette.theme_lookup()))


def test_changed_pin(tmp_path):
    import check

    import contract
    shutil.copytree(REPO / 'contract', tmp_path / 'contract')
    path = Path('icons/apps/x.16.svg')
    source = SVG.format('<rect width="1" height="1"/>').encode()
    spec, receipt = contract.load(tmp_path)
    assert not list(check.drawing(path, source, spec, {}))
    spec['profile']['elements']['rect']['attributes'].remove('width')
    raw = json.dumps(spec).encode()
    receipt.update(commit='1'*40, sha256=hashlib.sha256(raw).hexdigest())
    (tmp_path / 'contract/os.json').write_bytes(raw)
    (tmp_path / 'contract/source.json').write_text(json.dumps(receipt))
    changed, _ = contract.load(tmp_path)
    assert any('width' in line for line in check.drawing(path, source, changed, {}))


def test_contract_only_staged_change(tmp_path):
    git(tmp_path, 'init', '-b', 'main')
    for name in ['palette.json', 'contract/os.json']:
        (tmp_path / name).parent.mkdir(exist_ok=True)
        shutil.copy(REPO / name, tmp_path / name)
    folder = tmp_path / 'icons/apps'
    folder.mkdir(parents=True)
    for suffix in ('', '.16', '.24'):
        (folder / f'x{suffix}.svg').write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48" width="48" height="48">'
            '<path d="M12 24H36" fill="none" stroke="var(--accent)" stroke-width="12"/></svg>')
    git(tmp_path, 'add', '.')
    args = [sys.executable, REPO / 'tools/check_icons.py', '--staged', '--root', tmp_path]
    code, out, err = run_tree(args)
    assert code == 0, (out, err)
    git(tmp_path, 'commit', '-m', 'token')
    file = tmp_path / 'contract/os.json'
    data = json.loads(file.read_bytes())
    del data['tokens']['values']['accent']
    file.write_text(json.dumps(data))
    git(tmp_path, 'add', '.')
    shutil.copy(REPO / 'contract/os.json', file)
    code, out, err = run_tree(args)
    assert code == 1 and 'stroke' in out + err and 'accent' in out + err


@pytest.mark.parametrize('theme', ['light', 'dark', 'contrast'])
def test_artist_resolution(tmp_path, theme):
    source = tmp_path / 'artist.svg'
    source.write_text(SVG.format('<rect width="1" height="1" fill="var(--accent)"/>'))
    args = [sys.executable, REPO / 'tools/palette.py', 'resolve', source, '--theme', theme]
    code, out, err = run_tree(args)
    tokens = json.loads((REPO / 'contract/os.json').read_bytes())['tokens']
    colors = tokens['values']['accent']
    expected = colors.get(theme, colors[tokens['fallback_theme']])
    assert code == 0 and f'fill="{expected}"' in out and 'var(' not in out, (out, err)


@pytest.mark.parametrize('body', ['<path style="fill:#fff"/>', '<style>path { fill: #fff }</style><path/>'])
def test_identity_css(body):
    import check
    spec = json.loads((REPO / 'contract/os.json').read_bytes())
    path = Path('identity/logo.svg')
    assert any('style' in e and str(path) in e for e in check.drawing(path, SVG.format(body).encode(), spec, {}))


def test_standalone_and_combined():
    import check
    spec = json.loads((REPO / 'contract/os.json').read_bytes())
    lookup = palette.theme_lookup()
    mixed = SVG.format('<filter/><path stroke="#fff"/>').encode()
    errors = list(check.drawing(Path('icons/src/x.svg'), mixed, spec, lookup))
    assert len(errors) == 2 and 'filter' in errors[0] and 'stroke' in errors[1]
    art = b'<s:svg xmlns:s="http://www.w3.org/2000/svg"><s:path fill="palette:paper.white"/></s:svg>'
    assert not list(check.drawing(Path('identity/logo.svg'), art, spec, lookup))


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
    for folder in ('tools', 'parts', 'design', 'identity', 'icons', 'wallpapers', 'contract', 'pack', 'cursors'):
        shutil.copytree(REPO / folder, tmp_path / folder, ignore=shutil.ignore_patterns('__pycache__'))
    for file in ('CREDITS.md', 'LICENSE', 'defaults.json'):
        shutil.copyfile(REPO / file, tmp_path / file)
    (tmp_path / 'palette.json').symlink_to(REPO / 'palette.json')
    code, _out, err = run_tree([sys.executable, 'tools/check.py'], cwd=tmp_path, timeout=PACK_TIMEOUT)
    assert code == 1 and 'palette.json' in err


@pytest.mark.parametrize('paint', ['#fff', 'palette:no.such', 'var(--absent)'])
def test_independent_geometry_and_paint(paint):
    import check
    spec = json.loads((REPO / 'contract/os.json').read_bytes())
    raw = (FIX / 'geometry-and-paint.svg').read_bytes().replace(b'#fff', paint.encode())
    errors = list(check.drawing(Path('icons/src/x.svg'), raw, spec, palette.theme_lookup()))
    assert any(e.startswith('palette:') and 'stroke' in e for e in errors)
    assert 'profile: path data: M with 1 numbers in icons/src/x.svg' in errors


def test_multiple_profile_errors():
    import check
    spec = json.loads((REPO / 'contract/os.json').read_bytes())
    data = (FIX / 'multiple.svg').read_bytes()
    lines = list(check.drawing(Path('icons/src/x.svg'), data, spec, palette.theme_lookup()))
    for expected in ['profile: filter in', 'profile: script in', "attribute 'class'", "attribute 'data-absent'",
                     'path data:', 'polygon', 'stroke=#fff', '#absent', '#lost', '#missing']:
        assert sum(expected in line and 'icons/src/x.svg' in line for line in lines) == 1, lines


def test_independent_reference_components():
    import check
    spec = json.loads((REPO / 'contract/os.json').read_bytes())
    spec['profile']['limits']['elements'] = 6
    data = (FIX / 'cycles.svg').read_bytes()
    lines = list(check.drawing(Path('icons/src/x.svg'), data, spec, palette.theme_lookup()))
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
    import check
    spec = json.loads((REPO / 'contract/os.json').read_bytes())
    lines = list(check.drawing(Path('icons/src/x.svg'), SVG.format(body).encode(), spec, {}))
    assert lines and not any('cycle' in line for line in lines), lines


def test_cycle_diagnostics_are_local():
    import check
    spec = json.loads((REPO / 'contract/os.json').read_bytes())
    groups = ''.join(f'<g id="part{i}"><use href="#part{i+1}"/></g>' for i in range(80))
    body = groups + '<g id="part80">' + '<use href="#part0"/>' * 100 + '</g>'
    lines = list(check.drawing(Path('icons/src/x.svg'), SVG.format(body).encode(), spec, {}))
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
