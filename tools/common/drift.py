"""Is everything taken, made or published here still what its source says? What is not is repaired.

    python3 tools/drift.py --built build/site                 name each difference and change nothing
    python3 tools/drift.py --repair                           write what a machine may write (then build again)
    python3 tools/drift.py --about                            this computer: put description, address and topics on GitHub
    python3 tools/drift.py --built build/site --live-only --wait 900     after a publication: every file is the built one

family.json has a row for each thing. A row is in step, changed (what is here is not what its source says) or
unreachable (nobody can say now). What a repair could not settle is "left" for a person. The kinds:
  copy   files of another repository; "files" names them here and there, "folders" whole folders. Repaired.
  values keys of a JSON file, "under" names their place: each one here has the value the owner gives it. Not repaired,
         because the art was drawn with the old value.
  made   written by a command here. "check" says whether it is right (exit 0; 75: nobody can say now) and "make" repairs it.
  live   the website: every file it serves is the one built from this commit. Repaired by publishing again.
  about  the box on GitHub. A workflow may read it, not write it: --about does that on the operator's computer.
  family the members of the family as Impossible SDK lists them. Repaired.
  links  the addresses of the family answer.
"""
import argparse
import errno
import http.client
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from email.utils import parsedate_to_datetime
from hashlib import sha1
from itertools import takewhile
from pathlib import Path, PurePosixPath
from queue import Empty, SimpleQueue
from urllib.parse import quote

from common.shell import MARK, PART, ROOT, aside, digest, facts, save

SDK = "rizonesoft/ImpossibleSDK"
KEYS = ("name", "short", "header", "kind", "line", "site", "repository")
# What others are made of comes first: the README is made from the family and from copied files.
ORDER = ("family", "copy", "values", "made", "about", "links", "live")
LIMIT, WHOLE = 256 << 20, 300     # the most bytes of one answer, and the most seconds one may take
ADDRESS = re.compile(r"https://[a-z0-9.-]+(?:/[A-Za-z0-9._-]+)*/?")


class Unreachable(Exception):
    pass


def whole(answer, come=None):
    parts, size, come = [], 0, come if come is not None else {}
    come["all"] = getattr(answer, "length", None)
    while part := answer.read1(1 << 16):
        parts.append(part)
        come["size"] = size = size + len(part)
        if size > LIMIT:
            raise OSError("its answer has no end")
    if getattr(answer, "length", 0):
        raise OSError("its answer broke off")
    return b"".join(parts)


def fetch(call, heard=None):
    """One answer from the first step to the last in WHOLE seconds: a slow one cannot hold on for ever, whatever part of it is slow.
    heard is told each second how many bytes have come, of how many when that is known, also when none do. Here and not beside the
    reading: after the last second nothing is said any more."""
    said, come, end = SimpleQueue(), {}, time.monotonic() + WHOLE

    def work():
        try:
            with urllib.request.urlopen(call, timeout=40) as answer:
                if call.get_method() in ("GET", "HEAD") and answer.status != 200:     # 206 is a part, and what a part leaves out would count as gone
                    raise OSError(f"answers {answer.status}, and only 200 is a whole answer")
                said.put((whole(answer, come), None))
        except Exception as error:
            said.put((None, error))
    threading.Thread(target=work, daemon=True).start()
    while True:
        try:
            data, error = said.get(timeout=max(0, min(1, end - time.monotonic())))
            break
        except Empty:
            if time.monotonic() >= end:
                raise Unreachable(f"{call.full_url}: no whole answer in {WHOLE} seconds") from None
            if heard:
                heard(come.get("size", 0), come.get("all"))
    if error:
        raise error
    return data


def pause(error, turn):
    """The seconds a busy host asks for (Retry-After as a number or as a moment), or some that double when it does not say."""
    said = (error.headers or {}).get("Retry-After") or ""
    if said.strip().isdecimal():
        return max(1, int(said.strip()[:9]))
    try:
        return max(1, parsedate_to_datetime(said).timestamp() - time.time())
    except (TypeError, ValueError, OverflowError):
        return min(60, 2 * 2 ** turn)


