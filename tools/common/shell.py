"""The frame of an Impossible website: pages, guides, addresses and the list that proves what is published.

tools/website.py of each repository adds its own pages to a Site and calls finish(). Every page is checked before a
file is written, and a build that fails leaves the old one as it is. This folder is the same in Impossible Icons,
Cursors, Wallpapers and Sounds; Impossible Icons owns it and tools/drift.py keeps the copies equal.
"""
import argparse
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from hashlib import sha256
from html import escape, unescape
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[2]
FRAME = Path(__file__).resolve().parent / "site"
MARK = "site.json"     # only a folder that holds it is ever replaced


class Refused(Exception):
    pass


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()


def digest(data):
    return sha256(data).hexdigest()


def embed(value):
    """JSON for a <script> element: no text in it can end the element."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")


def slug(name):
    """A name that may stand in an address, an attribute and a file name as it is."""
    if not isinstance(name, str) or not re.fullmatch(r"[a-z0-9]+(?:[-_][a-z0-9]+)*", name):
        raise Refused(f"{name!r} is not a name of small letters, digits, - and _")
    return name


def inside(root, path, folder):
    """The file that a manifest names, only when it stands under the folder it belongs to."""
    there = (root / path).resolve()
    if PurePosixPath(path).is_absolute() or ".." in PurePosixPath(path).parts or not there.is_relative_to((root / folder).resolve()) or str(PurePosixPath(path)) != path:
        raise Refused(f"{path!r} is not a file of {folder}/")
    return there


def facts(root=ROOT):
    return json.loads((root / "family.json").read_bytes())


def archive(files):
    """A ZIP that holds the same bytes on every computer and every day."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as made:
        for path, content in sorted(files.items()):
            entry = zipfile.ZipInfo(path, (1980, 1, 1, 0, 0, 0))
            entry.external_attr, entry.create_system = 0o644 << 16, 3
            entry.compress_type = zipfile.ZIP_STORED if path.endswith((".jpg", ".png")) else zipfile.ZIP_DEFLATED
            made.writestr(entry, content)
    return out.getvalue()


def commit_of(root=ROOT):
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, check=True).stdout.strip()


