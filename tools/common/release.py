"""A release: the version, the archives, the draft that is read back, and what the page says of the newest one. The
repository gives its name and what its archives hold; its own tools/release.py calls main().

    python3 tools/release.py --check [v1.0.0]                  the version, the notes and the tag belong together
    python3 tools/release.py --out build/release               the archives, SHA256SUMS and notes.md, in a new folder
    python3 tools/release.py --publish v1.0.0 --from <folder>  release.yml only: a draft, read back, then public
    python3 tools/release.py --newest [--write]                is release.json the newest public release?

The version stands in family.json and the notes in CHANGELOG.md, newest first.
"""
import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import drift
from .shell import ROOT, Refused, commit_of, digest, facts, save

NUMBER = r"(?:0|[1-9]\d{0,5})"
VERSION = re.compile(rf"{NUMBER}\.{NUMBER}\.{NUMBER}", re.ASCII)
SUMS, NOTES = "SHA256SUMS", "notes.md"
HOSTS = ("https://api.github.com/", "https://uploads.github.com/")     # nobody else gets the token
US = "github-actions[bot]"     # who makes the drafts of release.yml


def order(version):
    return tuple(int(n) for n in version.split("."))


def entries(text):
    """[(version, date, text)] of CHANGELOG.md, newest first."""
    title, *parts = re.split(r"(?m)^## ", text)
    for line in "\n".join([title.partition("\n")[2], *(p.partition("\n")[2] for p in parts)]).splitlines():
        if re.match(r"\s*#{1,2}(?!#)", line):
            raise Refused(f"CHANGELOG.md: {line!r} is not of the form '## 1.0.0 (2026-12-24)'")
    if not parts:
        raise Refused("CHANGELOG.md has no entry")
    found = []
    for part in parts:
        head, _, body = part.partition("\n")
        said = re.fullmatch(rf"({VERSION.pattern}) \((\d{{4}}-\d\d-\d\d)\)", head, re.ASCII)
        if not said:
            raise Refused(f"CHANGELOG.md: '## {head}' is not of the form '## 1.0.0 (2026-12-24)'")
        version, date = said.groups()
        try:
            datetime.date.fromisoformat(date)
        except ValueError:
            raise Refused(f"CHANGELOG.md: {version} has no real date: {date}") from None
        if not body.strip():
            raise Refused(f"CHANGELOG.md: {version} says nothing")
        if found and order(version) >= order(found[-1][0]):
            raise Refused(f"CHANGELOG.md: {version} stands below {found[-1][0]} and is not older")
        found.append((version, date, body.strip()))
    return found


def current(root, tag=None):
    """(version, date, notes) of this commit."""
    said = facts(root)
    version = said.get("version") if isinstance(said, dict) else None
    if not isinstance(version, str) or not VERSION.fullmatch(version):
        raise Refused(f"family.json: the version {version!r} is not three numbers such as 1.0.0")
    newest = entries((root / "CHANGELOG.md").read_text(encoding="utf-8"))[0]
    if newest[0] != version:
        raise Refused(f"the newest entry of CHANGELOG.md is {newest[0]}, and family.json says {version}")
    if tag is not None and tag != f"v{version}":
        raise Refused(f"the tag {tag} is not v{version}, the version of family.json")
    return newest


def contents(root, archives):
    """(version, {name: bytes}) of every file of the release of this commit. archives(root, version) gives {name: bytes}."""
    version, _, notes = current(root)
    files = dict(archives(root, version))
    files[SUMS] = "".join(f"{digest(files[name])}  {name}\n" for name in sorted(files)).encode()
    files[NOTES] = (notes + "\n").encode()
    return version, files


def build(root, out, archives):
    if os.path.lexists(out):
        raise Refused(f"{out} exists already; a release is built into a new folder")
    version, files = contents(root, archives)
    out.parent.mkdir(parents=True, exist_ok=True)
    made = Path(tempfile.mkdtemp(prefix=".release-", dir=out.parent))
    try:
        for name, content in files.items():
            (made / name).write_bytes(content)
        made.chmod(0o755)
        made.rename(out)
    except BaseException:
        shutil.rmtree(made, ignore_errors=True)
        raise
    return version, files


def pages(ask, address):
    """Every entry of a list that GitHub gives in pages of 100."""
    found = []
    for page in range(1, 51):
        some = ask(f"{address}?per_page=100&page={page}")
        if not isinstance(some, list):
            raise ValueError(f"{address} is no list")
        found += some
        if len(some) < 100:
            return found
    raise ValueError(f"{address} has no end")


