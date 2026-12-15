"""Finish a packed draft using the most recent accepted review."""

import re

import icon_engine as engine
import pack_inputs
import part_new
import polish
import render
import score
import sheet
from polish import GUIDE, read, require

import contract
import pack
import reconcile

STATUS = 'icons/status.json'
PACK = 'pack/manifest.json'
PENDING = render.TRANSITION
TARGETS = (GUIDE, PACK, STATUS)


def check_table(root):
    guide = reconcile.read(root, GUIDE)
    require(guide is not None, f'missing {GUIDE}')
    _, rows, index, _ = part_new.draft_rows(guide)
    records = engine.ownership(root)
    reasons = score.ledger(reconcile.read(root, score.REJECTIONS))
    require(reasons.keys() <= records.keys(), 'rejection for unknown icon')
    expected = {}
    for key, item in records.items():
        if item['status'] == 'draft':
            app = key.startswith('app_') and (root / f'icons/apps/{key[4:]}.svg').is_file()
            expected[key] = (key[4:] if app else key) + '.svg'
    folder = root / 'icons/drafts'
    require(not folder.is_symlink(), 'linked drafts directory')
    for path in sorted(folder.glob('*')):
        key = path.stem
        require(
            path.suffix in ('.json', '.svg') and render.NAME.fullmatch(key + '.svg') and '.' not in key,
            f'invalid draft: {path}',
        )
        require(key not in records, f'ambiguous draft: {key}')
        for suffix in ('.json', '.svg'):
            require(reconcile.read(root, 'icons/drafts/' + key + suffix), f'incomplete draft: {key}')
        expected[key] = key + '.svg'
    for (key, part), i in index.items():
        if part or (key.startswith('+') and (key[1:], False) in index):
            continue
        require(key in expected, f'non-draft: {key}')
        filename = expected.pop(key)
        label = rows[i].split('|')[3].strip()
        # Original drafts keep their request reference until the next rejection.
        if label.startswith('Rejected R'):
            require(key in reasons, f'{key}: missing rejection history')
            expected_label = score.reason_label(reasons[key], len(rows[i].rstrip()) - len(label))
            require(label == expected_label, f'{key}: wrong rejection reason')
        actual = rows[i].split('|')[2].split(' [5: ', 1)[0].strip()
        require(actual in (filename, f'`{filename}`'), f'{key}: expected {filename}')
    if expected:
        raise ValueError('missing draft row: ' + ', '.join(sorted(expected)))


def catalogue_rows(lines, key, app):
    # Pre-rejection snapshots retain the original three-column catalogue.
    headers = ('| Program | Repository | Name | File | The icon shows |',
               '| Program | Repository | The icon shows |') if app else ('| Icon | File | Used for |',)
    heading = '## App icons' if app else '## The set'
    sections = [i for i, line in enumerate(lines) if line.rstrip() == heading]
    require(len(sections) == 1, f'{GUIDE}: expected one {heading} section')
    start = sections[0] + 1
    end = next((i for i in range(start, len(lines)) if lines[i].startswith(('## ', '# '))), len(lines))
    tables = [i for i in range(start, end) if lines[i].rstrip() in headers]
    require(len(tables) == 1, f'{GUIDE}: expected one catalogue table for {key}')
    if not app:
        for line in lines[start:tables[0]]:
            require(not line.lstrip().startswith('|'), f'{GUIDE}: unexpected row before header {line.strip()}')
        separator = lines[tables[0] + 1].strip() if tables[0] + 1 < end else ''
        require(separator == '| --- | --- | --- |', f'{GUIDE}: invalid system separator {separator}')
    extended = app and lines[tables[0]].rstrip() == headers[0]
    for i in range(tables[0] + 2, end):
        if not lines[i].startswith('|'):
            break
        fields = lines[i].rstrip().split('|')
        require(len(fields) == (7 if extended else 5), f'malformed catalogue row at {i + 1}')
        yield i, fields, extended


def check_system_catalogue(root, sources):
    guide = reconcile.read(root, GUIDE)
    require(guide is not None, f'missing {GUIDE}')
    missing = set(sources)
    previous = None
    lines = guide.decode().splitlines()
    for i, fields, _ in catalogue_rows(lines, 'system icons', False):
        label, name, use = (field.strip() for field in fields[1:4])
        if label == '+':
            require(name == previous, f'{GUIDE}: invalid continuation for {name}')
            history = polish.history(name, reconcile.read(root, f'icons/polish/{name}.json'))
            require(history and not history[-1]['failed'] and use == score_note(history[-1]),
                    f'{GUIDE}: incorrect promotion score for {name}')
            previous = None
            continue
        if name.startswith('`') and name.endswith('`'):
            name = name[1:-1]
        require(label and use, f'{GUIDE}: missing name or use for {name} at {i + 1}')
        require(name in missing, f'{GUIDE}: duplicate or unknown system icon {name} at {i + 1}')
        missing.remove(name)
        previous = None if '[failed:' in use or 'contrast fails' in use else name.removesuffix('.svg')
    if missing:
        raise ValueError(f'{GUIDE}: missing system icon rows: {", ".join(sorted(missing))}')
    if sources:
        for line in lines[i+1:]:
            if line.startswith(('## ', '# ')):
                break
            require(not line.lstrip().startswith('|'), f'{GUIDE}: detached system row {line.strip()}')


