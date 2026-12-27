"""The site kit itself, the same tests in each of its four repositories. tests/test_site.py runs them."""
import contextlib
import http.server
import io
import json
import os
import queue
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
import tracemalloc
import unittest
import urllib.request
import urllib.response
import zipfile
from email.message import Message
from io import BytesIO
from pathlib import Path
from unittest import mock

from common import drift, issue, readme, release, repairs, shell


def placed(then, before=0):
    """Something happens each time a file has taken its place, or once: before the step with that number."""
    real, steps = Path.replace, []

    def replace(part, path):
        steps.append(path)
        if len(steps) == before:
            then(path)
        done = real(part, path)
        if not before:
            then(path)
        return done
    return mock.patch.object(Path, "replace", replace)


class Pages(unittest.TestCase):
    """A repository gives build = the build() of its tools/website.py."""
    build = None

    @classmethod
    def setUpClass(cls):
        cls.site = shell.Site(commit="0" * 40)
        cls.__dict__["build"].__func__(cls.site)
        cls.files = dict(cls.site.finish())

    def test_every_class_of_these_tests_runs_in_this_repository(self):
        here = vars(sys.modules[type(self).__module__])
        kit = {name for name, one in globals().items() if isinstance(one, type) and issubclass(one, unittest.TestCase)} - {"Pages"}     # that one runs as a class of the repository
        self.assertEqual({name for name in kit if name not in here}, set(), "tests/test_site.py does not import them from common.test_common")

    def test_a_second_build_is_the_same(self):
        again = shell.Site(commit="0" * 40)
        type(self).__dict__["build"].__func__(again)
        self.assertEqual(again.finish(), self.files)

    def test_the_list_names_every_file(self):
        self.assertEqual(set(json.loads(self.files[shell.MARK])["files"]) | {shell.MARK}, set(self.files))

    def test_every_page_has_a_title_a_description_and_one_heading(self):
        titles = []
        for path, content in self.files.items():
            if path.endswith(".html"):
                text = content.decode()
                self.assertEqual(len(re.findall(r"<h1\b", text)), 1, path)
                titles.append(re.findall(r"<title>([^<]*)</title>", text))
                self.assertTrue(len(titles[-1]) == 1 and 5 <= len(titles[-1][0].strip()) <= 100, f"{path}: {titles[-1]}")
                self.assertTrue(20 <= len(re.search(r'<meta name="description" content="([^"]*)"', text)[1]) <= 200, path)
        self.assertEqual(len({one[0] for one in titles}), len(titles), "two pages have the same title")

    def test_nothing_comes_from_another_host(self):
        for path, content in self.files.items():
            if path.endswith((".html", ".css")):
                self.assertNotRegex(content.decode(), r'(?:src="|url\(["\']?|rel="stylesheet" href=")https?:', path)

    def test_a_dead_link_stops_the_build(self):
        for main, dead in (('<a href="/nowhere/">x</a>', "/nowhere/"), ('<a href="missing.html">x</a>', "missing.html"), ('<script src="/gone.js"></script>', "/gone.js"),
                           ('<a href="#q">x</a><i data-id="q"></i>', "#q"), ('<img srcset="/style.css 1x, /gone.png 2x" alt="">', "/gone.png"), ("<a href=/x/y>x</a>", "/x/y")):
            site = shell.Site(commit="0" * 40)
            site.files = {"x/index.html": main.encode(), "style.css": b""}
            with self.assertRaisesRegex(shell.Refused, "^" + re.escape(f"dead links: x/index.html: {dead}") + "$"):
                site.links()
        site = shell.Site(commit="0" * 40)
        site.files = {"style.css": b"", "x/index.html": '''<b id="q"></b><a href="#q">x</a><a href="?a=b#q">x</a><a href="../style.css">x</a><a href="mailto:x@example.org">x</a><script>const a = '<a href="/not/a/link">';</script>'''.encode()}
        site.links()

    def test_a_page_can_name_its_own_shared_picture(self):
        def shown(picture):
            site = shell.Site(commit="0" * 40)
            site.add("shared/one & two.png", b"png")
            site.page("x/", "Title", "What it is", "<h1>x</h1>", picture=picture)
            site.files = {k: v for k, v in site.files.items() if k == "x/index.html" or not k.endswith(".html")} | {"index.html": b"", "docs/index.html": b""}
            read = dict(re.findall(r'<meta property="og:(image[a-z:]*)" content="([^"]*)">', site.files["x/index.html"].decode()))
            return site, [read[k] for k in ("image", "image:width", "image:height", "image:alt")]
        site, usual = shown(None)
        self.assertEqual(usual, [f"{site.home}/social-preview.png", "1280", "640", f"{site.name}: {site.facts['line']}"])
        site, own = shown(("shared/one & two.png", 1200, 630, 'The "first" design'))
        self.assertEqual(own, [f"{site.home}/shared/one%20%26%20two.png", "1200", "630", "The &quot;first&quot; design"])
        site, _ = shown(("shared/gone.png", 1200, 630, "Gone"))
        with self.assertRaisesRegex(shell.Refused, "dead links: .*shared/gone.png"):
            site.links()
        for wrong in (("https://example.org/a.png", 1, 1, "a"), ("/a.png", 1, 1, "a"), ("../a.png", 1, 1, "a"), ("", 1, 1, "a"), ("a.png", 0, 1, "a"), ("a.png", 1, "1", "a"),
                      ("a.png", 1, 1, " ")):
            with self.assertRaisesRegex(shell.Refused, "x/: a shared picture is"):
                shown(wrong)

    def site_of(self, text, repository="x/y"):
        files = {"index.html": text, "a/b.js": b"b"}
        return files | {shell.MARK: shell.compact({"repository": repository, "files": {k: shell.digest(v) for k, v in files.items()}})}

    def test_a_folder_of_somebody_else_is_never_replaced(self):
        def standing(place, change):
            shell.write(self.site_of(b"old"), place / "site")
            change(place / "site")
            return {p: p.read_bytes() for p in place.rglob("*") if p.is_file()}
        for change in (lambda s: (s / "mine.txt").write_text("mine"), lambda s: (s / "index.html").write_text("I changed it"), lambda s: (s / shell.MARK).unlink(), lambda s: (s / shell.MARK).write_text("[]"),
                       lambda s: (s / shell.MARK).write_bytes(self.site_of(b"old", "x/other")[shell.MARK]), lambda s: ((s / "index.html").unlink(), (s / "index.html").symlink_to("a/b.js")), lambda s: (s / "mine").symlink_to("a")):
            with tempfile.TemporaryDirectory() as place:
                before = standing(Path(place), change)
                with self.assertRaises(shell.Refused):
                    shell.write(self.site_of(b"new"), Path(place) / "site")
                self.assertEqual({p: p.read_bytes() for p in Path(place).rglob("*") if p.is_file()}, before)

    def test_a_build_leaves_what_stands_beside_it(self):
        with tempfile.TemporaryDirectory() as place:
            for name in ("site.new", "site.old", ".site.building"):
                (Path(place) / name).mkdir()
                (Path(place) / name / "mine.txt").write_text("mine")
            for content in (b"1", b"2"):
                shell.write(self.site_of(content), Path(place) / "site")
            self.assertEqual((Path(place) / "site/index.html").read_bytes(), b"2")
            self.assertEqual(sorted(p.name for p in Path(place).iterdir()), [".site.building", "site", "site.new", "site.old"])

    def test_a_folder_that_cannot_be_read_is_not_taken_for_ours(self):
        with tempfile.TemporaryDirectory() as place:
            site = Path(place) / "site"
            shell.write(self.site_of(b"old"), site)
            (site / "closed").mkdir()
            (site / "closed/mine.txt").write_text("mine")
            (site / "closed").chmod(0)
            try:
                self.assertFalse(shell.built_here(site, "x/y"))
            finally:
                (site / "closed").chmod(0o755)

    def test_a_build_that_is_killed_leaves_a_whole_website(self):
        """A process of its own kills itself before each of its calls to the system that changes a file."""
        code = """if True:
            import os, signal, sys
            from pathlib import Path
            sys.path.insert(0, sys.argv[1])
            from common import shell, test_common
            calls, last = [0], int(sys.argv[3])
            def watch(event, given):
                if event in ("os.mkdir", "os.rename", "os.remove", "os.rmdir", "shutil.rmtree", "ctypes.dlsym") or event == "open" and given[2] & os.O_WRONLY | given[2] & os.O_RDWR:
                    calls[0] += 1
                    if calls[0] == last:
                        os.kill(os.getpid(), signal.SIGKILL)
            files = test_common.Pages.site_of(None, b"new")
            sys.addaudithook(watch)
            shell.write(files, Path(sys.argv[2]) / "site")"""
        with tempfile.TemporaryDirectory() as folder:
            seen = set()
            for last in range(1, 60):
                place = Path(folder) / str(last)
                place.mkdir()
                shell.write(self.site_of(b"old"), place / "site")
                done = subprocess.run([sys.executable, "-c", code, str(shell.ROOT / "tools"), str(place), str(last)], capture_output=True, text=True)
                self.assertTrue(shell.built_here(place / "site", "x/y"), last)
                self.assertEqual(sum(p.is_file() for p in (place / "site").rglob("*")), 3, last)
                seen.add((place / "site/index.html").read_bytes())
                shell.write(self.site_of(b"newer"), place / "site")
                self.assertEqual(([p.name for p in place.iterdir() if not p.name.startswith(".site.")], (place / "site/index.html").read_bytes()), (["site"], b"newer"))
                if not done.returncode:
                    break
                self.assertEqual(done.returncode, -9, done.stderr)
            self.assertEqual((done.returncode, seen), (0, {b"old", b"new"}))

    def test_a_build_that_cannot_write_leaves_the_old_website(self):
        full = OSError(28, "No space left on device")
        for broken in (mock.patch.object(Path, "write_bytes", side_effect=full), mock.patch.object(Path, "mkdir", side_effect=PermissionError(13, "Permission denied")), mock.patch.object(shell, "exchange", side_effect=OSError(22, "Invalid argument"))):
            with tempfile.TemporaryDirectory() as place:
                there = Path(place) / "site"
                shell.write(self.site_of(b"old"), there)
                with broken, self.assertRaises(OSError):
                    shell.write(self.site_of(b"new"), there)
                self.assertEqual(([p.name for p in Path(place).iterdir()], (there / "index.html").read_bytes()), (["site"], b"old"))
                shell.write(self.site_of(b"new"), there)
                self.assertEqual((there / "index.html").read_bytes(), b"new")
        with tempfile.TemporaryDirectory() as place, mock.patch.object(shell.shutil, "rmtree", side_effect=lambda path, ignore_errors=False: None):     # what stays is cleared by the next build
            for text in (b"old", b"new"):
                shell.write(self.site_of(text), Path(place) / "site")
                self.assertEqual((Path(place) / "site/index.html").read_bytes(), text)

    def test_a_file_is_written_whole_or_not_at_all(self):
        with tempfile.TemporaryDirectory() as folder:
            place, target = Path(folder) / "a.json", Path(folder) / "elsewhere"
            place.write_text("old")
            place.chmod(0o755)
            for name, owner in (("fsync", shell.os), ("chmod", Path), ("replace", Path), ("open", shell)):
                with mock.patch.object(owner, name, side_effect=OSError(28, "No space left on device"), create=True), self.assertRaisesRegex(OSError, "No space"):
                    shell.save(place, "new")
                self.assertEqual([(p.name, p.read_text()) for p in Path(folder).iterdir()], [("a.json", "old")], name)
            target.write_text("not mine")
            others = {".a.json.part": "somebody's", f".{'0' * 16}.site-kit-part": "of a killed run, or not"}
            with mock.patch.object(shell.secrets, "token_hex", return_value="0" * 16):     # the name is taken, by whomever
                (Path(folder) / f".{'0' * 16}.site-kit-part").write_text("of a killed run, or not")
                self.assertRaises(FileExistsError, shell.save, place, "new")
                self.assertEqual(place.read_text(), "old")
            for name, text in others.items():
                (Path(folder) / name).write_text(text)
            real = open
            for name in ("write", "flush", "close"):     # a disk that is full shows itself in any of them
                def full(path, mode):
                    out = mock.MagicMock(wraps=real(path, mode))
                    fails = lambda *_: (_ for _ in ()).throw(OSError(28, "No space left on device"))
                    out.__enter__.return_value = out
                    if name == "close":
                        out.__exit__.side_effect = lambda *_: out._mock_wraps.close() or fails()
                    else:
                        out.__exit__.side_effect = lambda *_: out._mock_wraps.close()
                        setattr(out, name, fails)
                    return out
                with mock.patch.object(shell, "open", full, create=True), self.assertRaisesRegex(OSError, "No space"):
                    shell.save(place, "new")
                self.assertEqual({p.name: p.read_text() for p in Path(folder).iterdir()}, {"a.json": "old", "elsewhere": "not mine"} | others, name)
            shell.save(place, "new")
            self.assertEqual((place.stat().st_mode & 0o777, {p.name: p.read_text() for p in Path(folder).iterdir()}), (0o755, {"a.json": "new", "elsewhere": "not mine"} | others))

    def test_a_name_or_a_path_that_leads_away_is_refused(self):
        for path in ("../x", "/x", "a/../../x", "a//x"):
            with self.assertRaises(shell.Refused):
                shell.Site(commit="0" * 40).add(path, b"")
        for path in ("web/../LICENSE", "../x", "/etc/hosts", "web/a/../x", str(shell.ROOT / "web/x")):
            with self.assertRaises(shell.Refused):
                shell.inside(shell.ROOT, path, "web")
        for name in ('a"b', "A", "", "a/b", "a b", None):
            with self.assertRaises(shell.Refused):
                shell.slug(name)
        self.assertEqual(json.loads(shell.embed({"a": "</script>"})), {"a": "</script>"})
        self.assertNotIn("<", shell.embed({"a": "</script>"}))

    def test_the_readme_is_renewed(self):
        self.assertEqual(subprocess.run([sys.executable, "tools/readme.py"], cwd=shell.ROOT).returncode, 0)
        old = "<!-- made:x -->\nold\n<!-- /made:x -->\n"
        self.assertEqual(readme.renew(old, {"x": "new"}), old.replace("old", "new"))
        first, last = "<!-- made:x -->\n", "<!-- /made:x -->\n"
        for wrong in ("", first, last, last + first, first + first + "kept\n" + last, first + last + first + last, first + last + last, first + "<!-- made:y -->\nkept\n<!-- /made:y -->\n" + last):
            with self.assertRaisesRegex(SystemExit, "made:x"):
                readme.renew(wrong, {"x": "new"})

    def test_the_readme_says_which_part_is_old_and_is_written_whole(self):
        with tempfile.TemporaryDirectory() as folder:
            place = Path(folder) / "README.md"
            place.write_text("<!-- made:x -->\nold\n<!-- /made:x -->\n<!-- made:y -->\nright\n<!-- /made:y -->\n")
            with mock.patch.object(readme, "ROOT", Path(folder)), mock.patch.object(readme, "parts", lambda own: {"x": "new", "y": "right"}), mock.patch("builtins.print") as said:
                with mock.patch.object(sys, "argv", ["readme.py"]):
                    self.assertEqual(readme.main({}), 1)
                self.assertIn("out of date in x:", said.call_args[0][0])
                with mock.patch.object(sys, "argv", ["readme.py", "--write"]):
                    with mock.patch.object(Path, "replace", side_effect=OSError(28, "full")), self.assertRaises(OSError):
                        readme.main({})
                    self.assertIn("old", place.read_text())
                    with mock.patch.object(shell.os, "fsync", lambda number: place.write_text("a person")):     # while the new one is written
                        self.assertEqual((readme.main({}), place.read_text()), (1, "a person"))
                    place.write_text("<!-- made:x -->\nold\n<!-- /made:x -->\n<!-- made:y -->\nright\n<!-- /made:y -->\n")
                    self.assertEqual((readme.main({}), "old" in place.read_text()), (0, False))

    def test_the_family_in_the_readme_is_who_has_a_website(self):
        made = {"name": "Mine", "repository": "x/y", "licence": "MIT", "links": [
            {"name": "Mine", "kind": "family", "site": "https://mine.co/"}, {"name": "Fonts", "kind": "family", "site": "https://f.co/"},
            {"name": "Savers", "kind": "program", "site": "https://s.co/"}, {"name": "Sums", "kind": "program", "site": None}]}
        with mock.patch.object(readme, "facts", lambda root: made):
            self.assertEqual(readme.parts({"badges": []})["family"], "[Fonts](https://f.co/) \u00b7 [Savers](https://s.co/)")