def get(url, tries=4, method="GET", until=0, heard=None):
    """What an address answers, None when it is not there. 429 and 503 say "not now": up to the moment `until` they cost no try."""
    head = {"User-Agent": "impossible-drift", "Cache-Control": "no-cache"}
    turn = busy = 0
    while turn < tries:
        try:
            call = urllib.request.Request(url, headers=head, method=method)     # a new one each time: urllib leaves its proxy and its redirects in it
            if url.startswith("https://api.github.com/") and os.environ.get("GH_TOKEN"):
                call.add_unredirected_header("Authorization", "Bearer " + os.environ["GH_TOKEN"])     # an ordinary header goes along to any host an answer sends to
            return fetch(call, heard)
        except urllib.error.HTTPError as error:
            if error.code in (404, 410):
                return None
            why = f"answers {error.code}"
            if error.code in (429, 503) and time.monotonic() + (rest := pause(error, busy)) < until:
                busy += 1
                time.sleep(rest)
                continue
        except (OSError, ValueError, http.client.HTTPException) as error:
            why = str(error)
        time.sleep(2 * 3 ** turn if turn < tries - 1 else 0)
        turn += 1
    raise Unreachable(f"{url}: {why}")


def strict(data):
    """JSON that says one thing: a name that stands twice in an object, NaN and Infinity raise ValueError."""
    def pairs(found):
        if len(dict(found)) != len(found):
            twice = next(name for name, times in Counter(name for name, _ in found).items() if times > 1)
            raise ValueError(f"the name {plain(twice[:60])!r} stands twice in an object")
        return dict(found)

    def constant(word):
        raise ValueError(f"{word} is no JSON")
    return json.loads(data, object_pairs_hook=pairs, parse_constant=constant)


def told(url):
    """The JSON object an address answers with, or None when it is not there."""
    data = get(url)
    if data is None:
        return None
    try:
        answer, why = strict(data), "it is another kind of value"
    except (ValueError, RecursionError) as error:
        answer, why = None, plain(str(error))[:200]
    if not isinstance(answer, dict):
        raise Unreachable(f"{url}: what came is no JSON object that can be used: {why}")
    return answer


def plain(text):
    """Text that can be written: half a pair of surrogates, which JSON allows, stands there as \\udXXX."""
    return text.encode("utf-8", "backslashreplace").decode()


def blob(data):
    return sha1(b"blob %d\0" % len(data) + data).hexdigest()


MODES = {"blob": ("100644", "100755", "120000"), "tree": ("040000",), "commit": ("160000",)}


def tree(owner):
    """The commit, and {path: (digest, may it be run)} of every file. None for may it be run: a link or a module, no file."""
    def right(path):
        if not isinstance(path, str) or len(path.encode("utf-8", "surrogatepass")) > 4096 or any(len(part.encode("utf-8", "surrogatepass")) > 255 for part in path.split("/")):
            return False     # no system here can write it, and a repair would break off at it
        return path not in ("", ".") and str(PurePosixPath(path)) == path and path[0] != "/" and plain(path) == path and not {"..", ".git"} & set(PurePosixPath(path).parts) and "\0" not in path

    def digest_of(value):
        return isinstance(value, str) and re.fullmatch("[0-9a-f]{40}", value)

    def under(files, listed):
        """Is there a file with files under it? One folder at a time: all of them together would fill the memory."""
        return any(str(way) in files for e in listed for way in PurePosixPath(e["path"]).parents)
    answer = told(f"https://api.github.com/repos/{owner}/git/trees/main?recursive=1") or {}
    listed = answer.get("tree")
    if not isinstance(listed, list) or answer.get("truncated") is not False or not digest_of(answer.get("sha")) \
            or not all(isinstance(e, dict) and right(e.get("path")) and digest_of(e.get("sha")) and isinstance(e.get("type"), str) and e.get("mode") in MODES.get(e["type"], ()) for e in listed) \
            or len({e["path"] for e in listed}) != len(listed) \
            or under({e["path"] for e in listed if e["type"] != "tree"}, listed):
        raise Unreachable(f"{owner}: its files could not be listed")
    return answer["sha"], {e["path"]: (e["sha"], {"100644": False, "100755": True}.get(e["mode"])) for e in listed if e["type"] != "tree"}