class Site:
    def __init__(self, root=ROOT, commit=None):
        self.root, self.facts = root, facts(root)
        self.commit = commit or commit_of(root)
        self.home, self.name = self.facts["about"]["homepage"], self.facts["name"]
        self.short = self.name.removeprefix("Impossible ")
        self.repository = "https://github.com/" + self.facts["repository"]
        self.files, self.sources = {}, {}
        self.icons = {p.stem: p.read_text().strip() for p in (FRAME / "icons").glob("*.svg")}
        self.frame = (FRAME / "page.html").read_text()
        style = b"".join((FRAME / name).read_bytes() for name in ("fonts/faces.css", "style.css"))
        self.files["style.css"], self.files["frame.js"] = style, (FRAME / "frame.js").read_bytes()
        for path in sorted((FRAME / "fonts").iterdir()):
            if path.name != "faces.css":
                self.files["fonts/" + path.name] = path.read_bytes()
        for there, here in (("icon.ico", "icon.ico"), ("icon.svg", "icon/icon.svg"), ("icon-small.svg", "icon/icon-small.svg"),
                            ("icon-256.png", "png/icon-256.png"), ("social-preview.png", "social-preview.png")):
            self.files[there] = (root / "identity" / here).read_bytes()
        # The name of a stylesheet or script carries its content, so a browser never pairs a new page with an old look.
        self.batch = digest(style + self.files["frame.js"])[:10]

    def add(self, path, content):
        if path != str(PurePosixPath(path)) or path.startswith("/") or ".." in PurePosixPath(path).parts:
            raise Refused(f"{path!r} is not a place in the website")
        if path in self.files:
            raise Refused(f"{path}: made twice")
        self.files[path] = content if isinstance(content, bytes) else content.encode()

    def stamp(self, path):
        return f"/{path}?v={digest(self.files[path])[:10]}"

    def page(self, path, title, description, main, head="", here=""):
        """One page. A path that ends in / becomes the index.html of that folder and gets a place in the sitemap."""
        index = not path or path.endswith("/")
        about = f'<link rel="canonical" href="{self.home}/{path}">\n' if index else '<meta name="robots" content="noindex">\n'
        family = [m for m in self.facts["links"] if m["name"] != self.name]
        links = "".join(f'<a href="{escape(m["site"])}" title="{escape(m["name"])}">{escape(m["short"])}</a>' for m in family if m.get("header"))
        own = "".join(f'<a href="{a}"{" aria-current=page" if a == here else ""}>{escape(t)}</a>' for t, a in self.facts["menu"])
        foot = "".join(f'<li><a href="{escape(m["site"] or m["repository"])}">{escape(m["name"])}</a><span>{escape(m["line"])}</span></li>' for m in family)
        values = dict(title=escape(title), description=escape(description), head=about + head, family=links, own=own, foot=foot, name=escape(self.name),
                      short=escape(self.short), home=self.home, repository=self.repository, commit=self.commit, seven=self.commit[:7], line=escape(self.facts["line"]),
                      licence=escape(self.facts["licence"] + "".join(f"; {o['name']}: {o['licence']}" for o in self.facts.get("other_licences", []))), batch=self.batch, **{"icon_" + k: v for k, v in self.icons.items()})
        shell = re.sub(r"\{\{(\w+)\}\}", lambda m: values[m[1]] if m[1] != "main" else "\0", self.frame)
        self.add(path + "index.html" if index else path, shell.replace("\0", main))

    def guides(self):
        """docs/ as pages: family.json names each guide, its title and what it answers."""
        import markdown
        listed = self.facts["guides"]
        places = {g["file"]: "/docs/" + PurePosixPath(g["file"]).stem.lower() + "/" for g in listed}

        def address(source, link):
            if re.match(r"[a-z]+:|#|/", link):
                return link
            path, _, part = link.partition("#")
            there = os.path.normpath(str(PurePosixPath(source).parent / path)).replace(os.sep, "/")
            if there in places:
                return places[there] + ("#" + part if part else "")
            if there.startswith("..") or not (self.root / there).exists():
                raise Refused(f"{source}: links to {link}, which is not here")
            return f"{self.repository}/{'tree' if (self.root / there).is_dir() else 'blob'}/main/{there}" + ("#" + part if part else "")

        side = lambda at: '<nav class="guide-list" aria-label="Guides">' + "".join(
            f'<a href="{places[g["file"]]}"{" aria-current=page" if g["file"] == at else ""}>{escape(g["title"])}</a>' for g in listed) + "</nav>"
        for g in listed:
            text = (self.root / g["file"]).read_text()
            made = markdown.Markdown(extensions=["tables", "fenced_code", "toc", "sane_lists"], extension_configs={"toc": {"permalink": False}})
            body = made.convert(text)
            body = re.sub(r'(href|src)="([^"]*)"', lambda m: f'{m[1]}="{escape(address(g["file"], unescape(m[2])))}"', body)
            body = body.replace("<table>", '<div class="wide" tabindex="0" role="group" aria-label="Table"><table>').replace("</table>", "</table></div>")
            body = body.replace("<pre>", '<pre tabindex="0">')
            self.page(places[g["file"]][1:], f"{g['title']}, {self.name}", g["about"],
                      f'<main id="main" tabindex="-1" class="guide wrap">{side(g["file"])}<article class="prose">{body}'
                      f'<p class="edit"><a href="{self.repository}/blob/main/{g["file"]}">This guide on GitHub</a></p></article></main>', here="/docs/")
        cards = "".join(f'<li><a href="{places[g["file"]]}"><b>{escape(g["title"])}</b><span>{escape(g["about"])}</span></a></li>' for g in listed)
        self.page("docs/", f"Guides, {self.name}", f"The guides of {self.name}.",
                  f'<main id="main" tabindex="-1" class="wrap plain"><h1>Guides</h1><p class="lead">{escape(self.facts["guides_line"])}</p><ul class="cards">{cards}</ul></main>', here="/docs/")

    def finish(self):
        self.guides()
        self.page("404.html", f"Not found, {self.name}", "This page is not here.",
                  '<main id="main" tabindex="-1" class="wrap plain"><h1>This page is not here</h1><p class="lead">The address may be mistyped, or the page may have moved. '
                  '<a href="/">Go to the first page</a> or read <a href="/docs/">the guides</a>.</p></main>')
        self.add("CNAME", self.home.removeprefix("https://") + "\n")
        self.add("robots.txt", f"User-agent: *\nAllow: /\nSitemap: {self.home}/sitemap.xml\n")
        pages = sorted(p.removesuffix("index.html") for p in self.files if p.endswith("index.html"))
        self.add("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                 + "".join(f"<url><loc>{self.home}/{p}</loc></url>\n" for p in pages) + "</urlset>\n")
        self.links()
        self.add(MARK, compact({"repository": self.facts["repository"], "commit": self.commit, "files": {p: digest(c) for p, c in sorted(self.files.items())}}))
        return self.files

    def links(self):
        """Every address inside the site answers, and every #part of a page is there."""
        dead, ids = set(), {p: set(re.findall(r'\bid="([^"]+)"', c.decode())) for p, c in self.files.items() if p.endswith(".html")}
        for path, content in self.files.items():
            if not path.endswith(".html"):
                continue
            text = re.sub(r"<script\b.*?</script>", "", content.decode(), flags=re.S)
            for link in re.findall(r'(?:href|src|property="og:image" content)="(?:' + re.escape(self.home) + r')?([/#][^"]*)"', text):
                link, _, part = unescape(link).partition("#")
                link = link.partition("?")[0]
                there = path if not link else link.lstrip("/") + ("index.html" if link.endswith("/") else "")
                if there not in self.files or part and there in ids and part not in ids[there]:
                    dead.add(f"{path}: {link}{'#' + part if part else ''}")
        if dead:
            raise Refused("dead links: " + "; ".join(sorted(dead)[:20]))


def write(files, out):
    """Beside its place first; the old site leaves only when the new one is whole."""
    if out.exists() and any(out.iterdir()) and not (out / MARK).is_file():
        raise Refused(f"{out} holds something else than a built site")
    out.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=out.name + ".", dir=out.parent))     # a folder of this run alone
    new, old = stage / "new", stage / "old"
    for path, content in files.items():
        (new / path).parent.mkdir(parents=True, exist_ok=True)
        (new / path).write_bytes(content)
    if out.exists():
        out.rename(old)
    try:
        new.rename(out)
    except OSError:
        if old.exists():
            old.rename(out)
        raise
    shutil.rmtree(stage)


def main(build, about):
    parser = argparse.ArgumentParser(description=about)
    parser.add_argument("--out", type=Path, required=True)
    given = parser.parse_args()
    try:
        site = Site()
        build(site)
        files = site.finish()
        write(files, given.out.absolute())
    except (Refused, OSError) as error:
        print(f"refused: {error}", file=sys.stderr)
        return 2
    print(f"{len(files)} files, {sum(map(len, files.values())) / 1048576:.1f} MB, commit {site.commit[:7]}")
    return 0