class Container(unittest.TestCase):
    def test_the_browsers_take_one_core_or_as_many_as_are_named(self):
        with tempfile.TemporaryDirectory() as place:
            for name, does in (("docker", 'printf "%s\\n" "$@"'), ("node", "echo 1.2.3")):
                (Path(place) / name).write_text(f"#!/bin/sh\n{does}\n")
                (Path(place) / name).chmod(0o755)
            for given in ("build/site", "--test"):
                for cpus, want in ({}, "1"), ({"CPUS": "4"}, "4"):
                    environment = {k: v for k, v in os.environ.items() if k != "CPUS"} | cpus | {"PATH": f"{place}:{os.environ['PATH']}"}
                    said = subprocess.run(["bash", Path(drift.__file__).with_name("browser") / "all.sh", given], env=environment, capture_output=True, text=True, check=True).stdout.splitlines()
                    self.assertEqual((said[0], said[said.index("--cpus") + 1]), ("run", want))


class Archive(unittest.TestCase):
    def test_only_a_named_file_can_be_run(self):
        files = {"start.sh": b"#!/bin/sh\n", "a/readme.txt": b"read"}
        modes = lambda data: {one.filename: one.external_attr >> 16 for one in zipfile.ZipFile(io.BytesIO(data)).infolist()}
        self.assertEqual(modes(shell.archive(files, runs=["start.sh"])), {"start.sh": 0o755, "a/readme.txt": 0o644})
        self.assertEqual(modes(shell.archive(files)), {"start.sh": 0o644, "a/readme.txt": 0o644})
        self.assertEqual(modes(shell.archive(files, runs=iter(["start.sh"])))["start.sh"], 0o755)     # read once, as any list may be
        self.assertEqual(shell.digest(shell.archive({"a.png": b"a"})), "502084117aca7f5229d02df272a929a82150b55024f186e3a37e3c5f1a5da9f0")     # without a name every archive stays as it was
        with self.assertRaisesRegex(shell.Refused, "gone.sh"):
            shell.archive(files, runs=["gone.sh"])


class Newest(unittest.TestCase):
    def test_a_release_json_that_changes_while_github_is_asked_stays(self):
        with tempfile.TemporaryDirectory() as folder:
            place, new = Path(folder, "release.json"), {"version": "1.0.0", "date": "2026-12-24", "address": "https://x.co/"}
            for old in ("{}\n", None):
                place.unlink(missing_ok=True)
                place.write_text(old) if old else None
                with mock.patch.object(release, "facts", lambda root: {"repository": "x/y"}), mock.patch("builtins.print"):
                    with mock.patch.object(release, "newest", lambda name: place.write_text("a person") and new):
                        self.assertEqual((release.renew(Path(folder), True), place.read_text()), (1, "a person"))
                    place.write_text(old) if old else place.unlink()
                    with mock.patch.object(release, "newest", lambda name: new):
                        self.assertEqual((release.renew(Path(folder), True), json.loads(place.read_text())), (0, new))


