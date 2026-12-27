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


def more(root):
    """The pointers that only some sets have: ({name: drawing}, [their sets]). An archive of a version before 1.5 has none."""
    listed = unique_json('catalogue.json', (root / 'catalogue.json').read_bytes()).get('more', {'sets': [], 'names': {}})
    if not isinstance(listed, dict) or listed.keys() != {'sets', 'names'} or not isinstance(listed['sets'], list) or not isinstance(listed['names'], dict):
        raise ValueError('catalogue.json: more names its sets and its names')
    names, sets = listed['names'], listed['sets']
    for alias, drawing in names.items():
        if names.get(drawing) != drawing:
            raise ValueError(f'catalogue.json: {alias} leads to {drawing}, which is no pointer of more')
    if len(set(sets)) != len(sets) or set(sets) - REVIEWS.keys():
        raise ValueError(f'catalogue.json: more is for sets that are drawn here, once each, not {sets}')
    return names, sets


def own_names(root, theme, names):
    """{name: drawing} of one set: NAMES, which every set has, and what `more` in catalogue.json gives it."""
    extra, sets = more(root)
    if twice := extra.keys() & {*names, *names.values()}:
        raise ValueError(f'catalogue.json: more has {sorted(twice)[0]}, which every set has already')
    return names | extra if theme in sets else names


def plasma(root, names):
    """{name: drawing} of the older names that Plasma and programs made with Qt ask for. Every archive for Linux has them as links,
    so that Plasma shows a whole set where one is chosen. They are not among the names that Impossible OS agreed on. NAMES: those of names.json."""
    listed = unique_json('catalogue.json', (root / 'catalogue.json').read_bytes()).get('plasma', {})
    for alias, name in listed.items():
        if alias in names or name not in names:
            raise ValueError(f'catalogue.json: plasma has {alias} for {name}, and it has to be a new name for one that every set has')
    return {alias: names[name] for alias, name in listed.items()}


def loose(root, theme):
    """The pointers of a set for which Windows has no role: a program loads their files itself."""
    extra, sets = more(root)
    return list(dict.fromkeys(extra.values())) if theme in sets else []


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
