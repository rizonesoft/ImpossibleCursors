"""A release: the version, the archives, and what is refused before and while it is published."""
import ast
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import textwrap
import unittest
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
import changes  # noqa: E402
import release  # noqa: E402
from gitfixtures import commit_files, git, run_tree  # noqa: E402

LOG = "# What changed\n\n## 1.10.0 (2027-02-01)\n\n- Two.\n\n## 1.9.0 (2027-01-01)\n\n- One.\n"


class Versions(unittest.TestCase):
    def test_the_newest_is_on_top(self):
        newest, older = changes.versions(LOG)
        self.assertEqual((newest.name, newest.day, newest.notes, older.name), ("1.10.0", "1 February 2027", "- Two.\n", "1.9.0"))

    def test_what_is_no_version_is_refused(self):
        for wrong, said in ((LOG.replace("1.10.0 ", "1.10 "), "is not"), (LOG.replace("1.10.0 ", "v1.10.0 "), "is not"), (LOG.replace("1.10.0 ", "1.010.0 "), "is not"),
                            (LOG.replace("2027-02-01", "2027-02-30"), "is no date"), (LOG.replace("(2027-02-01)", ""), "is not"), (LOG.replace("- Two.", ""), "what changed"), (LOG.replace("## 1.10", " ## 1.10"), "is not"), (LOG.replace("## 1.10", "### 1.10"), "is not"),
                            (LOG.replace("1.10.0", "1.8.0"), "has to be first"), (LOG.replace("1.10.0", "1.9.0"), "has to be first"),
                            (LOG.replace("2027-02-01", "2026-02-01"), "has to be first"), ("# What changed\n", "no version")):
            with self.assertRaisesRegex(ValueError, said, msg=wrong):
                changes.versions(wrong)


