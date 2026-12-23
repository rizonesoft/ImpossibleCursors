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
import http.client
import json
import os
from pathlib import Path
import queue
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
CORE = {f"rizonesoft/{name}" for name in ("impossible-os", "ImpossibleSDK", "ImpossibleFonts", "Iodine")}
SECONDS, MOST = 30, 32 << 20  # one try of one address, and the most bytes it may send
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


def attempt(address, stop):
    """The bytes of one answer. It leaves at the next part once nobody waits for it."""
    request, body = urllib.request.Request(address, headers={"User-Agent": "Mozilla/5.0 (link check)"}), bytearray()
    with urllib.request.build_opener(OneHost).open(request, timeout=SECONDS) as reply:
        while not stop.is_set() and (part := reply.read1(1 << 16)):
            body += part
            if len(body) > MOST:
                raise ValueError(f"{address}: sends more than {MOST} bytes")
    return bytes(body)


def fetch(address):
    """The bytes of an address, asked twice at most and never taken from another host. One clock runs over the whole
    attempt, from the name of the host to the last byte, because a limit on each read starts anew with every part."""
    for _ in (1, 2):
        found, stop = queue.SimpleQueue(), threading.Event()

        def work(found=found, stop=stop):
            try:
                found.put((attempt(address, stop), None))
            except Exception as error:
                found.put((None, error))
        threading.Thread(target=work, daemon=True).start()
        try:
            body, fault = found.get(timeout=SECONDS)
        except queue.Empty:
            body, fault = None, TimeoutError(f"not whole after {SECONDS} seconds")
            stop.set()
        if fault is None:
            return body
        if not isinstance(fault, (OSError, http.client.HTTPException)):
            raise fault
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
    chosen = parser.add_mutually_exclusive_group()
    for name in ("--check", "--links", "--live", "--about"):
        chosen.add_argument(name, action="store_true")
    options = parser.parse_args(arguments)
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
