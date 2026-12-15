"""Announce a verified Brand tag to Impossible OS."""
import argparse
import ast
import hashlib
import os
import re
import subprocess
import tarfile
import tempfile
from pathlib import Path

from pack import ROOT, pack, read

ORIGIN = re.compile(r'(?:https://github[.]com/|git@github[.]com:|ssh://git@github[.]com/)'
                    r'rizonesoft/impossiblebrand(?:[.]git)?', re.IGNORECASE)


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT, env={**os.environ, 'GIT_NO_REPLACE_OBJECTS': '1'})


def archived_aliases(commit):
    """Read the independent literal pinned by this revision, without executing its code."""
    data = git('cat-file', 'blob', f'{commit}:tools/pack_inputs.py')
    try:
        tree = ast.parse(data)
    except (SyntaxError, ValueError) as error:
        raise ValueError('invalid archived cursor approval') from error
    values = [node.value for node in tree.body if isinstance(node, ast.Assign)
              and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
              and node.targets[0].id == 'CURSOR_ALIASES']
    if (len(values) != 1 or not isinstance(values[0], ast.Constant)
            or not isinstance(values[0].value, str) or not re.fullmatch('[0-9a-f]{64}', values[0].value)):
        raise ValueError('expected one archived cursor approval in tools/pack_inputs.py')
    return values[0].value


def verify_archive(commit, main, required=None):
    # Only ancestors of the last subset commit may use the original schema 1 inventory.
    last_subset = 'af7c950bb7df5cd99cf09cdf842ed39026b303e9'
    last_uncategorized = '74103e422c41ce8cadf31d3ac74b7d345d52cb1f'
    last_without_themes = '5f3abbb2455ade10351a0df68513113157485da1'
    last_without_linux_export = 'bda63ad0ee74f86e566b8f1f0aa033fd0ac68524'
    last_without_export = {
        'windows-11': '66fffbe8039892ddaea1ca4e2e372c61e0c3dfa1',
        'mac': 'ade1267af8187fae8e7f63c53798e827eb0bef19',
    }
    commit = git('rev-parse', '--verify', f'{commit}^{{commit}}').decode().strip()
    descendants = git('rev-list', '--ancestry-path', f'{commit}..{main}').decode().splitlines()
    subset = commit == last_subset or last_subset in descendants
    before_categories = commit == last_uncategorized or last_uncategorized in descendants
    before_themes = commit == last_without_themes or last_without_themes in descendants
    before_linux = commit == last_without_linux_export or last_without_linux_export in descendants
    # A verification branch may fork before the export. Only actual ancestors qualify.
    drawn = []
    if git('rev-parse', '--is-shallow-repository').strip() == b'true':
        raise ValueError('fetch full Brand history to verify exports')
    for theme, cutoff in last_without_export.items():
        try:
            git('merge-base', '--is-ancestor', commit, cutoff)
        except subprocess.CalledProcessError as error:
            if error.returncode != 1:
                raise ValueError(f'fetch full Brand history including {cutoff} to verify exports') from error
            drawn.append(theme)
    windows = []
    extra = [] if subset else ['icons', 'identity', 'contract', 'palette.json', 'pack/identity.json',
                               'design/apps.json', 'design/system-icons.json']
    if not before_linux:
        extra.append('CREDITS.md')
        windows.append('linux')
    for theme in drawn:
        import cursor_quality
        extra.extend([f'design/cursors-{theme}.json', f'docs/quality/{theme}.md', f'docs/quality/{theme}.csv',
                      cursor_quality.REVIEWS[theme]])
        windows.append(theme)
    with tempfile.TemporaryDirectory() as directory:
        archive = Path(directory) / 'release.tar'
        git('archive', '--format=tar', f'--output={archive}', commit, 'defaults.json', 'design/wallpapers.json',
                      'wallpapers',
                      'cursors', 'pack/manifest.json', 'LICENSE', *extra)
        with tarfile.open(archive) as files:
            if any(not (entry.isfile() or entry.isdir()) for entry in files):
                raise ValueError('release assets must be regular files')
            files.extractall(directory, filter='data')
        root = Path(directory)
        aliases = None if before_themes else archived_aliases(commit)
        pack(root, subset=subset, windows=tuple(windows), before_categories=before_categories,
             before_themes=before_themes, archive_aliases=aliases)
        for theme in drawn:
            evidence = cursor_quality.inspect(root, theme, None, aliases=aliases)
            for revision in cursor_quality.verify(root, theme, evidence).values():
                git('merge-base', '--is-ancestor', revision, commit)
                git('diff', '--quiet', revision, commit, '--', f'cursors/{theme}/src', 'cursors/names.json')
        if required:
            assets = read(Path(directory) / 'pack/manifest.json')['assets']
            if not any((a['kind'], a['name']) == required for a in assets):
                raise ValueError(f'missing requested {required[0]} {required[1]} in {commit}')


