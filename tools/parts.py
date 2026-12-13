"""Compose Brand's trusted drawing functions in painter order on a 48 unit canvas.

Use compose('inbox', Part('folder'), Part('badge')). Each occurrence owns
its gradient and clip IDs. Definitions select registered parts by name only.
"""
import math
from pathlib import Path
import re
import runpy

_ROOT = Path(__file__).resolve().parents[1] / 'parts'
_LIBRARY = {name: runpy.run_path(str(_ROOT / f'{name}.py'))
            for name in ('monitor', 'folder', 'document', 'drive', 'bin', 'badge', 'glyph')}
_HEADER = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48" width="48" height="48">'


def _stem(name):
    if not isinstance(name, str) or not re.fullmatch(r'[a-z0-9]+(?:_[a-z0-9]+)*', name):
        raise ValueError(f'invalid icon name: {name!r}')
    return name


def _valid(value, rule):
    if rule is bool:
        return type(value) is bool
    if isinstance(rule, tuple):
        return (type(value) in (int, float) and rule[0] <= value <= rule[1]
                and math.isfinite(value))
    return type(value) is str and value in rule


class Part:
    """One validated occurrence. Rules are bool, inclusive numeric bounds or choices."""

    def __init__(self, name, **params):
        if not isinstance(name, str) or name not in _LIBRARY:
            raise ValueError(f'unknown part: {name!r}')
        module = _LIBRARY[name]
        for key, value in params.items():
            if key not in module['PARAMS']:
                raise ValueError(f'{name}: unknown parameter {key}')
            if not _valid(value, module['PARAMS'][key]):
                raise ValueError(f'{name}: invalid {key}={value!r}')
        self.name = name
        self._params = params

    def _draw(self, prefix):
        return _LIBRARY[self.name]['draw'](prefix, **self._params)

    def fragment(self, name, index):
        """Return the definitions and visible markup for an occurrence."""
        if type(index) is not int or index < 0:
            raise ValueError('expected a nonnegative occurrence index')
        return self._draw(f'{_stem(name)}-p{index}')


def _svg(defs, body):
    header = f'<defs>{defs}</defs>\n' if defs else ''
    return f'{_HEADER}\n{header}{body}\n</svg>\n'


def compose(name, *parts):
    if not parts or not all(isinstance(part, Part) for part in parts):
        raise ValueError('expected one or more parts')
    defs, bodies = zip(*(part.fragment(name, i) for i, part in enumerate(parts)))
    return _svg(''.join(defs), '\n'.join(bodies))


class FilledBin(Part):
    """Insert a trusted paper function returning (clips, pile, mouth) for its prefix."""

    def __init__(self, paper):
        super().__init__('bin')
        if not callable(paper):
            raise ValueError('expected a paper drawing function')
        self._paper = paper

    def _draw(self, prefix):
        clips, pile, mouth = self._paper(prefix)
        return _LIBRARY['bin']['filled'](prefix, clips, pile, mouth)
