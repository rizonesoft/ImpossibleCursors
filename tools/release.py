"""Make, check, publish and announce a release.

python3 tools/release.py --write              SHA256SUMS for the version on top of CHANGELOG.md
python3 tools/release.py --check              the archives are those of SHA256SUMS, and the version is new or unchanged
python3 tools/release.py --out <new folder>   the archives, SHA256SUMS and notes.md
python3 tools/release.py --publish v1.0.0     the release on GitHub; .github/workflows/release.yml runs it for the tag
python3 tools/release.py v1.0.0 "<what is new>"   ask Impossible OS to take it
"""
import argparse
import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import urllib.request
from pathlib import Path

import changes
import cursor_quality
import safe_files
from changes import SUMS
from pack import ROOT, pack, read
from pack_inputs import REVIEWS, shipped

ORIGIN = re.compile(r'(?:https://github[.]com/|git@github[.]com:|ssh://git@github[.]com/)'
                    r'rizonesoft/impossiblecursors(?:[.]git)?', re.IGNORECASE)


REPOSITORY = 'rizonesoft/ImpossibleCursors'


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT, env={**os.environ, 'GIT_NO_REPLACE_OBJECTS': '1'})


def archived_literal(tree, key, kind):
    values = [node.value for node in tree.body if isinstance(node, ast.Assign)
              and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
              and node.targets[0].id == key]
    if len(values) != 1:
        raise ValueError(f'expected one archived {kind} approval for {key} in tools/pack_inputs.py')
    value = ast.literal_eval(values[0])
    if isinstance(value, dict) and len(value) != len(values[0].keys):
        raise ValueError(f'duplicate archived approval key in {key}')
    return value


def archived_inputs(commit):
    # Read literal pins without executing code from a release.
    try:
        return ast.parse(git('cat-file', 'blob', f'{commit}:tools/pack_inputs.py'))
    except (SyntaxError, ValueError) as error:
        raise ValueError('invalid archived pack approvals') from error


def archived_aliases(commit):
    value = archived_literal(archived_inputs(commit), 'CURSOR_ALIASES', 'cursor')
    if not isinstance(value, str) or not re.fullmatch('[0-9a-f]{64}', value):
        raise ValueError('expected one archived cursor approval in tools/pack_inputs.py')
    return value


def contents(themes=REVIEWS):
    """The files and folders that a release of today holds. The list lives where the hook can read it without Pillow."""
    return shipped(themes)


def drawn_by(commit):
    """The sets of today that this commit or one before it has. A set that was there and is gone is still asked for."""
    return [theme for theme in REVIEWS if git('log', '-1', '--format=%H', commit, '--', f'cursors/{theme}').strip()]


def verify_archive(commit, required=None):
    commit = git('rev-parse', '--verify', f'{commit}^{{commit}}').decode().strip()
    if git('rev-parse', '--is-shallow-repository').strip() == b'true':
        raise ValueError('fetch full Cursors history to verify exports')
    themes = drawn_by(commit)
    with tempfile.TemporaryDirectory() as directory:
        archive = Path(directory) / 'release.tar'
        git('archive', '--format=tar', f'--output={archive}', commit, *contents(themes))
        with tarfile.open(archive) as files:
            if any(not (entry.isfile() or entry.isdir()) for entry in files):
                raise ValueError('release assets must be regular files')
            files.extractall(directory, filter='data')
        root = Path(directory)
        aliases = archived_aliases(commit)
        pack(root, archive_aliases=aliases, archive_themes=themes)
        for theme in themes:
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
    verify_archive(commit, (kind, name))
    print(f'Archive verified for {kind} {name} at {commit}')


def archives():
    """The archives that the website of this checkout offers, under the names a release gives them, and SHA256SUMS."""
    import website
    from common import shell
    site = shell.Site(commit='0' * 40)
    website.build(site)
    version = changes.newest(ROOT).name
    return {changes.file_name(version, *path.removeprefix('download/').rsplit('-', 1)) if path != f'download/{SUMS}' else SUMS: data
            for path, data in site.files.items() if path.startswith('download/')}


def tags():
    """The versions that have a tag, as numbers."""
    return [tuple(map(int, t[1:].split('.'))) for t in git('tag', '--list', 'v*').decode().split()
            if re.fullmatch(r'v\d+\.\d+\.\d+', t)]


def given(version):
    """Each SHA256SUMS that this version was given out with: that of the commit that brought it, because the website gives
    out what is on main, and that of its tag, wherever the tag stands."""
    if git('rev-parse', '--is-shallow-repository').strip() == b'true':
        raise ValueError('fetch the whole history with its tags to check a version')
    first = git('log', '--reverse', '--format=%H', f'-S## {version} (', '--', 'CHANGELOG.md').decode().split()[:1]
    tag = [f'refs/tags/v{version}'] if git('tag', '--list', f'v{version}').strip() else []
    return {git('show', f'{commit}:{SUMS}') for commit in first + tag}


