"""The site kit itself, the same tests in each of its four repositories. tests/test_site.py runs them."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
import urllib.request
import urllib.response
from email.message import Message
from io import BytesIO
from pathlib import Path
from unittest import mock

from common import drift, issue, readme, shell


class Pages(unittest.TestCase):
    """A repository gives build = the build() of its tools/website.py."""
    build = None

    @classmethod
    def setUpClass(cls):
        cls.site = shell.Site(commit="0" * 40)
        type(cls).__dict__.get("build")
        cls.__dict__["build"].__func__(cls.site)
        cls.files = dict(cls.site.finish())

    def test_a_second_build_is_the_same(self):
        again = shell.Site(commit="0" * 40)
        type(self).__dict__["build"].__func__(again)
        self.assertEqual(again.finish(), self.files)

    def test_the_list_names_every_file(self):
        self.assertEqual(set(json.loads(self.files[shell.MARK])["files"]) | {shell.MARK}, set(self.files))

    def test_every_page_has_a_title_a_description_and_one_heading(self):
        for path, content in self.files.items():
            if path.endswith(".html"):
                text = content.decode()
                self.assertEqual(len(re.findall(r"<h1\b", text)), 1, path)
                self.assertTrue(20 <= len(re.search(r'<meta name="description" content="([^"]*)"', text)[1]) <= 200, path)

    def test_nothing_comes_from_another_host(self):
        for path, content in self.files.items():
            if path.endswith((".html", ".css")):
                self.assertNotRegex(content.decode(), r'(?:src="|url\(["\']?|rel="stylesheet" href=")https?:', path)

    def test_a_dead_link_stops_the_build(self):
        site = shell.Site(commit="0" * 40)
        site.page("x/", "x", "x", '<a href="/nowhere/">x</a>')
        with self.assertRaisesRegex(shell.Refused, "x/index.html: /nowhere/"):
            site.links()

    def test_a_folder_of_somebody_else_is_never_replaced(self):
        with tempfile.TemporaryDirectory() as place:
            (Path(place) / "mine.txt").write_text("mine")
            with self.assertRaises(shell.Refused):
                shell.write({"a": b"a"}, Path(place))
            self.assertEqual((Path(place) / "mine.txt").read_text(), "mine")

    def test_a_build_leaves_what_stands_beside_it(self):
        with tempfile.TemporaryDirectory() as place:
            for name in ("site.new", "site.old"):
                (Path(place) / name).mkdir()
                (Path(place) / name / "mine.txt").write_text("mine")
            for content in (b"1", b"2"):
                shell.write({shell.MARK: content}, Path(place) / "site")
            self.assertEqual((Path(place) / "site" / shell.MARK).read_bytes(), b"2")
            self.assertEqual(sorted(p.name for p in Path(place).iterdir()), ["site", "site.new", "site.old"])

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

    def test_the_family_in_the_readme_is_who_has_a_website(self):
        made = {"name": "Mine", "repository": "x/y", "licence": "MIT", "links": [
            {"name": "Mine", "kind": "family", "site": "https://mine.co/"}, {"name": "Fonts", "kind": "family", "site": "https://f.co/"},
            {"name": "Savers", "kind": "program", "site": "https://s.co/"}, {"name": "Sums", "kind": "program", "site": None}]}
        with mock.patch.object(readme, "facts", lambda root: made):
            self.assertEqual(readme.parts({"badges": []})["family"], "[Fonts](https://f.co/) \u00b7 [Savers](https://s.co/)")


class Drift(unittest.TestCase):
    get = staticmethod(drift.get)     # the real one: setUp puts another in its place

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

    def test_a_website_that_cannot_be_read_back_is_not_proven(self):
        rows = {"rows": [{"name": "website", "kind": "live"}]}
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
            member = {"name": shell.facts()["name"], "short": "x", "kind": "family", "line": "x", "site": site, "repository": "https://github.com/x/y"}
            with mock.patch.object(drift, "get", lambda url, **_: json.dumps({"members": [member]}).encode()):
                faults, done, left = drift.family(True)
            self.assertEqual((len(faults), done, left), (1, [], faults))
        member |= {"site": None, "header": True}     # the menu needs an address
        with mock.patch.object(drift, "get", lambda url, **_: json.dumps({"members": [member]}).encode()):
            self.assertEqual(drift.family(True)[1], [])

    def test_a_run_that_breaks_off_is_said(self):
        needs = {"look": {"result": "failure"}, "propose": {"result": "skipped"}, "site": {"result": "success"}}
        self.assertIn("the part look", issue.failures(needs, "R"))
        self.assertEqual(issue.failures({k: {"result": "skipped"} for k in needs}, "R"), "")

    def test_an_issue_stays_while_nobody_can_say(self):
        row = lambda **more: dict(name="art", state="changed", repaired=[], left=["x"], faults=["x"]) | more
        self.assertEqual(issue.settle([row()]), ([("art", ["x"])], False))
        self.assertEqual(issue.settle([row(repaired=["y"])]), ([("art", ["x"])], False))
        self.assertEqual(issue.settle([row(left=[], repaired=["y"])]), ([], True))
        self.assertEqual(issue.settle([row(state="unreachable")]), ([], False))
        self.assertEqual(issue.settle([row(name="website", state="unreachable")]), ([("website", ["x"])], False))
        self.assertEqual(issue.settle([]), ([], False))
        self.assertEqual(issue.settle([], "its tests failed"), ([("repair", ["its tests failed"])], False))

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
            self.assertEqual(drift.live({}, built), ["1 of 3 files are not the built ones: a.js"])
            served["a.js"] = b"script"
            self.assertEqual(drift.live({}, built), [])
