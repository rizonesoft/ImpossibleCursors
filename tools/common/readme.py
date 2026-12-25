"""The parts of README.md that are made from facts, between <!-- made:name --> and <!-- /made:name -->.

    python3 tools/readme.py            say which part is out of date
    python3 tools/readme.py --write    write them
"""
import argparse
import re
import sys

from common.shell import ROOT, facts, save


def badge(text, value, colour):
    clean = lambda s: str(s).replace("-", "--").replace("_", "__").replace(" ", "%20").replace(",", "%2C")
    return f"https://img.shields.io/badge/{clean(text)}-{clean(value)}-{colour}"


def parts(own, root=ROOT):
    """own: what this repository counts, {"badges": [[text, value, address]], "counts": "a sentence"} and any part of its own."""
    f = facts(root)
    repo = "https://github.com/" + f["repository"]
    flows = [("Tests", "tests"), ("Site", "pages"), ("Drift", "drift")]
    badges = [f"[![{t}]({repo}/actions/workflows/{w}.yml/badge.svg?branch=main)]({repo}/actions/workflows/{w}.yml)" for t, w in flows]
    badges += [f"[![{t}: {v}]({badge(t, v, '0078D4')})]({a})" for t, v, a in own["badges"]]
    badges.append(f"[![License: {f['licence']}]({badge('License', f['licence'], 'blue')})](LICENSE)")
    badges += [f"[![{o['name']}: {o['licence']}]({badge(o['name'], o['licence'], 'blue')})]({o['file']})" for o in f.get("other_licences", [])]
    family = [m for m in f["links"] if m.get("site") and m["name"] != f["name"]]  # a program too, from the day it has a website
    return {"badges": "\n".join(badges), "family": " · ".join(f"[{m['name']}]({m['site']})" for m in family)} | {k: v for k, v in own.items() if k != "badges"}


def renew(text, made):
    for name, content in made.items():
        first, last = f"<!-- made:{name} -->", f"<!-- /made:{name} -->"
        found = re.search(rf"({first}\n)((?:.*?\n)?)({last})", text, re.S)
        if not found or text.count(first) != 1 or text.count(last) != 1 or "<!-- made:" in found[2] or "<!-- /made:" in found[2]:
            raise SystemExit(f"README.md: {first} and {last} must stand there once each, in this order and with no other mark between")
        text = text[:found.end(1)] + content + "\n" + text[found.start(3):]
    return text


def main(own):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--write", action="store_true")
    write, path = parser.parse_args().write, ROOT / "README.md"
    old, made = path.read_text(), parts(own)
    new = renew(old, made)
    if new != old and write:
        if not save(path, new, sure=lambda: path.read_text() == old):
            print("README.md was changed while it was made: run this again", file=sys.stderr)
            return 1
    elif new != old:
        print(f"README.md is out of date in {', '.join(n for n in made if renew(old, {n: made[n]}) != old)}: python3 tools/readme.py --write", file=sys.stderr)
        return 1
    return 0
