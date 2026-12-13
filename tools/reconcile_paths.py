"""Importable resource pairs and separate document rules for OS reconciliation."""
import json
import re
from pathlib import Path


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
        self.protected = set(data['protect_deletion'])
        self.pairs = [(key, value, group == 'trees') for group in ('trees', 'files')
                      for key, value in data[group].items()]
        disjoint([self.document['brand'], *self.local_only, *(a for a, _, _ in self.pairs)])
        disjoint([self.document['os'], *(b for _, b, _ in self.pairs)])
        for brand, os_path, _ in self.pairs:
            if not os_path.startswith('resources/') or brand.split('/')[0] not in (
                    'icons', 'identity', 'wallpapers', 'cursors'):
                raise ValueError(f'expected an art pair: {brand}, {os_path}')
        for name in self.protected:
            if self.to_os(name) is None:
                raise ValueError(f'protected path outside map: {name}')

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
        return self.translate(name, reverse=True)

    def to_os(self, name):
        return self.translate(name, reverse=False)

    def protected_change(self, name, local, incoming):
        """A licence disagreement needs explicit resolution, including a deletion."""
        if name in self.protected and local != incoming:
            return name
        return None

    def engine(self, text):
        """Only the engine paragraph in the mixed OS section belongs in manual review."""
        rule = self.document['manual']
        sections = re.split(r'^## ', text.replace('\r\n', '\n'), flags=re.M)[1:]
        bodies = [section.partition('\n')[2] for section in sections if section.partition('\n')[0] == rule['heading']]
        if len(bodies) != 1:
            raise ValueError('missing or ambiguous OS icon engine heading')
        matches = [block.strip() for block in re.split(r'\n(?=- |[ \t]*\n)', bodies[0].strip())
                   if block.strip().startswith(rule['paragraph'])]
        if len(matches) != 1:
            raise ValueError('missing or ambiguous OS icon engine paragraph')
        return matches[0]
