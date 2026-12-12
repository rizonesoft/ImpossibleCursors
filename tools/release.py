"""Announce a verified Brand tag to Impossible OS."""
import argparse
import io
import os
import re
import subprocess
import tarfile
import tempfile
from pathlib import Path

from pack import ROOT, pack


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT, env={**os.environ, 'GIT_NO_REPLACE_OBJECTS': '1'})


def announce(tag, changes):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*', tag) or not changes.strip() or len(changes.splitlines()) != 1:
        raise ValueError('expected a release tag and one line describing the changes')
    ref = 'refs/tags/' + tag
    commit = git('rev-parse', '--verify', ref + '^{commit}').decode().strip()
    git('fetch', '--no-tags', 'origin', 'refs/heads/main')
    main = git('rev-parse', 'FETCH_HEAD').decode().strip()
    git('merge-base', '--is-ancestor', commit, main)
    with tempfile.TemporaryDirectory() as directory:
        archive = git('archive', commit, 'defaults.json', 'design/wallpapers.json', 'wallpapers',
                      'cursors', 'pack/manifest.json', 'LICENSE')
        with tarfile.open(fileobj=io.BytesIO(archive)) as files:
            if any(not (entry.isfile() or entry.isdir()) for entry in files):
                raise ValueError('release assets must be regular files')
            files.extractall(directory, filter='data')
        pack(Path(directory))
    refs = {key: value for value, key in (line.split() for line in
            git('ls-remote', 'origin', ref, ref + '^{}', 'refs/heads/main').decode().splitlines())}
    if refs.get('refs/heads/main') != main or refs.get(ref + '^{}', refs.get(ref)) != commit:
        raise ValueError('remote main changed or remote tag missing or different')
    subprocess.run(['helio', '--as', 'impossible/brand', 'tell', 'impossible/main',
                    f'Brand release {tag}: {changes}', '--key', f'impossible/brand release {tag}'],
                   input=f'{tag} {commit}\n{changes}\n', text=True, check=True, cwd=ROOT)
    print(f'Announced {tag} {commit}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tag')
    parser.add_argument('changes')
    args = parser.parse_args()
    try:
        announce(args.tag, args.changes)
    except (ValueError, OSError, KeyError, TypeError, tarfile.TarError, subprocess.CalledProcessError) as error:
        parser.exit(1, f'release: {error}\n')