class Files(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # The command builds beside this process, so nothing is shared between the two.
        cls.place = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.place.cleanup)
        cls.out = Path(cls.place.name) / "out"
        with ThreadPoolExecutor(1) as beside:
            command = beside.submit(run_tree, [sys.executable, "tools/release.py", "--out", str(cls.out)], cwd=ROOT, timeout=600)
            cls.files = release.archives()
            cls.code, cls.said, cls.wrong = command.result()
        cls.now = changes.newest()

    def held(self, **other):
        """check() with these archives in place of a second build."""
        return mock.patch.multiple(release, archives=lambda: self.files, **other)

    def test_the_archives_are_those_of_the_list_in_the_repository(self):
        """Red here: an archive changed. It needs a new version in CHANGELOG.md, and then python3 tools/release.py --write."""
        with self.held():
            now, files = release.check("v" + self.now.name)
        self.assertEqual(len(files), 13)
        self.assertEqual({n for n in files if n != "SHA256SUMS"}, {f"impossible-cursors-{now.name}-{s}-{k}" for s in ("windows-11", "mac", "desktop", "linux") for k in ("windows.zip", "linux.tar.gz", "png.zip")})

    def test_a_second_build_gives_the_same_bytes_and_every_archive_opens(self):
        self.assertEqual((self.code, self.wrong), (0, ""))
        self.assertIn("14 files of", self.said)
        self.assertEqual({p.name: p.read_bytes() for p in self.out.iterdir()}, self.files | {"notes.md": self.now.notes.encode()})
        for name, data in self.files.items():
            if name.endswith(".zip"):
                self.assertIsNone(zipfile.ZipFile(io.BytesIO(data)).testzip())
            elif name.endswith(".gz"):
                self.assertGreater(len(tarfile.open(fileobj=io.BytesIO(data)).getnames()), 59)

    def test_one_other_byte_is_named(self):
        name = f"impossible-cursors-{self.now.name}-mac-png.zip"
        wrong = {n: d for n, d in self.files.items() if n != "SHA256SUMS"} | {name: self.files[name][:-1] + b"!"}
        wrong["SHA256SUMS"] = changes.sums(wrong)
        with mock.patch.object(release, "archives", lambda: wrong), self.assertRaisesRegex(ValueError, f"says: {name}\\. New"):
            release.check()

    def test_a_version_that_was_given_out_never_changes(self):
        with self.held(given=lambda version: {b"0  other\n"}):
            for act in (release.check, release.write):
                with self.assertRaisesRegex(ValueError, "given out with other archives"):
                    act()
        with self.held(tags=lambda: [(99, 0, 0)]), self.assertRaisesRegex(ValueError, "older than v99.0.0"):
            release.check()

    def test_a_version_is_given_out_with_the_commit_that_brings_it(self):
        with tempfile.TemporaryDirectory() as place:
            root = Path(place)
            git(root, "init", "-q")
            for log, sums in ((LOG.partition("## 1.10")[0] + "## 1.9.0 (2027-01-01)\n\n- One.\n", "a"), (LOG, "b"), ("# Nothing\n", "c"), (LOG + "- More.\n", "d")):
                commit_files(root, {"CHANGELOG.md": log, "SHA256SUMS": sums})
            with mock.patch.object(release, "ROOT", root):
                self.assertEqual([release.given(v) for v in ("1.9.0", "1.10.0", "2.0.0")], [{b"a"}, {b"b"}, set()])

    def test_a_tag_on_another_commit_with_another_list_is_refused(self):
        """In a real repository: the version came with the right list, and somebody put its tag on a commit with another one."""
        with tempfile.TemporaryDirectory() as place, self.held(ROOT=Path(place), given=release.given, tags=release.tags):
            root, right = Path(place), self.files["SHA256SUMS"]
            log = (ROOT / "CHANGELOG.md").read_text()
            git(root, "init", "-q")
            for name, sums in (("CHANGELOG.md", right.decode()), ("README.md", "another list\n"), ("README.md", right.decode())):
                commit_files(root, {name: log if name == "CHANGELOG.md" else sums, "SHA256SUMS": sums})
            tag = "v" + changes.newest(ROOT).name
            git(root, "tag", tag)
            release.check(), release.write()
            git(root, "tag", "--delete", tag), git(root, "tag", tag, "HEAD~1")
            for act in (release.check, release.write):
                with self.assertRaisesRegex(ValueError, "given out with other archives"):
                    act()

    def test_a_list_that_was_damaged_is_named(self):
        with tempfile.TemporaryDirectory() as place, self.held(ROOT=Path(place)):
            (Path(place) / "CHANGELOG.md").write_bytes((ROOT / "CHANGELOG.md").read_bytes())
            (Path(place) / "SHA256SUMS").write_bytes(b"\n" + self.files["SHA256SUMS"])
            with self.assertRaisesRegex(ValueError, "says: an empty line"):
                release.check()

    def test_another_tag_is_refused(self):
        with self.held(), self.assertRaisesRegex(ValueError, "is not v"):
            release.check("v0.0.1")

    def test_the_folder_is_whole_or_not_there(self):
        with tempfile.TemporaryDirectory() as place:
            out = Path(place) / "release"
            release.put(out, self.files)
            subprocess.run(["sha256sum", "--check", "--strict", "--quiet", "SHA256SUMS"], cwd=out, check=True)
            with self.assertRaisesRegex(ValueError, "there already"):
                release.put(out, self.files)
            with mock.patch.object(Path, "write_bytes", side_effect=OSError("No space left")), self.assertRaises(OSError):
                release.put(Path(place) / "second", self.files)
            self.assertEqual([p.name for p in Path(place).iterdir()], ["release"])


BOT = {"login": "github-actions[bot]"}


def asset(name, **other):
    return {"name": name, "label": "", "uploader": BOT} | other