def check(tag=None):
    """The files of the version on top of CHANGELOG.md, proven to be those of SHA256SUMS."""
    now = changes.newest(ROOT)
    if tag is not None and tag != 'v' + now.name:
        raise ValueError(f'the tag {tag} is not v{now.name}, the version of CHANGELOG.md')
    files, held = archives(), (ROOT / SUMS).read_bytes()
    if held != (made := files[SUMS]):
        wrong = sorted({(line.split() or [b'an empty line'])[-1].decode(errors='replace') for line in set(held.splitlines()) ^ set(made.splitlines())})
        raise ValueError(f'not as {SUMS} says: {", ".join(wrong) or "the end of a line"}. New archives need a new version in CHANGELOG.md, '
                         'and then python3 tools/release.py --write')
    if given(now.name) - {held}:
        raise ValueError(f'{now.name} was given out with other archives: give this one a new version')
    if now.number not in (released := tags()) and released and now.number < max(released):
        raise ValueError(f'{now.name} is older than v{".".join(map(str, max(released)))}, which is published')
    return now, files


def write():
    now = changes.newest(ROOT)
    made = archives()[SUMS]
    if given(now.name) - {made}:
        raise ValueError(f'{now.name} was given out with other archives: write a new version on top of CHANGELOG.md first')
    before = safe_files.occupant(ROOT / SUMS)
    if before != made:
        safe_files.publish(ROOT / SUMS, made, before)
    print(f'{SUMS} is that of {now.name}')


def put(folder, files):
    """A new folder, there whole or not at all."""
    folder = Path(folder).absolute()
    if os.path.lexists(folder):
        raise ValueError(f'{folder} is there already')
    folder.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(dir=folder.parent, prefix='.release-'))
    try:
        for name, data in files.items():
            (stage / name).write_bytes(data)
        stage.chmod(0o755)
        safe_files.rename_atomic(stage, folder, safe_files.RENAME_NOREPLACE)
    finally:
        shutil.rmtree(stage, ignore_errors=True)


def gh(*args):
    return subprocess.run(['gh', *args], check=True, stdout=subprocess.PIPE, cwd=ROOT).stdout


def on_github(tag):
    """The release of a tag, also when it is a draft, which GitHub does not find by its tag."""
    found = [r for page in json.loads(gh('api', '--paginate', '--slurp', f'repos/{REPOSITORY}/releases'))
             for r in page if r['tag_name'] == tag]
    if len(found) > 1:
        raise ValueError(f'GitHub has {len(found)} releases for {tag}: a person has to look')
    return found[0] if found else None


def title(tag):
    return f'Impossible Cursors {tag.removeprefix("v")}'


def by_the_workflow(release):
    """release.yml made this draft and put every file into it, and no person set anything that same() does not read."""
    people = {who['login'] for who in (release['author'], *(a['uploader'] for a in release['assets']))} - {'github-actions[bot]'}
    if people:
        raise ValueError(f'it is of {", ".join(sorted(people))}')
    if release['prerelease'] or any(a['label'] for a in release['assets']):
        raise ValueError('it is marked as a trial version, or a file has a label')


def same(tag, files, notes):
    """Read everything back: these files, all of them, nothing else, the title and the notes."""
    release = on_github(tag)
    if release is None:
        raise ValueError(f'GitHub shows no release for {tag}')
    names = sorted(a['name'] for a in release['assets'])
    if names != sorted(files):
        raise ValueError(f'the release {tag} has other files: {sorted(set(names) ^ set(files)) or names}')
    if release['name'] != title(tag):
        raise ValueError(f'the release {tag} has another title: {release["name"]}')
    if release['body'] != notes:      # GitHub gives them back byte by byte. Its page writes \r\n, so that is a person too
        raise ValueError(f'the release {tag} has other notes')
    with tempfile.TemporaryDirectory() as folder:
        if files:
            gh('release', 'download', tag, '--repo', REPOSITORY, '--dir', folder)
        for name, data in files.items():
            if (Path(folder) / name).read_bytes() != data:
                raise ValueError(f'the release {tag} gives another {name}')


def same_for_all(tag, files):
    """As somebody gets it who is not signed in."""
    for name, data in files.items():
        with urllib.request.urlopen(f'https://github.com/{REPOSITORY}/releases/download/{tag}/{name}', timeout=60) as answer:
            if answer.read() != data:
                raise ValueError(f'{name} is another one for the public')


def tagged(tag):
    """The commit of the tag on GitHub, which has to be the one that is checked out."""
    ref = f'refs/tags/{tag}'
    refs = {name: value for value, name in (line.split() for line in git('ls-remote', 'origin', ref, ref + '^{}').decode().splitlines())}
    commit = refs.get(ref + '^{}', refs.get(ref))
    head = git('rev-parse', 'HEAD').decode().strip()
    if commit != head:
        raise ValueError(f'{tag} is {commit} on GitHub, and {head} is checked out')
    return commit