def known(paths):
    """What git here keeps of these files and folders: the path of each file and its blob."""
    said = subprocess.run(["git", "ls-files", "-sz", "--", *paths], cwd=ROOT, capture_output=True).stdout.decode() if paths else ""     # no git, nothing kept
    return {path: head.split()[1] for head, path in (entry.split("\t", 1) for entry in said.split("\0") if entry)}


LONGER = 36     # bytes: the end of a path, and how much longer than the shortest name the one is under which a file is written
WROTE = {}     # what the rows before wrote in this run: a later row may write it again


def now(path):
    """The blob of a file or of a link as it stands here, or None."""
    if path.is_symlink():
        return blob(os.fsencode(os.readlink(path)))
    return blob(path.read_bytes()) if path.exists() else None


def kept(path, ours, there=None):
    """Whether nothing is lost when this file goes: git here has it as it is, or it is the owner's already."""
    return now(path) in (None, ours.get(str(path.relative_to(ROOT))), there, WROTE.get(path))


def link(path):
    """The nearest folder between this path and the project that is a link, or None. Each is looked at once: a path may be 2,000 folders deep."""
    return next((way for way in takewhile(lambda way: way != ROOT, path.parents) if os.path.islink(way)), None)


def tell(text):
    """What is being done now, on the error stream: the report on the other one stays as it is. Nobody has to listen."""
    try:
        if sys.stderr:
            print(plain(text), file=sys.stderr, flush=True)
    except (OSError, ValueError):     # what could not be said would be tried again at the end, and make the exit code 120
        with suppress(OSError, ValueError), open(os.devnull, "w") as nowhere:
            os.dup2(nowhere.fileno(), sys.stderr.fileno())


class Stock:
    """What a row has fetched and checked, under build/drift/kept until the row is done: a run that breaks off is gone on with.
    Each file has its Git digest for a name and is checked by it again before it is used. Where nothing can be kept, the
    repair goes on without; a link on the way there is not followed."""

    def __init__(self, name, wanted):
        self.name, self.home = name, ROOT / "build/drift/kept" / sha1(name.encode()).hexdigest()[:12]
        self.open = not link(self.home / "file")
        with suppress(OSError):     # it is not there, or may not be read
            for path in list(self.home.iterdir()) if self.open else ():     # what the owner has no more, and what a kill left half
                if path.name not in wanted:
                    self.drop(path)

    @staticmethod
    def drop(path):
        if os.path.isdir(path) and not os.path.islink(path):     # these answer no where a Path raises before Python 3.14: in a folder that may not be read
            shutil.rmtree(path, ignore_errors=True)
        else:
            with suppress(OSError):
                path.unlink()

    def take(self, name):
        path = self.home / name
        with suppress(OSError):
            if self.open and stat.S_ISREG((found := path.lstat()).st_mode) and found.st_size <= LIMIT and blob(data := path.read_bytes()) == name:
                return data
        if self.open:
            self.drop(path)
        return None

    def put(self, name, data):
        if not self.open:
            return
        part = self.home / f"{name}.part"
        try:
            self.home.mkdir(parents=True, exist_ok=True)
            with part.open("xb") as file:     # never into something that stands there
                file.write(data)
            os.replace(part, self.home / name)
        except OSError as error:     # a full disk: what is kept must not take the room that the repair needs
            tell(f"{self.name}: nothing is kept for the next run: {error}")
            self.done()

    def done(self):
        if self.open:
            self.open = False
            self.drop(self.home)
            with suppress(OSError):     # another row still has something there
                self.home.parent.rmdir()