class GitHub:
    """What gh and git answer, and what was asked of them."""
    COMMIT = "a" * 40

    def __init__(self, files, tests=("failure", "success"), held=None, spoil=lambda n, d: d, tag=(COMMIT,), drop=(), main=True, newer=()):
        self.files, self.tests, self.release, self.spoil, self.tag, self.drop, self.main, self.newer, self.asked = files, tests, held, spoil, list(tag), drop, main, newer, []
        self.held = dict(files)

    def git(self, *args):
        if args[0] == "ls-remote":
            return f"{self.tag.pop(0) if len(self.tag) > 1 else self.tag[0]}\trefs/tags/v1.0.0\n".encode()
        if args[0] == "merge-base" and not self.main:
            raise subprocess.CalledProcessError(1, "git merge-base")
        return self.COMMIT.encode() if args[0] == "rev-parse" else b"v1.0.0\n" + b"".join(self.newer) if args[0] == "tag" else b""

    def gh(self, *args):
        self.asked.append(args[:2] if args[0] == "release" else "read")
        if "-X" in args or args[1] == "delete":
            raise AssertionError(f"nothing is ever deleted: {args}")
        if args[0] == "run":
            return json.dumps([{"conclusion": c, "updatedAt": f"2027-01-0{i}T00:00:00Z"} for i, c in enumerate(self.tests, 1)]).encode()
        elif args[0] == "api":
            return json.dumps([[self.release] if self.release else []]).encode()
        elif args[1] == "create":
            files = [Path(a) for a in args[args.index("--notes-file") + 2:]]
            self.held = {f.name: f.read_bytes() for f in files}
            self.release = {"id": 1, "tag_name": "v1.0.0", "draft": True, "prerelease": False, "author": BOT, "name": args[args.index("--title") + 1], "body": Path(args[args.index("--notes-file") + 1]).read_text(),
                            "assets": [asset(f.name) for f in files if f.name not in self.drop]}
        elif args[1] == "upload":
            for f in map(Path, args[args.index("--repo") + 2:]):
                if f.name in {a["name"] for a in self.release["assets"]}:
                    raise AssertionError(f"{f.name} would be written over")
                self.held[f.name] = f.read_bytes()
                self.release["assets"].append(asset(f.name))
        elif args[1] == "download":
            for name in [a["name"] for a in self.release["assets"]]:
                (Path(args[-1]) / name).write_bytes(self.spoil(name, self.held[name]))
        elif args[1] == "edit":
            self.release |= {"draft": False, "latest": "--latest=true" in args}
        return b""


