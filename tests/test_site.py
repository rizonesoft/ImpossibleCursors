import hashlib
import io
import json
import re
import sys
import tarfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import website
import xcursor
from PIL import Image, ImageChops
from common import shell
from common.test_common import Drift, Pages     # noqa: F401  the tests of the site kit

ROOT = shell.ROOT


class Site(Pages):
    build = staticmethod(website.build)

    def test_every_pointer_of_the_catalogue_has_its_page_and_its_tile(self):
        front = self.files["index.html"].decode()
        for name in json.loads((ROOT / "catalogue.json").read_bytes())["cursors"]:
            self.assertIn(f"cursors/{name}/index.html", self.files)
            self.assertIn(f'<a href="/cursors/{name}/"', front)

    def test_a_pointer_in_no_group_stops_the_build(self):
        listed = json.loads((ROOT / "catalogue.json").read_bytes())
        listed["cursors"]["hand"]["group"] = "piont"
        real = Path.read_bytes
        with mock.patch.object(Path, "read_bytes", lambda p: json.dumps(listed).encode() if p.name == "catalogue.json" else real(p)):
            with self.assertRaisesRegex(shell.Refused, "in no group, or in two: hand"):
                website.build(shell.Site(commit="0" * 40))

    def test_the_page_says_the_point_that_clicks_of_the_file_it_gives(self):
        """Read back from the Xcursor files, for every set, pointer and size, and the line of code belongs to the picture it names."""
        listed = json.loads((ROOT / "catalogue.json").read_bytes())
        for name, about in listed["cursors"].items():
            page = self.files[f"cursors/{name}/index.html"].decode()
            for theme in listed["sets"]:
                path = ROOT / website.FOLDERS[theme] / about["css"]
                spots = {i.nominal: (i.x, i.y) for i in xcursor.decode(path.read_bytes(), path)}
                for size, (x, y) in spots.items():
                    self.assertRegex(page, rf'href="/(?:png|moving)/{theme}/{size}/{name}.png" download="{name}-{size}.png">{size} px<small>{x}, {y}</small>')
                x, y = spots[32]
                self.assertIn(f"cursor: url({name}-32.png) {x} {y}, {about['css']};", page)

    def test_a_name_with_a_picture_of_its_own_shows_it(self):
        page = self.files["cursors/hand/index.html"].decode()
        self.assertIn('<img src="/names/hand1.png" alt="" width="32" height="32"><code>hand1</code><span>15, 2</span>', page)
        self.assertNotIn("/names/hand2.png", page)
        self.assertIn("<code>e-resize</code><span>25, 17</span>", self.files["cursors/ew-resize/index.html"].decode())

    def test_one_file_comes_with_its_notice_too(self):
        notice = self.files["licence/linux.txt"].decode()
        self.assertIn("GNOME Project", notice)
        self.assertIn((ROOT / "cursors/COPYING").read_text(), notice)
        for path, content in self.files.items():
            if path.startswith("cursors/"):
                self.assertIn('By the GNOME Project, <a href="/licence/linux.txt">', content.decode(), path)

    def test_a_pointer_that_moves_is_given_whole(self):
        page = self.files["cursors/wait/index.html"].decode()
        self.assertIn('href="/moving/mac/48/wait.png" download="wait-48.png"', page)
        with zipfile.ZipFile(io.BytesIO(self.files["svg/mac/wait.zip"])) as pack:
            self.assertEqual({n for n in pack.namelist() if n != "LICENSE.txt"}, {p.name for p in (ROOT / "cursors/mac/src/wait").iterdir()})

    def test_the_archive_for_windows_holds_what_its_installer_names(self):
        for theme in ("windows-11", "mac", "linux"):
            with zipfile.ZipFile(io.BytesIO(self.files[f"download/{theme}-windows.zip"])) as pack:
                inf = pack.read("install.inf").decode("utf-8-sig").replace("\r", "")
                named = re.findall(r"(?m)^([\w.-]+)=1$", inf.partition("[SourceDisksFiles]")[2].partition("\n[")[0])
                self.assertGreaterEqual(len(named), 17)
                for name in named:
                    self.assertEqual(hashlib.sha256(pack.read(name)).digest(), hashlib.sha256((ROOT / f"cursors/{theme}/windows" / name).read_bytes()).digest())
                self.assertEqual(set(pack.namelist()), {"install.inf", *named, *self.LICENCES[theme]})     # the one for Linux installs its notices too

    def test_the_front_page_gives_the_version_and_its_checksums(self):
        import changes
        now, page = changes.newest(), self.files["index.html"].decode()
        self.assertIn(f"Version {now.name}, {now.day}.", page)
        self.assertIn('href="/download/SHA256SUMS"', page)
        self.assertIn('href="https://github.com/rizonesoft/ImpossibleCursors/releases"', page)
        self.assertIn(re.search(r"(?m)^- (.*)$", now.notes)[1], page)
        for line in self.files["download/SHA256SUMS"].decode().splitlines():
            digest, name = line.split("  ")
            at = re.search(rf'href="/(download/[^"]+)" download="{re.escape(name)}"', page)[1]
            self.assertEqual(hashlib.sha256(self.files[at]).hexdigest(), digest)

    LICENCES = {"windows-11": {"LICENSE.txt": "LICENSE"}, "mac": {"LICENSE.txt": "LICENSE"}, "linux": {"COPYING": "cursors/COPYING", "AUTHORS.txt": None}}

    def test_the_archive_for_linux_is_a_whole_theme(self):
        names = json.loads((ROOT / "cursors/names.json").read_bytes())
        for theme, title in (("windows-11", "Windows-11"), ("mac", "Mac"), ("linux", "Linux")):
            with tarfile.open(fileobj=io.BytesIO(self.files[f"download/{theme}-linux.tar.gz"])) as pack:
                held = {m.name.removeprefix(f"Impossible-{title}/"): pack.extractfile(m).read() for m in pack}
            self.assertTrue(held.pop("index.theme").startswith(b"[Icon Theme]\nName=Impossible "))
            self.licences(theme, held)
            self.assertEqual(set(held), {f"cursors/{n}" for n in names})
            for name in names:
                self.assertEqual(held[f"cursors/{name}"], (ROOT / website.FOLDERS[theme] / name).read_bytes(), name)

    def test_the_archive_of_pictures_holds_every_size_and_the_points(self):
        listed = json.loads((ROOT / "catalogue.json").read_bytes())
        for theme in listed["sets"]:
            with zipfile.ZipFile(io.BytesIO(self.files[f"download/{theme}-png.zip"])) as pack:
                held = {n: pack.read(n) for n in pack.namelist()}
            points = json.loads(held.pop("hotspots.json"))
            self.licences(theme, held)
            wanted = set()
            for name, about in listed["cursors"].items():
                path = ROOT / website.FOLDERS[theme] / about["css"]
                images = xcursor.decode(path.read_bytes(), path)
                for size in (24, 32, 48, 64, 96):
                    frames = [i for i in images if i.nominal == size]
                    self.assertEqual(points[name][str(size)], [frames[0].x, frames[0].y])
                    for i, frame in enumerate(frames):
                        wanted.add(file := f"{size}/{name}{f'.{i:02}' if len(frames) > 1 else ''}.png")
                        # An Xcursor holds the colours times their alpha and a PNG does not: that rounds a colour by one at most.
                        with Image.open(io.BytesIO(held[file])) as picture:
                            got = Image.frombytes("RGBa", picture.size, picture.convert("RGBa").tobytes("raw", "BGRa"))
                        *colours, alpha = ImageChops.difference(got, Image.frombytes("RGBa", (frame.width, frame.height), frame.pixels)).getextrema()
                        self.assertTrue(alpha == (0, 0) and all(most <= 1 for _, most in colours), f"{theme} {file}")
            self.assertEqual(set(held), wanted)

    def licences(self, theme, held):
        for name, source in self.LICENCES[theme].items():
            text = held.pop(name)
            if source:
                self.assertEqual(text, (ROOT / source).read_bytes())

    def test_the_browser_check_of_this_website_is_where_the_kit_looks_for_it(self):
        self.assertTrue((ROOT / "tools/browser/product.mjs").is_file())


del Pages     # it runs as Site, with the pages of this repository

if __name__ == "__main__":
    unittest.main()
