"""Exercise the wallpaper inspection against genuine selected masters."""
import sys

import pytest
from gitfixtures import REPO, run_tree

from tools import wallpaper_quality as qa


def test_board_swapped_modes():
    board = (REPO / 'README.md').read_text()
    qa.check_board(board)
    swapped = board.replace('silk-light', 'swap').replace('silk-dark', 'silk-light').replace('swap.jpg', 'silk-dark.jpg')
    with pytest.raises(ValueError, match='silk'):
        qa.check_board(swapped)


@pytest.mark.parametrize('mode, options', [('RGB', {'progressive': True}), ('L', {}), ('RGB', {'exif': None})])
def test_jpeg_profile(tmp_path, mode, options):
    from PIL import Image
    path = tmp_path / 'wrong.jpg'
    if 'exif' in options:
        options['exif'] = Image.Exif()
        options['exif'][274] = 6
    Image.new(mode, (2560, 1440)).save(path, **options)
    with pytest.raises(ValueError, match='JPEG'):
        qa.check_jpeg(path)


def test_standalone_inspection():
    code, _, err = run_tree([sys.executable, 'tools/wallpaper_quality.py', '--check'], cwd=REPO)
    assert code == 0, err


@pytest.mark.parametrize('mutation', ['missing', 'stale', 'swapped', 'contradiction'])
def test_reject_wrong_decision(tmp_path, mutation):
    report = REPO / 'docs/quality/wallpapers.md'
    original = report.read_text()
    row = next(line for line in original.splitlines() if line.startswith('| silk-light/native |'))
    values = row.split('|')
    if mutation == 'missing':
        bad = ''
    elif mutation == 'stale':
        bad = row.replace(values[2], ' 0000000000000000 ')
    elif mutation == 'swapped':
        bad = row.replace('silk-light/native', 'silk-dark/native')
    else:
        values[-2] = ' pass ' if values[-2].strip() != 'pass' else ' pending '
        bad = '|'.join(values)
    copy = tmp_path / 'wallpapers.md'
    copy.write_text(original.replace(row, bad))
    code, _, err = run_tree([sys.executable, 'tools/wallpaper_quality.py', '--check', '--report', copy],
                            cwd=REPO, timeout=120)
    assert code != 0 and 'silk-light/native' in err
    if mutation == "contradiction":
        assert "contradictory disposition" in err


def test_catalogue_target():
    with pytest.raises(ValueError, match='board'):
        qa.check_board((REPO / 'README.md').read_text(), 'README.md#missing')


@pytest.mark.parametrize('change', ['duplicate', 'columns', 'notes', 'source', 'verdict'])
def test_inspection_consistency(change):
    import hashlib
    import json
    report = (REPO / 'docs/quality/wallpapers.md').read_text()
    baseline = json.loads((REPO / 'docs/quality/wallpapers.json').read_text())
    head, table = report.split('## View measurements\n')
    key = 'silk-dark/native'
    row = next(line for line in table.splitlines() if line.startswith(f'| {key} |'))
    expected = 'measurements'
    if change == 'duplicate':
        report += '## View measurements\n' + table
    elif change == 'columns':
        report = report.replace('Label ratios', 'Contrast scores')
    elif change == 'notes':
        head += 'Visible seam on silk-dark/native.\n'
        baseline['inspection'] = hashlib.sha256(head.encode()).hexdigest()
        report = head + '## View measurements\n' + table
        expected = key
    elif change == 'source':
        baseline['observations'][key]['seam'] = 'defect'
        expected = key
    else:
        changed = row.replace('pass', 'OS')
        baseline['views'][key] = hashlib.sha256((baseline['inspection'] + changed).encode()).hexdigest()
        report = report.replace(row, changed)
        expected = 'contradictory disposition'
    with pytest.raises(ValueError, match=expected):
        qa.validate(report, baseline, qa.inventory(baseline))


def test_decode_once():
    # Run the complete set with an instrumented decoder.
    calls = []
    class Host:
        def decode(self, *args):
            calls.append(1)
            return 0

        def render(self, *args):
            return 0

    assert len(list(qa.render_views(Host(), 'master.jpg'))) == 7
    assert len(calls) == 1


def test_missing_master_path(tmp_path):
    import shutil
    for file in ('README.md', 'defaults.json', 'design/wallpapers.json', 'pack/manifest.json',
                 'docs/quality/wallpapers.md', 'docs/quality/wallpapers.json', 'tools/pack_inputs.py', 'tools/wallpaper_quality.py'):
        target = tmp_path / file
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO / file, target)
    (tmp_path / 'wallpapers').mkdir()
    for source in (REPO / 'wallpapers').glob('*.jpg'):
        (tmp_path / 'wallpapers' / source.name).symlink_to(source)
    missing = 'wallpapers/strata-light.jpg'
    (tmp_path / missing).rename(tmp_path / 'wallpapers/renamed.jpg')
    code, _, err = run_tree([sys.executable, 'tools/wallpaper_quality.py', '--check'], cwd=tmp_path)
    assert code != 0 and missing in err and 'wallpapers/renamed.jpg' in err