def catalogue_position(lines, key, source):
    app = source.parent.name == 'apps'
    if app:
        require(key == 'app_' + source.stem, f'inconsistent app key for {source}')
    # Fonts moved into Impossible OS, retaining its public key and drawings.
    matches = []
    for i, fields, extended in catalogue_rows(lines, key, app):
        owner = 'os' if extended and key == 'app_fonts' else source.stem
        cell = fields[2].strip().strip('`')
        if app:
            if fields[1].strip() == '+':
                continue
            cell = cell.casefold()
        if extended:
            name, path = (field.strip().strip('`') for field in fields[3:5])
            if key == name or cell == owner or path == f'icons/apps/{source.name}':
                require((cell, name, path) == (owner, key, f'icons/apps/{source.name}'),
                        f'inconsistent app catalogue row at {i + 1}')
        if cell == (owner if app else source.name):
            matches.append(i)
    require(len(matches) == 1, f'{GUIDE}: expected one catalogue entry for {key}')
    return matches[0] + 1


def clear_verdict(lines, key, source):
    """Retire the previous score and its failure annotations at a status change."""
    i = catalogue_position(lines, key, source)
    lines[i - 1] = re.sub(r' \[failed: [a-z0-9_,]+\](?= *\|$)', '', lines[i - 1])
    if source.parent.name == 'src':
        lines[i - 1] = re.sub(r' Light contrast fails at [0-9]+(?: and [0-9]+)* px(?= *\|$)', '', lines[i - 1])
    while i < len(lines) and lines[i].startswith(f'| + | {key} |'):
        if lines[i].startswith(f'| + | {key} | Score ') or (
                source.parent.name == 'apps' and re.fullmatch(r'\| \| \| \[failed: [a-z0-9_,]+\] \|', lines[i].split(key + ' ', 1)[1].strip())):
            lines.pop(i)
        else:
            break
    return i


def score_note(result):
    count = len(result['score']['points'])
    unit = 'round' if result['round'] == 1 else 'rounds'
    return f'Score {count}/{count} in {result["round"]} {unit}, attempt {result["attempt"]}'


def catalogue(guide, key, source, result):
    polish.annotated(guide, key, filename=source.name)
    before, rows, index, tail = part_new.draft_rows(guide)
    del rows[index[key, False]]
    lines = (before + part_new.HEADER + ''.join(rows) + tail).splitlines(keepends=True)
    i = clear_verdict(lines, key, source)
    note = f'| + | {key} | {score_note(result)} |\n'
    if lines[i - 1].count('|') == 6:
        note = note.rstrip() + ' | |\n'
    require(len(note.rstrip()) <= 120, 'score row too long')
    lines.insert(i, note)
    return ''.join(lines).encode()


def accepted(key, raw, spec):
    rounds = polish.history(key, raw)
    reasons = score.reasons(key, read(score.REJECTIONS))
    extra = score.rejection_points(reasons)
    if not rounds or any(rounds[-1]['score']['points'].get(k) != v for k, v in extra.items()):
        raise ValueError('pending: ' + ', '.join((*score.JUDGED, *extra)))
    result = rounds[-1]
    require(not result['failed'], 'failed: ' + ', '.join(result['failed']))
    inputs = score.snapshot(key, spec)
    _, report = score.compute(key, spec, *inputs)
    require(render.digest(report) == result['score_sha256'], 'stale score, renew polish evidence')
    views = sheet.sources(engine.ROOT, key, spec)
    pixels = bytearray()
    png, _ = sheet.compute(key, spec, views, subject_pixels=pixels)
    require(
        render.digest(png) == result['sheet_sha256'] and render.digest(pixels) == result['subject'],
        'stale sheet, renew polish evidence',
    )
    return result, inputs, views