def copy(row, repair):
    """All of a row is fetched before one file of it is written, so a download that fails leaves everything as it was."""
    commit, there = tree(row["owner"])
    pairs, whole, ours = dict(row.get("files", {})), {}, known([*row.get("folders", {}), *row.get("files", {})])
    for here, source in row.get("folders", {}).items():
        own = sorted(p for p in (ROOT / here).rglob("*") if (p.is_file() or p.is_symlink() and not p.is_dir()) and "__pycache__" not in p.parts and "node_modules" not in p.parts)
        whole |= {str(p.relative_to(ROOT)): f"{source}/{p.relative_to(ROOT / here)}" for p in own}
        whole |= {here + p.removeprefix(source): p for p in there if p.startswith(source + "/")}
    whole = {here: source for here, source in whole.items() if source in there or here in ours or not PART.fullmatch(PurePosixPath(here).name)}     # what a killed run left is no fault and is not deleted
    if not any(source in there for source in (*pairs.values(), *whole.values())):
        return ["its source is gone"], [], ["its source is gone"]
    if long := [here for here in (*whole, *pairs) if len(os.fsencode(ROOT / here)) + LONGER > 4096]:
        raise Unreachable(f"{row['owner']}: {long[0][:60]}... and the folder it goes to are longer than a path may be here")
    faults, left, gone, fetch, links = [], [], [], {}, []
    for here, source in sorted((whole | pairs).items()):
        path = ROOT / here
        if way := link(path):     # behind it may stand what is not ours
            faults.append(f"{here}: {way.relative_to(ROOT)} is a link here, and no folder")
            left.append(faults[-1])
        elif source not in there:
            faults.append(f"{here}: the owner has it no more")
            if here in pairs:      # family.json names this file, so a person says what takes its place
                left.append(faults[-1])
            elif here not in ours:
                faults[-1] = f"{here}: the owner does not have it, and git here does not know it"
                left.append(faults[-1])
            elif not kept(path, ours):
                faults[-1] += ", and here it has changes that are not committed"
                left.append(faults[-1])
            else:
                gone.append(here)
        elif there[source][1] is None:
            faults.append(f"{here}: the owner has a link there, and no file")
            links.append(here)
        elif path.is_symlink() or not path.is_file() or (blob(path.read_bytes()), bool(path.stat().st_mode & 0o100)) != there[source]:
            faults.append(f"{here}: not the file of the owner")
            if kept(path, ours, there[source][0]):
                fetch[here] = source
            else:
                faults[-1] += ", and git here does not have it as it is"
                left.append(faults[-1])
    if not repair or links:     # a list with a link in it is not taken, no part of it
        return faults, [], faults
    names = {there[source][0] for source in fetch.values()}     # a file that goes to two places is one
    stock, new, came, again, told_at = Stock(row["name"], names), {}, {}, set(), [time.monotonic()]

    def count(more="", now=False):
        """How far it is, once a second at most."""
        if now or time.monotonic() - told_at[0] >= 1:
            told_at[0] = time.monotonic()
            tell(f"{row['name']}: {len(came)} of {len(names)} files" + (f", {len(again)} kept from a run before and {len(came) - len(again)} fetched" if again else "") + more)

    def coming(size, most):
        """The file that comes now, said each second by fetch: how much of it, how fast and how long still."""
        speed = size / max(.001, time.monotonic() - start)
        count(f", {size / 1024:.0f} KB" + (f" of {most / 1024:.0f}" if most else "") + f" of the next at {speed / 1024:.0f} KB a second" + (f", {(most - size) / speed:.0f} s to go" if most and speed else ""), now=True)
    for here, source in fetch.items():
        name, start = there[source][0], time.monotonic()
        if name in came:
            new[here] = came[name]
            continue
        if (data := stock.take(name)) is not None:
            came[name] = data
            again.add(name)
        for place in (commit, "main") if name not in came else ():
            try:
                data = get(f"https://raw.githubusercontent.com/{row['owner']}/{place}/{quote(source)}", heard=coming)
            except Unreachable:
                tell(f"{row['name']}: broke off after {len(came)} of {len(names)} files" + (", and the next repair asks only for the rest" if stock.open else ""))
                raise
            if data is not None and blob(data) == name:
                came[name] = data
                stock.put(name, data)
                break
        if name not in came:
            raise Unreachable(f"{source}: what came is not what the owner lists")
        new[here] = came[name]
        count(now=len(came) in (1, len(names)))

    def still(here, owner=None):
        """Looked at again before it is touched: somebody may have worked on it while the files came."""
        path = ROOT / here
        good = kept(path, ours, owner) and not link(path)
        if not good:
            left.append(f"{here}: it was changed here while the repair was made")
        return good
    new = {ROOT / here: (data, 0o755 if there[fetch[here]][1] else 0o644) for here, data in new.items()}
    put = lambda: change(new, [ROOT / here for here in gone], lambda path: still(str(path.relative_to(ROOT)), blob(new[path][0]) if path in new else None))
    before = len(left)
    try:
        done = put()
    except OSError as error:
        if error.errno not in (errno.ENOSPC, errno.EDQUOT) or not stock.open:
            raise
        del left[before:]
        stock.done()     # what is kept takes the room that the repair needs, and all of it is in the memory
        done = put()
    stock.done()
    return faults, sorted(str(path.relative_to(ROOT)) for path in done), left