class GitHub:
    """What a release needs of GitHub, each call once: a run that breaks off is started again as a whole."""

    def __init__(self, repository, token):
        self.home, self.token = f"https://api.github.com/repos/{repository}", token

    def ask(self, address, method="GET", data=None, kind="application/json", take="application/vnd.github+json"):
        address = self.home + address if address.startswith("/") else address
        if not address.startswith(HOSTS):
            raise Refused(f"GitHub sends to {address}, which does not get the token")
        call = urllib.request.Request(address, data=data, method=method,
                                      headers={"User-Agent": "impossible-release", "Accept": take, "Content-Type": kind})
        call.add_unredirected_header("Authorization", "Bearer " + self.token)     # a file comes from another host, which must not see it
        content = drift.fetch(call)     # it knows an answer without an end, one that breaks off and one that takes for ever
        return json.loads(content) if content and take != "application/octet-stream" else content

    def releases(self, tag):
        return [r for r in pages(self.ask, "/releases") if r["tag_name"] == tag]

    def commit(self, tag):
        """The commit that the tag names now, or None."""
        try:
            there = self.ask(f"/git/ref/tags/{tag}")["object"]
            while there["type"] == "tag":
                there = self.ask(f"/git/tags/{there['sha']}")["object"]
        except urllib.error.HTTPError as error:
            if error.code == 404:
                error.close()
                return None
            raise
        return there["sha"]

    def draft(self, tag, title, notes):
        return self.ask("/releases", "POST", json.dumps({"tag_name": tag, "name": title, "body": notes, "draft": True}).encode())

    def add(self, release, name, content):
        self.ask(release["upload_url"].partition("{")[0] + f"?name={name}", "POST", content, "application/octet-stream")

    def read(self, release, wanted):
        """The release as GitHub has it now, and [(name, content)] of its files; one that nobody wants is not taken."""
        now, files = self.ask(f"/releases/{release['id']}"), pages(self.ask, f"/releases/{release['id']}/assets")
        names = [a["name"] for a in files]
        return now, [(a["name"], self.ask(a["url"], take="application/octet-stream") if a["name"] in wanted and names.count(a["name"]) == 1 else None) for a in files]

    def state(self, release):
        now = self.ask(f"/releases/{release['id']}")
        return now.get("id"), now.get("tag_name"), (now.get("author") or {}).get("login"), now.get("draft")

    def remove(self, release):
        self.ask(f"/releases/{release['id']}", "DELETE")

    def open(self, release):
        # "legacy": GitHub calls the highest version the latest, so a release of an older one never becomes it
        self.ask(f"/releases/{release['id']}", "PATCH", json.dumps({"draft": False, "make_latest": "legacy"}).encode())

    def close(self, release):
        self.ask(f"/releases/{release['id']}", "PATCH", json.dumps({"draft": True}).encode())


class Older(Refused):
    """GitHub still shows the draft of a release that is public: its answer is older than the publication, and proves nothing."""


def same(hub, release, tag, title, notes, wanted, draft):
    """Refuses unless GitHub gives back what was built, as the release it is meant to be; the release as GitHub has it."""
    now, files = hub.read(release, wanted)
    got = dict(files)
    faults = [f"GitHub's {what} is {now.get(what)!r} and not {right!r}" for what, right in (("id", release["id"]), ("tag_name", tag), ("prerelease", False), ("draft", draft)) if (type(now.get(what)), now.get(what)) != (type(right), right)]     # 1 is not True
    faults += [f"{n} is missing" for n in sorted(wanted.keys() - got.keys())] + [f"{n} is not a file of this release" for n in sorted(got.keys() - wanted.keys())]
    faults += [f"{n} is there twice" for n in sorted(got) if sum(name == n for name, _ in files) > 1]
    faults += [f"{n} came back changed" for n in sorted(wanted.keys() & got.keys()) if got[n] != wanted[n]]
    faults += [f"the {what} came back changed" for what, a, b in (("title", now["name"], title), ("text", (now["body"] or "").replace("\r\n", "\n").strip(), notes.strip())) if a != b]
    if faults:
        raise (Older if now.get("draft") is True and not draft else Refused)("; ".join(faults))
    return now


