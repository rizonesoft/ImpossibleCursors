"""Check the seed paths without needing a second checkout or a network fetch."""
import hashlib
import json

import pytest
from gitfixtures import REPO, git

MAP = REPO / 'reconcile/paths.json'
BRAND = '0a43272787bbcd741f3743672e7ad1a49146dc74'
OS = '75c468c3263d59f4aa281f42bfdabf2098dbd529'
# git ls-tree -r --name-only <OS seed> -- resources/{icons/src,icons/color,brand,logo,cursors,backgrounds}
# followed by LC_ALL=C sort | sha256sum
OS_PATHS = '23a0a30ec354b240ef27ae3261ab37e46b44c9443d30e8811bb200958cc97e8f'


# Same inventory with each Brand counterpart prepended, sorted Brand TAB OS LF.
PAIRS = '207b603f1191aa4c5af99567ba7c448db7ec1ec354de4a6fd3710d94b2cd0722'


def inventory(paths):
    names = git(REPO, '--no-replace-objects', 'ls-tree', '-r', '--name-only', BRAND, '--',
                'icons', 'cursors', 'identity', 'wallpapers').splitlines()
    assert len(names) == 354
    mapped = [paths.to_os(name) for name in names]
    assert all(mapped)
    assert [paths.to_brand(name) for name in mapped] == names
    pairs = ''.join(f'{a}\t{b}\n' for a, b in sorted(zip(names, mapped)))
    assert hashlib.sha256(pairs.encode()).hexdigest() == PAIRS
    assert hashlib.sha256(''.join(f'{name}\n' for name in sorted(mapped)).encode()).hexdigest() == OS_PATHS


def test_seed():
    from reconcile_paths import PathMap
    paths = PathMap.load(MAP)
    assert paths.seed == OS
    inventory(paths)
    assert paths.to_os('identity/desktop-preview.png') == 'resources/brand/desktop-preview.png'
    assert paths.to_brand('resources/brand/shortcuts/another.svg') == 'identity/shortcuts/another.svg'
    assert paths.to_brand('resources/brand/src/new.svg') == 'identity/src/new.svg'
    assert paths.to_brand('resources/icons/FluentSystemIcons-Light.css') is None
    assert paths.to_os('identity/impossible-brand/icon.ico') is None
    for name in ('new.svg', 'src-copy/asset', 'logo.svg/new', 'fresh/asset'):
        with pytest.raises(ValueError, match='resources/brand/'):
            paths.to_brand('resources/brand/' + name)


def test_each_pair_is_needed():
    check_required_pairs(json.loads(MAP.read_text()))


def check_required_pairs(current):
    from reconcile_paths import PathMap
    names = git(REPO, 'ls-tree', '-r', '--name-only', BRAND).splitlines()
    for group in ('files', 'trees'):
        for name in current[group]:
            if not any(n == name or n.startswith(name + '/') for n in names):
                continue
            data = dict(current, **{group: current[group].copy()})
            del data[group][name]
            with pytest.raises((ValueError, AssertionError)):
                inventory(PathMap(data))


@pytest.mark.parametrize('source,target', [
    ('identity', 'resources/new'), ('identity/new', 'resources/brand/src/file'),
    ('identity/new', 'resources/brand/logo.svg'), ('icons/src/new', 'resources/brand/new'),
    ('../new', 'resources/brand/new'), ('identity/new', '/resources/brand/new'),
    ('identity/new', 'resources/brand/../new'), ('identity/new', 'resources/brand//new'),
    ('CREDITS.md', 'resources/brand/credits'),
])
def test_invalid_pairs(source, target):
    from reconcile_paths import PathMap
    data = json.loads(MAP.read_text())
    data['files'][source] = target
    with pytest.raises(ValueError):
        PathMap(data)


