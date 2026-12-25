"""Pack paths shared by verification and staged change detection, without renderer imports."""
import json

# Alias map reviewed at 435dd72, independent of the editable catalogue.
CURSOR_ALIASES = '790557d45e979b3b67bd310dd89e44e03b70a6f0fb7dab05fa0bd2eac1f50f05'


def unique_json(file, data):
    def unique(pairs):
        values = dict(pairs)
        if len(values) != len(pairs):
            raise ValueError(f'duplicate field in {file}')
        return values
    return json.loads(data, object_pairs_hook=unique)


def defaults(root):
    defaults = unique_json('defaults.json', (root / 'defaults.json').read_bytes())
    if not isinstance(defaults, dict) or defaults.keys() != {'cursor_theme'}:
        raise ValueError('defaults.json must contain only cursor_theme')
    return defaults


DIRECTORIES = ('contract', 'pack', 'cursors', 'design')
FILES = ('CREDITS.md', 'catalogue.json', 'defaults.json', 'LICENSE', 'palette.json')
INPUTS = DIRECTORIES + FILES
# What tools/release.py archives, tools/limits.py weighs and tools/check.py takes from the index.
ALWAYS = ('contract', 'cursors', 'pack/manifest.json', *FILES)
# The sets that are drawn here, each with its review. The other tools read them from this list, so that a set cannot be
# taken out of cursors/themes.json and out of every check in one step.
REVIEWS = {'windows-11': 'docs/reviews/05-cursors/D05-T01-s6.md', 'mac': 'docs/reviews/05-cursors/D05-T01-s7.md',
           'desktop': 'docs/reviews/01-cursors/D01-T01-s5.md'}


def theme_files(theme):
    """The source, the evidence and the review of a cursor theme that is drawn here."""
    return [f'design/cursors-{theme}.json', f'docs/quality/{theme}.md', f'docs/quality/{theme}.csv', REVIEWS[theme]]


def shipped(themes=REVIEWS):
    """The files and folders that a release holds."""
    return [*ALWAYS, *(name for theme in themes for name in theme_files(theme))]