def recover(key, marker, targets=TARGETS, operation='promote'):
    journal = engine.parse(marker, PENDING)
    checksum = journal.pop('checksum', None)
    require(checksum == render.digest(engine.encode(journal)), 'damaged promotion journal')
    require(journal['key'] == key, f'resume promotion of {journal["key"]} first')
    require(journal.get('operation', 'promote') == operation, 'resume the interrupted operation first')
    before = {k: journal['before'][k].encode() if journal['before'][k] is not None else None for k in targets}
    current = {k: read(k) for k in targets}
    for k, data in current.items():
        require(
            data == before[k] or (data and render.digest(data) == journal['after'][k]),
            f'conflict: edited {k} during promotion',
        )
    for k in reversed(targets):
        engine.publish(k, current[k], before[k])
    engine.publish(PENDING, marker, None)


def pack_state(root, targets=TARGETS):
    # Include new, deleted and replaced inputs outside the icon score inventory.
    state = {}
    for name in pack_inputs.INPUTS:
        base = root / name
        require(not base.is_symlink(), f'linked pack input: {name}')
        for path in base.rglob('*') if base.is_dir() else (base,):
            relative = path.relative_to(root).as_posix()
            require(not path.is_symlink(), f'linked pack input: {relative}')
            if not path.is_dir() and relative not in targets:
                state[relative] = render.digest(reconcile.read(root, relative))
    return state


def manifest(key, mode, previous, status, snapshot, prior):
    root = engine.ROOT
    cache = pack.FrameCache(root, pack.publish)
    outputs = pack.outputs(root, cache, snapshot=snapshot, status=status, verify_windows=pack.WINDOWS_EXPORTS)
    proposed = outputs.pop(root / PACK)
    for path, data in outputs.items():
        relative = path.relative_to(root).as_posix()
        require(read(relative) == data, f'stale {relative}, run python3 tools/pack.py build')
    # Verify the previous pack by reversing only the proposed status in memory.
    manifest = engine.parse(proposed, PACK)
    (entry,) = [a for a in manifest['assets'] if a['kind'] == 'icon' and a['name'] == key]
    require(entry['status'] == mode, 'incorrect promoted status')
    entry['status'] = previous
    require(engine.encode(manifest) == prior, 'stale manifest, run python3 tools/pack.py build')
    return proposed


def publish(key, before, after, baseline, verify, operation='promote'):
    targets = tuple(before)
    journal = {
        'key': key,
        'operation': operation,
        'before': {k: v.decode() if v is not None else None for k, v in before.items()},
        'after': {k: render.digest(v) for k, v in after.items()},
    }
    journal['checksum'] = render.digest(engine.encode(journal))
    marker = engine.encode(journal)
    engine.publish(PENDING, None, marker)
    try:
        for k in targets:
            engine.publish(k, before[k], after[k])
        require(pack_state(engine.ROOT, targets) == baseline, 'pack inputs changed')
        check_table(engine.ROOT)
        require(all(read(k) == v for k, v in after.items()), 'publication conflict')
        verify()
    except (OSError, ValueError):
        recover(key, marker, targets, operation)
        raise
    engine.publish(PENDING, marker, None)


def finish(key, snapshot):
    root = engine.ROOT
    spec, _ = snapshot
    marker = read(PENDING)
    if marker is not None:
        recover(key, marker)
    before = {k: read(k) for k in TARGETS}
    status = engine.parse(before[STATUS], STATUS)
    require(key in status, f'{key}: prepare a packed draft with native drawings first')
    require(status[key]['status'] == 'draft', f'{key}: promotion requires a draft')
    history = f'icons/polish/{key}.json'
    raw = read(history)
    result, inputs, views = accepted(key, raw, spec)
    baseline = pack_state(root)
    check_table(root)
    guide = catalogue(before[GUIDE], key, inputs[1][key], result)
    mode = 'generated' if inputs[0].get(f'icons/defs/{key}.json') is not None else 'hand-authored'
    status[key]['status'] = mode
    proposed = manifest(key, mode, 'draft', status, snapshot, before[PACK])
    after = {STATUS: engine.encode(status), GUIDE: guide, PACK: proposed}
    require(
        inputs[0][STATUS] == before[STATUS]
        and score.snapshot(key, spec) == inputs
        and sheet.sources(root, key, spec) == views
        and read(history) == raw,
        'promotion inputs changed',
    )

    def verify():
        require(
            read(history) == raw
            and all(read(k) == v for files in (inputs[0], views[0]) for k, v in files.items() if k != STATUS),
            'promotion inputs changed',
        )

    publish(key, before, after, baseline, verify)
    print(f'{key}: {mode}, round {result["round"]}')


def run(key):
    require(render.NAME.fullmatch(key + '.svg') and '.' not in key, f'invalid icon name: {key}')
    with render.render_lock(resume=True):
        render.checked(engine.ROOT / 'build/contract.lock')
        with contract.pinned(engine.ROOT) as snapshot:
            finish(key, snapshot)
