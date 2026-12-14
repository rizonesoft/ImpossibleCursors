"""Return finished artwork to draft and preserve every operator reason."""

from datetime import UTC, datetime

import icon_engine as engine
import part_new
import polish
import promote
import render
import score
from polish import GUIDE, read, require
from promote import PACK, STATUS
from score import REJECTIONS

import contract


def guide_row(data, key, source, values):
    lines = data.decode().splitlines(keepends=True)
    index = promote.catalogue_position(lines, key, source)
    if index < len(lines) and lines[index].startswith(f'| + | {key} | Score '):
        lines.pop(index)
    before, rows, ids, tail = part_new.draft_rows(''.join(lines).encode())
    require((key, False) not in ids, f'duplicate draft: {key}')
    day = datetime.now(UTC).date().isoformat()
    template = f'| {key} | `{source.name}` | {{}} | {day} |'
    row = template.format(score.reason_label(values, len(template.format(''))))
    require(len(row) <= 120, 'draft row too long')
    return (before + part_new.HEADER + ''.join(rows) + row + '\n' + tail).encode()


def apply(key, reason, snapshot):
    root = engine.ROOT
    report = f'build/icons/{key}.score.json'
    targets = (REJECTIONS, *promote.TARGETS, report)
    operation = 'reject ' + render.digest(reason.encode())
    marker = read(promote.PENDING)
    if marker is not None:
        promote.recover(key, marker, targets, operation)
    before = {k: read(k) for k in targets}
    status = engine.ownership(root)
    previous = status.get(key, {}).get('status')
    require(previous in ('generated', 'hand-authored'), f'{key}: reject requires a finished icon')
    baseline = promote.pack_state(root, targets)
    promote.check_table(root)
    ledger = score.ledger(before[REJECTIONS])
    values = ledger.setdefault(key, [])
    rounds = polish.history(key, read(f'icons/polish/{key}.json'))
    if rounds:
        last = rounds[-1]
        require(not last['failed'] and last['score']['rejections'] == values, 'rejection history changed')
    values.append(reason)
    inputs = score.snapshot(key, snapshot[0])
    files, families, roles = inputs
    require(
        files[STATUS] == before[STATUS] and files[REJECTIONS] == before[REJECTIONS], 'rejection inputs changed'
    )
    guide = guide_row(before[GUIDE], key, families[key], values)
    status[key]['status'] = 'draft'
    manifest = promote.manifest(key, 'draft', previous, status, snapshot, before[PACK])
    after = {REJECTIONS: engine.encode(ledger), GUIDE: guide, PACK: manifest, STATUS: engine.encode(status)}
    proposed = {**files, STATUS: after[STATUS], REJECTIONS: after[REJECTIONS]}
    _, after[report] = score.compute(key, snapshot[0], proposed, families, roles)
    require(score.snapshot(key, snapshot[0]) == inputs, 'rejection inputs changed')

    def verify():
        require(score.snapshot(key, snapshot[0]) == (proposed, families, roles), 'rejection inputs changed')

    promote.publish(key, before, after, baseline, verify, operation)
    print(f'{key}: draft, rejection_{len(values)} pending')


def run(key, reason):
    require(render.NAME.fullmatch(key + '.svg') and '.' not in key, f'invalid icon name: {key}')
    require(reason.strip() and reason.isprintable(), 'expected a printable, nonblank reason')
    part_new.require_checkout('reject icons in Impossible Brand')
    with render.render_lock(resume=True):
        render.checked(engine.ROOT / 'build/contract.lock')
        with contract.pinned(engine.ROOT) as snapshot:
            apply(key, reason, snapshot)