def publish(root, tag, folder, hub, commit, archives):
    version, _, notes = current(root, tag)
    title = f"{facts(root)['name']} {version}"
    built = {p.name: p.read_bytes() for p in folder.iterdir()}
    if built != contents(root, archives)[1]:
        raise Refused(f"{folder} is not what --out makes of this commit")
    del built[NOTES]     # it is the text of the release

    def still():
        there = hub.commit(tag)
        if there != commit:
            raise Refused(f"the tag {tag} names {there or 'nothing'}, and {commit} was tested and built")

    still()
    there = hub.releases(tag)
    if any(type(r.get("id")) is not int or type(r.get("draft")) is not bool or type(r.get("prerelease")) is not bool for r in there):
        raise Refused(f"GitHub's list of the releases of {tag} is not whole; nothing was changed")
    public, drafts = [r for r in there if not r["draft"]], [r for r in there if r["draft"]]
    if public:
        same(hub, public[0], tag, title, notes, built, False)
        return f"{title} is public already, and is what was built: {public[0]['html_url']}"
    strange = [r["author"]["login"] for r in drafts if r["author"]["login"] != US]
    if strange:
        raise Refused(f"{', '.join(strange)} has a draft of {tag}; look at it and take it away first")
    for old in drafts:
        state = hub.state(old)
        if state != (old["id"], tag, US, True) or state[-1] is not True:     # asked again, for itself, before it goes
            raise Refused(f"the release {old['id']} is not the draft that GitHub's list says; nothing was changed")
        hub.remove(old)
    new = hub.draft(tag, title, notes)
    for name in sorted(built):
        hub.add(new, name, built[name])
    same(hub, new, tag, title, notes, built, True)
    still()
    hub.open(new)
    try:
        still()     # moved in this very moment
        for wait in (2, 4, 8, 16, None):     # an answer may be older than the publication
            try:
                now = same(hub, new, tag, title, notes, built, False)
                break
            except Refused:
                if wait is None:
                    raise
            time.sleep(wait)
        still()
    except Older as error:
        raise Refused(f"{error}; it was made public, so run this again") from None
    except Refused as error:
        hub.close(new)     # public, and not what was tested: it does not stay so
        raise Refused(f"{error}; the release is a draft again") from None
    return f"{title} is public: {now['html_url']}"


def here(root):
    """The commit of this folder, when its files are the ones of that commit."""
    changed = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=root, capture_output=True, text=True, check=True).stdout
    if changed:
        raise Refused(f"these files are not the ones of the commit: {changed.strip()[:200]}")
    return commit_of(root)


def newest(repository):
    """What release.json has to say: {} before the first release. Raises Unreachable when nobody can say."""
    address = f"https://api.github.com/repos/{repository}/releases"
    try:
        said = pages(lambda page: drift.strict(drift.get(page) or b""), address)
        if any(type(r[key]) is not bool for r in said for key in ("draft", "prerelease")):
            raise ValueError
        found = [r for r in said if not r["draft"] and not r["prerelease"] and r["tag_name"][:1] == "v" and VERSION.fullmatch(r["tag_name"][1:])]
        best = max(found, key=lambda r: order(r["tag_name"][1:]), default=None)
        if best is None:
            return {}
        date = datetime.datetime.strptime(best["published_at"], "%Y-%m-%dT%H:%M:%SZ").date().isoformat()
    except (ValueError, TypeError, KeyError, IndexError) as error:
        raise drift.Unreachable(f"{address}: a broken answer ({type(error).__name__})") from None
    return {"version": best["tag_name"][1:], "date": date, "address": f"https://github.com/{repository}/releases/tag/{best['tag_name']}"}


def renew(root, write):
    place = root / "release.json"
    stands = lambda: place.read_text(encoding="utf-8") if place.exists() else None
    old = stands()     # before GitHub is asked, which takes a while
    try:
        want = newest(facts(root)["repository"])
    except drift.Unreachable as error:
        print(f"nobody can say now which release is the newest: {error}")
        return os.EX_TEMPFAIL     # drift.py: unreachable, and nothing changes
    text = json.dumps(want, indent=2) + "\n"
    if old == text:
        return 0
    known = json.loads(old).get("version") if old is not None else None
    if known and (not want or order(want["version"]) < order(known)):     # an answer that is not whole looks the same
        print(f"release.json names {known}, and GitHub shows {want.get('version', 'no release')}: if {known} was really taken back, a person writes {{}} into release.json and runs this again")
        return 1
    if not write:
        print(f"release.json is not the newest release, {want.get('version', 'none')}: python3 tools/release.py --newest --write")
        return 1
    if not save(place, text, sure=lambda: stands() == old):
        print("release.json was changed while GitHub was asked: run this again")
        return 1
    return 0


def main(archives, words=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    one = parser.add_mutually_exclusive_group(required=True)
    one.add_argument("--check", nargs="?", const="", metavar="TAG")
    one.add_argument("--out", type=Path)
    one.add_argument("--publish", metavar="TAG")
    one.add_argument("--newest", action="store_true")
    parser.add_argument("--from", type=Path, dest="folder")
    parser.add_argument("--write", action="store_true")
    asked = parser.parse_args(words)
    if (asked.folder is None) != (asked.publish is None) or asked.write and not asked.newest:
        parser.error("--publish goes with --from, and --write with --newest")
    try:
        if asked.newest:
            return renew(ROOT, asked.write)
        if asked.out:
            version, files = build(ROOT, asked.out, archives)
            print(f"{version}: {len(files)} files in {asked.out}")
        elif asked.publish:
            if not os.environ.get("GH_TOKEN"):
                raise Refused("GH_TOKEN is not set; release.yml publishes, not a computer")
            print(publish(ROOT, asked.publish, asked.folder, GitHub(facts()["repository"], os.environ["GH_TOKEN"]), here(ROOT), archives))
        else:
            print(current(ROOT, asked.check or None)[0])
    except (Refused, OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        print(f"release: {error}", file=sys.stderr)
        return 1
    return 0