class Publishing(unittest.TestCase):
    FILES = {"a.zip": b"one", "b.zip": b"two"}
    FILES["SHA256SUMS"] = changes.sums(FILES)
    NOW = changes.Version("1.0.0", None, "- One.\n")

    def publish(self, hub, verify=lambda commit: None, public=lambda n, d: d):
        public = lambda address, timeout, change=public: io.BytesIO(change(n := address.rsplit("/", 1)[1], self.FILES[n]))
        with mock.patch.multiple(release, git=hub.git, gh=hub.gh, check=lambda tag: (self.NOW, self.FILES), verify_archive=verify), \
                mock.patch("urllib.request.urlopen", public), mock.patch("builtins.print"):
            release.publish("v1.0.0")

    def published(self, **other):
        return {"id": 1, "tag_name": "v1.0.0", "draft": False, "prerelease": False, "author": BOT, "name": "Impossible Cursors 1.0.0", "body": "- One.\n", "assets": [asset(n) for n in self.FILES]} | other

    def test_a_draft_is_read_back_before_it_is_published(self):
        hub = GitHub(self.FILES)
        self.publish(hub)
        done = [a for a in hub.asked if a != "read"]
        self.assertEqual(done, [("release", "create"), ("release", "download"), ("release", "edit")])
        self.assertFalse(hub.release["draft"])

    def test_nothing_is_made_for_a_commit_that_may_not_be_published(self):
        def unseen(commit):
            raise ValueError("no approval")
        for hub, verify, said in ((GitHub(self.FILES, tests=()), None, "have not passed"), (GitHub(self.FILES, tests=("success", "failure")), None, "have not passed"), (GitHub(self.FILES, tests=("",)), None, "have not passed"),
                                  (GitHub(self.FILES, tag=["b" * 40]), None, "is checked out"), (GitHub(self.FILES, main=False), None, "merge-base"), (GitHub(self.FILES), unseen, "no approval")):
            with self.assertRaisesRegex((ValueError, subprocess.CalledProcessError), said):
                self.publish(hub, verify or (lambda commit: None))
            self.assertIsNone(hub.release)

    def test_what_comes_back_different_stays_a_draft(self):
        for hub in (GitHub(self.FILES, spoil=lambda n, d: d + b"!" if n == "b.zip" else d), GitHub(self.FILES, drop=("a.zip",)), GitHub(self.FILES, drop=("SHA256SUMS",)), GitHub(self.FILES, tag=[GitHub.COMMIT, "b" * 40])):
            with self.assertRaises(ValueError):
                self.publish(hub)
            self.assertTrue(hub.release["draft"])

    def test_a_run_that_was_cut_off_goes_on(self):
        for there in ([], ["a.zip"], list(self.FILES)):
            hub = GitHub(self.FILES, held=self.published(draft=True, assets=[asset(n) for n in there]))
            self.publish(hub)
            self.assertEqual(("release", "upload") in hub.asked, len(there) < 3)
            self.assertFalse(hub.release["draft"])
            self.assertEqual({a["name"] for a in hub.release["assets"]}, set(self.FILES))

    def test_the_draft_that_a_person_touched_is_left_alone(self):
        me = {"login": "somebody"}
        for other, spoil in (({"author": me, "assets": []}, None), ({"author": me}, None), ({"assets": [asset("a.zip", uploader=me)]}, None),
                             ({"prerelease": True}, None), ({"assets": [asset("a.zip", label="Mine")]}, None), ({"body": "- Mine."}, None),
                             ({"body": "    - One.\n"}, None), ({"body": "- One.\r\n"}, None), ({"body": "- One."}, None), ({"body": None}, None),
                             ({"name": "Mine"}, None), ({"assets": [asset("mine.png")]}, None), ({"assets": [asset("a.zip")]}, "a.zip")):
            held = self.published(draft=True, **other)
            hub = GitHub(self.FILES, held=dict(held), spoil=lambda n, d, spoil=spoil: b"mine" if n == spoil else d)
            hub.held["mine.png"] = b"mine"
            with self.assertRaisesRegex(ValueError, "a person has to look"):
                self.publish(hub)
            self.assertEqual(hub.release, held)
            self.assertLessEqual(set(hub.asked), {"read", ("release", "download")})

    def test_the_public_gets_the_same_files_also_at_a_second_start(self):
        for held in (None, self.published()):
            with self.assertRaisesRegex(ValueError, "b.zip is another one"):
                self.publish(GitHub(self.FILES, held=held), public=lambda n, d: d + b"!" if n == "b.zip" else d)

    def test_an_older_version_is_not_made_the_newest(self):
        for newer, latest in (((), True), ((b"v1.1.0\n",), False)):
            hub = GitHub(self.FILES, newer=newer)
            self.publish(hub)
            self.assertIs(hub.release["latest"], latest)

    def test_a_published_release_is_never_touched(self):
        hub = GitHub(self.FILES, held=self.published())
        self.publish(hub)
        for other in ({"assets": []}, {"body": "- Two."}):
            hub = GitHub(self.FILES, held=self.published(**other))
            with self.assertRaises(ValueError):
                self.publish(hub)
            self.assertEqual([a for a in hub.asked if a not in ("read", ("release", "download"))], [])


