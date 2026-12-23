#!/usr/bin/env python3
"""Find what differs from its source, and keep it repaired: python3 tools/repo_drift.py --check

  --check         the assets, their built files, README.md, the website in git, its links, the About box and the pictures
                  that come from other repositories
  --live          every file of the live website, byte for byte, against a website that is made now
  --wait MINUTES  with --live: ask again for the files that differ, for a website that is on its way
  --repair        --live, and where it differs one new publication and a wait until the live website is right
  --reviewed GUIDE    write into the first line of a guide that it was read today against its sources
  --report        with --check: one GitHub issue for each fault, updated by the next run and closed when the fault is gone

Nothing here changes a source. Three kinds of repair, named with each fault: "publish" makes the live copy again,
"make" is a command that makes a generated file again, and "person" needs one, so --report opens an issue.
Exit 0: no fault. Exit 1: a fault. Exit 3: only servers that did not answer.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from hashlib import sha256
import http.client
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from typing import NamedTuple
import urllib.error
from urllib.parse import quote, unquote

if __package__:
    from . import repository
else:
    import repository

ROOT = Path(__file__).resolve().parents[1]
RAW = "https://raw.githubusercontent.com/rizonesoft/"
TITLE = "Drift: "


class Fault(NamedTuple):
    place: str
    text: str
    repair: str  # publish, make, person or wait


def digest(data):
    return sha256(data).hexdigest()


def published(address):
    """The bytes of one of some two thousand files, too many for the process of its own that repository.fetch gives each."""
    for last in (False, True):
        try:
            return b"".join(repository.read(address, repository.MOST, repository.SECONDS))
        except (OSError, http.client.HTTPException) as error:
            if last or isinstance(error, urllib.error.HTTPError):
                raise ValueError(f"{address}: {error}") from None


def different(address, wanted, repair):
    """The fault of one address whose bytes should have a digest, or None."""
    for pause in (5, 20, 60, 60, 0):
        try:
            if digest(published(address)) == wanted:
                return None
            return Fault(address, "holds other bytes than its source", repair)
        except ValueError as error:
            if "HTTP Error 404" in str(error):
                return Fault(address, "is missing", repair)
            if "HTTP Error 429" not in str(error) or not pause:
                return Fault(address, f"does not answer: {error}", "wait")
            time.sleep(pause)  # GitHub Pages asks for a slower pace


def assets():
    """Every file that the manifest names, by its digest, and every picture that is built from them."""
    manifest = json.loads((ROOT / "pack/manifest.json").read_bytes())
    for asset in manifest["assets"]:
        for part in [asset, *asset.get("variants", {}).values()]:
            path = ROOT / part["source"]
            if not path.is_file() or digest(path.read_bytes()) != part["sha256"]:
                yield Fault(part["source"], f"is not the {asset['kind']} {asset['name']} of pack/manifest.json", "person")
    done = subprocess.run([sys.executable, "-B", "tools/check.py"], cwd=ROOT, capture_output=True, text=True)
    if done.returncode:
        for line in done.stderr.splitlines():
            yield Fault("tools/check.py", line, "person")


def made():
    """The parts of the repository that a command makes from another file."""
    try:
        for name in repository.take_family(check=True):
            yield Fault("design/family.json", f"differs from the list of Impossible SDK in {name} (python3 tools/repository.py --family, then python3 tools/repository.py)", "make")
    except ValueError as error:
        yield Fault("design/family.json", str(error), "wait")
    for tool, place in (("repository.py", "README.md"), ("readme_picture.py", "docs/images"), ("showcase.py", "site"), ("program_banners.py", "identity/programs")):
        done = subprocess.run([sys.executable, "-B", f"tools/{tool}", "--check"], cwd=ROOT, capture_output=True, text=True)
        if done.returncode:
            yield Fault(place, f"{done.stderr.strip()} (python3 tools/{tool})", "make")


def outside():
    """What GitHub and the family show: every address, the badges and the About box."""
    for task, place in ((repository.links, "links"), (lambda: repository.about(check=True), "About box")):
        try:
            task()
        except (SystemExit, ValueError) as error:
            for line in str(error).removeprefix("error: ").splitlines():
                yield Fault(place, line, "person")


def borrowed():
    """The scenes of Screensavers and the symbols of Impossible SDK, against the main branch of their repositories."""
    guide = (ROOT / "docs/program-banners.md").read_text(encoding="utf-8")
    asked = []
    for name, wanted in re.findall(r"^\| (\w+) \| [^|]+ \| `(\w{64})` \|$", guide, re.M):
        asked.append((f"{RAW}Screensavers/HEAD/design/frames/{name}-38.png", wanted))
    symbols = re.findall(r"^\| (\w+) \| (\w+) \| (U\+\w+) \| `(\w{64})` \|$", guide, re.M)
    for name, style, _, wanted in symbols:
        asked.append((f"{RAW}ImpossibleSDK/HEAD/icons/{style.lower()}/{name}.20.svg", wanted))
    if len(asked) != 21:
        raise ValueError("docs/program-banners.md: six scenes and fifteen symbols are listed there")
    with ThreadPoolExecutor(8) as pool:
        yield from filter(None, pool.map(lambda one: different(*one, "person"), asked))
    index = f"{RAW}ImpossibleSDK/HEAD/icons/index.json"
    try:
        points = {entry["name"]: entry["codepoint"] for entry in json.loads(repository.fetch(index))}
    except ValueError as error:
        yield Fault(index, f"does not answer: {error}", "wait")
        return
    for name, _, point, _ in symbols:
        if points.get(name) != point:
            yield Fault(index, f"names {points.get(name)} for {name}, not {point}", "person")


def live(folder, minutes=0):
    """Every file of the website that tools/showcase.py made, against the published one."""
    home = json.loads((ROOT / "design/repository.json").read_bytes())["homepage"]
    files = sorted(path for path in folder.rglob("*") if path.is_file())
    if not files:
        raise ValueError(f"{folder} holds no website")
    wanted = every = {home + quote(path.relative_to(folder).as_posix()): digest(path.read_bytes()) for path in files}
    end = time.monotonic() + 60 * minutes
    while True:
        with ThreadPoolExecutor(8) as pool:
            faults = list(filter(None, pool.map(lambda address: different(address, wanted[address], "publish"), wanted)))
        if not faults and len(wanted) < len(files):  # another publication may have changed what was right before
            wanted = every
            continue
        if not faults or time.monotonic() >= end:
            return faults
        wanted = {fault.place: every[fault.place] for fault in faults}
        time.sleep(30)


GUIDES = ("README.md", "docs/icons.md", "docs/cursors.md", "docs/program-banners.md")
LINE = re.compile(r"<!-- page: sources=(\S+) reviewed=(\S+) seen=(\w+) -->")


def seen(sources):
    """One digest of the sources of a guide: of a folder, every file that git tracks there."""
    listed = subprocess.run(["git", "ls-files", "-z", "--", *sources], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\0")
    return digest("".join(f"{path} {digest((ROOT / path).read_bytes())}\n" for path in sorted(filter(None, listed))).encode())[:12]


def reviewed(guide):
    path = ROOT / guide
    first, rest = path.read_text(encoding="utf-8").split("\n", 1)
    found = LINE.fullmatch(first)
    if guide not in GUIDES or not found:
        raise ValueError(f"{guide}: needs a first line with its sources, <!-- page: sources=a,b reviewed=0 seen=0 -->")
    repository.write(path, f"<!-- page: sources={found[1]} reviewed={date.today()} seen={seen(found[1].split(','))} -->\n{rest}".encode())
    return 0


def guides():
    """What a guide names and is not there, and whether its sources changed since somebody read it against them."""
    for guide in GUIDES:
        text = (ROOT / guide).read_text(encoding="utf-8")
        found = LINE.fullmatch(text.split("\n", 1)[0])
        if not found:
            yield Fault(guide, "names no sources in its first line", "person")
            continue
        sources = found[1].split(",")
        gone = [source for source in sources if not (ROOT / source).exists()]
        yield from (Fault(guide, f"names the source {source}, which is not there", "person") for source in gone)
        try:
            if date.fromisoformat(found[2]) > date.today() + timedelta(days=1):
                yield Fault(guide, f"was reviewed in the future, on {found[2]}", "person")
        except ValueError:
            yield Fault(guide, f"has no day of review: {found[2]}", "person")
        if not gone and seen(sources) != found[3]:
            yield Fault(guide, f"was not read again after its sources changed; read it against {', '.join(sources)}, then run python3 tools/repo_drift.py --reviewed {guide}", "person")
        for target in sorted(set(re.findall(r"\]\(([^)#\s]+)[^)]*\)", text))):
            if not re.match(r"\w+:", target) and not (ROOT / guide).parent.joinpath(unquote(target)).exists():
                yield Fault(guide, f"links to {target}, which is not there", "person")
        for tool, options in sorted(set(re.findall(r"python3 ((?:tools|scripts)/[\w/-]+\.py)([^`\n|&;]*)", text))):
            if not (ROOT / tool).is_file():
                yield Fault(guide, f"names {tool}, which is not there", "person")
                continue
            source = (ROOT / tool).read_text(encoding="utf-8")
            for option in re.findall(r"(?<!\S)--[a-z][a-z-]*", options):
                if option != "--help" and option not in source:
                    yield Fault(guide, f"gives {tool} the option {option}, which it does not have", "person")


def repair():
    """Publish once more where the live website differs, unless main moved on and brings its own publication."""
    faults = website(0)
    for fault in faults[:20]:
        print(f"{fault.repair}: {fault.place} {fault.text}")
    if not any(fault.repair == "publish" for fault in faults):
        print("the live website equals this commit" if not faults else "some files did not answer, so nothing is known")
        return 3 if faults else 0
    name = json.loads((ROOT / "design/repository.json").read_bytes())["repository"]
    moved = lambda: json.loads(repository.gh("api", f"repos/{name}/commits/main"))["sha"] != subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    if moved():
        print("main moved on, and its own publication brings the new website")
        return 0
    repository.gh("workflow", "run", "pages.yml", "--repo", name, "--ref", "main")
    faults = website(20)
    if not faults:
        print("published again, and the live website equals this commit")
        return 0
    if moved():
        print("main moved on during the wait, and its own publication brings the new website")
        return 0
    print(f"{len(faults)} files still differ after a new publication, such as {faults[0].place}")
    return 1


def everything():
    yield from assets()
    yield from guides()
    yield from made()
    yield from outside()
    yield from borrowed()


def website(minutes):
    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary) / "website"
        subprocess.run([sys.executable, "-B", "tools/showcase.py", "--out", folder], cwd=ROOT, check=True)
        return live(folder, minutes)


def report(faults):
    """One open issue for each place that a person must repair. A run without that fault closes it."""
    name = json.loads((ROOT / "design/repository.json").read_bytes())["repository"]
    wanted = {}
    for fault in faults:
        if fault.repair in ("person", "make"):
            wanted.setdefault(fault.place, []).append(f"- {fault.text}")
    # The mark in its text makes an issue ours. The list, unlike the search, has a new issue at once.
    listed = json.loads(repository.gh("issue", "list", "--repo", name, "--state", "open", "--limit", "1000", "--json", "number,body"))
    opened = {found[1]: issue for issue in listed if (found := re.match(r"<!-- repo_drift: (.+?) -->", issue["body"]))}
    for place, lines in wanted.items():
        body = "\n".join([f"<!-- repo_drift: {place} -->", *lines, "", "Found by `python3 tools/repo_drift.py --check`. The next run without this fault closes the issue."])
        if place not in opened:
            repository.gh("issue", "create", "--repo", name, "--title", TITLE + place, "--body", body)
        elif opened[place]["body"].replace("\r", "").strip() != body:
            repository.gh("issue", "edit", str(opened[place]["number"]), "--repo", name, "--body", body)
    waiting = any(fault.repair == "wait" for fault in faults)
    for place, issue in opened.items():
        if place not in wanted and not waiting:  # a server that did not answer proves nothing
            repository.gh("issue", "close", str(issue["number"]), "--repo", name, "--comment", "The fault is gone.")


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    chosen = parser.add_mutually_exclusive_group(required=True)
    chosen.add_argument("--check", action="store_true")
    chosen.add_argument("--live", action="store_true")
    chosen.add_argument("--repair", action="store_true")
    chosen.add_argument("--reviewed", metavar="GUIDE")
    parser.add_argument("--wait", type=float, metavar="MINUTES")
    parser.add_argument("--report", action="store_true")
    options = parser.parse_args(arguments)
    if options.report and not options.check or options.wait is not None and not options.live:
        parser.error("--report belongs to --check, and --wait to --live")
    if options.reviewed:
        return reviewed(options.reviewed)
    if options.repair:
        return repair()
    faults = list(website(options.wait or 0) if options.live else everything())
    for fault in faults:
        print(f"{fault.repair}: {fault.place} {fault.text}")
    if options.report:
        report(faults)
    if not faults:
        print("everything equals its source")
    return 0 if not faults else 3 if all(fault.repair == "wait" for fault in faults) else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ValueError as error:
        sys.exit(f"error: {error}")