def test_pack_default(tmp_path, monkeypatch):
    import json
    import shutil
    for file in ['README.md', 'design/wallpapers.json', 'pack/manifest.json', 'defaults.json']:
        (tmp_path / file).parent.mkdir(exist_ok=True)
        shutil.copyfile(REPO / file, tmp_path / file)
    shutil.copytree(REPO / 'wallpapers', tmp_path / 'wallpapers')
    monkeypatch.setattr(qa, 'ROOT', tmp_path)
    baseline = json.loads((REPO / 'docs/quality/wallpapers.json').read_bytes())
    manifest = tmp_path / 'pack/manifest.json'
    defaults = tmp_path / 'defaults.json'
    data = json.loads(manifest.read_bytes())
    alternate = 'vesper' if data['defaults']['wallpaper'] != 'vesper' else 'silk'
    for choice in (alternate, 'unknown'):
        data['defaults']['wallpaper'] = choice
        manifest.write_text(json.dumps(data))
        with pytest.raises(ValueError, match='default'):
            qa.inventory(baseline)
        defaults.write_text(json.dumps(data['defaults']))
        if choice == alternate:
            assert len(qa.inventory(baseline)) == 10
        else:
            with pytest.raises(ValueError, match='default'):
                qa.inventory(baseline)


def committed_file(commit, path):
    code, data, err = run_tree(
        ['git', '--no-replace-objects', 'show', f'{commit}:{path}'], cwd=REPO, text=False)
    assert code == 0, err
    return data


def check_default(catalogue, defaults, manifest, data):
    import hashlib
    import io

    from PIL import Image

    assert catalogue.get('approved') == '2026-12-10', 'approval'
    name = catalogue['default']
    assert name == 'silk' and catalogue['pairs'].count(name) == 1
    assert defaults['wallpaper'] == manifest['defaults']['wallpaper'] == name, 'default mismatch'
    pair, = [item for item in manifest['wallpapers'] if item['name'] == name]
    path = pair['dark']
    assert path == 'wallpapers/silk-dark.jpg' and catalogue['files'].count(path) == 1, 'dark path'
    asset, = [item for item in manifest['assets']
              if item['kind'] == 'wallpaper' and item['name'] == name + '-dark']
    assert asset['source'] == path and asset['sha256'] == hashlib.sha256(data).hexdigest()
    # SHA-256 of bcc9eb8cf8563948e59bd02e026c4a36ffcad3d5:wallpapers/silk-dark.jpg.
    selected = 'af8261bf3658fd7cec01a1eb12abe57061b743cd83ad265cb5481cbd75b54c77'
    assert asset['sha256'] == selected, 'selected master'
    with Image.open(io.BytesIO(data)) as image:
        assert image.format == 'JPEG' and image.size == (2560, 1440)
        assert asset['sizes'] == list(image.size)
        image.load()


def test_committed_default():
    import hashlib
    import io

    import pack_inputs
    from gitfixtures import git
    from PIL import Image

    commit = git(REPO, 'rev-parse', 'HEAD').strip()
    catalogue, defaults, manifest = [
        pack_inputs.unique_json(path, committed_file(commit, path))
        for path in ('design/wallpapers.json', 'defaults.json', 'pack/manifest.json')]
    hashes, name = pack_inputs.check_wallpapers(catalogue)
    assert defaults['wallpaper'] == manifest['defaults']['wallpaper'] == name
    pair, = [item for item in manifest['wallpapers'] if item['name'] == name]
    path = f'wallpapers/{name}-dark.jpg'
    assert pair['dark'] == path
    asset, = [item for item in manifest['assets'] if item['source'] == path]
    assert (asset['kind'], asset['name']) == ('wallpaper', name + '-dark')
    data = committed_file(commit, path)
    assert hashlib.sha256(data).hexdigest() == asset['sha256'] == hashes[path]
    with Image.open(io.BytesIO(data)) as image:
        assert image.format == 'JPEG' and image.size == (2560, 1440)
        assert list(image.size) == asset['sizes']
        image.load()


def test_original_silk():
    import hashlib
    import json

    commit = '46276f5ae10fd7b86c2cc048a05af18eab714eb6'
    catalogue, defaults, manifest = [
        json.loads(committed_file(commit, path))
        for path in ('design/wallpapers.json', 'defaults.json', 'pack/manifest.json')]
    pair, = [item for item in manifest['wallpapers'] if item['name'] == manifest['defaults']['wallpaper']]
    dark = committed_file(commit, pair['dark'])
    check_default(catalogue, defaults, manifest, dark)

    other = dict(defaults, wallpaper='vesper')
    changed = dict(manifest, defaults=other)
    for values, pack in ((other, manifest), (defaults, changed), (other, changed)):
        with pytest.raises(AssertionError, match='default mismatch'):
            check_default(catalogue, values, pack, dark)
    with pytest.raises(AssertionError, match='approval'):
        check_default({k: v for k, v in catalogue.items() if k != 'approved'}, defaults, manifest, dark)
    with pytest.raises(AssertionError, match='dark path'):
        wrong = [dict(item, dark=item['light']) if item is pair else item for item in manifest['wallpapers']]
        check_default(catalogue, defaults, dict(manifest, wallpapers=wrong), dark)

    light = committed_file(commit, 'wallpapers/silk-light.jpg')
    asset, = [item for item in manifest['assets'] if item['source'] == pair['dark']]
    asset['sha256'] = hashlib.sha256(light).hexdigest()
    with pytest.raises(AssertionError, match='selected master'):
        check_default(catalogue, defaults, manifest, light)
