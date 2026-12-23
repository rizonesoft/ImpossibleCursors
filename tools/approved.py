"""Check already selected app families against a pinned Brand revision and the gallery."""
import argparse
import re
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

import gallery
import icon_engine as engine
import os_probe
import polish
import promote
import render
import score

import contract

ROOT = Path(__file__).resolve().parents[1]


def paths(name):
    return [f'icons/apps/{name}{suffix}.svg' for suffix in ('', '.16', '.24')]


def sources(name, listed, expected, current):
    for path in paths(name):
        if not isinstance(listed, list) or listed.count(path) != 1:
            raise ValueError(f'{path}: missing or duplicate design approval')
        if not expected.get(path) or expected[path] != current.get(path):
            raise ValueError(f'{path}: approved source changed')


def export(name, size, drawings, png, fingerprint):
    source = size if size in (16, 24) else 0
    expected = render.convert(shutil.which('rsvg-convert'), drawings[source][1], size)
    if expected != png or render.digest(png) != fingerprint:
        raise ValueError(f'icons/color/{size}/{name}.png: wrong render or fingerprint')


def reports(spec, keys):
    remaining = set(keys)
    for key, data in score.batch(spec, list(keys)):
        if key not in remaining:
            raise ValueError(f'{key}: duplicate or unexpected score')
        remaining.remove(key)
        report = engine.parse(data)
        if report.get("name") != key:
            raise ValueError(f"{key}: wrong score identity")
        yield key, report
    if remaining:
        raise ValueError(f'missing scores: {sorted(remaining)}')


def measured(key, points):
    peers = set(engine.ownership(ROOT)) - {key}
    for name, subjects in (('contrast', (16, 20, 24, 32, 48)), ('distance', peers)):
        required = {f'{ground}/{subject}' for ground in ('light', 'dark') for subject in subjects}
        actual = points[name].get('measurements', {})
        if not required or set(actual) != required:
            raise ValueError(f'{key}: {name} measurement mismatch {sorted(required ^ set(actual))[:3]}')
        margins = []
        for subject, reading in actual.items():
            size = int(subject.split('/')[1]) if name == 'contrast' else 16
            floor = (size**2 + 9)//10 if name == 'contrast' else score.MIN_DISTANCE
            value = reading.get('value')
            if (type(value) is not int or not 0 <= value <= size**2
                    or type(reading.get('threshold')) is not int or reading['threshold'] != floor
                    or reading.get('operator') != '>='
                    or reading.get('status') != ('pass' if value >= floor else 'fail')):
                raise ValueError(f'{key}: invalid {name} reading for {subject}')
            margins.append(value - floor)
        point = points[name]
        threshold = 0 if name == 'contrast' else score.MIN_DISTANCE
        margin = min(margins)
        if (type(point.get('value')) is not int or point['value'] != margin + threshold
                or type(point.get('threshold')) is not int or point['threshold'] != threshold
                or point.get('operator') != '>='
                or point.get('status') != ('pass' if margin >= 0 else 'fail')):
            raise ValueError(f'{key}: inconsistent {name} summary')
    failed = []
    for name in polish.MECHANICAL:
        point = points[name]
        if name not in ('contrast', 'distance'):
            errors = point.get('errors')
            if (not isinstance(errors, list) or type(point.get('value')) is not int
                    or point['value'] != len(errors) or point.get('operator') != '=='
                    or type(point.get('threshold')) is not int or point['threshold'] != 0
                    or point.get('status') != ('fail' if errors else 'pass')):
                raise ValueError(f'{key}: inconsistent {name} error count')
        if point['status'] == 'fail':
            failed.append(name)
    return failed


def committed(ref, path):
    data = os_probe.show(ROOT, f'{ref}:{path}', None)
    if data is None:
        raise ValueError(f'{path}: missing at {ref}')
    return data


def packed(ref, path):
    data = gallery.read(path)
    if committed(ref, path) != data:
        raise ValueError(f'{path}: tested file differs from committed pack')
    return data


def cards(page):
    """Open each real score disclosure and index its visible decisions once."""
    from playwright.sync_api import sync_playwright  # here, so that --help needs no browser

    with sync_playwright() as api:
        browser = api.chromium.launch()
        try:
            tab = browser.new_page(offline=True)
            tab.set_content(page)
            records = tab.evaluate("""() => {
                const visible = e => e && e.checkVisibility({opacityProperty:true, visibilityProperty:true});
                const text = e => visible(e) ? e.innerText : null;
                return Array.from(document.querySelectorAll("article[data-key]"), article => {
                    const verdicts = article.querySelectorAll("[data-verdict]");
                    const scores = article.querySelectorAll("details:has(> ol)");
                    const score = scores[0];
                    const summary = score?.querySelector(":scope > summary");
                    const rows = [];
                    if (scores.length === 1 && visible(summary)) {
                        if (!score.open) summary.click();
                        for (const row of score.querySelectorAll(":scope > ol > li")) {
                            const value = row.querySelector(":scope > strong");
                            rows.push([text(row.querySelector(":scope > b")),
                                text(row.querySelector(":scope > span")), text(value), value?.className]);
                        }
                    }
                    const badge = verdicts.length === 1 ? verdicts[0] : null;
                    return [article.dataset.key, [badge?.dataset.verdict, text(badge)], rows];
                });
            }""")
        finally:
            browser.close()
    index = {}
    for key, status, rows in records:
        if key in index:
            raise ValueError(f'{key}: duplicate gallery article')
        index[key] = status, rows
    return index


