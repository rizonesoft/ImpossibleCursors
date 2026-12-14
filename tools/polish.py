"""Record one agent judgement against fresh evidence without modifying the artwork."""

import re
from itertools import chain

import icon_engine as engine
import part_new
import render
import score
import sheet

import contract
import reconcile

CAP = 5
GUIDE = part_new.GUIDE
REJECTIONS = score.REJECTIONS
MECHANICAL = ('grid', 'palette', 'profile', 'native', 'contrast', 'distance')
POINTS = MECHANICAL + score.JUDGED
SUBMISSION = {'round', 'revision', 'judged', 'score_sha256', 'sheet_sha256'}


def read(path):
    return reconcile.read(engine.ROOT, path)


def require(condition, problem):
    if not condition:
        raise ValueError(problem)


def text(value):
    return isinstance(value, str) and value.strip() and value.isprintable()


def digest(value):
    return isinstance(value, str) and re.fullmatch('[a-f0-9]{64}', value)


def check_submission(item, number, extra):
    require(type(item['round']) is int and item['round'] == number, f'expected round {number}')
    require(text(item['revision']), 'missing revision')
    require(digest(item['score_sha256']) and digest(item['sheet_sha256']), 'invalid evidence digest')
    names = (*score.JUDGED, *extra)
    judged = engine.mapping(item['judged'], names)
    for name in names:
        require(name in judged, f'stale or incomplete judgement: {name}')
        point = engine.mapping(judged[name], ('status', 'reason'))
        require(point['status'] in ('pass', 'fail') and text(point['reason']), f'incomplete judgement: {name}')


def failures(report, judged):
    expected = (*MECHANICAL, *judged)
    points = engine.mapping(report['points'], expected)
    require(all(points[k]['status'] == 'pending' for k in judged), 'invalid visual score')
    return sorted(k for k in expected if (judged if k in judged else points)[k]['status'] != 'pass')


def encode(key, rounds):
    return engine.encode({'name': key, 'rounds': rounds, 'checksum': render.digest(engine.encode(rounds))})


def history(key, raw):
    if raw is None:
        return []
    rounds = engine.parse(raw, 'polish history')['rounds']
    require(isinstance(rounds, list) and rounds and raw == encode(key, rounds), 'invalid polish history')
    previous = None
    for row in rounds:
        engine.mapping(row, SUBMISSION | {'attempt', 'subject', 'score', 'failed'})
        new_attempt = previous is None or not previous['failed']
        report = engine.mapping(row['score'])
        reasons = report['rejections']
        require(isinstance(reasons, list) and all(text(v) for v in reasons), 'invalid recorded rejections')
        attempt = len(reasons) + 1
        if previous:
            prior = previous['score']['rejections']
            attempt = previous['attempt'] + int(new_attempt)
            require(
                reasons[: len(prior)] == prior
                and len(reasons) - len(prior) <= int(new_attempt)
                and (not new_attempt or any(row[k] != previous[k] for k in ('score_sha256', 'sheet_sha256'))),
                'invalid attempt history',
            )
        n = 1 if new_attempt else previous['round'] + 1
        require(type(row['attempt']) is int and row['attempt'] == attempt and n <= CAP, 'invalid attempt')
        # Pre-rejection reports carried the reasons but had no extra rubric points.
        extra = score.rejection_points(reasons) if 'rejection_1' in report['points'] else {}
        require(all(report['points'].get(k) == v for k, v in extra.items()), 'invalid recorded rejection')
        check_submission(row, n, extra)
        require(
            digest(row['subject']) and (new_attempt or row['subject'] != previous['subject']),
            'invalid subject history',
        )
        require(
            report['name'] == key
            and render.digest(engine.encode(report)) == row['score_sha256']
            and failures(report, row['judged']) == row['failed'],
            'invalid recorded score',
        )
        previous = row
    return rounds


def annotation_names(failed):
    names = ','.join(failed)
    if len(names) <= 72:
        return names
    codes = ''.join(chr(65 + POINTS.index(name)) for name in failed if name in POINTS)
    extra = ','.join('R' + name[10:] for name in failed if name.startswith('rejection_'))
    compact = ' '.join(filter(None, (codes, extra)))
    return compact if len(compact) <= 72 else 'see polish history'


def annotated(guide, key, failed=None, *, filename=None, alternatives=()):
    """Append failures to File or use an adjacent continuation for a full row."""
    before, rows, index, tail = part_new.draft_rows(guide)
    require((key, False) in index, f'missing draft row: {key}')
    i = index[key, False]
    fields = rows[i].rstrip('\n').split('|')
    marker = ' [5: '
    actual = fields[2].split(marker, 1)[0].strip()
    expected = filename or key + '.svg'
    require(
        any(actual in (name, f'`{name}`') for name in chain((expected,), alternatives)),
        f'{GUIDE}: {key} lists {actual}, expected {expected}',
    )
    continuation = ('+' + key, False)
    if marker in fields[2] or continuation in index:
        require(failed, 'cap reached')
        value = (fields[2] if marker in fields[2] else rows[index[continuation]].split('|')[2]).strip()
        require(
            value.endswith(marker.strip() + ' ' + annotation_names(failed) + ']'), 'conflicting cap annotation'
        )
        return guide
    if not failed:
        return guide
    note = marker + annotation_names(failed) + ']'
    fields[2] = fields[2].rstrip() + note + ' '
    line = '|'.join(fields)
    if len(line) <= 120:
        rows[i] = line + '\n'
    else:
        line = f'| + |{note} | above | {fields[4].strip()} |'
        require(len(line) <= 120, 'draft failure continuation exceeds 120 characters')
        rows.insert(i + 1, line + '\n')
    return (before + part_new.HEADER + ''.join(rows) + tail).encode()


