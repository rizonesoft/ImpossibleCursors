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


def covered(alpha, first, last, beside):
    """The pixels outside of the field from FIRST to LAST, but less than BESIDE away from it, that are not clear."""
    def away(v): return max(first - v - 1, v - last)
    near = [v for v in range(alpha.width) if away(v) < beside - .01]
    return [(x, y, alpha.getpixel((x, y))) for x in near for y in near if max(away(x), away(y)) > -.01 and alpha.getpixel((x, y))]
