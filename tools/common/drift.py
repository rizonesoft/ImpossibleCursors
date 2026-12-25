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
  made   written by a command here. "check" says whether it is right and "make" repairs it.
  live   the website: every file it serves is the one built from this commit. Repaired by publishing again.
  about  the box on GitHub. A workflow may read it, not write it: --about does that on the operator's computer.
  family the members of the family as Impossible SDK lists them. Repaired.
  links  the addresses of the family answer.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha1
from urllib.parse import quote

from common.shell import MARK, ROOT, digest, facts

SDK = "rizonesoft/ImpossibleSDK"
KEYS = ("name", "short", "header", "kind", "line", "site", "repository")
# What others are made of comes first: the README is made from the family and from copied files.
ORDER = ("family", "copy", "values", "made", "about", "links", "live")
ADDRESS = re.compile(r"https://[a-z0-9.-]+(?:/[A-Za-z0-9._-]+)*/?")


class Unreachable(Exception):
    pass


def get(url, tries=4, method="GET"):
    head = {"User-Agent": "impossible-drift", "Cache-Control": "no-cache"}
    for turn in range(tries):
        try:
            call = urllib.request.Request(url, headers=head, method=method)     # a new one each time: urllib leaves its proxy and its redirects in it
            if url.startswith("https://api.github.com/") and os.environ.get("GH_TOKEN"):
                call.add_unredirected_header("Authorization", "Bearer " + os.environ["GH_TOKEN"])     # an ordinary header goes along to any host an answer sends to
            with urllib.request.urlopen(call, timeout=40) as answer:
                return answer.read()
        except urllib.error.HTTPError as error:
            if error.code in (404, 410):
                return None
            why = f"answers {error.code}"
        except (OSError, ValueError) as error:
            why = str(error)
        time.sleep(2 * 3 ** turn if turn < tries - 1 else 0)
    raise Unreachable(f"{url}: {why}")


def blob(data):
    return sha1(b"blob %d\0" % len(data) + data).hexdigest()


def tree(owner):
    """The commit, and {path: (digest, may it be run)} of every file."""
    answer = json.loads(get(f"https://api.github.com/repos/{owner}/git/trees/main?recursive=1") or b"{}")
    if "tree" not in answer or answer.get("truncated"):
        raise Unreachable(f"{owner}: its files could not be listed")
    return answer["sha"], {e["path"]: (e["sha"], e["mode"] == "100755") for e in answer["tree"] if e["type"] == "blob"}


def copy(row, repair):
    """All of a row is fetched before one file of it is written, so a download that fails leaves everything as it was."""
    commit, there = tree(row["owner"])
    pairs, whole = dict(row.get("files", {})), {}
    for here, source in row.get("folders", {}).items():
        own = sorted(p for p in (ROOT / here).rglob("*") if p.is_file() and "__pycache__" not in p.parts and "node_modules" not in p.parts)
        whole |= {str(p.relative_to(ROOT)): f"{source}/{p.relative_to(ROOT / here)}" for p in own}
        whole |= {here + p.removeprefix(source): p for p in there if p.startswith(source + "/")}
    if not any(source in there for source in (*pairs.values(), *whole.values())):
        return ["its source is gone"], [], ["its source is gone"]
    faults, left, gone, fetch = [], [], [], {}
    for here, source in sorted((whole | pairs).items()):
        path = ROOT / here
        if source not in there:
            faults.append(f"{here}: the owner has it no more")
            if here in pairs:      # family.json names this file, so a person says what takes its place
                left.append(faults[-1])
            else:
                gone.append(here)
        elif not path.is_file() or (blob(path.read_bytes()), bool(path.stat().st_mode & 0o100)) != there[source]:
            faults.append(f"{here}: not the file of the owner")
            fetch[here] = source
    if not repair:
        return faults, [], faults
    new = {}
    for here, source in fetch.items():
        for place in ([commit] if len(commit) == 40 else []) + ["main"]:
            data = get(f"https://raw.githubusercontent.com/{row['owner']}/{place}/{quote(source)}")
            if data is not None and blob(data) == there[source][0]:
                new[here] = data
                break
        else:
            raise Unreachable(f"{source}: what came is not what the owner lists")
    for here, data in new.items():
        path = ROOT / here
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_name(path.name + ".new")
        part.write_bytes(data)
        part.chmod(0o755 if there[fetch[here]][1] else 0o644)
        part.replace(path)
    for here in gone:
        (ROOT / here).unlink()
    return faults, sorted([*new, *gone]), left


def values(row):
    data = get(f"https://raw.githubusercontent.com/{row['owner']}/main/{quote(row['source'])}")
    theirs, ours = json.loads(data or b"{}").get(row["under"]), json.loads((ROOT / row["here"]).read_bytes())[row["under"]]
    if not theirs:
        return ["its source is gone"]
    return [f"{k}: {v} here, and the owner has {theirs.get(k, 'it no more')}" for k, v in ours.items() if theirs.get(k) != v]


def made(row, repair):
    run = lambda command: subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    first = run(row["check"])
    if not first.returncode:
        return [], [], []
    faults = [(first.stdout + first.stderr).strip()[-400:] or "its check fails"]
    if not repair or "make" not in row:
        return faults, [], faults
    done = run(row["make"])
    return (faults, row["here"], []) if not done.returncode and not run(row["check"]).returncode else (faults, [], faults)


