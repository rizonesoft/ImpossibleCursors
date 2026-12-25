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
import http.client
import json
import os
import re
import subprocess
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha1
from pathlib import Path, PurePosixPath
from queue import Empty, SimpleQueue
from urllib.parse import quote

from common.shell import MARK, PART, ROOT, digest, facts, save

SDK = "rizonesoft/ImpossibleSDK"
KEYS = ("name", "short", "header", "kind", "line", "site", "repository")
# What others are made of comes first: the README is made from the family and from copied files.
ORDER = ("family", "copy", "values", "made", "about", "links", "live")
LIMIT, WHOLE = 256 << 20, 300     # the most bytes of one answer, and the most seconds one may take
ADDRESS = re.compile(r"https://[a-z0-9.-]+(?:/[A-Za-z0-9._-]+)*/?")


class Unreachable(Exception):
    pass


def whole(answer):
    parts, size = [], 0
    while part := answer.read1(1 << 16):
        parts.append(part)
        size += len(part)
        if size > LIMIT:
            raise OSError("its answer has no end")
    if getattr(answer, "length", 0):
        raise OSError("its answer broke off")
    return b"".join(parts)


def fetch(call):
    """One answer from the first step to the last in WHOLE seconds: a slow one cannot hold on for ever, whatever part of it is slow."""
    said = SimpleQueue()

    def work():
        try:
            with urllib.request.urlopen(call, timeout=40) as answer:
                said.put((whole(answer), None))
        except Exception as error:
            said.put((None, error))
    threading.Thread(target=work, daemon=True).start()
    try:
        data, error = said.get(timeout=WHOLE)
    except Empty:
        raise Unreachable(f"{call.full_url}: no whole answer in {WHOLE} seconds") from None
    if error:
        raise error
    return data


def get(url, tries=4, method="GET"):
    head = {"User-Agent": "impossible-drift", "Cache-Control": "no-cache"}
    for turn in range(tries):
        try:
            call = urllib.request.Request(url, headers=head, method=method)     # a new one each time: urllib leaves its proxy and its redirects in it
            if url.startswith("https://api.github.com/") and os.environ.get("GH_TOKEN"):
                call.add_unredirected_header("Authorization", "Bearer " + os.environ["GH_TOKEN"])     # an ordinary header goes along to any host an answer sends to
            return fetch(call)
        except urllib.error.HTTPError as error:
            if error.code in (404, 410):
                return None
            why = f"answers {error.code}"
        except (OSError, ValueError, http.client.HTTPException) as error:
            why = str(error)
        time.sleep(2 * 3 ** turn if turn < tries - 1 else 0)
    raise Unreachable(f"{url}: {why}")


def told(url):
    """The JSON object an address answers with, or None when it is not there."""
    data = get(url)
    try:
        answer = None if data is None else json.loads(data)
    except (ValueError, RecursionError):
        answer = ""
    if answer is not None and not isinstance(answer, dict):
        raise Unreachable(f"{url}: what came is no JSON object")
    return answer


def blob(data):
    return sha1(b"blob %d\0" % len(data) + data).hexdigest()


MODES = {"blob": ("100644", "100755", "120000"), "tree": ("040000",), "commit": ("160000",)}


def tree(owner):
    """The commit, and {path: (digest, may it be run)} of every file. None for may it be run: a link or a module, no file."""
    def right(path):
        return isinstance(path, str) and path not in ("", ".") and str(PurePosixPath(path)) == path and path[0] != "/" and not {"..", ".git"} & set(PurePosixPath(path).parts) and "\0" not in path

    def digest_of(value):
        return isinstance(value, str) and re.fullmatch("[0-9a-f]{40}", value)
    answer = told(f"https://api.github.com/repos/{owner}/git/trees/main?recursive=1") or {}
    listed = answer.get("tree")
    if not isinstance(listed, list) or answer.get("truncated") is not False or not digest_of(answer.get("sha")) \
            or not all(isinstance(e, dict) and right(e.get("path")) and digest_of(e.get("sha")) and e.get("mode") in MODES.get(e.get("type"), ()) for e in listed) \
            or len({e["path"] for e in listed}) != len(listed):
        raise Unreachable(f"{owner}: its files could not be listed")
    return answer["sha"], {e["path"]: (e["sha"], {"100644": False, "100755": True}.get(e["mode"])) for e in listed if e["type"] != "tree"}


