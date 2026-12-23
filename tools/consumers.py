"""Refresh the Brand registry offline from sibling origin/main commits, and report the copies of its art that fell behind.

  python3 tools/consumers.py refresh        write consumers.json
  python3 tools/consumers.py behind         compare the art in identity/ of each program with this repository, both at
                                            origin/main; exit code 1 when a copy is not in step, 3 when one is not known
  python3 tools/consumers.py behind --ask   the same, and one Heliograph request to each program that is behind

The rows of the public repositories stand in site/family.json of Impossible SDK, and its tools/family_sync.py looks at them.
"""

import argparse
from hashlib import sha256
import json
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import os_probe as probe
import sdk_manifest

import reconcile

ROOT = Path(__file__).resolve().parents[1]
FILE = 'consumers.json'
SDK = 'rizonesoft/ImpossibleSDK'
# Retired program origins may still have a local origin/main with app.json.
RETIRED_PROGRAMS = {
    'fonts': {'rizonesoft/fonts', 'rizonesoft/impossiblefonts'},
    'fontmanager': {'rizonesoft/fontmanager'},
}
ORIGIN = re.compile(
    r'(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)rizonesoft/([\w.-]+?)(?:\.git)?/?',
    re.ASCII | re.IGNORECASE,
)


def check_main(folder, clock):
    if probe.object_type(folder, 'refs/remotes/origin/main', clock) != 'commit':
        raise ValueError(f'{folder.name}: cannot read origin/main')


def committed_app(folder, clock):
    def git(*args):
        code, data = probe.run_git(list(args), folder, probe.CALL_SECONDS, clock)
        if code:
            raise ValueError(f'{folder.name}: cannot read origin/main or its app.json')
        return data

    commit = git('rev-parse', '--verify', 'refs/remotes/origin/main^{commit}').decode().strip()
    entry = git('ls-tree', '-z', commit, '--', 'app.json')
    if not entry:
        return False
    if not entry.startswith((b'100644 blob ', b'100755 blob ')):
        raise ValueError(f'{folder.name}: app.json must be an ordinary file')
    oid = entry.split()[2].decode()
    if int(git('cat-file', '-s', oid)) > 1024 * 1024:
        raise ValueError(f'{folder.name}: app.json too large (1 MiB limit)')
    try:
        app, faults = sdk_manifest.validate_bytes(git('cat-file', 'blob', oid))
    except (ValueError, RecursionError):
        raise ValueError(f'{folder.name}: invalid app.json') from None
    if faults or app['name'] != folder.name:
        raise ValueError(f'{folder.name}: invalid app.json or mismatched checkout name')
    return True


def discover(root):
    clock = probe.Clock(30)
    os_path, url = probe.os_target(root, clock, bind=True)
    if not ORIGIN.fullmatch(url):
        raise ValueError('OS: expected the rizonesoft GitHub origin')
    check_main(os_path, clock)
    records = [
        {
            'name': os_path.name,
            'remote': probe.OS_REMOTE,
            'kind': 'os',
            'requests': 'docs/design/brand-requests.json',
        }
    ]
    remotes = {probe.OS_REMOTE}
    for folder in sorted(root.parent.iterdir()):
        if folder == root or folder == os_path or folder.is_symlink() or not (folder / '.git').is_dir():
            continue
        url = probe.origin_url(folder, clock)
        if url is None:
            continue
        match = ORIGIN.fullmatch(url)
        if not match:
            continue
        remote = 'rizonesoft/' + match[1]
        if remote.lower() in remotes:
            raise ValueError(f'{folder.name}: duplicate remote {remote}')
        if remote.lower() == SDK.lower():
            check_main(folder, clock)
            kind = 'sdk'
            remote = SDK
        elif folder.name.lower() in RETIRED_PROGRAMS or any(
            remote.lower() in origins for origins in RETIRED_PROGRAMS.values()
        ):
            continue
        elif committed_app(folder, clock):
            kind = 'program'
            if folder.name.lower() == match[1].lower():
                remote = 'rizonesoft/' + folder.name
        else:
            continue
        records.append({'name': folder.name, 'remote': remote, 'kind': kind, 'requests': 'brand.json'})
        remotes.add(remote.lower())
    if SDK.lower() not in remotes:
        raise ValueError('missing SDK checkout')
    if len({entry['name'].lower() for entry in records}) != len(records):
        raise ValueError('duplicate checkout names')
    return sorted(records, key=lambda entry: entry['name'])