def values(row):
    said = told(f"https://raw.githubusercontent.com/{row['owner']}/main/{quote(row['source'])}")
    ours = json.loads((ROOT / row["here"]).read_bytes())[row["under"]]
    if said is None:
        return ["its source is gone"]
    theirs = said.get(row["under"])
    if not theirs or not isinstance(theirs, dict):     # whole JSON, so it was committed like that: a person looks, and no later answer mends it
        return [f"{row['source']} of the owner has no values under {row['under']!r}"]
    return [f"{k}: {v} here, and the owner has {theirs.get(k, 'it no more')}" for k, v in ours.items() if theirs.get(k) != v]


def twin(place):
    """The files of this folder as they stand, in another one: what is made there touches nothing here."""
    listed = subprocess.run(["git", "ls-files", "-coz", "--exclude-standard"], cwd=ROOT, capture_output=True, check=True).stdout
    for name in {os.fsdecode(path) for path in listed.split(b"\0") if path}:
        here, there = ROOT / name, place / name
        if here.is_symlink() or here.is_file():     # not one that is deleted here, and no module
            there.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(here, there, follow_symlinks=False)


def made(row, repair):
    """Made and checked in a copy of the folder, so that nothing there is anybody's but the generator's. Then each file
    comes here, as long as the one here is still what it was at the start."""
    def run(command, folder=ROOT):
        done = subprocess.run(command, cwd=folder, capture_output=True, text=True)
        return done.returncode, [line for line in done.stdout.splitlines() if line.strip()] + [done.stderr.strip()] * bool(done.stderr.strip())     # each line it prints is a fault; a program that broke off is one
    code, words = run(row["check"])
    if not code:
        return [], [], []
    faults = words or ["its check fails"]
    if code == os.EX_TEMPFAIL:
        raise Unreachable("\n".join(faults))
    if not repair or "make" not in row:
        return faults, [], faults
    paths, ours = [ROOT / here for here in row["here"]], known(row["here"])
    before = {path: stood(path) for path in paths}     # read once: what git is asked about is what may be replaced
    was = {path: old and blob(old[0]) for path, old in before.items()}
    lost = [f"{here}: git here does not have it as it is, so it is not made again" for here, path in zip(row["here"], paths) if path.is_symlink() or was[path] not in (None, ours.get(here), WROTE.get(path))]
    if lost:
        return faults + lost, [], faults + lost
    with tempfile.TemporaryDirectory() as place:
        twin(Path(place))
        code, words = run(row["make"], place)
        if not code:
            code, words = run(row["check"], place)
        if code == os.EX_TEMPFAIL:
            raise Unreachable("\n".join(words or faults))
        new = {path: Path(place, here) for here, path in zip(row["here"], paths)}
        absent = [here for here, path in zip(row["here"], paths) if new[path].is_symlink() or not new[path].is_file()]
        if code or absent:
            faults += [f"after its repair: {said}" for said in words or [f"{absent[0]} is no file" if absent else "its check fails"]]
            return faults, [], faults
        new = {path: (made.read_bytes(), made.stat().st_mode & 0o777) for path, made in new.items()}
    differ = {path: made for path, made in new.items() if not now(path) == was[path] == blob(made[0])}
    done = change(differ, [], lambda path: now(path) == was[path], together=True)
    if len(done) < len(differ):
        other = next((path for path in differ if now(path) != was[path]), [*differ][0])
        faults.append(f"{other.relative_to(ROOT)}: it was changed here while the repair was made")
        return faults, [], faults
    WROTE.update({path: blob(data) for path, (data, _) in new.items()})
    return faults, row["here"], []