class Drift(unittest.TestCase):
    get, tree = staticmethod(drift.get), staticmethod(drift.tree)     # the real ones: setUp puts others in their place

    def setUp(self):
        self.place = tempfile.TemporaryDirectory()
        self.addCleanup(self.place.cleanup)
        self.root = Path(self.place.name)
        there = {"art/a.svg": b"new", "art/b.svg": b"b"}
        for p in (mock.patch.object(drift, "ROOT", self.root), mock.patch.object(drift, "tree", lambda o: ("c" * 40, {k: (drift.blob(v), k == "art/b.svg") for k, v in there.items()})),
                  mock.patch.object(drift, "get", lambda url, **_: there.get(url.split("c" * 40 + "/")[-1]))):
            p.start()
            self.addCleanup(p.stop)
        (self.root / "mine").mkdir()
        (self.root / "mine/a.svg").write_bytes(b"old")
        (self.root / "mine/gone.svg").write_bytes(b"gone")
        self.row = {"name": "art", "kind": "copy", "owner": "x/y", "folders": {"mine": "art"}}
        for command in (["init", "-q"], ["add", "mine"]):
            subprocess.run(["git", *command], cwd=self.root, check=True)

    def test_a_large_copy_goes_on_where_it_stopped(self):
        """Each run is a process of its own and knows only what is on the disk. The owner is a server that writes down what it is asked for."""
        there = {f"art/{n}.svg": n.encode() * 9 for n in "abcde"} | {"art/twin.svg": b"a" * 9}
        asked, broken, slow, files = [], {"art/c.svg"}, threading.Event(), threading.Event()
        slow.set()
        files.set()

        class Owner(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                slow.wait(60)
                path = self.path.split("/x/y/")[-1].split("/", 1)[-1]
                if "/git/trees/" in self.path:
                    said = json.dumps({"sha": "c" * 40, "truncated": False, "tree": [{"path": k, "type": "blob", "mode": "100755" if k == "art/e.svg" else "100644", "sha": drift.blob(v)} for k, v in there.items()]}).encode()
                else:
                    if asked:
                        files.wait(60)
                    asked.append(path.removeprefix("art/"))
                    said = there[path]
                self.send_response(200)
                self.send_header("Content-Length", str(len(said)))
                self.end_headers()
                self.wfile.write(said[:3] if path in broken and "/git/trees/" not in self.path else said)
                self.close_connection = True

            def log_message(self, *_):
                pass
        with http.server.ThreadingHTTPServer(("127.0.0.1", 0), Owner) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.shutdown)
            (self.root / "family.json").write_text(json.dumps({"rows": [self.row]}))
            run = """import json, sys, time; from pathlib import Path; sys.path[:0] = [sys.argv[1]]
from common import drift
drift.ROOT, drift.time.sleep, server = Path.cwd(), lambda seconds: None, sys.argv[2]
drift.facts, real = lambda: json.loads(Path("family.json").read_text()), drift.fetch
def fetch(call, *more):
    call.full_url = call.full_url.replace("https://api.github.com", server).replace("https://raw.githubusercontent.com", server)
    return real(call, *more)
drift.fetch, sys.argv = fetch, ["drift.py", *sys.argv[3:]]
print("ready", file=sys.stderr, flush=True)
sys.exit(drift.main())"""
            @contextlib.contextmanager
            def start(*words):
                one = subprocess.Popen([sys.executable, "-c", run, str(Path(drift.__file__).parents[1]), f"http://127.0.0.1:{server.server_port}", *words], cwd=self.root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
                try:
                    yield one
                finally:     # nothing that hangs outlives the test
                    with contextlib.suppress(ProcessLookupError):
                        os.killpg(one.pid, signal.SIGKILL)
                    one.communicate()

            def look(*words):
                asked.clear()
                with start(*words) as one:
                    out, said = one.communicate(timeout=60)
                return out, said.splitlines()[1:], asked[:]
            kept, before = self.root / "build/drift/kept", {p.name: p.read_bytes() for p in (self.root / "mine").iterdir()}
            other, report = kept / "another row/of it", self.root / "build/drift/sources.json"
            other.parent.mkdir(parents=True)
            other.write_bytes(b"x")
            report.write_text("[]")
            out, said, first = look("--repair")
            self.assertEqual((first, {p.name: p.read_bytes() for p in (self.root / "mine").iterdir()}), (["a.svg", "b.svg", *["c.svg"] * 4], before))
            self.assertIn("art: unreachable", out)
            self.assertEqual(said, ["art: looking", "art: 1 of 5 files", "art: broke off after 2 of 5 files, and the next repair asks only for the rest"])
            held = lambda: {p.name: p.read_bytes() for home in kept.iterdir() if home != other.parent for p in home.iterdir()}
            self.assertEqual(held(), {drift.blob(n * 9): n * 9 for n in (b"a", b"b")})
            self.assertEqual(look()[2], [])     # a look alone fetches nothing and leaves what is kept
            self.assertEqual(len(held()), 2)
            broken.clear()
            out, said, second = look("--repair")
            self.assertEqual((second, said[-1]), (["c.svg", "d.svg", "e.svg"], "art: 5 of 5 files, 2 kept from a run before and 3 fetched"))
            self.assertEqual({f"art/{p.name}": p.read_bytes() for p in (self.root / "mine").iterdir()}, there)
            subprocess.run(["git", "add", "mine"], cwd=self.root, check=True)
            there |= {f"art/{n}.svg": n.encode() * 8 for n in "abcde"} | {"art/twin.svg": b"a" * 8}
            broken.add("art/c.svg")
            self.assertEqual(look("--repair")[2][:2], ["a.svg", "b.svg"])
            broken.clear()
            there["art/b.svg"] = b"B" * 9     # the owner went on in the meantime
            out, said, second = look("--repair")
            self.assertEqual((second, said[-1]), (["b.svg", "c.svg", "d.svg", "e.svg"], "art: 5 of 5 files, 1 kept from a run before and 4 fetched"))
            self.assertEqual({f"art/{p.name}": p.read_bytes() for p in (self.root / "mine").iterdir()}, there)
            self.assertEqual({p.name for p in (self.root / "mine").iterdir() if p.stat().st_mode & 0o100}, {"e.svg"})
            self.assertEqual(([p.name for p in kept.iterdir()], other.read_bytes(), report.read_text()), (["another row"], b"x", "[]"))     # only its own is taken away
            self.assertEqual(look("--repair")[0], "art: in step\n")
            slow.clear()     # the row is named before the first answer, and the files are counted while they come
            subprocess.run(["git", "add", "mine"], cwd=self.root, check=True)
            there["art/a.svg"], there["art/b.svg"] = b"A", b"B"
            files.clear()
            asked.clear()
            with start("--repair") as one:
                heard = queue.SimpleQueue()
                threading.Thread(target=lambda: [heard.put(line) for line in one.stderr], daemon=True).start()
                self.assertEqual(heard.get(timeout=60), "ready\n")
                self.assertEqual(heard.get(timeout=1), "art: looking\n")
                slow.set()
                self.assertEqual(heard.get(timeout=60), "art: 1 of 2 files\n")     # the second is still held back
                files.set()
                self.assertEqual((heard.get(timeout=60), one.wait(60)), ("art: 2 of 2 files\n", 0))

    def test_each_file_is_asked_for_once_at_the_commit_the_list_names(self):
        for right, places in (("c" * 40, ["c" * 40] * 2), ("main", ["c" * 40, "main"] * 2)):     # main is asked only when the first has no answer
            asked, there = [], {"art/a.svg": b"newer", "art/b.svg": b"b2"}
            listed = "c" * 40, {name: (drift.blob(data), False) for name, data in there.items()}

            def get(url, **_):
                place, name = url.removeprefix("https://raw.githubusercontent.com/x/y/").split("/", 1)
                asked.append(place)
                return there[name] if place == right else None
            for name in ("a.svg", "b.svg"):
                (self.root / "mine" / name).write_bytes(b"old")
            subprocess.run(["git", "add", "mine"], cwd=self.root, check=True)
            with mock.patch.object(drift, "tree", lambda _: listed), mock.patch.object(drift, "get", get):
                drift.copy(self.row, True)
            self.assertEqual((asked, (self.root / "mine/a.svg").read_bytes()), (places, b"newer"))

    def test_a_large_file_is_counted_while_it_comes(self):
        go, big = threading.Event(), b"x" * 5120

        class Slow(BytesIO):     # one KB, then nothing until it may go on
            status, length = 200, 5120

            def read1(self, _):
                if self.tell():
                    go.wait(60)
                part = self.read(1024)
                self.length -= len(part)
                return part
        listed, said = ("c" * 40, {"art/a.svg": (drift.blob(big), False)}), io.StringIO()

        def heard(text):
            print(text, file=said)
            if said.getvalue().count("to go") == 2:     # it was said twice while nothing came
                go.set()
        with mock.patch.object(drift, "tree", lambda _: listed), mock.patch.object(drift, "get", self.get), mock.patch("urllib.request.urlopen", lambda call, timeout: Slow(big)), mock.patch.object(drift, "tell", heard):
            drift.copy(self.row, True)
            self.assertRegex(said.getvalue(), r"\A(art: 0 of 1 files, 1 KB of 5 of the next at [01] KB a second, \d+ s to go\n){2}art: 1 of 1 files\n\Z")
            go.clear()
            lines = []
            with mock.patch.object(drift, "WHOLE", 2.5), mock.patch.object(drift, "tell", lines.append):     # it never ends: after the last second nobody speaks of it
                call = drift.urllib.request.Request("https://raw.githubusercontent.com/a/b/c/art/a.svg")
                self.assertRaisesRegex(drift.Unreachable, "no whole answer", drift.fetch, call, lambda size, most: lines.append(size))
                self.assertEqual(lines, [1024, 1024])
                go.set()
                time.sleep(1.2)
                self.assertEqual(lines, [1024, 1024])

    def test_what_is_kept_is_used_only_when_it_is_what_the_owner_lists(self):
        new, asked, real = drift.blob(b"new"), [], drift.get
        listen = lambda url, **_: asked.append(url.rsplit("/", 1)[-1]) or real(url)
        outside = self.root / "outside"
        outside.write_bytes(b"new")
        wrong = {"another text": lambda p: p.write_bytes(b"old"), "half": lambda p: p.write_bytes(b"ne"), "a link": lambda p: p.symlink_to(outside), "a folder": lambda p: (p.mkdir(), (p / "x").write_bytes(b"x")), "a pipe": os.mkfifo, "right": lambda p: p.write_bytes(b"new")}
        for what, make in wrong.items():
            (self.root / "mine/a.svg").write_bytes(b"old")
            (self.root / "mine/b.svg").write_bytes(b"b")
            (self.root / "mine/b.svg").chmod(0o755)
            home = drift.Stock("art", ()).home
            home.mkdir(parents=True)
            make(home / new)
            (home / "f.part").write_bytes(b"a kill left it")
            asked.clear()
            with mock.patch.object(drift, "get", listen):
                self.assertEqual(drift.copy(self.row, True)[2], [], what)
            self.assertEqual((asked, (self.root / "mine/a.svg").read_bytes(), outside.read_bytes(), home.exists()), ([] if what == "right" else ["a.svg"], b"new", b"new", False), what)

    def test_a_place_that_cannot_keep_costs_no_repair(self):
        with tempfile.TemporaryDirectory() as other:
            (Path(other) / "drift/kept").mkdir(parents=True)
            (Path(other) / "drift/kept/mine").write_bytes(b"not ours")
            (self.root / "build").symlink_to(other)     # nothing is written or deleted behind a link
            self.assertEqual(drift.copy(self.row, True)[1:], (["mine/a.svg", "mine/b.svg", "mine/gone.svg"], []))
            self.assertEqual([p.name for p in Path(other).rglob("*") if p.is_file()], ["mine"])
            (self.root / "build").unlink()
        (self.root / "mine/a.svg").write_bytes(b"old")
        opened = Path.open

        def no_room(path, *given, **more):
            if path.name.endswith(".part"):
                raise OSError(28, "full")
            return opened(path, *given, **more)
        with mock.patch.object(Path, "open", no_room), mock.patch("sys.stderr", io.StringIO()) as said:
            self.assertEqual(drift.copy(self.row, True)[1:], (["mine/a.svg"], []))
        self.assertIn("art: nothing is kept for the next run", said.getvalue())
        self.assertFalse((self.root / "build/drift/kept").exists())

        class Closed(io.StringIO):
            def write(self, _):
                raise BrokenPipeError
        (self.root / "mine/a.svg").write_bytes(b"old")
        for nobody in (Closed(), None):
            with mock.patch("sys.stderr", nobody), contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(drift.look(self.row, mock.Mock(repair=True))["left"], [])
            self.assertEqual(out.getvalue(), "")
        kept, real = self.root / "build/drift/kept", drift.aside

        def tight(*given):     # there is room for the repair, or for what is kept
            if kept.exists():
                raise OSError(28, "full")
            return real(*given)
        for mode in (0o755, 0o000)[:2 if os.geteuid() else 1]:     # and a folder of another run that may not be read; nothing is closed to root
            (self.root / "mine/a.svg").write_bytes(b"old")
            home = drift.Stock("art", ()).home
            home.mkdir(parents=True)
            home.chmod(mode)
            with mock.patch.object(drift, "aside", tight if mode else real), mock.patch("sys.stderr"):
                self.assertEqual(drift.copy(self.row, True)[1:], (["mine/a.svg"], []))
            if mode:
                self.assertFalse(kept.exists())
            else:
                home.chmod(0o755)
        read, write = os.pipe()
        os.close(read)
        self.assertEqual(subprocess.run([sys.executable, "-c", "from common.drift import tell; tell('art: looking'); tell('art: 1 of 1 files')"], cwd=Path(drift.__file__).parents[1], stderr=write).returncode, 0)
        os.close(write)

    def test_a_new_file_that_git_does_not_know_is_kept(self):
        (self.root / "mine/new.svg").write_bytes(b"drawn today")
        faults, done, left = drift.copy(self.row, True)
        self.assertEqual((left, (self.root / "mine/new.svg").read_bytes()), (["mine/new.svg: the owner does not have it, and git here does not know it"], b"drawn today"))
        self.assertIn("mine/gone.svg", done)

    def test_a_repair_takes_nothing_that_git_cannot_bring_back(self):
        """The owner publishes the name of a file drawn here, changes one that is changed here, and drops another."""
        for name, was in (("b.svg", b"drawn today"), ("a.svg", b"half done"), ("gone.svg", b"changed today")):
            (self.root / "mine" / name).write_bytes(was)
        faults, done, left = drift.copy(self.row, True)
        self.assertEqual((len(faults), done, left), (3, [], faults))
        self.assertEqual({p.name: p.read_bytes() for p in (self.root / "mine").iterdir()}, {"b.svg": b"drawn today", "a.svg": b"half done", "gone.svg": b"changed today"})
        subprocess.run(["git", "add", "mine"], cwd=self.root, check=True)     # now git has them
        self.assertEqual(len(drift.copy(self.row, True)[1]), 3)

    def test_what_changes_while_the_files_come_stays(self):
        real = drift.get
        (self.root / "elsewhere").mkdir()

        def slow(url, **_):
            for name in ("a.svg", "b.svg", "gone.svg"):
                (self.root / "mine" / name).write_bytes(b"drawn just now")
            return real(url)
        with mock.patch.object(drift, "get", slow):
            _, done, left = drift.copy(self.row, True)
        self.assertEqual((done, len(left)), ([], 3), left)
        self.assertEqual({p.name: p.read_bytes() for p in (self.root / "mine").iterdir()}, dict.fromkeys(("a.svg", "b.svg", "gone.svg"), b"drawn just now"))

    def test_what_changes_while_another_file_is_written_stays(self):
        with placed(lambda path: (self.root / "mine/gone.svg").write_bytes(b"drawn just now")):
            _, done, left = drift.copy(self.row, True)
        self.assertEqual((done, len(left)), (["mine/a.svg", "mine/b.svg"], 1), left)
        self.assertEqual((self.root / "mine/gone.svg").read_bytes(), b"drawn just now")

    def test_what_changes_while_its_own_file_is_written_stays(self):
        def slow(number):     # the last step before the new file takes the place
            (self.root / "mine/a.svg").write_bytes(b"drawn just now")
        with mock.patch.object(shell.os, "fsync", slow):
            _, done, left = drift.copy(self.row, True)
        self.assertEqual((self.root / "mine/a.svg").read_bytes(), b"drawn just now")
        self.assertEqual((done, len(left), [p.name for p in (self.root / "mine").iterdir() if shell.PART.fullmatch(p.name)]), (["mine/b.svg", "mine/gone.svg"], 1, []))

    def test_an_old_a_missing_and_a_dropped_file_are_found_and_repaired(self):
        faults, done, _ = drift.copy(self.row, False)
        self.assertEqual((len(faults), done, (self.root / "mine/a.svg").read_bytes()), (3, [], b"old"))
        faults, done, left = drift.copy(self.row, True)
        self.assertEqual((len(faults), len(done), left), (3, 3, []))
        self.assertEqual({p.name: p.read_bytes() for p in (self.root / "mine").iterdir()}, {"a.svg": b"new", "b.svg": b"b"})
        self.assertTrue((self.root / "mine/b.svg").stat().st_mode & 0o100)
        self.assertEqual(drift.copy(self.row, False), ([], [], []))
        (self.root / "mine/b.svg").chmod(0o644)
        self.assertEqual(drift.copy(self.row, True)[1], ["mine/b.svg"])

    def test_a_download_that_fails_changes_nothing(self):
        with mock.patch.object(drift, "get", lambda url, **_: b"new" if url.endswith("a.svg") else None), self.assertRaises(drift.Unreachable):
            drift.copy(self.row, True)
        self.assertEqual({p.name: p.read_bytes() for p in (self.root / "mine").iterdir()}, {"a.svg": b"old", "gone.svg": b"gone"})

    def test_only_github_gets_the_token(self):
        """The real urllib follows the redirect and the proxy; only the network under it is made up."""
        asked, down = [], []

        class Network(urllib.request.HTTPSHandler, urllib.request.HTTPHandler):
            def https_open(self, call):
                asked.append((call.type, call.host, call.get_header("Authorization")))
                if down:
                    raise down.pop()
                there = Message()
                there["Location"] = "https://example.org/elsewhere"
                code = 302 if call.full_url.startswith("https://api.github.com/") else 200
                answer = urllib.response.addinfourl(BytesIO(b"the answer"), there, call.full_url, code)
                answer.msg = "made up"
                return answer
            http_open = https_open

        def ask(url, tries=1, **proxies):
            asked.clear()
            network = urllib.request.build_opener(urllib.request.ProxyHandler(proxies), Network)
            with mock.patch.dict(os.environ, GH_TOKEN="made-up"), mock.patch("urllib.request.urlopen", network.open), mock.patch("time.sleep"), mock.patch("urllib.request.proxy_bypass", return_value=False):
                self.assertEqual(self.get(url, tries), b"the answer")
            return asked
        first, second = ("https", "api.github.com", "Bearer made-up"), ("https", "example.org", None)
        self.assertEqual(ask("https://api.github.com/repos/x/y"), [first, second])
        self.assertEqual(ask("https://example.org/first"), [second])
        down[:] = [OSError("down")]
        self.assertEqual(ask("https://api.github.com/repos/x/y", 2), [first, first, second])
        down[:] = [OSError("down")]     # a request that is used twice goes to the proxy without TLS the second time
        self.assertEqual([one[0] for one in ask("https://api.github.com/repos/x/y", 2, https="http://proxy.invalid:3128")], ["https"] * 3)

    def test_an_address_that_is_none_is_said(self):
        for url in ("https://[invalid/", "no address"):
            self.assertRaisesRegex(drift.Unreachable, re.escape(url), self.get, url, 1)

    def test_a_named_file_that_the_owner_dropped_waits_for_a_person(self):
        row = {"name": "art", "kind": "copy", "owner": "x/y", "files": {"mine/a.svg": "art/a.svg", "mine/gone.svg": "art/gone.svg"}}
        faults, done, left = drift.copy(row, True)
        self.assertEqual((len(faults), done, left), (2, ["mine/a.svg"], ["mine/gone.svg: the owner has it no more"]))
        self.assertTrue((self.root / "mine/gone.svg").exists())

    def test_options_that_do_not_go_together_are_refused_before_anything_is_done(self):
        touched = mock.Mock()
        alone = ["--built=x", "--repair", "--live-only", "--wait=9", "--wait=0", "--report=x"]
        with mock.patch.multiple(drift, about=touched, look=touched, facts=touched, save=touched), mock.patch("sys.stderr"):
            for words in (*(["--about", one] for one in alone), ["--live-only", "--repair", "--built=x"], ["--wait=9"], ["--wait=0"]):
                with mock.patch.object(sys, "argv", ["drift.py", *words]), self.assertRaises(SystemExit) as ended:
                    drift.main()
                self.assertEqual((ended.exception.code, touched.mock_calls), (2, []), words)

    def test_a_website_that_cannot_be_read_back_is_not_proven(self):
        rows = {"rows": [{"name": "website", "kind": "live"}]}
        for words, there in ((["--live-only"], rows), (["--live-only", "--built", str(self.root)], {"rows": []})):     # nothing would be looked at
            with mock.patch.object(drift, "facts", lambda: there), mock.patch.object(sys, "argv", ["drift.py", *words]), mock.patch("sys.stderr"), self.assertRaises(SystemExit) as ended:
                drift.main()
            self.assertEqual(ended.exception.code, 2)
        for answer, status in ((drift.Unreachable("down"), 1), ([["one file"]], 1), ([[]], 0)):
            with mock.patch.object(drift, "facts", lambda: rows), mock.patch.object(drift, "live", side_effect=answer), mock.patch.object(sys, "argv", ["drift.py", "--built", str(self.root), "--live-only"]), mock.patch("builtins.print"):
                self.assertEqual(drift.main(), status)

    def test_what_others_are_made_of_is_repaired_first(self):
        seen = []
        rows = {"rows": [{"name": k, "kind": k} for k in ("live", "made", "links", "family", "copy")]}
        with mock.patch.object(drift, "facts", lambda: rows), mock.patch.object(drift, "look", lambda row, given: seen.append(row["kind"]) or dict(name="", state="in step", faults=[], repaired=[], left=[])), \
                mock.patch.object(sys, "argv", ["drift.py", "--built", str(self.root)]), mock.patch("builtins.print"):
            drift.main()
        self.assertEqual(seen, ["family", "copy", "made", "links", "live"])

    def test_a_list_with_a_wrong_address_is_not_taken(self):
        for site in ('https://x.co/" onclick="y', "javascript:x", "http://x.co/"):
            member = {"name": shell.facts()["name"], "short": "x", "header": False, "kind": "family", "line": "x", "site": site, "repository": "https://github.com/x/y"}
            with mock.patch.object(drift, "get", lambda url, **_: json.dumps({"members": [member]}).encode()):
                faults, done, left = drift.family(True)
            self.assertEqual((len(faults), done, left), (1, [], faults))
        member |= {"site": None, "header": True}     # the menu needs an address
        with mock.patch.object(drift, "get", lambda url, **_: json.dumps({"members": [member]}).encode()):
            self.assertEqual(drift.family(True)[1], [])

    def test_a_list_of_members_that_is_not_whole_is_not_taken(self):
        right = {"name": shell.facts()["name"], "short": "x", "header": False, "kind": "family", "line": "x", "site": None, "repository": "https://github.com/x/y"}
        lists = [[right | change] for change in ({"repository": ""}, {"header": "yes"}, {"header": True}, {"site": 1}, {"name": " "}, {"line": None})]
        lists += [[{k: v for k, v in right.items() if k != gone}] for gone in ("site", "header", "repository")] + [[right, "x"], [right, right]]
        (self.root / "family.json").write_text("mine")
        subprocess.run(["git", "add", "family.json"], cwd=self.root, check=True)
        for members in lists:
            with mock.patch.object(drift, "facts", shell.facts), mock.patch.object(drift, "get", lambda url, **_: json.dumps({"members": members}).encode()):
                faults, done, left = drift.family(True)
            self.assertEqual((len(faults), done, left), (1, [], faults), members)
        with mock.patch.object(drift, "facts", shell.facts), mock.patch.object(drift, "get", lambda url, **_: json.dumps({"members": [right]}).encode()):
            with mock.patch.object(Path, "replace", side_effect=OSError(28, "full")), self.assertRaises(OSError):
                drift.family(True)
            self.assertEqual((self.root / "family.json").read_text(), "mine")
            (self.root / "family.json").write_text("mine, half done")
            faults, done, left = drift.family(True)
            self.assertEqual((done, left, (self.root / "family.json").read_text()), ([], faults, "mine, half done"))
            (self.root / "family.json").write_text("mine")
            self.assertEqual(drift.family(True)[1], ["family.json"])
        self.assertEqual(json.loads((self.root / "family.json").read_text())["links"], [right])

    def test_a_wrong_answer_from_outside_changes_nothing_and_stops_no_other_row(self):
        whole = {"sha": "c" * 40, "truncated": False, "tree": [{"path": "art/a.svg", "type": "blob", "mode": "100644", "sha": drift.blob(b"new")}]}
        entry = whole["tree"][0]
        bad = [b"<!doctype html><p>busy", b"[]", b"{}", b"", b"\xff\xfe", b"[" * 100000, b'"text"', b"null", b'{"a": NaN}', b'{"a": -Infinity}']
        bad += [b'{"tree": null, "members": null, "description": null, ' + json.dumps(whole | {"members": [], "description": "x"})[1:].encode()]     # the last of two would be read
        none = [answer for answer in bad if answer != b"{}"]
        bad += [json.dumps(whole | change).encode() for change in ({"truncated": True}, {"sha": "main"}, {"tree": {}}, {"tree": [1]}, *({"tree": [entry | e]} for e in (
            {"path": "art/../../x"}, {"path": "/etc/x"}, {"path": "art//x"}, {"path": ""}, {"path": 1}, {"path": "art/.git/x"}, {"sha": "x"}, {"mode": None}, {"type": []}, {"type": {}}, {"type": None}, {"path": "art/x\ud800"})))] + [json.dumps({k: v for k, v in whole.items() if k != "truncated"}).encode()]
        rows = [self.row, {"name": "family", "kind": "family"}, {"name": "about", "kind": "about"}, {"name": "values", "kind": "values", "owner": "x/y", "source": "p.json", "here": "p.json", "under": "roles"}]
        (self.root / "p.json").write_text('{"roles": {"blue": "#00f"}}')
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        given = mock.Mock(repair=True)
        for answer in bad:
            with mock.patch.object(drift, "get", lambda url, **_: answer), mock.patch.object(drift, "facts", shell.facts), mock.patch.object(drift, "tree", self.tree):
                states = [drift.look(row, given)["state"] for row in rows]
            self.assertEqual(states[:3], ["unreachable"] * 3, answer[:60])
            self.assertEqual(states[3], "unreachable" if answer in none else "changed", answer[:60])     # a whole object without the values was committed like that
        self.assertEqual({p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}, before)
        about = {"description": "x", "homepage": None, "topics": ["a"]}     # whole JSON, and still no answer
        for change in ({"topics": None}, {"topics": "x"}, {"topics": [1, 2]}, {"topics": [{"a": 1}]}, {"topics": [1, "a"]}, {"description": 5}, {"homepage": []}, {}):
            with mock.patch.object(drift, "told", lambda url: about | change), mock.patch.object(drift, "facts", shell.facts):
                found = drift.look(rows[2], given)
            self.assertEqual((found["state"], next(iter(change), "GitHub") in found["faults"][0]), ("unreachable" if change else "changed", True), change)
        for answer, what in ((None, "its source is gone"), *((a, "p.json of the owner has no values under 'roles'") for a in ({}, {"roles": None}, {"roles": []}))):     # a file that was committed like that waits for a person
            with mock.patch.object(drift, "told", lambda url: answer):
                self.assertEqual((drift.look(rows[3], given)["state"], drift.look(rows[3], given)["left"]), ("changed", [what]))
        with mock.patch.object(drift, "copy", side_effect=KeyError("a fault of ours")), mock.patch("traceback.print_exc"):
            found = drift.look(self.row, given)
        self.assertEqual((found["state"], found["left"]), ("changed", ["its look broke off: KeyError: 'a fault of ours'"]))

    def test_a_link_of_the_owner_is_not_taken(self):
        listed = {"sha": "c" * 40, "truncated": False, "tree": [{"path": "art", "type": "tree", "mode": "040000", "sha": "d" * 40}] + [{"path": f"art/{n}", "type": "blob", "mode": m, "sha": drift.blob(b"old")} for n, m in (("a.svg", "120000"), ("gone.svg", "100644"))]}
        with mock.patch.object(drift, "get", lambda url, **_: json.dumps(listed).encode() if "/git/trees/" in url else b"old"), mock.patch.object(drift, "tree", self.tree):
            faults, done, left = drift.copy(self.row, True)
        self.assertEqual((done, left), ([], faults))     # nothing of such a list is taken
        self.assertIn("mine/a.svg: the owner has a link there, and no file", left)
        self.assertEqual({p.name: p.read_bytes() for p in (self.root / "mine").iterdir()}, {"a.svg": b"old", "gone.svg": b"gone"})

    def test_a_link_in_the_place_of_a_copy_is_no_copy(self):
        (self.root / "same.svg").write_bytes(b"new")
        (self.root / "mine/a.svg").unlink()
        (self.root / "mine/a.svg").symlink_to(self.root / "same.svg")
        subprocess.run(["git", "add", "mine"], cwd=self.root, check=True)
        self.assertIn("mine/a.svg: not the file of the owner", drift.copy(self.row, False)[0])
        drift.copy(self.row, True)
        self.assertEqual(((self.root / "mine/a.svg").is_symlink(), (self.root / "mine/a.svg").read_bytes(), (self.root / "same.svg").read_bytes()), (False, b"new", b"new"))

    def test_a_list_that_contradicts_itself_deletes_nothing(self):
        entry = lambda path, kind="blob", mode="100644": {"path": path, "type": kind, "mode": mode, "sha": drift.blob(b"old")}
        for wrong in ([entry("art/a.svg", "tree")], [entry("art/a.svg", "blob", "040000")], [entry("art/a.svg", "tag")], [entry("art/gone.svg")], [entry("art/gone.svg/b.svg")], [entry("art/gone.svg/b/c.svg")]):
            listed = {"sha": "c" * 40, "truncated": False, "tree": [entry("art/gone.svg"), *wrong]}
            with mock.patch.object(drift, "get", lambda url, **_: json.dumps(listed).encode() if "/git/trees/" in url else b"old"), mock.patch.object(drift, "tree", self.tree), self.assertRaises(drift.Unreachable):
                drift.copy(self.row, True)
            self.assertTrue((self.root / "mine/a.svg").exists())

    def test_nothing_is_written_behind_a_link(self):
        listed = {"sha": "c" * 40, "truncated": False, "tree": [{"path": "art/in/x.svg", "type": "blob", "mode": "100644", "sha": drift.blob(b"new")}]}
        with tempfile.TemporaryDirectory() as other:
            (self.root / "mine/in").symlink_to(other)
            with mock.patch.object(drift, "get", lambda url, **_: json.dumps(listed).encode() if "/git/trees/" in url else b"new"), mock.patch.object(drift, "tree", self.tree):
                left = drift.copy(self.row, True)[2]
            self.assertEqual((left, os.listdir(other)), (["mine/in/x.svg: mine/in is a link here, and no folder"], []))

    def test_a_copy_that_breaks_off_is_whole_after_the_next_look(self):
        half = f".{'a' * 16}.site-kit-part"

        def second_breaks(path):
            calls.append(path)
            if len(calls) == 1:
                (path.parent / half).write_bytes(b"half")     # as a kill leaves it
                raise KeyboardInterrupt
        look = lambda: {p.name: p.read_bytes() for p in (self.root / "mine").iterdir()}
        for killed in (False, True):     # a kill gives no time to take anything back
            (self.root / "mine/a.svg").write_bytes(b"old")
            (self.root / "mine/gone.svg").write_bytes(b"gone")
            (self.root / "mine/b.svg").unlink(missing_ok=True)
            calls = []
            with placed(second_breaks, before=2), mock.patch.object(drift, "back", mock.Mock(return_value=[]) if killed else drift.back), self.assertRaises(KeyboardInterrupt):
                drift.copy(self.row, True)
            self.assertEqual(look(), {"a.svg": b"new" if killed else b"old", half: b"half", "gone.svg": b"gone"})
            with mock.patch.object(drift, "get", side_effect=AssertionError("all of it is here")):     # each file is the old or the new one, whole, and the next repair ends it without the owner
                self.assertEqual(drift.copy(self.row, True)[1:], (["mine/a.svg"] * (not killed) + ["mine/b.svg", "mine/gone.svg"], []))
            self.assertEqual(look(), {"a.svg": b"new", "b.svg": b"b", half: b"half"})
            self.assertEqual(drift.copy(self.row, True), ([], [], []))

    def test_an_interrupt_right_after_a_file_took_its_place_is_taken_back_too(self):
        before = {p.name: p.read_bytes() for p in (self.root / "mine").iterdir()}
        for last in (1, 2):
            calls = []

            def breaks(path):
                calls.append(path)
                if len(calls) == last:
                    raise KeyboardInterrupt
            with placed(breaks), self.assertRaises(KeyboardInterrupt):
                drift.copy(self.row, True)
            self.assertEqual({p.name: p.read_bytes() for p in (self.root / "mine").iterdir()}, before, last)

    def test_a_folder_that_becomes_a_link_while_the_files_come_gets_none_of_them(self):
        """Not for a moment: a run that is killed would leave them there."""
        with tempfile.TemporaryDirectory() as other:
            place, seen, real = self.root / "mine", [], drift.aside
            new = {place / "deep/x.svg": (b"new", 0o644), place / "a.svg": (b"new", 0o644)}
            (place / "deep").symlink_to(other)

            def watched(path, *rest):
                seen.append(path.name)
                return real(path, *rest)
            with mock.patch.object(drift, "aside", watched):
                self.assertEqual(drift.change(new, [], lambda path: True), [place / "a.svg"])
            self.assertEqual((os.listdir(other), "x.svg" in seen), ([], False))
            with mock.patch.object(drift, "aside", watched):
                self.assertEqual(drift.change({place / "a.svg": (b"more", 0o644), place / "deep/x.svg": (b"new", 0o644)}, [], lambda path: True, together=True), [])
            self.assertEqual(((place / "a.svg").read_bytes(), os.listdir(other)), (b"new", []))

    def test_what_cannot_be_put_back_is_in_the_report(self):
        real, calls = Path.replace, []

        def once(part, path):     # the first file goes, the second does not, and the first cannot come back
            calls.append(path)
            if len(calls) > 1:
                raise PermissionError(13, "not yours")
            return real(part, path)
        with mock.patch.object(Path, "replace", once), mock.patch.object(drift.traceback, "print_exc"):
            found = drift.look(self.row | {"name": "art", "kind": "copy"}, mock.Mock(repair=True))
        self.assertEqual((found["repaired"], len(found["left"])), ([], 2))
        self.assertIn("not yours", found["left"][0])
        self.assertRegex(found["left"][1], r"^mine/a\.svg: half of a repair stays here.*git restore")
        self.assertEqual((self.root / "mine/a.svg").read_bytes(), b"new")

    @staticmethod
    def full(good, real=drift.aside):
        """What writes `good` files, and then finds no room any more."""
        calls = []

        def write(*given):
            calls.append(given)
            if len(calls) > good:
                raise OSError(28, "full")
            return real(*given)
        return write

    def test_a_copy_that_cannot_go_on_is_taken_back(self):
        """A full disk at the second file, or a file that cannot be deleted: the report says nothing was done, and so it is."""
        (self.root / "mine/a.svg").chmod(0o755)
        (self.root / "mine/b.svg").symlink_to("a.svg")     # in the place of a file of the owner, and git has it
        subprocess.run(["git", "add", "mine"], cwd=self.root, check=True)
        look = lambda: {p.name: (os.readlink(p) if p.is_symlink() else p.read_bytes(), p.lstat().st_mode) for p in (self.root / "mine").iterdir()}
        before = look()
        for broken in range(4):     # the disk is full from the first, second, third or fourth file on that is written beside its place, and stays so
            with mock.patch.object(drift, "aside", self.full(broken)), self.assertRaises(OSError):
                drift.copy(self.row, True)
            self.assertEqual(look(), before, broken)
        for refused in (1, 2):     # no room at all from the moment all is written, and a rename that is refused
            with mock.patch.object(shell.os, "fsync", self.full(4, shell.os.fsync)), placed(self.full(0, None), before=refused), self.assertRaises(OSError):
                drift.copy(self.row, True)
            self.assertEqual(look(), before, refused)
        away = Path.unlink

        def fast(path, *rest, **more):
            if path.name == "gone.svg":
                raise PermissionError(13, "not yours")
            return away(path, *rest, **more)
        with mock.patch.object(Path, "unlink", fast), self.assertRaises(PermissionError):
            drift.copy(self.row, True)
        self.assertEqual(look(), before)
        self.assertEqual(drift.copy(self.row, True)[1:], (["mine/a.svg", "mine/b.svg", "mine/gone.svg"], []))

    def test_a_file_that_was_deleted_comes_back_when_the_next_cannot_go(self):
        (self.root / "mine/later.svg").write_bytes(b"later")
        subprocess.run(["git", "add", "mine"], cwd=self.root, check=True)
        away = Path.unlink

        def last(path, *rest, **more):
            if path.name == "later.svg":
                raise PermissionError(13, "not yours")
            return away(path, *rest, **more)
        with mock.patch.object(Path, "unlink", last), self.assertRaises(PermissionError):
            drift.copy(self.row, True)
        self.assertEqual({p.name: p.read_bytes() for p in (self.root / "mine").iterdir()}, {"a.svg": b"old", "gone.svg": b"gone", "later.svg": b"later"})

    def test_a_name_that_no_system_can_write_is_no_list(self):
        entry = lambda path: {"path": path, "type": "blob", "mode": "100644", "sha": drift.blob(b"new")}
        for path, good in (("n" * 255, True), ("n" * 256, False), ("\u00e9" * 128, False), ("d/" * 2047 + "x", True), ("d/" * 2048 + "x", False)):
            listed = {"sha": "c" * 40, "truncated": False, "tree": [entry(path)]}
            with mock.patch.object(drift, "get", lambda url, **_: json.dumps(listed).encode()):
                if good:
                    self.assertEqual(list(self.tree("x/y")[1]), [path])
                else:
                    self.assertRaisesRegex(drift.Unreachable, "could not be listed", self.tree, "x/y")
        listed = {"sha": "c" * 40, "truncated": False, "tree": [entry(f"{n}/" + "d/" * 2000 + "x") for n in range(20)]}     # each has folders of its own
        with mock.patch.object(drift, "get", lambda url, **_: json.dumps(listed).encode()):
            tracemalloc.start()
            self.addCleanup(tracemalloc.stop)
            self.tree("x/y")
            self.assertLess(tracemalloc.get_traced_memory()[1], 20 << 20)     # each folder of each path at once: 80 MB

    def test_a_path_that_is_too_long_only_here_is_no_list_either(self):
        """The owner's path is short enough, and with the folder that it goes to it is not."""
        room = 4096 - drift.LONGER - len(os.fsencode(self.root / "mine")) - 1
        for size, good in ((room, True), (room + 1, False)):
            name = "d/" * ((size - 1) // 2) + "x" * (1 + (size - 1) % 2)
            listed = {"sha": "c" * 40, "truncated": False, "tree": [{"path": f"art/{name}", "type": "blob", "mode": "100644", "sha": drift.blob(b"new")}]}
            with mock.patch.object(drift, "get", lambda url, **_: json.dumps(listed).encode() if "/git/trees/" in url else b"new"), mock.patch.object(drift, "tree", self.tree):
                if good:
                    self.assertIn(f"mine/{name}: not the file of the owner", drift.copy(self.row, False)[0])
                    path = drift.ROOT / "mine" / name
                    self.assertRaises(FileNotFoundError, path.with_name("." + "0" * 16 + ".site-kit-part").stat)     # and not that its name is too long
                else:
                    self.assertRaisesRegex(drift.Unreachable, "longer than a path may be here", drift.copy, self.row, True)

    def test_only_a_whole_answer_is_one(self):
        class Answer(BytesIO):
            length = 0
        for status in (200, 203, 204, 206):
            answer = Answer(b'{"truncated": false}')
            answer.status = status
            with mock.patch("urllib.request.urlopen", lambda call, timeout: answer), mock.patch("time.sleep"):
                if status == 200:
                    self.assertEqual(self.get("https://x.co/", 1), b'{"truncated": false}')
                else:
                    self.assertRaisesRegex(drift.Unreachable, f"answers {status}", self.get, "https://x.co/", 1)

    def test_a_busy_host_is_asked_again_as_long_as_there_is_time(self):
        class Answer(BytesIO):
            status, length = 200, 0
        now, slept = [1000.0], []

        def sleep(seconds):
            slept.append(seconds)
            now[0] += seconds

        def ask(answers, until):
            now[0] = 1000.0
            slept.clear()
            answers = iter(answers)

            def opened(call, timeout):
                code, said = next(answers)
                if code == 200:
                    return Answer(b"page")
                raise urllib.error.HTTPError(call.full_url, code, "busy", {"Retry-After": said} if said else {}, None)
            with mock.patch("urllib.request.urlopen", opened), mock.patch("time.sleep", sleep), mock.patch("time.monotonic", lambda: now[0]), mock.patch("time.time", lambda: now[0]):
                return self.get("https://x.co/", until=until)
        moment = "Thu, 01 Jan 1970 00:17:20 GMT"     # forty seconds after the thousandth
        for answers, waited in (([(429, "68"), (200, "")], [68]), ([(503, moment), (200, "")], [40]), ([(429, "0"), (200, "")], [1]), ([(429, "soon"), (200, "")], [2]),
                                ([(429, "")] * 7 + [(200, "")], [2, 4, 8, 16, 32, 60, 60])):     # more often than an ordinary fault is tried
            self.assertEqual((ask(answers, 1900), slept), (b"page", waited))
        for until in (0, 1050):     # no time was given, or the pause is longer than what is left
            self.assertRaisesRegex(drift.Unreachable, "answers 429", ask, [(429, "68")] * 4, until)
            self.assertEqual([s for s in slept if s], [2, 6, 18])
        self.assertRaisesRegex(drift.Unreachable, "answers 500", ask, [(500, "")] * 4, 1900)

    def test_a_refused_answer_says_why(self):
        for answer, why in ((b'{"a": 1, "a": 2}', "the name 'a' stands twice"), (b'{"a": NaN}', "NaN is no JSON"), (b"[1]", "another kind"), (b"<p>", "Expecting value"),
                            (b'{"\\ud800": 1, "\\ud800": 2}', "ud800' stands twice"), (json.dumps({"n" * 999: 1})[:-1].encode() + b', "' + b"n" * 999 + b'": 2}', "the name '" + "n" * 60 + "' stands")):
            with mock.patch.object(drift, "get", lambda url, **_: answer), self.assertRaisesRegex(drift.Unreachable, why) as said:
                drift.told("https://x.co/")
            self.assertLess(len(str(said.exception).encode()), 320)

    def test_a_repaired_file_is_staged_alone_whatever_its_name(self):
        for name in ("[ab].svg", "two\nlines.svg", 'a "quote" \\ and \u00e9.svg', ":(top)x.svg"):
            (self.root / "mine" / name).write_bytes(b"new")
        (self.root / "mine/b.svg").write_bytes(b"not of the repair")
        names = [f"mine/{name}" for name in ("[ab].svg", "two\nlines.svg", 'a "quote" \\ and \u00e9.svg', ":(top)x.svg", "gone.svg")]
        subprocess.run(["git", "-c", "user.name=x", "-c", "user.email=x@x.invalid", "commit", "-qm", "x"], cwd=self.root, check=True)
        (self.root / "mine/gone.svg").unlink()
        (self.root / "mine/a.svg").write_bytes(b"not of the repair")
        (self.root / "report.json").write_text(json.dumps([{"repaired": names}]))
        lines = subprocess.run([sys.executable, Path(drift.__file__).with_name("issue.py"), "--repaired", self.root / "report.json"], capture_output=True, check=True).stdout
        subprocess.run(["git", "add", "--pathspec-from-file=-"], cwd=self.root, input=lines, check=True)
        staged = subprocess.run(["git", "diff", "--cached", "--name-only", "-z"], cwd=self.root, capture_output=True, check=True).stdout.decode().split("\0")[:-1]
        self.assertEqual(sorted(staged), sorted(names))

    def test_a_file_of_the_owner_that_looks_like_a_part_is_kept(self):
        """Whatever its name: nothing beside a file is taken away because of what it is called."""
        names = (".a.svg.part", f".{'0' * 16}.site-kit-part", "n" * 255)     # and the longest name there is
        listed = drift.tree("x/y")
        listed[1].update({f"art/{n}": listed[1]["art/a.svg"] for n in names})
        answer = drift.get
        with mock.patch.object(drift, "tree", lambda owner: listed), mock.patch.object(drift, "get", lambda url, **_: b"new" if url.endswith(("part", "nnn")) else answer(url)):
            drift.copy(self.row, True)
            (self.root / "mine/a.svg").write_bytes(b"old")
            drift.copy(self.row, True)
            self.assertEqual(drift.copy(self.row, False), ([], [], []))
        self.assertEqual({p.name for p in (self.root / "mine").iterdir()}, {"a.svg", "b.svg", *names})

    def test_an_answer_without_an_end_is_not_waited_for(self):
        class Answer(BytesIO):
            length = 0
        whole = Answer(b"all of it")
        self.assertEqual(drift.whole(whole), b"all of it")
        broken = Answer(b"half")
        broken.length = 5
        with self.assertRaisesRegex(OSError, "broke off"):
            drift.whole(broken)
        with mock.patch.object(drift, "LIMIT", 10), self.assertRaisesRegex(OSError, "no end"):
            drift.whole(Answer(b"x" * 100))
        for opened in (lambda call, timeout: time.sleep(5), lambda call, timeout: mock.MagicMock(__enter__=lambda s: mock.Mock(status=200, read1=lambda size: time.sleep(0.1) or b"x"))):     # before its first line, and in it
            with mock.patch("urllib.request.urlopen", opened), mock.patch.object(drift, "WHOLE", 0.3), self.assertRaisesRegex(drift.Unreachable, "no whole answer"):
                self.get("https://x.co/")

    def test_a_check_may_say_that_nobody_can_say(self):
        row = lambda code: {"name": "release", "kind": "made", "here": ["x"], "check": [sys.executable, "-c", f"print('GitHub is silent' + 'x' * 900); raise SystemExit({code})"]}
        for code, state in ((0, "in step"), (75, "unreachable"), (1, "changed")):
            found = drift.look(row(code), mock.Mock(repair=True))
            self.assertEqual(found["state"], state)
            self.assertEqual([len(f) for f in found["faults"]], [916] if code else [])     # the report holds the whole text
        self.assertLess(len("".join(drift.brief(found["faults"]))), 410)
        self.assertEqual(drift.brief(list("abcdefghij"))[-1], "and 2 more")

    def test_each_line_of_a_check_is_a_fault_and_the_issue_has_them_all(self):
        said = [f"icon {n}: " + "is asked for " * 9 for n in range(12)]
        row = {"name": "asked", "kind": "made", "here": [], "check": [sys.executable, "-c", f"import sys\nprint(*{said!r}, sep='\\n')\nraise ValueError('broke off')"]}
        found = drift.look(row, mock.Mock(repair=True))
        self.assertEqual((found["state"], [f.strip() for f in found["left"][:-1]]), ("changed", [f.strip() for f in said]))
        self.assertTrue(found["left"][-1].startswith("Traceback") and found["left"][-1].endswith("broke off"))
        text = issue.text_of(issue.settle([found])[0])
        self.assertEqual([n for n in range(12) if f"- icon {n}: is asked" not in text], [])
        self.assertIn("ValueError: broke off", text)
        many = issue.text_of([(str(n), ["x" * 999] * 99) for n in range(12)])
        self.assertTrue(len(many) < 65536 and many.count("more in the report of the run") == 12)

    def test_a_second_check_may_say_so_too(self):
        made = self.root / "made"
        for before in (None, "old"):     # nothing that was written stays, because the row says that nothing was repaired
            for code, state, said in ((75, "unreachable", "GitHub is silent"), (1, "changed", "after its repair: GitHub is silent")):
                made.unlink(missing_ok=True) if before is None else made.write_text(before)
                subprocess.run(["git", "add", "-A"], cwd=self.root, check=True)
                check = f"from pathlib import Path; p = Path('made'); new = p.exists() and p.read_text() == 'new'; print('GitHub is silent' if new else 'old'); raise SystemExit({code} if new else 1)"
                row = {"name": "release", "kind": "made", "here": ["made"], "check": [sys.executable, "-c", check], "make": [sys.executable, "-c", "open('made', 'w').write('new')"]}
                found = drift.look(row, mock.Mock(repair=True))
                self.assertEqual((found["state"], found["repaired"], found["faults"][-1]), (state, [], said))
                self.assertEqual(made.read_text() if made.exists() else None, before)

    def test_a_file_that_is_made_loses_nothing(self):
        """What is not in git, a link, and what somebody writes while the second check runs."""
        made = self.root / "made"
        mine = f"Path({str(made)!r}).write_text('mine')"
        row = lambda second: {"name": "x", "kind": "made", "here": ["made"], "make": [sys.executable, "-c", "from pathlib import Path; Path('made').unlink(); Path('made').write_text('new')"],
                              "check": [sys.executable, "-c", f"from pathlib import Path\nif Path('made').read_text() != 'new': raise SystemExit(1)\n{second}"]}
        made.write_text("old")
        found = drift.look(row(""), mock.Mock(repair=True))
        self.assertEqual((found["repaired"], made.read_text()), ([], "old"))
        self.assertIn("git here does not have it as it is", found["left"][-1])
        subprocess.run(["git", "add", "made"], cwd=self.root, check=True)
        for code, first in ((75, True), (1, True), (0, True), (75, False), (1, False), (0, False)):     # it is there at first, or not, and somebody writes it while the copy is checked
            made.unlink(missing_ok=True)
            made.write_text("old") if first else None
            now = row(f"{mine}; raise SystemExit({code})")
            now["make"][2] = "open('made', 'w').write('new')"
            now["check"][2] = f"import os\nif not os.path.exists('made'): raise SystemExit(1)\n{now['check'][2]}"
            found = drift.look(now, mock.Mock(repair=True))
            self.assertEqual((found["repaired"], made.read_text()), ([], "mine"), (code, first))
        made.write_text("old")
        for name in ("known", "blob"):     # somebody writes at once after git was asked, or after the file was looked at
            made.write_text("old")
            with mock.patch.object(drift, name, lambda *all, step=getattr(drift, name): (step(*all), made.write_text("mine"))[0]):
                self.assertEqual((drift.look(row(""), mock.Mock(repair=True))["repaired"], made.read_text()), ([], "mine"), name)
        made.write_text("old")
        # Nobody writes: what is wrong or half done in the copy never comes here, and a second file that was changed takes the first one back.
        seen = row(f"raise SystemExit(Path({str(made)!r}).read_text() != 'old')")
        self.assertEqual((drift.look(seen, mock.Mock(repair=True))["repaired"], made.read_text()), (["made"], "new"), "the file here changes before the copy is right")
        made.write_text("old")
        self.assertEqual((drift.look(row("raise SystemExit(1)"), mock.Mock(repair=True))["repaired"], made.read_text()), ([], "old"))
        gone = row("") | {"make": [sys.executable, "-c", "import os; os.remove('made')"], "check": [sys.executable, "-c", "raise SystemExit(__import__('os').path.exists('made'))"]}
        found = drift.look(gone, mock.Mock(repair=True))
        self.assertEqual((found["repaired"], made.read_text(), found["left"][-1]), ([], "old", "after its repair: made is no file"))
        more = self.root / "more"
        both = row("") | {"here": ["made", "more"], "make": [sys.executable, "-c", "for n in ('made', 'more'): open(n, 'w').write('new')"]}
        for first in ("old", None):     # the first one was there, or not
            more.write_text("old")
            made.write_text("old") if first else made.unlink()
            subprocess.run(["git", "add", "-A", "made", "more"], cwd=self.root, check=True)
            both["check"][2] = "import os\nraise SystemExit(not os.path.exists('made') or open('made').read() != 'new')"
            with placed(lambda path: path == made and more.write_text("mine")):
                found = drift.look(both, mock.Mock(repair=True))
            self.assertEqual((found["repaired"], made.read_text() if made.exists() else None, more.read_text()), ([], first, "mine"))
            self.assertIn("more: it was changed here", found["left"][-1])
            more.write_text("old")
            with placed(lambda path: path == made and [p.write_text("mine") for p in (made, more)]):     # both of them
                self.assertEqual((drift.look(both, mock.Mock(repair=True))["repaired"], made.read_text(), more.read_text()), ([], "mine", "mine"))
            made.write_text("old") if first else made.unlink()
        with mock.patch.object(drift, "aside", lambda path, *rest: shell.aside(path, *rest) if path == made else 1 / 0):     # the disk is full at the second one
            more.write_text("old")
            self.assertEqual((drift.look(both, mock.Mock(repair=True))["state"], made.exists()), ("changed", False))
        made.write_text("old")
        subprocess.run(["git", "add", "made"], cwd=self.root, check=True)
        self.assertEqual(drift.look(row(""), mock.Mock(repair=True))["repaired"], ["made"])
        again = row("") | {"check": [sys.executable, "-c", "raise SystemExit(open('made').read() != 'newer')"], "make": [sys.executable, "-c", "open('made', 'w').write('newer')"]}
        self.assertEqual(drift.look(again, mock.Mock(repair=True))["repaired"], ["made"])     # what this run wrote it may write again
        made.unlink()
        made.symlink_to("mine/a.svg")
        subprocess.run(["git", "add", "made"], cwd=self.root, check=True)
        found = drift.look(row(""), mock.Mock(repair=True))
        self.assertEqual((found["repaired"], made.is_symlink()), ([], True))
        self.assertIn("git here does not have it as it is", found["left"][-1])

    def test_a_long_list_of_members_takes_no_time(self):
        many = [{"name": f"m{i}", "short": "x", "header": False, "kind": "family", "line": "x", "site": None, "repository": "https://github.com/x/y"} for i in range(20000)]
        with mock.patch.object(drift, "told", lambda url: {"members": many}):
            begun = time.process_time()
            self.assertEqual(len(drift.family(False)[0]), 20000 + len(shell.facts()["links"]))
            self.assertLess(time.process_time() - begun, 5)     # 200 seconds when each is compared with each

    def test_an_address_that_answers_with_nothing_is_not_in_step(self):
        links = {"links": [{"site": "https://a.co/", "repository": "https://b.co/"}]}

        def say(answers):
            def get(url, **_):
                if isinstance(answers[url], Exception):
                    raise answers[url]
                return answers[url]
            with mock.patch.object(drift, "facts", lambda: links), mock.patch.object(drift, "get", get):
                found = drift.look({"name": "links", "kind": "links"}, mock.Mock())
            return found["state"], found["faults"]
        self.assertEqual(say({"https://a.co/": b"x", "https://b.co/": b"x"}), ("in step", []))
        self.assertEqual(say({"https://a.co/": b"x", "https://b.co/": b""}), ("unreachable", ["https://b.co/: its answer is empty"]))
        self.assertEqual(say({"https://a.co/": None, "https://b.co/": drift.Unreachable("down")}), ("changed", ["https://a.co/: not found", "https://b.co/: down"]))     # both are told

    def test_a_report_is_written_whole(self):
        there = self.root / "report.json"
        there.write_text("old")
        with mock.patch.object(drift, "facts", lambda: {"rows": []}), mock.patch.object(sys, "argv", ["drift.py", "--report", str(there)]):
            with mock.patch.object(Path, "replace", side_effect=OSError(28, "full")), self.assertRaises(OSError):
                drift.main()
            self.assertEqual(there.read_text(), "old")
            self.assertEqual((drift.main(), there.read_text()), (0, "[]"))

    def test_a_name_that_cannot_be_written_stops_no_report(self):
        half = {"name": "x\ud800", "short": "x", "header": False, "kind": "family", "line": "x", "site": None, "repository": "https://github.com/x/y"}
        answers = {"family.json": json.dumps({"members": [half]}).encode(), "p.json": b'{"roles": {"blue": "\\ud800"}}'}
        (self.root / "p.json").write_text('{"roles": {"blue": "#00f"}}')
        there = self.root / "report.json"
        rows = [{"name": "family", "kind": "family"}, {"name": "values", "kind": "values", "owner": "x/y", "source": "p.json", "here": "p.json", "under": "roles"}, self.row]
        with mock.patch.object(drift, "facts", lambda: {"rows": rows}), mock.patch.object(sys, "argv", ["drift.py", "--report", str(there)]), \
                mock.patch.object(drift, "get", lambda url, **_: answers[url.split("/")[-1]]), contextlib.redirect_stdout(io.TextIOWrapper(io.BytesIO(), "utf-8")):
            self.assertEqual(drift.main(), 1)
        said = {row["name"]: (row["state"], row["left"]) for row in json.loads(there.read_text())}
        self.assertEqual((sorted(said), said["family"][0], said["values"]), (["art", "family", "values"], "changed", ("changed", ["blue: #00f here, and the owner has \\ud800"])))
        self.assertTrue(said["family"][1][0].startswith("x\\ud800: its row in the list"), said["family"])

    def test_a_repair_keeps_to_its_rows(self):
        rows = [{"kind": "copy", "files": {"a.jpg": "x"}, "folders": {"identity": "i"}}, {"kind": "made", "here": ["README.md"], "make": ["x"]}, {"kind": "made", "here": ["later.md"]}, {"kind": "family"}]
        line = lambda path, mode="100644": f":100644 {mode} {'a' * 40} {'b' * 40} M\0{path}\0"
        self.assertEqual(repairs.refused("".join(map(line, ("a.jpg", "identity/x/y.png", "README.md", "family.json"))) + line("identity/z", "000000"), rows, lambda name: {}), [])
        self.assertEqual(repairs.refused(line("family.json"), rows, lambda name: {"rows": name}), ["family.json: more than its links is changed"])
        for raw in (line("tools/drift.py"), line("a.jpg") + line("later.md"), line("identity"), line("identity/link", "120000"), "", "x\0"):
            self.assertEqual(len(repairs.refused(raw, rows)), 1, raw)

    def test_a_run_that_breaks_off_is_said(self):
        needs = {"look": {"result": "failure"}, "propose": {"result": "skipped"}, "site": {"result": "success"}}
        self.assertIn("the part look", issue.failures(needs, "R"))
        self.assertEqual(issue.failures({k: {"result": "skipped"} for k in needs}, "R"), "")

    def test_an_issue_stays_while_nobody_can_say(self):
        row = lambda **more: dict(name="art", state="changed", repaired=[], left=["x"], faults=["x"]) | more
        self.assertEqual(issue.settle([row()]), ([("art", ["x"])], False))
        self.assertEqual(issue.settle([row(repaired=["y"])]), ([("art", ["x"])], False))
        self.assertEqual(issue.settle([row(left=[], repaired=["y"])]), ([], False))     # its website was not read back
        self.assertEqual(issue.settle([row(left=[], repaired=["y"])], proven=True), ([], True))
        self.assertEqual(issue.settle([row(state="unreachable")]), ([], False))
        self.assertEqual(issue.settle([row(name="website", state="unreachable")]), ([("website", ["x"])], False))
        self.assertEqual(issue.settle([row(state="unreachable")], lasts={"art"}), ([("art", ["4 looks in a row could not reach it", "x"])], False))
        self.assertEqual(issue.settle([row(name="website")]), ([], False))     # published, and nobody read it back
        self.assertEqual(issue.settle([row(name="website")], proven=True), ([], True))
        self.assertEqual(issue.settle([]), ([], False))
        self.assertEqual(issue.settle([], "its tests failed"), ([("repair", ["its tests failed"])], False))

    def test_the_one_issue(self):
        """issue.main() with a made-up gh: what it is asked, and what the looks before this one reported."""
        def run(row, open_ones=(), before=(), **needs):
            did = []
            there = self.root / "now.json"
            there.write_text(json.dumps([] if row is None else [dict(name="art", repaired=[], left=["x"], faults=["x"]) | row]))

            def gh(*words, text=None):
                if words[:2] == ("issue", "list"):
                    return json.dumps([{"number": n, "title": issue.TITLE} for n in open_ones] + [{"number": 99, "title": "Another"}])
                if words[:2] == ("run", "list"):
                    return json.dumps([{"databaseId": n} for n in range(len(before))][:int(words[words.index("--limit") + 1])])
                if words[:2] == ("run", "download"):
                    state = before[int(words[2])]
                    if state == "full":
                        raise OSError(28, "No space left on device")
                    if state is None:
                        raise subprocess.CalledProcessError(1, "gh", stderr="no artifact")
                    (Path(words[words.index("--dir") + 1]) / "sources.json").write_text(state if state == "damaged" else json.dumps([{"name": "art", "state": state}]))
                    return ""
                did.append((words[1], text or ""))
                return ""
            with mock.patch.object(issue, "gh", gh), mock.patch.dict(os.environ, NEEDS=json.dumps({"look": {"result": "success", "outputs": {}}} | needs), RUN="R"), mock.patch.object(sys, "argv", ["issue.py", str(there), str(self.root / "none.json")]), mock.patch("builtins.print"):
                issue.main()
            return [d[0] for d in did], "".join(d[1] for d in did)
        site = lambda **more: {"result": "success", "outputs": {}} | more
        self.assertEqual(run({"state": "changed"})[0], ["create"])
        self.assertEqual(run({"state": "changed"}, [7])[0], ["edit"])
        self.assertEqual(run({"state": "in step"}, [7])[0], ["close"])
        self.assertEqual(run({"state": "in step"})[0], [])
        self.assertEqual(run(None, [7])[0], [])     # no report
        self.assertEqual(run({"state": "changed", "name": "website"}, [7], site=site())[0], [])     # superseded: its jobs were skipped
        self.assertEqual(run({"state": "changed", "name": "website"}, [7], site=site(result="skipped"))[0], [])
        self.assertEqual(run({"state": "changed", "name": "website"}, [7], site=site(outputs={"proven": "yes"}))[0], ["close"])
        self.assertIn("the part site", run({"state": "changed", "name": "website"}, [7], site=site(result="failure"))[1])
        away = "unreachable"
        self.assertEqual(run({"state": away}, [7], (away, "full", away))[0], [])     # the memory cannot be read, and what is found now is still looked at
        self.assertEqual(run({"state": "changed"}, [7], ("full",) * 3)[0], ["edit"])
        self.assertIn("4 looks in a row", run({"state": away}, [], [away] * 3)[1])
        for before in ([], [away] * 2, [away, "in step", away], [away, None, away], [away, "damaged", away]):
            self.assertEqual(run({"state": away}, [7], before)[0], [], before)     # nothing is named, and nothing is closed
        many = run({"state": "changed", "left": ["y" * 5000] * 50})[1]
        self.assertLess(len(many), 3000)
        self.assertIn("and 45 more", many)

    def test_a_source_that_is_gone_deletes_nothing(self):
        row = self.row | {"folders": {"mine": "nowhere"}}
        self.assertEqual(drift.copy(row, True), (["its source is gone"], [], ["its source is gone"]))
        self.assertTrue((self.root / "mine/a.svg").exists())

    def test_a_value_of_the_owner_is_kept(self):
        row = {"owner": "x/y", "source": "p.json", "here": "p.json", "under": "roles"}
        (self.root / "p.json").write_text('{"roles": {"blue": "#00f", "red": "#f00"}}')
        for theirs, faults in ((b'{"roles": {"blue": "#00f", "red": "#f00", "new": "#fff"}}', []),
                               (b'{"roles": {"blue": "#00e"}}', ["blue: #00f here, and the owner has #00e", "red: #f00 here, and the owner has it no more"]),
                               (None, ["its source is gone"])):
            with mock.patch.object(drift, "get", lambda url, **_: theirs):
                self.assertEqual(drift.values(row), faults)

    def test_the_live_site_is_compared_file_by_file(self):
        built = self.root / "built"
        listed = {"index.html": b"page", "a.js": b"script"}
        for name, content in listed.items():
            (built / name).parent.mkdir(exist_ok=True)
            (built / name).write_bytes(content)
        (built / shell.MARK).write_text(json.dumps({"files": {k: shell.digest(v) for k, v in listed.items()}}))
        served = {"": b"page", "a.js": b"an older script", shell.MARK: (built / shell.MARK).read_bytes()}
        home = shell.facts()["about"]["homepage"]
        with mock.patch.object(drift, "facts", shell.facts), mock.patch.object(drift, "get", lambda url, **_: served.get(url.partition("?")[0].removeprefix(home + "/"))):
            self.assertEqual(drift.live({}, built), ["1 of 3 files are not the built ones", "a.js"])
            served["a.js"] = b"script"
            self.assertEqual(drift.live({}, built), [])
            (built / "a.js").write_bytes(b"changed after the build")
            self.assertIn("build it again", drift.live({}, built)[0])
            (built / "a.js").write_bytes(b"script")
        # Each file was right once, and never all together: no proof.
        turn, given = [], set()

        def flapping(url, until):
            given.add(until)
            path = url.partition("?")[0].removeprefix(home + "/")
            turn.append(path)
            return b"old" if path == ("a.js" if turn.count(path) % 2 else "") else served.get(path)
        clock = iter(range(1000))
        with mock.patch.object(drift, "facts", shell.facts), mock.patch.object(drift, "get", flapping), mock.patch("time.sleep"), mock.patch("time.monotonic", lambda: next(clock)):
            self.assertTrue(drift.live({}, built, 20))
        self.assertEqual(given, {20})     # a busy host has the time that the publication has
