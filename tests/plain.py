"""The colours of a drawing in plain numbers, worked out apart from tools/palette.py and tools/xcursor.py."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def plain(text, src):
    """TEXT of a drawing in SRC, as its set shows it: the inverse of the fill is the edge, and the other way round."""
    info = json.loads((src / 'hotspots.json').read_bytes())
    colours = {name: entry['light'] for name, entry in json.loads((ROOT / 'palette.json').read_bytes())['roles'].items()}
    if 'fill' in info:
        colours |= {'cursor.fill': info['fill'], 'cursor.edge': info['edge'],
                    'cursor.fill.inverse': info['edge'], 'cursor.edge.inverse': info['fill']}
    return re.sub(r'palette:([a-z0-9.-]+)', lambda m: colours[m[1]], text)