def verify_asset(kind, name, revision):
    if revision != 'HEAD' and not re.fullmatch('[0-9a-f]{40}', revision):
        raise ValueError('expected HEAD or full commit SHA')
    head = git('rev-parse', '--verify', 'HEAD^{commit}').decode().strip()
    commit = head if revision == 'HEAD' else revision
    git('merge-base', '--is-ancestor', commit, head)
    verify_archive(commit, head, (kind, name))
    print(f'Archive verified for {kind} {name} at {commit}')


def announce(tag, changes):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*', tag) or not changes.strip() or len(changes.splitlines()) != 1:
        raise ValueError('expected a release tag and one line describing the changes')
    url = git('remote', 'get-url', 'origin').decode().strip()
    if not ORIGIN.fullmatch(url):
        raise ValueError('origin must point to github.com/rizonesoft/ImpossibleBrand')
    subject = f'Brand release {tag}: {changes}'
    if len(subject.encode()) > 120:
        subject = subject.encode()[:117].decode('utf8', 'ignore') + '...'
    ref = 'refs/tags/' + tag
    commit = git('rev-parse', '--verify', ref + '^{commit}').decode().strip()
    body = f'{tag} {commit}\n{changes}\n'
    if len(body.encode()) > 16384:
        raise ValueError('release description exceeds Heliograph body limit')
    git('fetch', '--no-tags', 'origin', 'refs/heads/main')
    main = git('rev-parse', 'FETCH_HEAD').decode().strip()
    git('merge-base', '--is-ancestor', commit, main)
    verify_archive(commit, main)
    refs = {key: value for value, key in (line.split() for line in
            git('ls-remote', 'origin', ref, ref + '^{}', 'refs/heads/main').decode().splitlines())}
    if refs.get('refs/heads/main') != main or refs.get(ref + '^{}', refs.get(ref)) != commit:
        raise ValueError('remote main changed or remote tag missing or different')
    subprocess.run(['helio', '--as', 'impossible/brand', 'tell', 'impossible/main',
                    subject, '--key', 'brand-release-' + hashlib.sha256(tag.encode()).hexdigest()],
                   input=body, text=True, check=True, cwd=ROOT)
    print(f'Announced {tag} {commit}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tag', nargs='?')
    parser.add_argument('changes', nargs='?')
    parser.add_argument('--verify-asset', nargs=3, metavar=('KIND', 'NAME', 'REVISION'),
                        help='check a committed archive without announcing it')
    args = parser.parse_args()
    try:
        if args.verify_asset and args.tag is None:
            verify_asset(*args.verify_asset)
        elif not args.verify_asset and args.changes is not None:
            announce(args.tag, args.changes)
        else:
            parser.error('provide tag and changes or --verify-asset KIND NAME REVISION')
    except (ValueError, OSError, KeyError, TypeError, tarfile.TarError, subprocess.CalledProcessError) as error:
        parser.exit(1, f'release: {error}\n')