def known(paths):
    """What git here keeps of these files and folders: the path of each file and its blob."""
    said = subprocess.run(["git", "ls-files", "-sz", "--", *paths], cwd=ROOT, capture_output=True).stdout.decode() if paths else ""     # no git, nothing kept
    return {path: head.split()[1] for head, path in (entry.split("\t", 1) for entry in said.split("\0") if entry)}


def kept(path, ours, there=None):
    """Whether nothing is lost when this file goes: git here has it as it is, or it is the owner's already."""
    if not path.is_symlink() and not path.exists():
        return True
    now = blob(os.fsencode(os.readlink(path)) if path.is_symlink() else path.read_bytes())
    return now in (ours.get(str(path.relative_to(ROOT))), there)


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
    faults, left, gone, fetch, links = [], [], [], {}, []
    for here, source in sorted((whole | pairs).items()):
        path = ROOT / here
        way = next((p for p in path.parents if p != ROOT and p.is_relative_to(ROOT) and p.is_symlink()), None)
        if way:     # behind it may stand what is not ours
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
    new = {}
    for here, source in fetch.items():
        for place in (commit, "main"):
            data = get(f"https://raw.githubusercontent.com/{row['owner']}/{place}/{quote(source)}")
            if data is not None and blob(data) == there[source][0]:
                new[here] = data
                break
        else:
            raise Unreachable(f"{source}: what came is not what the owner lists")
    def still(here, owner=None):
        """Looked at again before it is touched: somebody may have worked on it while the files came."""
        path = ROOT / here
        good = kept(path, ours, owner) and not any(p.is_symlink() for p in path.parents if p != ROOT and p.is_relative_to(ROOT))
        if not good:
            left.append(f"{here}: it was changed here while the repair was made")
        return good
    done = []
    for here, data in new.items():
        if not still(here, there[fetch[here]][0]):
            continue
        path = ROOT / here
        path.parent.mkdir(parents=True, exist_ok=True)
        save(path, data, 0o755 if there[fetch[here]][1] else 0o644)
        done.append(here)
    for here in gone:
        if still(here):
            (ROOT / here).unlink()
            done.append(here)
    return faults, sorted(done), left


def values(row):
    said = told(f"https://raw.githubusercontent.com/{row['owner']}/main/{quote(row['source'])}")
    ours = json.loads((ROOT / row["here"]).read_bytes())[row["under"]]
    if said is None:
        return ["its source is gone"]
    theirs = said.get(row["under"])
    if not theirs or not isinstance(theirs, dict):     # whole JSON, so it was committed like that: a person looks, and no later answer mends it
        return [f"{row['source']} of the owner has no values under {row['under']!r}"]
    return [f"{k}: {v} here, and the owner has {theirs.get(k, 'it no more')}" for k, v in ours.items() if theirs.get(k) != v]


def made(row, repair):
    run = lambda command: subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    first = run(row["check"])
    if not first.returncode:
        return [], [], []
    faults = [(first.stdout + first.stderr).strip() or "its check fails"]
    if first.returncode == os.EX_TEMPFAIL:
        raise Unreachable(faults[0])
    if not repair or "make" not in row:
        return faults, [], faults
    before = {ROOT / here: (ROOT / here).read_bytes() if (ROOT / here).is_file() else None for here in row["here"]}
    done = run(row["make"])
    second = done if done.returncode else run(row["check"])
    if not second.returncode:
        return faults, row["here"], []
    for path, data in before.items():     # not repaired: the files are what they were, so that no later row is made from half a repair
        if data is None:
            path.unlink(missing_ok=True)
        elif not path.is_file() or path.read_bytes() != data:
            save(path, data)
    if second.returncode == os.EX_TEMPFAIL:
        raise Unreachable((second.stdout + second.stderr).strip() or faults[0])
    faults.append("after its repair: " + ((second.stdout + second.stderr).strip() or "its check fails"))
    return faults, [], faults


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
        got = get(address + f"?drift={int(time.time())}")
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
    return isinstance(m, dict) and all(isinstance(m.get(k), str) and m[k].strip() for k in ("name", "short", "kind", "line", "repository")) \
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
    f["links"] = said
    save(ROOT / "family.json", json.dumps(f, indent=2, ensure_ascii=False) + "\n")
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
        said = [f"its look broke off: {type(error).__name__}: {error}"]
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