class Opened(unittest.TestCase):
    """The step of release.yml that fetches the files on Linux and macOS, up to where it opens them.

    Its curl is one that a slow network ends unless it is told to try again, as at the release of 1.5.1."""
    NAMES = [f"impossible-cursors-1.0.0-{s}-{k}" for s in ("windows-11", "mac", "desktop", "linux") for k in ("windows.zip", "linux.tar.gz", "png.zip")]
    OTHER = "impossible-cursors-1.1.0-mac-png.zip"

    def run_step(self, change=lambda lines: lines, spoil=None):
        text = (ROOT / ".github/workflows/release.yml").read_text()
        known = {key: re.search(rf"^      {key}: ([^#\n]+)", text, re.M)[1].strip() for key in ("SETS", "KINDS")}
        step = textwrap.dedent(text.split("- if: runner.os != 'Windows'\n        run: |\n")[1]).split("for f in")[0]
        with tempfile.TemporaryDirectory() as place:
            store, here = Path(place) / "store", Path(place) / "here"
            store.mkdir(), here.mkdir()
            files = {n: n.encode() for n in (*self.NAMES, self.OTHER)}
            for name, data in files.items():
                (store / name).write_bytes(b"other" if name == spoil else data)
            (store / "SHA256SUMS").write_text("".join(change(changes.sums({n: files[n] for n in self.NAMES}).decode().splitlines(keepends=True))))
            return subprocess.run(["bash", "-e", "-c", 'curl() { [[ "$*" = *"--retry "*"--retry-all-errors"*"--connect-timeout "* ]] || return 28; cp "$STORE/${@: -1:1}" .; }\n' + step], cwd=here, capture_output=True, text=True, timeout=60,
                                  env=os.environ | {"STORE": str(store), "FROM": ".", "TAG": "v1.0.0", "RUNNER_OS": "Linux"} | known)

    def test_each_archive_with_its_checksum(self):
        done = self.run_step()
        self.assertEqual((done.returncode, done.stdout.count(": OK")), (0, len(self.NAMES)), done.stderr)

    def test_one_that_is_missing_twice_or_different_ends_it(self):
        other = f"{hashlib.sha256(self.OTHER.encode()).hexdigest()}  {self.OTHER}\n"
        for change, spoil in ((lambda l: l[:-1] + l[:1], None), (lambda l: l[:-1], None), (lambda l: l + l[:1], None),
                              (lambda l: l[:-1] + [l[-1].replace("impossible", "../impossible")], None), (lambda l: l, self.NAMES[4]),
                              (lambda l: l[:-1] + [other], None), (lambda l: ["bad" + l[0][64:]] + l[1:], None), (lambda l: l + ["bad\n"], None)):
            self.assertNotEqual(self.run_step(change, spoil).returncode, 0)


class Needed(unittest.TestCase):
    def test_the_release_is_made_with_a_gh_that_knows_what_is_asked_of_it(self):
        """The one that Ubuntu 26.04 has does not know gh api --slurp, and the first release ended there."""
        job = (ROOT / ".github/workflows/release.yml").read_text().split("  opens:")[0]
        self.assertNotRegex(job, r"apt-get install.* gh ")
        self.assertGreaterEqual(tuple(map(int, re.search(r"/v(\d+)\.(\d+)\.\d+/gh_", job).groups())), (2, 48))

    def test_what_the_tools_import_is_installed_where_they_run(self):
        """The release runs with requirements.txt alone, and the tests with a longer list of their own that hid what was missing."""
        tools, needs = [*(ROOT / "tools").glob("*.py"), *(ROOT / "tools/common").glob("*.py")], set()
        for tool in tools:
            for node in ast.walk(ast.parse(tool.read_text())):
                names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module] if isinstance(node, ast.ImportFrom) and not node.level else []
                needs |= {n.split(".")[0] for n in names}
        needs -= set(sys.stdlib_module_names) | {tool.stem for tool in tools} | {"tools", "common"}
        pins = (ROOT / "requirements.txt").read_text().split()
        self.assertEqual({{"PIL": "pillow", "markdown_it": "markdown-it-py"}.get(n, n) for n in needs}, {p.split("==")[0] for p in pins})
        tested = (ROOT / ".github/workflows/tests.yml").read_text().split()
        self.assertEqual([p for p in pins if p not in tested], [])


class Shown(unittest.TestCase):
    def test_the_readme_names_the_version(self):
        self.assertIn(f"Version-{changes.newest().name}-", (ROOT / "README.md").read_text())


if __name__ == "__main__":
    unittest.main()