def refresh(root=ROOT):
    old = reconcile.read(root, FILE)
    try:
        known = probe.committed_consumers(root, probe.Clock(5))
    except probe.NotCommitted:
        known = []
    if old is not None:
        known.extend(probe.parse_consumers(old))
    records = discover(root)
    spellings = {entry['remote'].lower(): entry['remote'] for entry in reversed(known)}
    for item in records:
        item['remote'] = spellings.get(item['remote'].lower(), item['remote'])
    data = (json.dumps({'schema': 1, 'consumers': records}, indent=2) + '\n').encode()
    if probe.parse_consumers(data) != records:
        raise ValueError('registry did not round-trip')
    # The checkout name locates a consumer. Its verified remote identifies it.
    current = {item['remote'].lower(): item for item in records}
    for entry in known:
        found = current.get(entry['remote'].lower())
        if not found or (entry | {'name': found['name'], 'remote': found['remote']}) != found:
            raise ValueError(f'{entry["name"]}: missing or changed consumer')
    if data != old:
        reconcile.publish(root / FILE, data, old, durable=True)
    if reconcile.read(root, FILE) != data:
        raise ValueError('registry changed during refresh')
    return len(records)


def art(name):
    """The files that a program takes: its path of the file, and the path here."""
    name = name.lower()
    sizes = {f'icon-{n}.png': f'icons/color/{n}/{name}.png' for n in (64, 256)}
    return sizes | {file: f'identity/programs/{name}/{file}' for file in ('banner-light.png', 'banner-dark.png', 'social-preview.png')}


def behind(root=ROOT):
    """Each copy in a program: its entry, its path, one word, and the commit here that an old one comes from."""
    def git(folder, *args):
        code, data = probe.run_git(list(args), folder, probe.FETCH_SECONDS, probe.Clock(probe.FETCH_SECONDS))
        return None if code else data.decode()

    main = 'refs/remotes/origin/main'

    def stale(folder):
        """Why its origin/main cannot be trusted. Nothing is fetched: another session may work there."""
        try:
            newest = probe.run_git(['ls-remote', '--refs', 'origin', 'refs/heads/main'], folder, probe.FETCH_SECONDS, offline=False,
                                   extra_env={'GIT_TERMINAL_PROMPT': '0'})[1].decode().split()
        except probe.NotMet:
            newest = []
        if not newest:
            return 'its remote does not answer'
        if newest[0] != (git(folder, 'rev-parse', main) or '').strip():
            return 'its origin/main is not the newest commit, run git fetch there'
        return 'its history is shallow' if (git(folder, 'rev-parse', '--is-shallow-repository') or '').strip() != 'false' else None

    if reason := stale(root):
        yield dict(name=root.name), 'origin/main', 'unreachable', reason
        return
    entries = [entry for entry in probe.parse_consumers(reconcile.read(root, FILE)) if entry['kind'] == 'program']
    places = [probe.consumer_checkout(root, entry) for entry in entries]
    with ThreadPoolExecutor(8) as pool:
        reasons = list(pool.map(lambda place: stale(place[0][0]) if place[0] else place[1], places))
    for entry, (found, _), reason in zip(entries, places, reasons):
        listed = None if reason else git(found[0], 'ls-tree', '-r', '-z', main, '--', 'identity')
        if listed is None:
            yield entry, 'identity', 'unreachable', reason or 'cannot read origin/main'
            continue
        copies = {path.removeprefix('identity/'): head.split()[2] for head, _, path in (row.partition('\t') for row in listed.split('\0') if row)}
        for file, source in art(entry['name']).items():
            ours = git(root, 'rev-parse', '--verify', '--quiet', f'{main}:{source}')
            if ours is None:  # there is no such art for it
                continue
            if file not in copies:
                once = git(found[0], 'log', '-1', '--format=%h', main, '--', f'identity/{file}')
                yield entry, file, 'missing' if once else 'not taken yet', source
            elif copies[file] == ours.strip():
                yield entry, file, 'in step', ''
            else:
                old = next((commit for commit in (git(root, 'log', '--format=%H', main, '--', source) or '').split()
                            if (git(root, 'rev-parse', '--verify', '--quiet', f'{commit}:{source}') or '').strip() == copies[file]), None)
                yield (entry, file, 'behind', old) if old else (entry, file, 'changed there', source)