def record(key, spec):
    root = engine.ROOT
    canonical = f'icons/polish/{key}.json'
    prefix = f'build/icons/{key}.'
    mirror = prefix + 'polish.json'
    prior, copy = read(canonical), read(mirror)
    rounds = history(key, prior)
    if copy is not None and copy != prior:
        saved = history(key, copy)
        require(saved == rounds[: len(saved)], 'conflicting polish history')
    guide = read(GUIDE)
    require(guide is not None, 'missing drafts table')
    record = engine.ownership(root).get(key)
    require(record is None or record['status'] == 'draft', 'polish requires a draft')
    rejection = read(REJECTIONS)
    reasons = score.reasons(key, rejection)
    attempt = len(reasons) + 1
    last = rounds[-1] if rounds else None
    recorded = None
    if last:
        past = last['score']['rejections']
        require(reasons[: len(past)] == past, 'rejection history changed')
        new_attempt = not last['failed']
        require(len(reasons) - len(past) <= int(new_attempt), 'invalid attempt transition')
        attempt = last['attempt'] + int(new_attempt)

        # Recover the accepted record before resolving the next drawing.
        capped = last['failed'] and last['round'] == CAP
        if copy != prior or capped or key.startswith('app_'):
            files = engine.mapping(last['score']['inputs'])
            candidates = [f'icons/src/{key}.svg', f'icons/drafts/{key}.svg']
            if key.startswith('app_'):
                candidates.append(f'icons/apps/{key[4:]}.svg')
            matches = [path for path in candidates if digest(files.get(path))]
            require(len(matches) == 1, 'invalid recorded drawing association')
            recorded = matches[0]
        if copy != prior or capped:
            # An application may have moved between draft and native layouts.
            def alternatives():
                if not capped and key.startswith('app_'):
                    live = [p for p in candidates if read(p) is not None]
                    if len(live) == 1:
                        yield live[0].split('/')[-1]

            recovery = annotated(
                guide,
                key,
                last['failed'] if capped else None,
                filename=recorded.split('/')[-1],
                alternatives=alternatives(),
            )

            def unchanged():
                require(read(canonical) == prior and read(GUIDE) == guide, 'polish history or guide changed')

            unchanged()
            if copy != prior:
                engine.publish(mirror, copy, prior)
                try:
                    unchanged()
                except (OSError, ValueError):
                    engine.publish(mirror, prior, copy)
                    raise
                copy = prior
            if capped:
                engine.publish(GUIDE, guide, recovery)
                raise ValueError('cap reached after five rounds')
        if new_attempt:
            last = None
    artifacts = {suffix: read(prefix + suffix) for suffix in ('score.json', 'sheet.png', 'judgement.json')}
    item = engine.mapping(engine.parse(artifacts['judgement.json'], 'judgement'), SUBMISSION)
    if rounds and last is None and past == reasons:
        refusal = 'cap reached after five rounds' if rounds[-1]['round'] == CAP else 'already passed'
        require(any(item.get(k) != rounds[-1][k] for k in ('score_sha256', 'sheet_sha256')), refusal)
    inputs = score.snapshot(key, spec)
    path = inputs[1][key]
    if inputs[0][str(path)] is None:
        raise ValueError(f'missing: {recorded or path}')
    filename = path.name
    annotated(guide, key, filename=filename)
    number = last['round'] + 1 if last else 1
    check_submission(item, number, score.rejection_points(reasons))
    for suffix in ('score.json', 'sheet.png'):
        field = suffix.split('.')[0] + '_sha256'
        require(artifacts[suffix] and item[field] == render.digest(artifacts[suffix]), f'stale {suffix}')
    views = sheet.sources(root, key, spec)
    points, report = score.compute(key, spec, *inputs)
    pixels = bytearray()
    png, _ = sheet.compute(key, spec, views, subject_pixels=pixels)
    for suffix, data in [('score.json', report), ('sheet.png', png)]:
        require(artifacts[suffix] == data, f'stale {suffix}')
    require(all(points[k]['status'] != 'not measured' for k in MECHANICAL), 'incomplete mechanical score')
    subject = render.digest(pixels)
    require(not last or last['subject'] != subject, 'unchanged subject, revise the drawing')
    measured = engine.parse(report)
    failed = failures(measured, item['judged'])
    row = dict(item, score=measured, subject=subject, failed=failed, attempt=attempt)
    data = encode(key, rounds + [row])
    capped = bool(failed) and number == CAP
    update = annotated(guide, key, failed, filename=filename) if capped else guide
    require(
        score.snapshot(key, spec) == inputs
        and sheet.sources(root, key, spec) == views
        and read(GUIDE) == guide
        and read(REJECTIONS) == rejection
        and read(mirror) == copy
        and all(read(prefix + k) == v for k, v in artifacts.items()),
        'polish inputs changed, retry',
    )
    engine.publish(canonical, prior, data)
    engine.publish(mirror, copy, data)
    if capped:
        engine.publish(GUIDE, guide, update)
    outcome = 'capped' if capped else 'revise' if failed else 'pass'
    print(f'{key} round {number}: {outcome}', *failed)


def run(key):
    if not render.NAME.fullmatch(key + '.svg') or '.' in key:
        raise ValueError(f'invalid icon name: {key}')
    with render.render_lock():
        render.checked(engine.ROOT / 'build/contract.lock')
        with contract.pinned(engine.ROOT) as (spec, _pin):
            record(key, spec)