def stood(path):
    """What stands here, to be put back: its bytes and its mode, a link's target and None, or None for nothing."""
    if path.is_symlink():
        return os.fsencode(os.readlink(path)), None
    return (path.read_bytes(), path.stat().st_mode & 0o777) if path.exists() else None


def change(new, gone, sure, together=False):
    """Puts the new files in their places and takes away those that are gone, and gives the paths it changed: each one that
    is still as sure wants it, or together all or none. What it breaks off at leaves everything as it was. All new files and
    all old ones are written beside their places first, so that from there on, forward and back, there are only renames,
    which need no room on a disk that is full. Nothing is written behind a link. What cannot be taken back is told with the
    error, for the report."""
    ready, old, done = {}, {}, []
    try:
        for path, made in new.items():
            if link(path):
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            ready[path] = aside(path, *made)
        for path in (*new, *gone):
            if not link(path) and (was := stood(path)):
                old[path] = aside(path, *was)
        for path in (*new, *gone):
            if sure(path) and not link(path) and (path in ready or path not in new):
                done.append(path)     # before it is done: what stops this between the two is taken back as well
                ready[path].replace(path) if path in ready else path.unlink()
            elif together:
                if stays := back(done, new, old):
                    raise OSError("\n".join(stays))
                return []
        return done
    except BaseException as error:
        for said in back(done, new, old):
            error.add_note(said)
        raise
    finally:
        for part in (*ready.values(), *old.values()):
            part.unlink(missing_ok=True)


def back(done, new, old):
    """Half a repair is taken back, but only where what it wrote still stands, or where nothing stands that it took away.
    One file that cannot be put back keeps none of the others, and is named in what this gives."""
    stays = []
    for path in done:
        try:
            if now(path) != (blob(new[path][0]) if path in new else None):
                continue
            old[path].replace(path) if path in old else path.unlink()
        except OSError as error:
            stays.append(f"{path.relative_to(ROOT)}: half of a repair stays here, and it could not be put back: {error}. git restore brings back the file as it was committed")
    return stays


