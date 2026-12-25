import hashlib
import io
import json
import re
import sys
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import website
import xcursor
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

    def test_red_on_purpose(self):
        """D01 T01 §1: this commit must never be published. The next push takes it back."""
        self.fail("red on purpose")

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


del Pages     # it runs as Site, with the pages of this repository

if __name__ == "__main__":
    unittest.main()
