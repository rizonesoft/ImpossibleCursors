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
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
START, END = "<!-- made:family -->", "<!-- /made:family -->"


def family(root=ROOT):
    """The projects and the programs of the family, each with a name, an address and a repository."""
    listed = json.loads((root / "design/family.json").read_bytes())
    for entry in [*listed["links"], *listed["programs"]]:
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9 ]*", entry["name"]) or not re.fullmatch(r"https://[a-z0-9.-]+/[\w./-]*", entry["address"]) \
                or not re.fullmatch(r"rizonesoft/[\w.-]+", entry["repository"]):
            raise ValueError(f"design/family.json: wrong entry {entry}")
    return listed["links"], listed["programs"]


def readme(text, root=ROOT):
    """README.md with the family links of family.json between their two marks."""
    if text.count(START) != 1 or text.count(END) != 1 or text.index(START) > text.index(END):
        raise ValueError(f"README.md needs {START} and {END}, once each")
    row = lambda entries: " · ".join(f"[{entry['name']}]({entry['address']})" for entry in entries)
    projects, programs = family(root)
    block = f"{START}\n{row(projects)}\n\nPrograms: {row(programs)}\n{END}"
    return text[:text.index(START)] + block + text[text.index(END) + len(END):]


def addresses(root=ROOT):
    text = (root / "README.md").read_text()
    found = set(re.findall(r"https://[^\s)\"'>`]+", text))
    return sorted(found | {entry["address"] for entries in family(root) for entry in entries})


def fetch(address):
    """The bytes of an address, asked twice at most and never taken from another host."""
    request = urllib.request.Request(address, headers={"User-Agent": "Mozilla/5.0 (link check)"})
    for attempt in (1, 2):
        try:
            with urllib.request.urlopen(request, timeout=30) as reply:
                if urllib.parse.urlsplit(reply.url).hostname != urllib.parse.urlsplit(address).hostname:
                    raise ValueError(f"{address}: leads to {reply.url}")
                return reply.read()
        except (urllib.error.URLError, OSError) as error:
            fault = error
    raise ValueError(f"{address}: {fault}")


def answer(address):
    """None when the address answers, or the fault."""
    try:
        fetch(address)
    except ValueError as error:
        return str(error)


def gh(*arguments):
    done = subprocess.run(["gh", *arguments], capture_output=True, text=True, timeout=60)
    if done.returncode:
        raise SystemExit(f"error: gh {arguments[0]} {arguments[1]}: {done.stderr.strip()}")
    return done.stdout


def links():
    asked = addresses()
    with ThreadPoolExecutor(8) as pool:
        faults = [fault for fault in pool.map(answer, asked) if fault]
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
        shown = re.search(r"<title>[^:<]*: ([^<]*)", fetch(badge).decode())
        if not kind or not shown or not truth[kind].startswith(shown[1]):
            faults.append(f"{badge}: shows {shown and shown[1]}, not {truth.get(kind)}")
    if faults:
        raise SystemExit("error: " + "\n".join(faults))
    print(f"{len(asked)} addresses answer")


def live():
    """The published root and gallery hold the bytes of site/, and the root leads to the gallery."""
    home = json.loads((ROOT / "design/repository.json").read_bytes())["homepage"]
    for name, address in (("index.html", home), ("icons.html", home + "icons.html")):
        if fetch(address) != (ROOT / "site" / name).read_bytes():
            raise SystemExit(f"error: {address} is not site/{name}")
    if b'url=icons.html"' not in (ROOT / "site/index.html").read_bytes():
        raise SystemExit("error: site/index.html does not lead to the gallery")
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
    for name in ("--check", "--links", "--live", "--about"):
        parser.add_argument(name, action="store_true")
    options = parser.parse_args(arguments)
    if options.links:
        return links()
    if options.live:
        return live()
    if options.about:
        return about()
    path = ROOT / "README.md"
    text = path.read_text()
    made = readme(text)
    if options.check:
        if made != text:
            raise SystemExit("error: stale family links in README.md; run python3 tools/repository.py")
    elif made != text:
        draft = path.with_suffix(".tmp")
        draft.write_text(made)
        os.replace(draft, path)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ValueError as error:
        sys.exit(f"error: {error}")
