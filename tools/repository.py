#!/usr/bin/env python3
"""Keep the public face of this repository equal to its sources.

  python3 tools/repository.py           write the family links into README.md from design/family.json
  python3 tools/repository.py --check   compare them and write nothing
  python3 tools/repository.py --links   ask every address, compare the badges with GitHub, and compare the listed programs
                                        with the public repositories of consumers.json
  python3 tools/repository.py --live    compare the published website with site/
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
AGAIN = 75  # the exit code of a try that may be made again
START, END = "<!-- made:family -->", "<!-- /made:family -->"


def family(root=ROOT):
    """The projects and the programs of the family, each with a name, an address and a repository."""
    listed = json.loads((root / "design/family.json").read_bytes())
    for entry in [*listed["links"], *listed["programs"]]:
        rules = dict(name=r"[A-Za-z][A-Za-z0-9 ]*", address=r"https://[a-z0-9.-]+/[\w./-]*", repository=r"rizonesoft/[\w.-]+")
        if not isinstance(entry, dict) or not all(isinstance(entry.get(key), str) and re.fullmatch(rule, entry[key]) for key, rule in rules.items()):
            raise ValueError(f"design/family.json: wrong entry {entry}")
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
    return text[:text.index(START)] + block + text[text.index(END) + len(END):]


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


def ask(address, most, seconds):
    """The child process of fetch: the bytes of one answer on its output, or its fault and an exit code. It holds the
    time limit too, so that it ends when nobody is left to end it."""
    clock = threading.Timer(seconds, os._exit, (AGAIN,))
    clock.daemon = True
    clock.start()
    request, sent = urllib.request.Request(address, headers={"User-Agent": "Mozilla/5.0 (link check)"}), 0
    try:
        with urllib.request.build_opener(OneHost).open(request) as reply:
            while part := reply.read1(1 << 16):
                sent += len(part)
                if sent > most:
                    raise ValueError(f"{address}: sends more than {most} bytes")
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
    raise ValueError(f"{address}: {fault}")


def answer(address):
    """The bytes of an address, or its fault."""
    try:
        return fetch(address)
    except ValueError as error:
        return error


def gh(*arguments):
    done = subprocess.run(["gh", *arguments], capture_output=True, text=True, timeout=60)
    if done.returncode:
        raise SystemExit(f"error: gh {arguments[0]} {arguments[1]}: {done.stderr.strip()}")
    return done.stdout


def links():
    asked = addresses()
    with ThreadPoolExecutor(8) as pool:
        replies = dict(zip(asked, pool.map(answer, asked)))
    faults = [str(reply) for reply in replies.values() if isinstance(reply, ValueError)]
    projects, programs = family()
    listed = {entry["repository"] for entry in [*projects, *programs]}
    known = {entry["remote"] for entry in json.loads((ROOT / "consumers.json").read_bytes())["consumers"] if entry["kind"] == "program"}
    for name in sorted(listed | known):
        public = not json.loads(gh("api", f"repos/{name}"))["private"]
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
        raise SystemExit("error: " + "\n".join(faults))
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


def about():
    wanted = json.loads((ROOT / "design/repository.json").read_bytes())
    name = wanted.pop("repository")
    read = lambda: {key: value for key, value in json.loads(gh("api", f"repos/{name}")).items() if key in wanted}
    before = read()
    if before != wanted:
        gh("api", f"repos/{name}", "-X", "PATCH", "-f", f"description={wanted['description']}", "-f", f"homepage={wanted['homepage']}")
        gh("api", f"repos/{name}/topics", "-X", "PUT", *[part for topic in wanted["topics"] for part in ("-f", f"names[]={topic}")])
    after = read()
    if after != wanted:
        wrong = [f"{key} reads {after.get(key)}, not {wanted[key]}" for key in wanted if after.get(key) != wanted[key]]
        raise SystemExit("error: the About box did not take every field, run it again: " + "; ".join(wrong))
    print("About box equals design/repository.json" + ("" if before == wanted else ", changed"))


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    chosen = parser.add_mutually_exclusive_group()
    for name in ("--check", "--links", "--live", "--about"):
        chosen.add_argument(name, action="store_true")
    chosen.add_argument("--ask", nargs=3, metavar=("ADDRESS", "MOST", "SECONDS"), help=argparse.SUPPRESS)
    options = parser.parse_args(arguments)
    if options.ask:
        return ask(options.ask[0], int(options.ask[1]), float(options.ask[2]))
    if options.links:
        return links()
    if options.live:
        return live()
    if options.about:
        return about()
    path = ROOT / "README.md"
    text = path.read_bytes().decode()  # as it is on the disk, with its line endings
    made = readme(text)
    if options.check:
        if made != text:
            raise SystemExit("error: stale family links in README.md; run python3 tools/repository.py")
    elif made != text:
        draft = path.with_suffix(".tmp")
        draft.write_bytes(made.encode())
        os.replace(draft, path)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ValueError as error:
        sys.exit(f"error: {error}")
