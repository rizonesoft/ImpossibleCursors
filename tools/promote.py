"""Finish a packed draft using the most recent accepted review."""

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
PENDING = 'build/promotion.json'
TARGETS = (GUIDE, PACK, STATUS)


def check_table(root):
    guide = reconcile.read(root, GUIDE)
    require(guide is not None, f'missing {GUIDE}')
    _, rows, index, _ = part_new.draft_rows(guide)
    records = engine.ownership(root)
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
        actual = rows[i].split('|')[2].split(' [5: ', 1)[0].strip()
        require(actual in (filename, f'`{filename}`'), f'{key}: expected {filename}')
    if expected:
        raise ValueError('missing draft row: ' + ', '.join(sorted(expected)))


def catalogue(guide, key, source, result):
    polish.annotated(guide, key, filename=source.name)
    before, rows, index, tail = part_new.draft_rows(guide)
    del rows[index[key, False]]
    lines = (before + part_new.HEADER + ''.join(rows) + tail).splitlines(keepends=True)
    app = source.parent.name == 'apps'
    header = '| Program | Repository | The icon shows |' if app else '| Icon | File | Used for |'
    heading = '## App icons' if app else '## The set'
    sections = [i for i, line in enumerate(lines) if line.rstrip() == heading]
    require(len(sections) == 1, f'{GUIDE}: expected one {heading} section')
    start = sections[0] + 1
    end = next((i for i in range(start, len(lines)) if lines[i].startswith(('## ', '# '))), len(lines))
    tables = [i for i in range(start, end) if lines[i].rstrip() == header]
    require(len(tables) == 1, f'{GUIDE}: expected one catalogue table for {key}')
    matches = []
    for i in range(tables[0] + 2, end):
        if not lines[i].startswith('|'):
            break
        fields = lines[i].rstrip().split('|')
        require(len(fields) == 5, f'malformed catalogue row at {i + 1}')
        cell = fields[2].strip().strip('`')
        if app:
            cell = cell.casefold()
        if cell == (source.stem if app else source.name):
            matches.append(i)
    require(len(matches) == 1, f'{GUIDE}: expected one catalogue entry for {key}')
    i = matches[0] + 1
    count = len(polish.POINTS)
    unit = 'round' if result['round'] == 1 else 'rounds'
    note = f'| + | {key} | Score {count}/{count} in {result["round"]} {unit}, attempt {result["attempt"]} |\n'
    require(len(note.rstrip()) <= 120, 'score row too long')
    if i < len(lines) and lines[i].startswith(f'| + | {key} | Score '):
        lines[i] = note
    else:
        lines.insert(i, note)
    return ''.join(lines).encode()


def accepted(key, raw, spec):
    rounds = polish.history(key, raw)
    if not rounds:
        raise ValueError('pending: ' + ', '.join(score.JUDGED))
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


def recover(key, marker):
    journal = engine.parse(marker, PENDING)
    checksum = journal.pop('checksum', None)
    require(checksum == render.digest(engine.encode(journal)), 'damaged promotion journal')
    require(journal['key'] == key, f'resume promotion of {journal["key"]} first')
    before = {k: journal['before'][k].encode() for k in TARGETS}
    current = {k: read(k) for k in TARGETS}
    for k, data in current.items():
        require(
            data == before[k] or (data and render.digest(data) == journal['after'][k]),
            f'conflict: edited {k} during promotion',
        )
    for k in reversed(TARGETS):
        engine.publish(k, current[k], before[k])
    engine.publish(PENDING, marker, None)


def pack_state(root):
    # Include new, deleted and replaced inputs outside the icon score inventory.
    state = {}
    for name in pack_inputs.INPUTS:
        base = root / name
        require(not base.is_symlink(), f'linked pack input: {name}')
        for path in base.rglob('*') if base.is_dir() else (base,):
            relative = path.relative_to(root).as_posix()
            require(not path.is_symlink(), f'linked pack input: {relative}')
            if not path.is_dir() and relative not in TARGETS:
                state[relative] = render.digest(reconcile.read(root, relative))
    return state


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
    cache = pack.FrameCache(root, pack.publish)
    outputs = pack.outputs(root, cache, snapshot=snapshot, status=status)
    proposed = outputs.pop(root / PACK)
    for path, data in outputs.items():
        relative = path.relative_to(root).as_posix()
        require(read(relative) == data, f'stale {relative}, run python3 tools/pack.py build')
    # Verify the previous pack by reversing only the proposed status in memory.
    manifest = engine.parse(proposed, PACK)
    (entry,) = [a for a in manifest['assets'] if a['kind'] == 'icon' and a['name'] == key]
    require(entry['status'] == mode, 'incorrect promoted status')
    entry['status'] = 'draft'
    require(engine.encode(manifest) == before[PACK], 'stale manifest, run python3 tools/pack.py build')
    after = {STATUS: engine.encode(status), GUIDE: guide, PACK: proposed}
    require(
        inputs[0][STATUS] == before[STATUS]
        and score.snapshot(key, spec) == inputs
        and sheet.sources(root, key, spec) == views
        and read(history) == raw,
        'promotion inputs changed',
    )
    journal = {
        'key': key,
        'before': {k: v.decode() for k, v in before.items()},
        'after': {k: render.digest(v) for k, v in after.items()},
    }
    journal['checksum'] = render.digest(engine.encode(journal))
    marker = engine.encode(journal)
    engine.publish(PENDING, None, marker)
    try:
        for k in TARGETS:
            engine.publish(k, before[k], after[k])
        require(pack_state(root) == baseline, 'pack inputs changed')
        check_table(root)
        require(all(read(k) == v for k, v in after.items()), 'publication conflict')
        require(
            read(history) == raw
            and all(read(k) == v for files in (inputs[0], views[0]) for k, v in files.items() if k != STATUS),
            'promotion inputs changed',
        )
    except (OSError, ValueError):
        recover(key, marker)
        raise
    engine.publish(PENDING, marker, None)
    print(f'{key}: {mode}, round {result["round"]}')


def run(key):
    require(render.NAME.fullmatch(key + '.svg') and '.' not in key, f'invalid icon name: {key}')
    with render.render_lock():
        render.checked(engine.ROOT / 'build/contract.lock')
        with contract.pinned(engine.ROOT) as snapshot:
            finish(key, snapshot)