def publish(tag):
    """A draft with everything, read back, and only then a release. Started again after any stop, it goes on."""
    now, files = check(tag)
    commit = tagged(tag)
    git('fetch', '--quiet', '--no-tags', 'origin', 'refs/heads/main')
    git('merge-base', '--is-ancestor', commit, 'FETCH_HEAD')
    runs = json.loads(gh('run', 'list', '--repo', REPOSITORY, '--workflow', 'tests.yml', '--branch', 'main', '--commit', commit,
                         '--json', 'conclusion,updatedAt'))
    if not runs or max(runs, key=lambda run: run['updatedAt'])['conclusion'] != 'success':
        raise ValueError(f'the last tests of {commit} have not passed: wait for them, and start this again')
    verify_archive(commit)
    held = on_github(tag)
    if held is not None and not held['draft']:
        same(tag, files, now.notes)
        same_for_all(tag, files)
        print(f'{tag} is published already, with these files')
        return
    there = set() if held is None else {a['name'] for a in held['assets']}
    if held is not None:       # of a run of release.yml that was cut off: it gets what is missing. Nothing is ever deleted or written over
        try:
            by_the_workflow(held)
            same(tag, {name: data for name, data in files.items() if name in there}, now.notes)
        except ValueError as error:
            raise ValueError(f'the draft of {tag} on GitHub is not as this tool made it, so a person has to look, and delete it or publish it: {error}') from error
    with tempfile.TemporaryDirectory() as folder:
        for name, data in files.items():
            (Path(folder) / name).write_bytes(data)
        notes = Path(folder) / 'notes.md'
        notes.write_text(now.notes, encoding='utf-8')
        missing = [str(Path(folder) / name) for name in sorted(files.keys() - there)]
        if held is None:
            gh('release', 'create', tag, '--repo', REPOSITORY, '--draft', '--verify-tag', '--title', title(tag), '--notes-file', str(notes), *missing)
        elif missing:
            gh('release', 'upload', tag, '--repo', REPOSITORY, *missing)
    same(tag, files, now.notes)
    tagged(tag)
    gh('release', 'edit', tag, '--repo', REPOSITORY, '--draft=false',
       f'--latest={str(now.number >= max(tags(), default=now.number)).lower()}')     # an older one that is published late is not the newest
    if on_github(tag)['draft']:
        raise ValueError(f'{tag} is still a draft')
    same_for_all(tag, files)
    print(f'Published {tag} at {commit}: {len(files)} files, all read back')


def announce(tag, changes):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*', tag) or not changes.strip() or len(changes.splitlines()) != 1:
        raise ValueError('expected a release tag and one line describing the changes')
    url = git('remote', 'get-url', 'origin').decode().strip()
    if not ORIGIN.fullmatch(url):
        raise ValueError('origin must point to github.com/rizonesoft/ImpossibleCursors')
    subject = f'Cursors release {tag}: {changes}'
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
    verify_archive(commit)
    refs = {key: value for value, key in (line.split() for line in
            git('ls-remote', 'origin', ref, ref + '^{}', 'refs/heads/main').decode().splitlines())}
    if refs.get('refs/heads/main') != main or refs.get(ref + '^{}', refs.get(ref)) != commit:
        raise ValueError('remote main changed or remote tag missing or different')
    subprocess.run(['helio', '--as', 'impossible/cursors', 'ask', 'impossible/main',
                    subject, '--key', 'cursors-release-' + hashlib.sha256(tag.encode()).hexdigest()],
                   input=body, text=True, check=True, cwd=ROOT)
    print(f'Announced {tag} {commit}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tag', nargs='?')
    parser.add_argument('changes', nargs='?')
    parser.add_argument('--verify-asset', nargs=3, metavar=('KIND', 'NAME', 'REVISION'),
                        help='check a committed archive without announcing it')
    act = parser.add_mutually_exclusive_group()
    act.add_argument('--write', action='store_true', help='write SHA256SUMS for the version on top of CHANGELOG.md')
    act.add_argument('--check', action='store_true', help='compare the archives with SHA256SUMS and the version with its tag')
    act.add_argument('--out', metavar='FOLDER', help='put the archives, SHA256SUMS and notes.md into a new folder')
    act.add_argument('--publish', metavar='TAG', help='make the release on GitHub')
    args = parser.parse_args()
    try:
        chosen = args.write or args.check or args.out or args.publish
        if chosen and (args.tag or args.verify_asset):
            parser.error('one thing at a time')
        if args.write:
            write()
        elif args.check:
            print(f'{check()[0].name}: the archives are those of {SUMS}')
        elif args.out:
            now, files = check()
            put(args.out, files | {'notes.md': now.notes.encode()})
            print(f'{len(files) + 1} files of {now.name} in {args.out}')
        elif args.publish:
            publish(args.publish)
        elif args.verify_asset and args.tag is None:
            verify_asset(*args.verify_asset)
        elif not args.verify_asset and args.changes is not None:
            announce(args.tag, args.changes)
        else:
            parser.error('provide tag and changes, or one of the options')
    except (ValueError, OSError, KeyError, TypeError, tarfile.TarError, subprocess.CalledProcessError) as error:
        parser.exit(1, f'release: {error}\n')
