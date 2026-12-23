#!/usr/bin/env python3
"""Keep the public face of this repository equal to its sources.

  python3 tools/repository.py           write the family links of design/family.json and the counts of icons/ into README.md
  python3 tools/repository.py --check   compare them and write nothing
  python3 tools/repository.py --links   ask every address, compare the badges with GitHub, and compare the listed programs
                                        with the public repositories of consumers.json
  python3 tools/repository.py --live    compare the published website with site/
  python3 tools/repository.py --family  take the family list of Impossible SDK into design/family.json
  python3 tools/repository.py --about   set the About box on GitHub from design/repository.json and read it back

tools/gallery.py puts the same family links on the website.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import http.client
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
CORE = {f"rizonesoft/{name}" for name in ("impossible-os", "ImpossibleSDK", "ImpossibleFonts", "Iodine")}
SECONDS, MOST = 30, 32 << 20  # one try of one address, and the most bytes it may send
FAMILY = "https://raw.githubusercontent.com/rizonesoft/ImpossibleSDK/HEAD/site/family.json"
WORDS = "no one two three four five six seven eight nine ten eleven twelve".split()
AGAIN = 75  # the exit code of a try that may be made again


class Silent(ValueError):
    """A server that did not answer. It proves nothing about what it holds."""


class NoAnswer(SystemExit):
    """The same for GitHub, or a login that may not ask."""


START, END = "<!-- made:family -->", "<!-- /made:family -->"


def family(root=ROOT):
    """The projects and the programs of the family, each with a name, an address and a repository."""
    return entries(json.loads((root / "design/family.json").read_bytes()))


def entries(listed):
    for entry in [*listed["links"], *listed["programs"]]:
        rules = dict(name=r"[A-Za-z][A-Za-z0-9 ]*", address=r"https://(([a-z0-9-]+\.)*impossibleos\.co|github\.com/rizonesoft)/[\w./-]*", repository=r"rizonesoft/[\w.-]+")
        if not isinstance(entry, dict) or not all(isinstance(entry.get(key), str) and re.fullmatch(rule, entry[key]) for key, rule in rules.items()):
            raise ValueError(f"design/family.json: wrong entry {entry}")
    names = [entry["repository"].lower() for entry in [*listed["links"], *listed["programs"]]]
    if twice := {name for name in names if names.count(name) > 1}:
        raise ValueError(f"design/family.json: {', '.join(sorted(twice))} stands there twice")
    missing = CORE - {entry["repository"] for entry in listed["links"]}
    if missing:
        raise ValueError(f"design/family.json: {', '.join(sorted(missing))} is missing")
    return listed["links"], listed["programs"]


def readme(text, root=ROOT):
    """README.md with the family links of family.json between their two marks."""
    if text.count(START) != 1 or text.count(END) != 1 or text.index(START) > text.index(END):
        raise ValueError(f"README.md needs {START} and {END}, once each")
    row = lambda entries: " · ".join(f"[{entry['name']}]({entry['address']})" for entry in entries)
    projects, programs = family(root)
    line = "\r\n" if f"{START}\r\n" in text else "\n"
    block = f"{START}\n{row(projects)}\n\nPrograms: {row(programs)}\n{END}".replace("\n", line)
    text = text[:text.index(START)] + block + text[text.index(END) + len(END):]
    for folder, rule, number in counts(root):
        text, found = re.subn(rf"(?m)^(\| \[`{folder}/`\]\({folder}/\) \| {rule[0]})\w+(?={rule[1]})", rf"\g<1>{number}", text)
        if found != 1:
            raise ValueError(f"README.md needs one row for {folder}/ with its number")
    return text


def counts(root):
    """Each number of the table of folders: its row, the words before and behind it, and what it is now."""
    word = lambda n: WORDS[n] if n < len(WORDS) else str(n)
    drawings = lambda folder: sum(1 for path in (root / folder).iterdir() if path.name.count(".") == 1)  # a small drawing has two
    pairs = sum(1 for path in (root / "wallpapers").glob("*-dark.jpg") if path.with_name(path.name.replace("-dark.jpg", "-light.jpg")).is_file())
    programs = sum(1 for path in (root / "identity/programs").iterdir() if (path / "banner-light.png").is_file())
    yield "icons/defs", ("", " system definitions"), drawings("icons/defs")
    yield "icons/src", ("", " system icons"), drawings("icons/src")
    yield "icons/apps", ("", " app icons"), drawings("icons/apps")
    yield "icons/color", ("Both sets rendered as PNGs at ", " sizes"), word(sum(1 for path in (root / "icons/color").iterdir() if path.name.isdigit()))
    yield "wallpapers", ("", " 2560 x 1440 JPEG wallpaper pairs"), word(pairs).capitalize()
    yield "identity/programs", ("The banners of ", " programs"), word(programs)


def members(listed, mine):
    """design/family.json with the members of the list of Impossible SDK. An entry that only stands here stays."""
    kinds, asked = {"family": "links", "program": "programs"}, []
    home, made = json.loads((ROOT / "design/repository.json").read_bytes())["repository"], {key: list(mine[key]) for key in ("links", "programs")}
    try:
        for member in listed["members"]:
            repository = member["repository"].removeprefix("https://github.com/")
            if member["kind"] not in kinds or repository == home:
                continue
            entry = dict(name=member["name"], address=member["site"] or member["repository"], repository=repository)
            if member["kind"] == "family":
                entry = dict(name=entry["name"], short=member["short"], address=entry["address"], repository=repository)
            key = kinds[member["kind"]]
            asked.append((key, repository))
            for other in made:  # it may have changed its kind
                made[other] = made[other] if other == key else [old for old in made[other] if old["repository"].lower() != repository.lower()]
            at = next((n for n, old in enumerate(made[key]) if old["repository"].lower() == repository.lower()), None)
            if at is None:
                made[key].append(entry)
            else:
                made[key][at] = entry
    except (KeyError, TypeError, AttributeError) as error:
        raise ValueError(f"the list of Impossible SDK has another form: {error!r}") from None
    if missing := {("links", name) for name in CORE} - set(asked):
        raise ValueError(f"the list of Impossible SDK is not whole: {', '.join(sorted(name for _, name in missing))} is missing")
    if len({name.lower() for _, name in asked}) != len(asked):
        raise ValueError("the list of Impossible SDK names a repository twice")
    made["programs"].sort(key=lambda entry: entry["name"])
    return made


def listing(data):
    row = lambda entry: "  " + json.dumps(entry, ensure_ascii=False)
    return "{\n" + ",\n".join(f' "{key}": [\n' + ",\n".join(map(row, data[key])) + "\n ]" for key in ("links", "programs")) + "\n}\n"


def take_family(check=False):
    path = ROOT / "design/family.json"
    mine = json.loads(path.read_bytes())
    try:
        listed = json.loads(fetch(FAMILY))
    except ValueError as error:
        kind = Silent if isinstance(error, Silent) else ValueError
        raise kind(f"{FAMILY}: {error}; design/family.json stays as it is") from None
    made = members(listed, mine)
    entries(made)
    if made == mine:
        return []
    if not check:
        write(path, listing(made).encode())
    return [entry["name"] for key in made for entry in made[key] if entry not in mine[key]]


def write(path, data):
    draft = path.with_suffix(".tmp")
    try:
        draft.write_bytes(data)
        os.replace(draft, path)
    finally:
        draft.unlink(missing_ok=True)


def addresses(root=ROOT):
    text = (root / "README.md").read_text()
    found = set(re.findall(r"https://[^\s)\"'>`]+", text))
    return sorted(found | {entry["address"] for entries in family(root) for entry in entries})


class OneHost(urllib.request.HTTPRedirectHandler):
    """A redirect to another host is refused before that host is asked."""

    def redirect_request(self, request, reply, code, message, headers, address):
        if urllib.parse.urlsplit(address)[:2] != urllib.parse.urlsplit(request.full_url)[:2]:
            raise ValueError(f"{request.full_url}: leads to {address}")
        return super().redirect_request(request, reply, code, message, headers, address)


def read(address, most, timeout=None):
    """The parts of one answer. The time limit is that of each wait for the server, not of the whole answer."""
    request, sent = urllib.request.Request(address, headers={"User-Agent": "Mozilla/5.0 (link check)"}), 0
    with urllib.request.build_opener(OneHost).open(request, timeout=timeout) as reply:
        while part := reply.read1(1 << 16):
            sent += len(part)
            if sent > most:
                raise ValueError(f"{address}: sends more than {most} bytes")
            yield part


def ask(address, most, seconds):
    """The child process of fetch: the bytes of one answer on its output, or its fault and an exit code. It holds the
    time limit too, so that it ends when nobody is left to end it."""
    clock = threading.Timer(seconds, os._exit, (AGAIN,))
    clock.daemon = True
    clock.start()
    try:
        for part in read(address, most):
            sys.stdout.buffer.write(part)
        return 0
    except (OSError, http.client.HTTPException) as error:
        print(error, file=sys.stderr)
        return AGAIN
    except ValueError as error:
        print(error, file=sys.stderr)
        return 1


def fetch(address):
    """The bytes of an address, asked twice at most and never taken from another host. Each try is a process of its own:
    when its time is over it is killed, whatever it waits for, and its connection ends with it."""
    late = f"not whole after {SECONDS} seconds"
    for _ in (1, 2):
        try:
            done = subprocess.run([sys.executable, __file__, "--ask", address, str(MOST), str(SECONDS)], capture_output=True, timeout=SECONDS)
        except subprocess.TimeoutExpired:
            fault = late
            continue
        if not done.returncode:
            return done.stdout
        fault = done.stderr.decode().strip() or late
        if done.returncode != AGAIN:
            raise ValueError(fault)
    gone = re.search(r"HTTP Error 4(?!08|29)", fault)  # a page that is not there, and not a server that is busy
    raise (ValueError if gone else Silent)(f"{address}: {fault}")


def answer(address):
    """The bytes of an address, or its fault."""
    try:
        return fetch(address)
    except ValueError as error:
        return error


def gh(*arguments):
    try:
        done = subprocess.run(["gh", *arguments], capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        raise NoAnswer(f"error: gh {arguments[0]} {arguments[1]}: no answer after 60 seconds") from None
    if done.returncode:
        raise NoAnswer(f"error: gh {arguments[0]} {arguments[1]}: {done.stderr.strip()}")
    return done.stdout


def is_public(name):
    """A login that may not see a private repository gets the answer that it does not exist."""
    try:
        return not json.loads(gh("api", f"repos/{name}"))["private"]
    except SystemExit as error:
        if "HTTP 404" in str(error):
            return False
        raise


def links():
    asked = addresses()
    with ThreadPoolExecutor(8) as pool:
        replies = dict(zip(asked, pool.map(answer, asked)))
    faults = [str(reply) for reply in replies.values() if isinstance(reply, ValueError)]
    projects, programs = family()
    listed = {entry["repository"] for entry in [*projects, *programs]}
    known = {entry["remote"] for entry in json.loads((ROOT / "consumers.json").read_bytes())["consumers"] if entry["kind"] == "program"}
    for name in sorted(listed | known):
        public = is_public(name)
        if public != (name in listed):
            faults.append(f"{name}: a public program is missing in design/family.json" if public else f"{name}: a private repository is named")
    name = json.loads((ROOT / "design/repository.json").read_bytes())["repository"]
    truth = {"v/tag": json.loads(gh("api", f"repos/{name}/tags?per_page=1"))[0]["name"],
             "license": json.loads(gh("api", f"repos/{name}"))["license"]["spdx_id"]}
    for badge in re.findall(r"\]\((https://img\.shields\.io/[^)]+)\)", (ROOT / "README.md").read_text()):
        kind = next((kind for kind in truth if f"/github/{kind}/{name}?" in badge), None)
        if isinstance(replies[badge], ValueError):
            continue
        shown = re.search(rb"<title>[^:<]*: ([^<]*)", replies[badge])
        shown = shown and shown[1].decode(errors="replace")
        if not kind or shown != truth[kind]:
            faults.append(f"{badge}: shows {shown}, not {truth.get(kind)}")
    if faults:
        failure = SystemExit("error: " + "\n".join(faults))
        failure.silent = [str(reply) for reply in replies.values() if isinstance(reply, Silent)]
        raise failure
    print(f"{len(asked)} addresses answer")


def live():
    """The published pages hold the bytes of site/, the root leads to the others, and one file of each kind has its digest."""
    home = json.loads((ROOT / "design/repository.json").read_bytes())["homepage"]
    root = (ROOT / "site/index.html").read_text(encoding="utf-8")
    for page in sorted((ROOT / "site").glob("*.html")):
        address = home if page.name == "index.html" else home + page.name
        if fetch(address) != page.read_bytes():
            raise SystemExit(f"error: {address} is not site/{page.name}")
        if address != home and f'href="{page.name}"' not in root:
            raise SystemExit(f"error: site/index.html does not lead to {page.name}")
    kinds = {asset["kind"]: asset for asset in json.loads((ROOT / "pack/manifest.json").read_bytes())["assets"]}
    for asset in kinds.values():
        if sha256(fetch(f"{home}pack/{asset['source']}")).hexdigest() != asset["sha256"]:
            raise SystemExit(f"error: {home}pack/{asset['source']} is not the file of the manifest")
    print(f"{home} equals site/")


def about(check=False):
    wanted = json.loads((ROOT / "design/repository.json").read_bytes())
    name = wanted.pop("repository")
    read = lambda: {key: value for key, value in json.loads(gh("api", f"repos/{name}")).items() if key in wanted}
    before = read()
    if before != wanted and not check:
        gh("api", f"repos/{name}", "-X", "PATCH", "-f", f"description={wanted['description']}", "-f", f"homepage={wanted['homepage']}")
        gh("api", f"repos/{name}/topics", "-X", "PUT", *[part for topic in wanted["topics"] for part in ("-f", f"names[]={topic}")])
    after = read()
    if after != wanted:
        wrong = [f"{key} reads {after.get(key)}, not {wanted[key]}" for key in wanted if after.get(key) != wanted[key]]
        raise SystemExit("error: " + ("" if check else "the About box did not take every field, run it again: ") + "; ".join(wrong))
    print("About box equals design/repository.json" + ("" if before == wanted else ", changed"))


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    chosen = parser.add_mutually_exclusive_group()
    for name in ("--check", "--links", "--live", "--family", "--about"):
        chosen.add_argument(name, action="store_true")
    chosen.add_argument("--ask", nargs=3, metavar=("ADDRESS", "MOST", "SECONDS"), help=argparse.SUPPRESS)
    options = parser.parse_args(arguments)
    if options.ask:
        return ask(options.ask[0], int(options.ask[1]), float(options.ask[2]))
    if options.links:
        return links()
    if options.live:
        return live()
    if options.family:
        changed = take_family()
        print("design/family.json: " + (", ".join(changed) + " taken; now run python3 tools/repository.py" if changed else "equals the list of Impossible SDK"))
        return None
    if options.about:
        return about()
    path = ROOT / "README.md"
    text = path.read_bytes().decode()  # as it is on the disk, with its line endings
    made = readme(text, ROOT)
    if options.check:
        if made != text:
            raise SystemExit("error: stale family links or counts in README.md; run python3 tools/repository.py")
    elif made != text:
        write(path, made.encode())


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ValueError as error:
        sys.exit(f"error: {error}")
