"""Importable resource pairs and separate document rules for OS reconciliation."""
import json
from pathlib import Path

from markdown_it import MarkdownIt


def unique(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError(f'duplicate mapping: {key}')
        result[key] = value
    return result


def checked(name):
    if not isinstance(name, str) or '\\' in name or '\0' in name or any(
            part in ('', '.', '..', '.git') for part in name.split('/')):
        raise ValueError(f'invalid repository path: {name!r}')
    return name


def disjoint(names):
    seen = set()
    for name in sorted(checked(name) for name in names):
        if name in seen or any(str(parent) in seen for parent in Path(name).parents):
            raise ValueError(f'overlapping mapping: {name}')
        seen.add(name)


class PathMap:
    @classmethod
    def load(cls, path):
        return cls(json.loads(Path(path).read_bytes(), object_pairs_hook=unique))

    def __init__(self, data):
        self.seed = data['os_seed']
        self.document = data['document']
        self.local_only = set(data['local_only'])
        self.derived = data['derived']
        disjoint(data['local_only'])
        self.protected = set(data['protect_deletion'])
        self.pairs = [(key, value, group == 'trees') for group in ('trees', 'files')
                      for key, value in data[group].items()]
        disjoint([self.document['brand'], *(a for a, _, _ in self.pairs)])
        disjoint([self.document['os'], *self.derived, *(b for _, b, _ in self.pairs)])
        for brand, os_path, _ in self.pairs:
            roots = ('resources/icons/src', 'resources/icons/color', 'resources/brand',
                     'resources/cursors', 'resources/logo', 'resources/backgrounds')
            if (not any(os_path == root or os_path.startswith(root + '/') for root in roots)
                    or brand.split('/')[0] not in ('icons', 'identity', 'wallpapers', 'cursors')
                    or self.excluded(brand)):
                raise ValueError(f'expected an art pair: {brand}, {os_path}')
        for name in self.protected:
            if self.to_os(name) is None:
                raise ValueError(f'protected path outside map: {name}')

    def excluded(self, name):
        # Only loose cursor files have counterparts in the OS seed.
        if name.startswith('cursors/') and name.count('/') > 1:
            return True
        return any(name == local or name.startswith(local + '/') for local in self.local_only)

    def translate(self, name, *, reverse):
        checked(name)
        for brand, os_path, tree in self.pairs:
            source, target = (os_path, brand) if reverse else (brand, os_path)
            if tree and name.startswith(source + '/'):
                return target + name[len(source):]
            if not tree and name == source:
                return target
            if name == source or name.startswith(source + '/') or source.startswith(name + '/'):
                raise ValueError(f'file and tree collision: {name}')
        if reverse and name.startswith('resources/brand/'):
            raise ValueError(f'unmapped OS art: {name}')
        return None

    def to_brand(self, name):
        result = self.translate(name, reverse=True)
        if result and self.excluded(result):
            raise ValueError(f'OS path collides with local art: {name}')
        return result

    def to_os(self, name):
        return None if self.excluded(checked(name)) else self.translate(name, reverse=False)

    def protected_change(self, name, local, incoming):
        """A licence disagreement needs explicit resolution, including a deletion."""
        if name in self.protected and local != incoming:
            return name
        return None

    def engine(self, text):
        """Only the engine paragraph in the mixed OS section belongs in manual review."""
        rule = self.document['manual']
        tokens = MarkdownIt().parse(text)
        lines = text.splitlines()
        inside = False
        count = 0
        matches = []
        for i, token in enumerate(tokens):
            if token.type == 'heading_open' and token.level == 0 and token.tag in ('h1', 'h2'):
                inside = token.tag == 'h2' and tokens[i + 1].content == rule['heading']
                count += inside
            if inside and token.type == 'list_item_open' and token.level == 1:
                start, end = token.map
                item = '\n'.join(lines[start:end]).strip()
                if item.startswith(rule['paragraph']):
                    matches.append(item)
        if count != 1 or len(matches) != 1:
            raise ValueError('missing or ambiguous OS icon engine paragraph')
        return matches[0]