def test_notice():
    from reconcile_paths import PathMap
    paths = PathMap.load(MAP)
    assert paths.to_os('CREDITS.md') is None
    assert paths.local_only == {'CREDITS.md', 'cursors/mac', 'cursors/windows-11', 'cursors/names.json', 'cursors/themes.json'}
    assert paths.protected == {'cursors/COPYING'}
    notice = paths.to_brand('resources/cursors/COPYING')
    assert notice == 'cursors/COPYING'
    assert paths.to_os(notice) == 'resources/cursors/COPYING'
    blob = git(REPO, 'rev-parse', '6f96b9ab1aaf86650379df689ddc2a95b6cd4d4a:cursors/COPYING').strip()
    assert blob == 'c2e01685a8c0cdf01f0e7577115691e0dbfabc48'
    assert paths.protected_change(notice, blob, blob) is None
    assert paths.protected_change(notice, blob, 'different') == notice
    assert paths.protected_change(notice, blob, None) == notice


def test_document():
    from reconcile_paths import PathMap
    paths = PathMap.load(MAP)
    doc = paths.document
    assert (doc['os'], doc['brand']) == ('docs/design/icons.md', 'docs/icons.md')
    assert paths.to_os(doc['brand']) is None
    text = git(REPO, 'show', f"{BRAND}:docs/icons.md")
    assert doc['manual_headings'] == ['Adding or changing an icon']
    assert doc['headings'] + doc['manual_headings'] == [line[3:] for line in text.splitlines() if line.startswith('## ')]
    sample = '## How are icons rendered?\n\nRenderer.\n\n- **The icon engine.** Generate.\n\n## Other\n'
    adjacent = sample.replace("Renderer.\n\n", "- **Rendering.** Renderer.\n")
    assert paths.engine(adjacent) == paths.engine(sample)
    assert paths.engine(sample) == paths.engine(sample.replace('Renderer', 'Renderer change'))
    assert paths.engine(sample) != paths.engine(sample.replace('Generate', 'Validate'))
    for invalid in (sample * 2, sample.replace('icon engine', 'other')):
        with pytest.raises(ValueError, match='engine'):
            paths.engine(invalid)


def test_swapped_destinations():
    from reconcile_paths import PathMap
    data = json.loads(MAP.read_text())
    files = data['files']
    a, b = 'identity/wordmark-dark-bg.png', 'identity/wordmark-light-bg.png'
    files[a], files[b] = files[b], files[a]
    with pytest.raises(AssertionError):
        inventory(PathMap(data))


@pytest.mark.parametrize('folder', ['fonts', 'boot', 'icons/FluentSystemIcons-Light.css'])
def test_os_interface_excluded(folder):
    from reconcile_paths import PathMap
    data = json.loads(MAP.read_text())
    data['trees']['identity/new'] = 'resources/' + folder
    with pytest.raises(ValueError):
        PathMap(data)


def test_mixed_document_ownership():
    from reconcile_paths import PathMap
    paths = PathMap.load(MAP)
    sample = ('## How are icons rendered?\n\n- **The icon engine.** Generate.\n\n'
              '  The drawing must pass.\n\n* Renderer cache by scale.\n')
    assert paths.engine(sample) != paths.engine(sample.replace('must pass', 'may skip'))
    assert paths.engine(sample) == paths.engine(sample.replace('by scale', 'by theme'))


def test_new_pair_keeps_seed_coverage():
    from reconcile_paths import PathMap
    data = json.loads(MAP.read_text())
    data['files']['identity/banner.svg'] = 'resources/brand/banner.svg'
    paths = PathMap(data)
    assert paths.to_brand('resources/brand/banner.svg') == 'identity/banner.svg'
    inventory(paths)
    check_required_pairs(data)


def test_current_boundaries():
    from reconcile_paths import PathMap
    paths = PathMap.load(MAP)
    for name in ('cursors/names.json', 'cursors/themes.json', 'cursors/windows-11/new', 'cursors/mac/new',
                 'cursors/extra/src/arrow.svg', 'cursors/linux/windows/arrow.cur'):
        assert paths.to_os(name) is None
        with pytest.raises(ValueError):
            paths.to_brand('resources/' + name)
    assert paths.to_os('wallpapers/faultline-dark.jpg') == 'resources/backgrounds/faultline-dark.jpg'
    assert paths.derived == {'resources/logo.svg': 'resources/brand/logo.svg',
                             'gh-pages/logo.svg': 'resources/brand/logo.svg'}