def ask(root, entry, files):
    """Whether it was asked, and what to say of it. One request for one state of the art. Heliograph drops a second one with the same key."""
    folder = root.parent / entry['name']
    conf = subprocess.run(['git', '-C', folder, 'show', 'refs/remotes/origin/main:helio.conf'], capture_output=True, text=True).stdout
    facts = dict(re.findall(r'^(project|lane): *([a-z0-9-]+)$', conf, re.M))
    if len(facts) != 2:
        return False, f"{entry['name']}: no lane in helio.conf, so nobody was asked"
    commit = subprocess.check_output(['git', '-C', root, 'log', '-1', '--format=%H', 'refs/remotes/origin/main', '--', *files.values()], text=True).strip()
    state = sha256('\n'.join(sorted(files)).encode()).hexdigest()[:8]  # another file that is behind later is another request
    body = '\n'.join([f'Please take these files of rizonesoft/ImpossibleBrand at {commit}, byte for byte:', '',
                      *(f'- {source} to identity/{file}' for file, source in files.items()), '',
                      'Yours are an older drawing. An icon.ico or a shortcut that is made from them is made again. Close this once your main has them.'])
    if not shutil.which('helio'):
        return False, f"{entry['name']}: not asked: helio is not on the PATH"
    done = subprocess.run(['helio', '--as', 'impossible/brand', 'ask', f"{facts['project']}/{facts['lane']}", 'Your icon or banners were drawn again',
                           '--key', f"art-{entry['name'].lower()}-{commit}-{state}", '--whenever'], input=body, capture_output=True, text=True)
    return not done.returncode, f"{entry['name']}: {'asked' if not done.returncode else 'not asked: ' + done.stderr.strip()}"


def report(root=ROOT, asking=False):
    """0: all in step. 1: a copy is not, or a request was not sent. 3: some could not be looked at, and the rest is in step."""
    old, words = {}, set()
    for entry, file, word, more in behind(root):
        if word == 'in step':
            continue
        words.add(word)
        print(f"{word}: {entry['name']} {file if word == 'unreachable' else 'identity/' + file} {'from ' + more[:8] if word == 'behind' else more}")
        if word == 'behind':
            old.setdefault(entry['name'], (entry, {}))[1][file] = art(entry['name'])[file]
    if asking:
        for entry, files in old.values():
            sent, said = ask(root, entry, files)
            print(said)
            words |= set() if sent else {'not asked'}
    words.discard('not taken yet')
    if not words:
        print('every copy that a program took is in step')
    return 0 if not words else 3 if words == {'unreachable'} else 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('refresh')
    commands.add_parser('behind').add_argument('--ask', action='store_true')
    options = parser.parse_args()
    if options.command == 'behind':
        try:
            sys.exit(report(asking=options.ask))
        except (ValueError, probe.NotMet, subprocess.TimeoutExpired) as error:
            sys.exit(f'error: {error}')
    try:
        print(f'{FILE}: {refresh()} consumers')
    except (ValueError, OSError, probe.NotMet, probe.Unreadable) as error:
        sys.exit(f'consumers: {error}')
