"""The pack refuses a default theme that it does not hold."""
import json
import sys

from test_os_pack import read, run
from test_os_pack import small as pack_fixture

small = pack_fixture


def test_unknown_defaults(small):
    settings = small / 'defaults.json'
    manifest = small / 'pack/manifest.json'
    original = read(settings)
    invalid = {**original, 'cursor_theme': 'unknown'}
    settings.write_text(json.dumps(invalid))
    matching = {**read(manifest), 'defaults': invalid}
    manifest.write_text(json.dumps(matching, sort_keys=True, indent=2) + '\n')
    before = manifest.read_bytes()
    for action in ('build', 'check'):
        error = run(small, sys.executable, 'tools/pack.py', action, ok=False)
        assert b'unknown cursor_theme: unknown' in error
        assert manifest.read_bytes() == before
