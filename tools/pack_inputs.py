"""Pack paths shared by verification and staged change detection, without renderer imports."""
DIRECTORIES = ('icons', 'identity', 'contract', 'pack', 'cursors', 'wallpapers', 'design')
FILES = ('defaults.json', 'LICENSE', 'palette.json')
INPUTS = DIRECTORIES + FILES


def category(name, record):
    value = record.get('category')
    if value not in ('folder', 'drive', 'file', 'system', 'app'):
        raise ValueError(f'icons/status.json: {name}: missing or invalid category')
    if name.startswith('app_') and value != 'app':
        raise ValueError(f'icons/status.json: {name}: application category must be app')
    return value
