"""Pack paths shared by verification and staged change detection, without renderer imports."""
# Alias map reviewed at 7fb01f6, independent of the editable catalogue.
CURSOR_ALIASES = '790557d45e979b3b67bd310dd89e44e03b70a6f0fb7dab05fa0bd2eac1f50f05'
DIRECTORIES = ('icons', 'identity', 'contract', 'pack', 'cursors', 'wallpapers', 'design')
FILES = ('CREDITS.md', 'defaults.json', 'LICENSE', 'palette.json')
INPUTS = DIRECTORIES + FILES


def category(name, record):
    value = record.get('category')
    if value not in ('folder', 'drive', 'file', 'system', 'app'):
        raise ValueError(f'icons/status.json: {name}: missing or invalid category')
    if name.startswith('app_') and value != 'app':
        raise ValueError(f'icons/status.json: {name}: application category must be app')
    return value