def live(row, built, wait=0):
    """The website serves the built files, all of them, byte for byte."""
    home, until = facts()["about"]["homepage"], time.monotonic() + wait
    want = {p: digest((built / p).read_bytes()) for p in json.loads((built / MARK).read_bytes())["files"] if p != "CNAME"}
    want[MARK] = digest((built / MARK).read_bytes())
    left = dict(want)

    def same(path):
        address = f"{home}/{quote(path.removesuffix('index.html') if path.endswith('index.html') else path)}"
        got = get(address + f"?drift={int(time.time())}")
        return path, got is not None and digest(got) == want[path]
    while True:
        with ThreadPoolExecutor(12) as pool:
            left = [p for p, right in pool.map(same, sorted(left)) if not right]
        if not left or time.monotonic() > until:
            break
        time.sleep(15)
    # The commit alone may differ: a commit that changes no page is not published, and its site.json then names the older one.
    if left == [MARK] and not wait:
        served = json.loads(get(f"{home}/{MARK}") or b"{}").get("files")
        left = [] if served == json.loads((built / MARK).read_bytes())["files"] else left
    return [f"{len(left)} of {len(want)} files are not the built ones: {', '.join(left[:6])}"] if left else []


def about(write=False):
    f = facts()
    want = {k: f["about"][k] for k in ("description", "homepage")} | {"topics": sorted(f["about"]["topics"])}
    if write:
        repo = f["repository"]
        subprocess.run(["gh", "api", "-X", "PATCH", f"repos/{repo}", "-f", f"description={want['description']}", "-f", f"homepage={want['homepage']}"], check=True, stdout=subprocess.DEVNULL)
        subprocess.run(["gh", "api", "-X", "PUT", f"repos/{repo}/topics", "--input", "-"], input=json.dumps({"names": want["topics"]}), text=True, check=True, stdout=subprocess.DEVNULL)
        if not os.environ.get("GH_TOKEN"):
            os.environ["GH_TOKEN"] = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, check=True).stdout.strip()
    has = json.loads(get(f"https://api.github.com/repos/{f['repository']}") or b"{}")
    return [f"{k} on GitHub is {has.get(k)!r}, not {v!r}" for k, v in want.items() if (sorted(has.get(k) or []) if k == "topics" else has.get(k)) != v]


def family(repair):
    said = json.loads(get(f"https://raw.githubusercontent.com/{SDK}/main/site/family.json") or b"{}").get("members")
    if not said:
        raise Unreachable("Impossible SDK shows no members")
    wrong = [str(m.get("name")) for m in said if not all(isinstance(m.get(k), str) for k in ("name", "short", "kind", "line", "repository"))
             or not all(ADDRESS.fullmatch(m[k]) for k in ("site", "repository") if m.get(k)) or m.get("header") and not m.get("site")]
    if wrong:
        faults = [f"{n}: its row in the list of Impossible SDK is not whole, or an address is not one" for n in wrong]
        return faults, [], faults
    said, f = [{k: m.get(k) for k in KEYS} for m in said], facts()
    if said == f["links"]:
        return [], [], []
    names = lambda members: {m["name"] for m in members}
    faults = [f"{n}: only {'there' if n in names(said) else 'here'}" for n in sorted(names(said) ^ names(f["links"]))] or ["a line or an address differs"]
    if not repair or f["name"] not in names(said):      # a list that does not know this repository yet is not taken
        return faults, [], faults
    f["links"] = said
    (ROOT / "family.json").write_text(json.dumps(f, indent=2, ensure_ascii=False) + "\n")
    return faults, ["family.json"], []


def links():
    ask = sorted({m[k] for m in facts()["links"] for k in ("site", "repository") if m[k]})
    with ThreadPoolExecutor(8) as pool:
        return [f"{a}: not found" for a, got in zip(ask, pool.map(get, ask)) if got is None]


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
            faults = live(row, given.built, given.wait)
        else:
            faults = {"about": about, "links": links}[row["kind"]]()
    except Unreachable as error:
        return dict(name=row["name"], state="unreachable", faults=[str(error)], repaired=[], left=[str(error)])
    return dict(name=row["name"], state="changed" if faults else "in step", faults=faults, repaired=done, left=faults if left is None else left)


def main():
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--built", type=Path)
    parser.add_argument("--repair", action="store_true")
    parser.add_argument("--about", action="store_true")
    parser.add_argument("--live-only", action="store_true")
    parser.add_argument("--wait", type=int, default=0, help="seconds a publication may take to arrive")
    parser.add_argument("--report", type=Path)
    given = parser.parse_args()
    if given.about:
        faults = about(write=True)
        print("\n".join(faults) or "GitHub says what family.json says")
        return bool(faults)
    rows = [r for r in facts()["rows"] if (r["kind"] == "live" or not given.live_only) and (r["kind"] != "live" or given.built)]
    rows.sort(key=lambda r: ORDER.index(r["kind"]))
    found = [look(row, given) for row in rows]
    for r in found:
        print(f"{r['name']}: {r['state']}" + "".join(f"\n  {f}" for f in r["faults"][:8]) + (f"\n  repaired: {', '.join(r['repaired'][:8])}" if r["repaired"] else ""))
    if given.report:
        given.report.write_text(json.dumps(found, ensure_ascii=False))
    # After a publication "nobody can say" is not good enough: the website is proven or it is not.
    return int(any(r["left"] and (r["state"] == "changed" or given.live_only) for r in found))
