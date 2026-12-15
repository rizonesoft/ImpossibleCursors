"""Refresh the Brand registry offline from sibling origin/main commits."""

import argparse
import json
import re
import sys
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


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['refresh'])
    parser.parse_args()
    try:
        print(f'{FILE}: {refresh()} consumers')
    except (ValueError, OSError, probe.NotMet, probe.Unreadable) as error:
        sys.exit(f'consumers: {error}')
