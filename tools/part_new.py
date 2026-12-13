"""Create a registered, reusable draft part in the Brand checkout."""
from datetime import datetime, timezone
from pathlib import Path
import re
import runpy

import contract
import draft
import palette
import reconcile
import render
import validate

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = 'parts/registry.json'
GUIDE = 'docs/icons.md'
PENDING = 'build/part-new.json'
HEADER = """### Drafts awaiting polish

| Icon | File | Needed by | Drafted |
| --- | --- | --- | --- |
"""
TEMPLATE = 'tools/part_template.py'


def read(path):
    return reconcile.read(ROOT, path)


def table(data, name, reference, day):
    text = data.decode()
    if text.count(HEADER) != 1 or text.count('### Drafts awaiting polish') != 1:
        raise ValueError(f'{GUIDE}: expected one drafts table')
    before, rest = text.split(HEADER)
    rows, tail = [], rest.splitlines(keepends=True)
    while tail and tail[0].strip():
        line = tail.pop(0)
        fields = [value.strip() for value in line.strip().split('|')]
        if len(fields) != 6 or fields[0] or fields[-1] or not all(fields[1:-1]):
            raise ValueError(f'{GUIDE}: malformed drafts row')
        if fields[1].strip('`') == name and fields[2].strip('`') == 'part':
            raise ValueError(f'{GUIDE}: part {name} already listed')
        rows.append(line)
    if ''.join(tail).lstrip().startswith('|'):
        raise ValueError(f'{GUIDE}: split drafts table')
    row = f'| {name} | part | {reference} | {day} |'
    if (len(row) > 120 or not reference.strip() or reference != reference.strip()
            or not reference.isprintable() or any(c in reference for c in '|\\\u2013\u2014')):
        raise ValueError('invalid name or --needed-by for a single Markdown row')
    return (before + HEADER + ''.join(rows) + row + '\n' + ''.join(tail)).encode()


def check_part(name, library):
    Part, compose = library['Part'], library['compose']
    # Use a neutral destination. The new part can be reused by unrelated icons.
    raw = compose('sample', Part(name)).encode()
    record = dict(status='draft', parts=[dict(name=name)])
    lookup = palette.theme_lookup(roles=palette.read(ROOT / 'palette.json')['roles'])
    palette.transform(raw, lookup, token_theme='light')
    render.checked(ROOT / 'build/contract.lock')
    spec, _ = contract.load(ROOT)
    problems = list(validate.draft('sample', raw, record, spec, lookup, library=library))
    if problems:
        raise ValueError('\n'.join(problems))


def create(name, needed_by):
    from icon_engine import parse
    refusal = 'parts are drawn in Impossible Brand'
    if (Path.cwd() != ROOT or not (ROOT / '.git').is_dir() or (ROOT / '.git').is_symlink()
            or read('tools/brand-revision') != b'$Format:%H$\n'):
        raise ValueError(refusal)
    manifest = read('pack/manifest.json')
    pack = parse(manifest, 'pack/manifest.json') if manifest else {}
    if pack.get('schema') != 1 or not isinstance(pack.get('assets'), list) or not pack['assets']:
        raise ValueError(refusal)
    if not re.fullmatch(r'[a-z0-9]+(?:_[a-z0-9]+)*', name):
        raise ValueError(f'invalid part name: {name}')
    with render.render_lock():
        apply(name, needed_by if needed_by is not None else 'null')


def apply(name, reference):
    from icon_engine import parse, encode
    module = f'parts/{name}.py'
    marker = read(PENDING)
    pending = parse(marker, PENDING) if marker is not None else None
    if pending is not None:
        if (name, reference) != (pending['name'], pending['reference']):
            raise ValueError(f"conflict: resume part new {pending['name']} first")
        for path in (REGISTRY, GUIDE):
            render.checked(ROOT / path)
            with render.anchored(ROOT / path) as target:
                draft.settle(target)
    files = {path: read(path) for path in (module, REGISTRY, GUIDE)}
    if not pending and files[module] is not None:
        raise ValueError(f'part {name} already exists')
    if files[GUIDE] is None:
        raise ValueError(f'{GUIDE}: missing guide')
    if pending:
        for path, data in files.items():
            if (render.digest(data) if data is not None else None) not in (
                    pending['before'][path], pending['after'][path]):
                raise ValueError(f'conflict: edited {path}')
    # Preview the trusted template in an isolated library before any publication.
    library = runpy.run_path(str(render.checked(ROOT / 'tools/parts.py')))
    names = library['available']()
    if not pending and name in names:
        raise ValueError(f'{name} already registered')
    day = pending['day'] if pending else datetime.now(timezone.utc).date().isoformat()
    template = read(TEMPLATE)
    if not template:
        raise ValueError(f'missing {TEMPLATE}')
    outputs = {module: template}
    for path in (REGISTRY, GUIDE):
        if pending and render.digest(files[path]) == pending['after'][path]:
            outputs[path] = files[path]
        elif path == GUIDE:
            outputs[path] = table(files[path], name, reference, day)
        else:
            outputs[path] = encode(sorted(names + [name]))
    after = {k: render.digest(v) for k, v in outputs.items()}
    if not pending:
        before = {k: render.digest(v) if v is not None else None for k, v in files.items()}
        marker = encode(dict(name=name, reference=reference, day=day, before=before, after=after))
    elif after != pending['after']:
        raise ValueError('conflict: part template changed')
    library['_LIBRARY'][name] = runpy.run_path(str(ROOT / TEMPLATE))
    check_part(name, library)
    if read(TEMPLATE) != template:
        raise ValueError('conflict: template changed during validation')
    if not pending:
        draft.publish(ROOT, ROOT / PENDING, marker)
    for path, data in outputs.items():
        if read(path) != files[path]:
            raise ValueError(f'conflict: edited {path}')
        if data != files[path]:
            draft.publish(ROOT, ROOT / path, data, files[path])
    if any(read(k) != v for k, v in outputs.items()):
        raise ValueError('conflict: scaffold changed during publication')
    with render.anchored(ROOT / PENDING) as target:
        reconcile.publish(target, None, marker)
    print(f'created {module} and registered {name} in {GUIDE}')
