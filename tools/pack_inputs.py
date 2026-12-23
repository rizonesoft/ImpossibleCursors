"""Pack paths shared by verification and staged change detection, without renderer imports."""
import json

# Alias map reviewed at 7fb01f6, independent of the editable catalogue.
CURSOR_ALIASES = '790557d45e979b3b67bd310dd89e44e03b70a6f0fb7dab05fa0bd2eac1f50f05'
# Ordered approvals at 642c213 and original JPEG bytes at 18dadaa.
WALLPAPER_STATUS = {
    'silk': 'generated',
    'vesper': 'hand-authored',
    'tideglass': 'hand-authored',
    'faultline': 'hand-authored',
    'strata': 'hand-authored',
}
NEW_PAIRS = ['vesper', 'tideglass', 'faultline', 'strata']
WALLPAPER_HASHES = {
    'wallpapers/silk-light.jpg': '858d9a67c9eee876a19085d0ac74381c9263adff132a3f1477100f7dbae02f69',
    'wallpapers/silk-dark.jpg': 'af8261bf3658fd7cec01a1eb12abe57061b743cd83ad265cb5481cbd75b54c77',
    'wallpapers/vesper-light.jpg': 'd6591e931f8d8e78dad37ec75ede3dc654d495e8f242633e45aab914698f31f7',
    'wallpapers/vesper-dark.jpg': 'dd9096cc8a51b51f5cd340956c80b80a49ea888936c32ef79b4ac31a836a38d4',
    'wallpapers/tideglass-light.jpg': '005b296881b527dbff9c1171ad1d629e2574f15aa83be523d35f342eb00db7aa',
    'wallpapers/tideglass-dark.jpg': '6686c37553112631d28ab90ecdf99a8dcfa3048aa63c31d879a555c874b9a387',
    'wallpapers/faultline-light.jpg': 'cd3bd52479a04c564573280a70d9168447aa3d1979ec7b85a8d4eec012931f0b',
    'wallpapers/faultline-dark.jpg': 'a01c570953f27ab014c1bbfc5a7aa990f3898b46ea184bbc890202f8565cf5d7',
    'wallpapers/strata-light.jpg': '4d4f190405a4d2d0f47ac474c1ba190e44975b6c75f6e8fbbc1c8852121ae937',
    'wallpapers/strata-dark.jpg': '05e15cafd1a6aeec7b802488ffc2125e9ffcfd2885f6f2b5f2f1bd819f8c1b47',
}


def unique_json(file, data):
    def unique(pairs):
        values = dict(pairs)
        if len(values) != len(pairs):
            raise ValueError(f'duplicate field in {file}')
        return values
    return json.loads(data, object_pairs_hook=unique)


def defaults(root):
    defaults = unique_json('defaults.json', (root / 'defaults.json').read_bytes())
    if not isinstance(defaults, dict) or defaults.keys() != {'wallpaper', 'cursor_theme'}:
        raise ValueError('defaults.json must contain only wallpaper and cursor_theme')
    return defaults


MAX_JPEG_BYTES = 32 * 1024 * 1024
WALLPAPER_DATE = '2026-12-10'


def check_wallpapers(catalogue, archived=None):
    if archived is None:
        archived = WALLPAPER_DATE, WALLPAPER_STATUS, NEW_PAIRS, WALLPAPER_HASHES
    date, status, additions, hashes = archived
    files = [f'wallpapers/{pair}-{mode}.jpg' for pair in status for mode in ('light', 'dark')]
    if not files or list(hashes) != files:
        raise ValueError('inconsistent wallpaper approval paths')
    expected = {'set': 'wallpapers', 'approved': date, 'board': 'README.md#wallpapers',
                'pairs': list(status), 'new_pairs': additions, 'status': status, 'files': files}
    for key, value in expected.items():
        if not isinstance(catalogue, dict) or catalogue.get(key) != value:
            raise ValueError(f'design/wallpapers.json: {key} differs from approved selection')
    selection = catalogue.get('default', 'silk')
    if selection not in catalogue['pairs']:
        raise ValueError(f'design/wallpapers.json: unknown default wallpaper {selection!r}')
    return hashes, selection


DIRECTORIES = ('icons', 'identity', 'contract', 'pack', 'cursors', 'wallpapers', 'design')
FILES = ('CREDITS.md', 'defaults.json', 'LICENSE', 'palette.json')
INPUTS = DIRECTORIES + FILES

# What tools/release.py archives, tools/limits.py weighs and tools/check.py takes from the index.
ALWAYS = ('defaults.json', 'design/wallpapers.json', 'wallpapers', 'cursors', 'pack/manifest.json', 'LICENSE')
# Since the pack holds every icon.
WHOLE = ('icons', 'identity', 'contract', 'palette.json', 'pack/identity.json', 'design/apps.json', 'design/system-icons.json')
CREDITS = 'CREDITS.md'  # since the cursors of Linux
REVIEWS = {'windows-11': 'docs/reviews/05-cursors/D05-T01-s6.md', 'mac': 'docs/reviews/05-cursors/D05-T01-s7.md'}


def theme_files(theme):
    """The source, the evidence and the review of a cursor theme that is drawn here."""
    return [f'design/cursors-{theme}.json', f'docs/quality/{theme}.md', f'docs/quality/{theme}.csv', REVIEWS[theme]]


def shipped():
    """The files and folders that a release of today holds."""
    return [*ALWAYS, *WHOLE, CREDITS, *(name for theme in REVIEWS for name in theme_files(theme))]


def category(name, record):
    value = record.get('category')
    if value not in ('folder', 'drive', 'file', 'system', 'app'):
        raise ValueError(f'icons/status.json: {name}: missing or invalid category')
    if name.startswith('app_') and value != 'app':
        raise ValueError(f'icons/status.json: {name}: application category must be app')
    return value