def live(row, built, wait=0):
    """The website serves the built files, all of them, byte for byte."""
    home, until = facts()["about"]["homepage"], time.monotonic() + wait
    listed = json.loads((built / MARK).read_bytes())["files"]
    if not listed or any(digest((built / p).read_bytes()) != said for p, said in listed.items()):
        return [f"{built} is not what its {MARK} lists: build it again"]
    want = {p: said for p, said in listed.items() if p != "CNAME"} | {MARK: digest((built / MARK).read_bytes())}
    left, every = list(want), True

    def same(path):
        address = f"{home}/{quote(path.removesuffix('index.html') if path.endswith('index.html') else path)}"
        got = get(address + f"?drift={int(time.time())}", until=until)
        return path, got is not None and digest(got) == want[path]
    while True:
        with ThreadPoolExecutor(12) as pool:
            wrong = [p for p, right in pool.map(same, sorted(left)) if not right]
        if not wrong and every or wrong and time.monotonic() >= until:
            break
        # Files that came right at different moments prove no website: at the end all are asked once more, in one round.
        left, every = (wrong, False) if wrong else (list(want), True)
        time.sleep(15 if wrong else 0)
    # The commit alone may differ: a commit that changes no page is not published, and its site.json then names the older one.
    if wrong == [MARK] and not wait and (told(f"{home}/{MARK}") or {}).get("files") == listed:
        wrong = []
    return [f"{len(wrong)} of {len(want)} files are not the built ones", *wrong] if wrong else []


def about(write=False):
    f = facts()
    want = {k: f["about"][k] for k in ("description", "homepage")} | {"topics": sorted(f["about"]["topics"])}
    if write:
        repo = f["repository"]
        subprocess.run(["gh", "api", "-X", "PATCH", f"repos/{repo}", "-f", f"description={want['description']}", "-f", f"homepage={want['homepage']}"], check=True, stdout=subprocess.DEVNULL)
        subprocess.run(["gh", "api", "-X", "PUT", f"repos/{repo}/topics", "--input", "-"], input=json.dumps({"names": want["topics"]}), text=True, check=True, stdout=subprocess.DEVNULL)
        if not os.environ.get("GH_TOKEN"):
            os.environ["GH_TOKEN"] = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, check=True).stdout.strip()
    has = told(f"https://api.github.com/repos/{f['repository']}") or {}
    strange = [k for k in want if k not in has or not (isinstance(has[k], list) and all(isinstance(t, str) for t in has[k]) if k == "topics" else has[k] is None or isinstance(has[k], str))]
    if strange:
        raise Unreachable(f"GitHub does not say what its box holds: {', '.join(strange)}")
    return [f"{k} on GitHub is {has[k]!r}, not {v!r}" for k, v in want.items() if (sorted(has[k]) if k == "topics" else has[k]) != v]


def member(m):
    """Is it a whole row? One without a website says so with null, and is not in the menu."""
    return isinstance(m, dict) and all(isinstance(m.get(k), str) and m[k].strip() and plain(m[k]) == m[k] for k in ("name", "short", "kind", "line", "repository")) \
        and isinstance(m.get("header"), bool) and "site" in m and ADDRESS.fullmatch(m["repository"]) \
        and (m["site"] is None and not m["header"] or isinstance(m["site"], str) and ADDRESS.fullmatch(m["site"]))


def family(repair):
    said = (told(f"https://raw.githubusercontent.com/{SDK}/main/site/family.json") or {}).get("members")
    if not said or not isinstance(said, list):
        raise Unreachable("Impossible SDK shows no members")
    wrong = [str(m.get("name") if isinstance(m, dict) else m)[:60] for m in said if not member(m)]
    wrong = wrong or sorted(n for n, many in Counter(m["name"] for m in said).items() if many > 1)
    if wrong:
        faults = [f"{n}: its row in the list of Impossible SDK is not whole, or an address is not one" for n in wrong]
        return faults, [], faults
    said, f = [{k: m.get(k) for k in KEYS} for m in said], facts()
    if said == f["links"]:
        return [], [], []
    theirs, mine = ({m["name"] for m in members} for members in (said, f["links"]))
    faults = [f"{n}: only {'there' if n in theirs else 'here'}" for n in sorted(theirs ^ mine)] or ["a line or an address differs"]
    if not repair or f["name"] not in theirs:      # a list that does not know this repository yet is not taken
        return faults, [], faults
    f["links"], path, ours = said, ROOT / "family.json", known(["family.json"])
    if path.is_symlink() or not save(path, json.dumps(f, indent=2, ensure_ascii=False) + "\n", sure=lambda: kept(path, ours)):
        faults.append("family.json: git here does not have it as it is, so the list is not taken")
        return faults, [], faults
    WROTE[path] = now(path)
    return faults, ["family.json"], []