def check_card(index, key, judged, failed):
    """Compare the actual browser view to the review independently of the formatter."""
    status, rows = index.get(key, (None, []))
    expected = ['needs-review', 'Needs review'] if failed else ['finished', 'Finished']
    if status != expected:
        raise ValueError(f'{key}: missing or stale verdict')
    for name in score.JUDGED:
        point = judged[name]
        title = name.replace('_', ' ').capitalize()
        result = 'Pass' if point['status'] == 'pass' else 'Needs review'
        if [row for row in rows if row[0] == title] != [[title, point['reason'], result, point['status']]]:
            raise ValueError(f'{key}: missing or stale {name} decision')


def check_notes(row, failed, following=()):
    if len(row) > 120:
        raise ValueError('catalogue row exceeds 120 characters')
    key = row.split('|')[3].strip()
    notes = [row]
    scored = False
    prefix = f'| + | {key} | '
    count = len(polish.POINTS)
    for line in following:
        if not line.startswith('| + |'):
            break
        if not line.startswith(prefix):
            raise ValueError(f'{key}: wrong continuation {line}')
        if len(line) > 120:
            raise ValueError('catalogue continuation exceeds 120 characters')
        body = line.removeprefix(prefix)
        if re.fullmatch(r'\| \| \[failed: [a-z0-9_,]+\] \|', body):
            notes.append(line)
            continue
        score_line = re.fullmatch(rf'Score {count}/{count} in ([1-9][0-9]*) (rounds?), attempt [1-9][0-9]* \| \| \|', body)
        if (not score_line or scored or failed or int(score_line[1]) > polish.CAP
                or score_line[2] != ('round' if score_line[1] == '1' else 'rounds')):
            raise ValueError(f'{key}: malformed or contradictory catalogue continuation')
        scored = True
    recorded = []
    for line in notes:
        marker = re.search(r'\[failed: ([a-z0-9_,]+)\] *\|$', line)
        if marker:
            recorded.extend(marker[1].split(','))
    if len(notes) > 1:
        subject = re.sub(r' \[failed: [a-z0-9_,]+\]$', '', row.rstrip('|').rstrip())
        if len(f"{subject} [failed: {','.join(recorded)}] |") <= 120:
            raise ValueError(f'{key}: use an inline failure note')
    if sorted(recorded) != sorted(failed):
        raise ValueError(f'{row}: expected failed points {failed}')


def snapshot():
    return os_probe.head_commit(ROOT, None), gallery.inputs(), gallery.read('site/icons.html')


def verify(base, names, spec):
    if not re.fullmatch('[a-f0-9]{40}', base):
        raise ValueError('expected a full baseline commit')
    for name, count in Counter(names).items():
        if count > 1:
            raise ValueError(f'{name}: duplicate app request')
    start = snapshot()
    results = []
    design = 'design/apps.json'
    listed = os_probe.design_manifest('apps', gallery.read(design))['files']
    baseline = os_probe.design_manifest('apps', committed(base, design))['files']
    published = os_probe.design_manifest('apps', committed(start[0], design))['files']
    for name in names:
        if not re.fullmatch('[a-z0-9_]+', name):
            raise ValueError(f'invalid app: {name}')
        before = {p: committed(base, p) for p in paths(name)}
        sources(name, listed, before, {p: gallery.read(p) for p in before})
        sources(name, baseline, before, before)
        sources(name, published, before, {p: committed(start[0], p) for p in before})
        engine.validate_one('app_' + name)
    _, families, _ = render.inventory('light')
    hashes = {path: value for value, path in
              (line.split('  ', 1) for line in packed(start[0], 'icons/color/SOURCES.sha256').decode().splitlines())}
    manifest = engine.parse(packed(start[0], 'pack/manifest.json'))['assets']
    page = gallery.read('site/icons.html').decode()
    guide = gallery.read('docs/icons.md').decode().splitlines()
    index = cards(page)
    starts = {match[1]: match.start() for match in re.finditer(r'<article data-key="([^"]+)"', page)}
    cache = {}
    for key, report in reports(spec, ['app_' + n for n in names]):
        name = key[4:]
        entry, = [a for a in manifest if a['kind'] == 'icon' and a['name'] == key]
        if (entry['status'] != 'hand-authored' or entry['sizes'] != list(render.SIZES)
                or entry['source'] != paths(name)[0]):
            raise ValueError(f'{key}: incorrect manifest entry')
        for size in render.SIZES:
            path = f'{size}/{name}.png'
            png = packed(start[0], 'icons/color/' + path)
            export(name, size, families[name], png, hashes[path])
        failed = measured(key, report['points'])
        judged, note = gallery.approved_review(key, report, spec, cache)
        if not judged:
            raise ValueError(f'{key}: current visual review required')
        failed.extend(k for k, v in judged.items() if v['status'] == 'fail')
        i = promote.catalogue_position(guide, key, Path(entry['source']))
        check_notes(guide[i - 1], failed, guide[i:])
        check_card(index, key, judged, failed)
        verdict, detail = gallery.rubric(report, judged, note, entry['status'])
        card_start = starts.get(key, -1)
        end = page.find('</article>', card_start)
        if card_start < 0 or end < 0 or page.find(detail, card_start, end) < 0:
            raise ValueError(f'{key}: missing or stale gallery review')
        results.append(f'{key}: hand-authored, 3 approved SVGs, {len(render.SIZES)} PNGs, {len(judged)} judgements, {verdict}')
    if snapshot() != start:
        raise ValueError('approval inputs changed during verification')
    print('\n'.join(results))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('base')
    parser.add_argument('names', nargs='+')
    args = parser.parse_args()
    try:
        with render.render_lock():
            spec, _ = contract.load(ROOT)
            verify(args.base, args.names, spec)
    except (os_probe.NotMet, ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError, contract.ContractError) as error:
        sys.exit(f'approved: {error}')
