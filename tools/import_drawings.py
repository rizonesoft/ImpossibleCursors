"""Copy an approved batch of drawings from its archive over the drawings it replaces.

    python3 tools/import_drawings.py batch.zip --sha256 <digest>          verify and list
    python3 tools/import_drawings.py batch.zip --sha256 <digest> --copy   verify, then replace

The archive holds one items.json, a list of {"id", "repo"}, beside one <id>.svg for each entry. An id is the drawing
name with its size, such as clock.16, or clock.main for the main drawing, and names exactly one destination. Every
byte written comes from the verified archive. Rerun the same command after an interruption: a drawing already
replaced is skipped, and any other uncommitted edit refuses the whole batch before a write."""
import argparse
import hashlib
import io
import json
import re
import sys
import zipfile
from pathlib import Path, PurePosixPath
from xml.etree import ElementTree

import reconcile
from os_probe import NotMet, run_git

ROOT = Path(__file__).resolve().parents[1]
LIMIT = 1024 * 1024
ARCHIVE_LIMIT = 64 * LIMIT  # the 2026-12-21 batch of 24 drawings with its pictures is under half a MiB


class Refused(ValueError):
    pass


def git(root, *args):
    code, out = run_git(list(args), root, 30)[:2]
    if code:
        raise Refused(f'git {args[0]} failed')
    return out.decode()


def archive(path):
    """The archive bytes, never more than the limit, whatever file is named."""
    with path.open('rb') as stream:
        data = stream.read(min(path.stat().st_size, ARCHIVE_LIMIT) + 1)
    if len(data) > ARCHIVE_LIMIT:
        raise Refused(f'{path}: over {ARCHIVE_LIMIT // LIMIT} MiB, not a batch of drawings')
    return data


def batch(data, digest):
    """{destination: drawing bytes} from the archive bytes that match the approved digest."""
    if hashlib.sha256(data).hexdigest() != digest:
        raise Refused('the archive is not the approved batch: its digest differs')
    with zipfile.ZipFile(io.BytesIO(data)) as files:
        if sum(info.file_size for info in files.infolist()) > ARCHIVE_LIMIT:
            raise Refused(f'the archive unpacks to more than {ARCHIVE_LIMIT} bytes')
        lists = [n for n in files.namelist() if PurePosixPath(n).name == 'items.json']
        if len(lists) != 1:
            raise Refused('expected one items.json')
        folder = PurePosixPath(lists[0]).parent
        found = {}
        for item in json.loads(member(files, lists[0])):
            match = re.fullmatch(r'([a-z0-9_]+)\.(16|24|main)', item['id'])
            if not match:
                raise Refused(f"{item['id']}: not a drawing id")
            name = match[1] + ('' if match[2] == 'main' else '.' + match[2]) + '.svg'
            if item['repo'] not in (f'icons/src/{name}', f'icons/apps/{name}'):
                raise Refused(f"{item['id']}: {item['repo']} is not its drawing")
            if item['repo'] in found:
                raise Refused(f"{item['repo']}: named twice")
            drawing = member(files, str(folder / (item['id'] + '.svg')))
            inspect(item['id'], drawing)
            found[item['repo']] = drawing
    if not found:
        raise Refused('the batch is empty')
    return found


def inspect(ident, drawing):
    """Refuse what a download adds, read from the parsed drawing so that no spelling or prefix hides it."""
    try:
        text = drawing.decode('utf-8')
        root = ElementTree.fromstring(text)
    except (UnicodeDecodeError, ValueError, ElementTree.ParseError):
        raise Refused(f'{ident}: not a UTF-8 drawing') from None
    names = [name for node in root.iter() if isinstance(node.tag, str) for name in (node.tag, *node.attrib)]
    if '<!DOCTYPE' in text or 'c2pa' in text.lower() or any(n.rpartition('}')[2] == 'metadata' for n in names):
        raise Refused(f'{ident}: carries download metadata')


def member(files, name):
    try:
        info = files.getinfo(name)
    except KeyError:
        raise Refused(f'{name}: missing from the archive') from None
    if info.file_size > LIMIT:
        raise Refused(f'{name}: over 1 MiB')
    return files.read(info)


def replace(root, found, copy):
    """Check every destination, then write. Returns the destinations that still differ from the batch.

    Each replacement expects the bytes read before the check, so an edit saved meanwhile is kept and stops the copy."""
    tracked = set(git(root, 'ls-files', '--', 'icons/src', 'icons/apps').splitlines())
    waiting = {}
    for path, drawing in found.items():
        target = root / path
        if path not in tracked or target.is_symlink() or not target.is_file():
            raise Refused(f'{path}: not a tracked drawing')
        if (before := target.read_bytes()) != drawing:
            waiting[path] = before
    if waiting and (dirty := git(root, 'status', '--porcelain', '--', *waiting)):
        raise Refused('uncommitted edits: ' + ', '.join(line[3:] for line in dirty.splitlines()))
    for path, before in waiting.items() if copy else ():
        reconcile.publish(root / path, found[path], before)
        if (root / path).read_bytes() != found[path]:
            raise Refused(f'{path}: readback differs')
    return waiting


def main(argv=None, root=ROOT):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--sha256', required=True)
    parser.add_argument('--copy', action='store_true')
    args = parser.parse_args(argv)
    try:
        found = batch(archive(args.archive), args.sha256)
        waiting = replace(root, found, args.copy)
    except (Refused, NotMet, OSError, KeyError, TypeError, ValueError, zipfile.BadZipFile) as error:
        print(f'refused: {error}', file=sys.stderr)
        return 1
    print(f"{len(found)} drawings verified, {len(waiting)} {'replaced' if args.copy else 'to replace'}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