def links():
    def answer(address):
        try:
            got = get(address)
            return "right" if got else got if got is None else ""
        except Unreachable as error:
            return str(error)
    ask = sorted({m[k] for m in facts()["links"] for k in ("site", "repository") if m[k]})
    with ThreadPoolExecutor(8) as pool:
        answers = dict(zip(ask, pool.map(answer, ask)))
    gone = [f"{a}: not found" for a, got in answers.items() if got is None]
    silent = [f"{a}: {got or 'its answer is empty'}" for a, got in answers.items() if got is not None and got != "right"]
    if silent and not gone:
        raise Unreachable("; ".join(silent))
    return gone + silent


def look(row, given):
    tell(f"{row['name']}: looking")
    found = find(row, given)
    return found | {key: [plain(said) for said in found[key]] for key in ("faults", "left")}     # what others wrote must not break the report


def find(row, given):
    done, left = [], None
    try:
        if row["kind"] == "copy":
            faults, done, left = copy(row, given.repair)
        elif row["kind"] == "made":
            faults, done, left = made(row, given.repair)
        elif row["kind"] == "values":
            faults = values(row)
        elif row["kind"] == "family":
            faults, done, left = family(given.repair)
        elif row["kind"] == "live":
            faults = live(row, given.built, given.wait or 0)
        else:
            faults = {"about": about, "links": links}[row["kind"]]()
    except Unreachable as error:
        return dict(name=row["name"], state="unreachable", faults=[str(error)], repaired=[], left=[str(error)])
    except Exception as error:     # one row that breaks off is a fault of its own; the others are still looked at
        traceback.print_exc()
        said = [f"its look broke off: {type(error).__name__}: {error}", *getattr(error, "__notes__", [])]
        return dict(name=row["name"], state="changed", faults=said, repaired=[], left=said)
    return dict(name=row["name"], state="changed" if faults else "in step", faults=faults, repaired=done, left=faults if left is None else left)


def brief(faults, most=8, long=400):
    """For people: the report holds them all."""
    return [f if len(f) <= long else "..." + f[-long:] for f in faults[:most]] + ([f"and {len(faults) - most} more"] if len(faults) > most else [])


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--built", type=Path)
    parser.add_argument("--repair", action="store_true")
    parser.add_argument("--about", action="store_true")
    parser.add_argument("--live-only", action="store_true")
    parser.add_argument("--wait", type=int, help="seconds a publication may take to arrive")
    parser.add_argument("--report", type=Path)
    given = parser.parse_args()
    if given.about and any(said is not None and said is not False for name, said in vars(given).items() if name != "about"):
        parser.error("--about writes the box on GitHub and does nothing else, so it stands alone")
    if given.live_only and given.repair or given.wait is not None and given.built is None:
        parser.error("--live-only repairs nothing, and --wait is for a website with --built")
    if given.about:
        faults = about(write=True)
        print("\n".join(faults) or "GitHub says what family.json says")
        return bool(faults)
    rows = [r for r in facts()["rows"] if (r["kind"] == "live" or not given.live_only) and (r["kind"] != "live" or given.built)]
    if given.live_only and not (given.built and rows):
        parser.error("--live-only needs --built and a row of the kind live in family.json: nothing was looked at")
    rows.sort(key=lambda r: ORDER.index(r["kind"]))
    found = [look(row, given) for row in rows]
    for r in found:
        print(f"{r['name']}: {r['state']}" + "".join(f"\n  {f}" for f in brief(r["faults"])) + (f"\n  repaired: {', '.join(r['repaired'][:8])}" if r["repaired"] else ""))
    if given.report:
        save(given.report, json.dumps(found, ensure_ascii=False))
    # After a publication "nobody can say" is not good enough: the website is proven or it is not.
    return int(any(r["left"] and (r["state"] == "changed" or given.live_only) for r in found))
