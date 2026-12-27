import ctypes.util
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import changes
import limits
import website
import wincursor
import xcursor
from PIL import Image
from common import shell
from common.test_common import Archive, Container, Drift, Newest, Pages     # noqa: F401  the tests of the site kit

ROOT = shell.ROOT
FIVE, NINE = (24, 32, 48, 64, 96), (24, 32, 40, 48, 64, 96, 128, 192, 256)
DRAW = ("pencil", "brush", "eraser", "fill", "color-picker", "rotate", "dot")     # these the set of Adwaita does not have
HAS = {"windows-11": NINE, "mac": NINE, "desktop": NINE, "linux": FIVE}     # in the words of this file, not of catalogue.json


def shipped(theme, css):
    """{size: [(picture, point)]} of a pointer in the files of this repository that have every size of its set."""
    folder = ROOT / f"cursors/{theme}/windows"
    still = (folder / f"{css}.cur").is_file()
    data = (folder / f"{css}{'.cur' if still else '.ani'}").read_bytes()
    held = wincursor.held(data)     # also more steps of the slider of Windows
    steps = [wincursor.read_cur(data, held)] if still else wincursor.read_ani(data, held)[0]
    return {size: [(step[held.index(size)].image, (step[held.index(size)].x, step[held.index(size)].y)) for step in steps] for size in HAS[theme]}


def sums(held):
    """The list of sums that an archive with these files has to have, in the order of the names."""
    return "".join(f"{hashlib.sha256(held[name]).hexdigest()}  {name}\n" for name in sorted(held) if name != "files.sha256")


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

    def test_nothing_is_built_from_a_set_that_is_half_written(self):
        read = website.exports.read_file

        def half(path, **more):
            data = read(path, **more)
            return data.replace(b'"pending": false', b'"pending": true') if path == ROOT / "cursors/desktop/windows/outputs.json" else data
        with mock.patch.object(website.exports, "read_file", half), self.assertRaisesRegex(shell.Refused, "cursors/desktop: its build has not ended"):
            website.build(shell.Site(commit="0" * 40))

    def test_the_page_says_the_point_that_clicks_of_the_file_it_gives(self):
        """Read back from the files, for every set, pointer and size, and the line of code belongs to the picture it names."""
        listed = json.loads((ROOT / "catalogue.json").read_bytes())
        for name, about in listed["cursors"].items():
            page = self.files[f"cursors/{name}/index.html"].decode()
            if name in DRAW:
                self.assertIn('Linux has no such pointer: Adwaita is taken as it is. There, programs use its <a class="keep" href="/cursors/crosshair/">crosshair</a>.', page)
                self.assertNotRegex(page, "/(?:png|moving|licence)/linux")
            word = "crosshair" if name in DRAW else about["css"]     # no browser knows the name of a pointer for drawing
            for theme in (t for t in listed["sets"] if t != "linux" or name not in DRAW):
                spots = {size: frames[0][1] for size, frames in shipped(theme, about["css"]).items()}
                self.assertEqual(tuple(int(s) for s in re.findall(rf'href="/(?:png|moving)/{theme}/(\d+)/{name}.png" download', page)), HAS[theme])
                for size, (x, y) in spots.items():
                    self.assertRegex(page, rf'href="/(?:png|moving)/{theme}/{size}/{name}.png" download="{name}-{size}.png">{size} px<small>{x}, {y}</small>')
                x, y = spots[32]
                self.assertIn(f"cursor: url({name}-32.png) {x} {y}, {word};", page)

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
            if path.startswith("cursors/") and path.split("/")[1] not in DRAW:
                self.assertIn('By the GNOME Project, <a href="/licence/linux.txt">', content.decode(), path)

    def test_a_pointer_that_moves_is_given_whole(self):
        page = self.files["cursors/wait/index.html"].decode()
        self.assertIn('href="/moving/mac/48/wait.png" download="wait-48.png"', page)
        with zipfile.ZipFile(io.BytesIO(self.files["svg/mac/wait.zip"])) as pack:
            self.assertEqual({n for n in pack.namelist() if n != "LICENSE.txt"}, {p.name for p in (ROOT / "cursors/mac/src/wait").iterdir()})

    def test_a_drawing_that_is_given_out_is_the_pointer(self):
        """Any program can draw it: no colour has a name that only the tools of this repository know."""
        for theme in ("windows-11", "mac", "desktop"):
            for name in json.loads((ROOT / "catalogue.json").read_bytes())["cursors"]:
                if single := self.files.get(f"svg/{theme}/{name}.svg"):
                    given = {f"png/{theme}/32/{name}.png": single}
                else:
                    with zipfile.ZipFile(io.BytesIO(self.files[f"svg/{theme}/{name}.zip"])) as pack:
                        given = {f"png/{theme}/32/{name}.{n[:2]}.png": pack.read(n) for n in pack.namelist() if n.endswith(".svg")}
                    self.assertEqual(len(given), 24)
                for at, drawing in given.items():
                    self.assertNotIn(b"palette:", drawing, at)
                at = min(given)
                made = subprocess.check_output(["rsvg-convert", "-w", "32", "-h", "32"], input=given[at])
                with Image.open(io.BytesIO(made)) as one, Image.open(io.BytesIO(self.files[at])) as two:
                    self.assertEqual(one.convert("RGBA").tobytes(), two.convert("RGBA").tobytes(), at)

    def test_the_archive_for_windows_holds_what_its_installer_names(self):
        for theme in ("windows-11", "mac", "desktop", "linux"):
            with zipfile.ZipFile(io.BytesIO(self.files[f"download/{theme}-windows.zip"])) as pack:
                inf = pack.read("install.inf").decode("utf-8-sig").replace("\r", "")
                named = re.findall(r"(?m)^([\w.-]+)=1$", inf.partition("[SourceDisksFiles]")[2].partition("\n[")[0])
                self.assertGreaterEqual(len(named), 17)
                self.assertEqual({f"{n}.cur" for n in DRAW} & {*named}, set() if theme == "linux" else {f"{n}.cur" for n in DRAW})
                for name in named:
                    self.assertEqual(hashlib.sha256(pack.read(name)).digest(), hashlib.sha256((ROOT / f"cursors/{theme}/windows" / name).read_bytes()).digest())
                self.assertEqual(set(pack.namelist()), {"install.inf", "install.ps1", "Install.cmd", "Remove.cmd", "files.sha256", "VERSION.txt", *named, *self.LICENCES[theme]})     # the one for Linux installs its notices too

    def test_what_is_installed_brings_its_installer_and_the_sums_of_all_its_files(self):
        """The installers compare every file with files.sha256 and take nothing away that is not in it."""
        for theme in HAS:
            with zipfile.ZipFile(io.BytesIO(self.files[f"download/{theme}-windows.zip"])) as pack:
                held = {name: pack.read(name) for name in pack.namelist()}
            for name in ("install.ps1", "Install.cmd", "Remove.cmd"):
                self.assertEqual(held[name].decode("ascii"), (ROOT / "install/windows" / name).read_text().replace("\n", "\r\n"), name)
            self.assertEqual(sums(held), held["files.sha256"].decode(), theme)
            with tarfile.open(fileobj=io.BytesIO(self.files[f"download/{theme}-linux.tar.gz"])) as pack:
                held = {m.name.partition("/")[2]: pack.extractfile(m).read() for m in pack}
            self.assertEqual(sums(held), held["files.sha256"].decode(), theme)
        self.assertEqual(self.files["install.sh"], (ROOT / "install/linux/install.sh").read_bytes())

    def test_the_front_page_gives_the_version_and_its_checksums(self):
        now, page = changes.newest(), self.files["index.html"].decode()
        self.assertIn(f"Version {now.name}, {now.day}.", page)
        self.assertIn('href="/download/SHA256SUMS"', page)
        self.assertIn('href="https://github.com/rizonesoft/ImpossibleCursors/releases"', page)
        note = re.sub(r"\[([^]]+)\]\([^)]+\)", r"\1", re.search(r"(?m)^- (.*)$", now.notes)[1])       # a link is read as its words
        self.assertIn(note, re.sub(r"</?a\b[^>]*>", "", page))
        for line in self.files["download/SHA256SUMS"].decode().splitlines():
            digest, name = line.split("  ")
            at = re.search(rf'href="/(download/[^"]+)" download="{re.escape(name)}"', page)[1]
            self.assertEqual(hashlib.sha256(self.files[at]).hexdigest(), digest)

    def test_every_column_of_a_table_has_a_heading(self):
        for name, data in self.files.items():
            if name.endswith(".html"):
                self.assertNotRegex(data.decode(), r"<th[^>]*>\s*</th>", name)

    def test_the_guide_names_each_set_as_its_archives_do(self):
        """What somebody copies from the guide installs the set of the download, and the table has the names of every set."""
        guide = (ROOT / "docs/use.md").read_text()
        held = {}
        for theme in HAS:
            with tarfile.open(fileobj=io.BytesIO(self.files[f"download/{theme}-linux.tar.gz"])) as pack:
                [folder] = {m.name.split("/")[0] for m in pack}
            with zipfile.ZipFile(io.BytesIO(self.files[f"download/{theme}-windows.zip"])) as pack:
                scheme = re.search(r'Schemes","([^"]+)"', pack.read("install.inf").decode("utf-8-sig"))[1]
            title = json.loads((ROOT / "catalogue.json").read_bytes())["sets"][theme]["title"]
            self.assertIn(f"| {title} | `{theme}` | {scheme} | `{folder}` |", guide)
            held[theme] = folder
        [theme] = re.findall(r"^tar xzf impossible-cursors-\*-(\S+)-linux\.tar\.gz -C ", guide, re.M)
        [chosen] = re.findall(r"^gsettings set \S+ cursor-theme (\S+)$", guide, re.M)
        self.assertEqual(chosen, held[theme])
        self.assertEqual(theme, "desktop")
        # The one command of the guide and of the front page fetches the script of this website, which knows every set by the name of its download.
        script = self.files["install.sh"].decode()
        command = 'sh -c \'s=$(curl -fL https://cursors.impossibleos.co/install.sh) && sh -c "$s$(printf "\\nexit 1")" - $0 || exit 1\' '
        self.assertIn("\n" + command + "desktop\n", guide)
        self.assertIn(website.escape(command + "windows-11") + "</code>", self.files["index.html"].decode())
        for name, folder in held.items():
            self.assertRegex(script, rf"(?m)^ +{name}\) name=\$word theme={folder} ;;$")

    def test_the_way_with_the_mouse_has_the_same_words_in_the_guide_and_on_the_website(self):
        # tests/desktops/plasma_mouse.py clicks the words in bold of the guide in a running Plasma.
        guide = (ROOT / "docs/use.md").read_text().split("## How do I install a set in Plasma with the mouse?\n")[1].split("\nWhat if something goes wrong?")[0]
        words = lambda text, bold: [w for w in re.findall(bold, text) if w != "Breeze Dark"]
        there, back = guide.split("\nTo go back, ")
        for page in ("index.html", "make/index.html"):
            way = self.files[page].decode().split('<section id="plasma">')[1].split("</section>")[0]
            to, fro = way.split("<p>To go back, ")
            self.assertEqual([w.replace("&amp;", "&") for w in words(to, r"<b>(.+?)</b>")], words(there, r"\*\*(.+?)\*\*"))
            self.assertEqual(set(words(fro, r"<b>(.+?)</b>")), set(words(back, r"\*\*(.+?)\*\*")))
        self.assertIn(' id="how-do-i-install-a-set-in-plasma-with-the-mouse"', self.files["docs/use/index.html"].decode())

    LICENCES = {"windows-11": {"LICENSE.txt": "LICENSE"}, "mac": {"LICENSE.txt": "LICENSE"}, "desktop": {"LICENSE.txt": "LICENSE"}, "linux": {"COPYING": "cursors/COPYING", "AUTHORS.txt": None}}

    def test_the_archive_for_linux_is_a_whole_theme(self):
        every, more = (json.loads((ROOT / n).read_bytes()) for n in ("cursors/names.json", "catalogue.json"))
        for theme, title in (("windows-11", "Windows-11"), ("mac", "Mac"), ("desktop", "Desktop"), ("linux", "Linux")):
            names = every if theme == "linux" else every | more["more"]["names"]
            older = more["plasma"]       # each is a link to a pointer of the set, and Plasma draws two of them where a set is chosen
            self.assertLessEqual({"left_ptr_watch", "size_fdiag"}, set(older))
            with tarfile.open(fileobj=io.BytesIO(self.files[f"download/{theme}-linux.tar.gz"])) as pack:
                held = {m.name.removeprefix(f"Impossible-{title}/"): pack.extractfile(m).read() for m in pack}
                links = {Path(m.name).name: m.linkname for m in pack if m.issym()}
            self.assertTrue(held.pop("index.theme").startswith(b"[Icon Theme]\nName=Impossible "))
            self.assertEqual(held.pop("install.sh"), (ROOT / "install/linux/install.sh").read_bytes())
            held.pop("files.sha256")
            self.licences(theme, held)
            self.assertEqual(set(held), {f"cursors/{n}" for n in (*names, *older)})
            self.assertTrue(all(held[f"cursors/{n}"] == held[f"cursors/{of}"] for n, of in older.items()))
            if theme == "linux":
                self.assertEqual(links, older)
                for name in names:
                    self.assertEqual(held[f"cursors/{name}"], (ROOT / website.FOLDERS[theme] / name).read_bytes(), name)
                continue
            cursors = json.loads((ROOT / "catalogue.json").read_bytes())["cursors"]
            self.assertEqual(links, {n: cursors[d]["css"] for n, d in names.items() if n != cursors[d]["css"]} | older)
            for name in names:
                # The five sizes byte by byte as they are committed, with their delays, and all nine as in the file for Windows.
                path = ROOT / website.FOLDERS[theme] / name
                images, committed, wide = xcursor.decode(held[f"cursors/{name}"], name), xcursor.decode(path.read_bytes(), name), shipped(theme, name)
                self.assertEqual([i for i in images if i.nominal in FIVE], committed, f"{theme} {name}")
                self.assertEqual(sorted({i.nominal for i in images}), list(NINE))
                delays = [i.delay for i in committed if i.nominal == 32]
                for size in NINE:
                    here = [i for i in images if i.nominal == size]
                    self.assertEqual([(i.width, i.height, i.delay) for i in here], [(size, size, d) for d in delays], f"{theme} {name} {size}")
                    self.assertEqual([((i.x, i.y), i.pixels) for i in here], [(at, p.convert("RGBa").tobytes("raw", "BGRa")) for p, at in wide[size]], f"{theme} {name} {size}")

    def test_the_library_that_linux_programs_use_loads_each_name_at_each_size(self):
        class Picture(ctypes.Structure):
            _fields_ = [(n, ctypes.c_uint32) for n in ("version", "size", "width", "height", "x", "y", "delay")] + [("pixels", ctypes.POINTER(ctypes.c_uint32))]

        class Pictures(ctypes.Structure):
            _fields_ = [("count", ctypes.c_int), ("images", ctypes.POINTER(ctypes.POINTER(Picture))), ("name", ctypes.c_char_p)]

        def loaded(pictures):
            every = [pictures.images[i].contents for i in range(pictures.count)]
            return [((p.width, p.height), (p.x, p.y), p.delay, ctypes.string_at(p.pixels, p.width * p.height * 4)) for p in every]

        def drawn(theme, name, size):
            delays = [i.delay for i in xcursor.decode((ROOT / f"cursors/{theme}/xcursor/{name}").read_bytes(), name) if i.nominal == 32]
            return [((size, size), at, delay, picture.convert("RGBa").tobytes("raw", "BGRa")) for (picture, at), delay in zip(wide[size], delays, strict=True)]
        found = ctypes.util.find_library("Xcursor")
        self.assertTrue(found, "libxcursor1 is not installed")
        library = ctypes.CDLL(found)
        library.XcursorLibraryLoadImages.restype = ctypes.POINTER(Pictures)
        with tempfile.TemporaryDirectory() as place, mock.patch.dict(os.environ, {"XCURSOR_PATH": place}):
            for theme, title in (("windows-11", "Windows-11"), ("mac", "Mac"), ("desktop", "Desktop")):
                with tarfile.open(fileobj=io.BytesIO(self.files[f"download/{theme}-linux.tar.gz"])) as pack:
                    pack.extractall(place, filter="data")
                for name in (*json.loads((ROOT / "cursors/names.json").read_bytes()), *json.loads((ROOT / "catalogue.json").read_bytes())["more"]["names"]):
                    wide = shipped(theme, name)
                    for size in NINE:
                        got = library.XcursorLibraryLoadImages(name.encode(), f"Impossible-{title}".encode(), size)
                        self.assertTrue(got, f"{theme} {name} {size}")
                        self.assertEqual(loaded(got.contents), drawn(theme, name, size), f"{theme} {name} {size}")
                        library.XcursorImagesDestroy(got)
            # What this compares is every picture and not the first alone: one point of one bar in the last picture of busy is enough.
            file = Path(place) / "Impossible-Desktop/cursors/wait"
            data, wide = bytearray(file.read_bytes()), shipped("desktop", "wait")
            data[-4 * 256 * 128 + 4 * 60] ^= 255
            file.write_bytes(data)
            got = library.XcursorLibraryLoadImages(b"wait", b"Impossible-Desktop", 256)
            self.assertEqual([a == b for a, b in zip(loaded(got.contents), drawn("desktop", "wait", 256), strict=True)], [True] * 23 + [False])
            library.XcursorImagesDestroy(got)

    def test_no_archive_grows_unseen(self):
        held, _ = limits.parse((ROOT / limits.FILE).read_bytes())
        self.assertEqual({n for n in held if n.startswith("archives.")}, {f"archives.{t}-{k}" for t in ("windows-11", "mac", "desktop") for k in ("windows.zip", "linux.tar.gz", "png.zip")})
        for name in limits.ARCHIVES:
            self.assertLessEqual(len(self.files[f"download/{name}"]), held[f"archives.{name}"], name)

    def test_the_archive_of_pictures_holds_every_size_and_the_points(self):
        listed = json.loads((ROOT / "catalogue.json").read_bytes())
        for theme in listed["sets"]:
            with zipfile.ZipFile(io.BytesIO(self.files[f"download/{theme}-png.zip"])) as pack:
                held = {n: pack.read(n) for n in pack.namelist()}
            points = json.loads(held.pop("hotspots.json"))
            self.licences(theme, held)
            wanted = set()
            for name, about in ((n, a) for n, a in listed["cursors"].items() if theme != "linux" or n not in DRAW):
                self.assertEqual(list(points[name]), [str(size) for size in HAS[theme]])
                for size, frames in shipped(theme, about["css"]).items():
                    self.assertEqual(points[name][str(size)], list(frames[0][1]))
                    for i, (frame, _) in enumerate(frames):
                        wanted.add(file := f"{size}/{name}{f'.{i:02}' if len(frames) > 1 else ''}.png")
                        with Image.open(io.BytesIO(held[file])) as picture:
                            self.assertEqual((picture.size, picture.convert("RGBA").tobytes()), ((size, size), frame.tobytes()), f"{theme} {file}")
            self.assertEqual(set(held), wanted)

    def licences(self, theme, held):
        now = changes.newest(ROOT)
        title = {"windows-11": "Windows 11", "mac": "Mac", "desktop": "Desktop", "linux": "Linux"}[theme]
        self.assertEqual(held.pop("VERSION.txt").decode().splitlines(), [f"Impossible Cursors {now.name}, {now.day}", f"Set: {title}", "https://github.com/rizonesoft/ImpossibleCursors/releases"])
        for name, source in self.LICENCES[theme].items():
            text = held.pop(name)
            if source:
                self.assertEqual(text, (ROOT / source).read_bytes())

    def test_the_browser_check_of_this_website_is_where_the_kit_looks_for_it(self):
        self.assertTrue((ROOT / "tools/browser/product.mjs").is_file())


del Pages     # it runs as Site, with the pages of this repository

if __name__ == "__main__":
    unittest.main()
