"""One issue for the drift that needs a person: opened, renewed and closed by drift.yml. python3 issue.py <report>...

--repaired <report> prints the files that a repair wrote, one in a line, for git add --pathspec-from-file: each is quoted as
git reads it and names itself alone, also with a pattern or a line break in its name.
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

TITLE = "Something here is no longer what its source says"
LOOKS = 4     # a source that so many looks in a row could not reach is a matter for a person


def gh(*words, text=None):
    return subprocess.run(["gh", *words, "--repo", os.environ["GITHUB_REPOSITORY"]], input=text, capture_output=True, text=True, check=True).stdout


def pathspec(path):
    """A line of a pathspec file that means this one file, whatever its name."""
    return '":(literal)' + "".join(chr(b) if 32 <= b < 127 and b not in b'"\\' else f"\\{b:03o}" for b in os.fsencode(path)) + '"'


def failures(needs, run):
    """Which part of the run itself broke off. A part that was not needed is skipped, and that is no fault."""
    return "; ".join(f"the part {name} of the run did not end well, see {run}" for name, job in needs.items() if job["result"] in ("failure", "cancelled"))


def silent(folder):
    """The rows that a look could not reach, from its reports."""
    return {row["name"] for path in sorted(Path(folder).glob("*.json")) for row in json.loads(path.read_text()) if row["state"] == "unreachable"}


def lasting(names):
    """Those of them that no look before this one could reach either: the reports of the finished runs are the memory."""
    if not names:
        return names
    try:
        runs = json.loads(gh("run", "list", "--workflow", "drift.yml", "--branch", "main", "--status", "completed", "--limit", str(LOOKS - 1), "--json", "databaseId"))
        if len(runs) < LOOKS - 1:
            return set()
        for run in runs:
            with tempfile.TemporaryDirectory() as place:
                gh("run", "download", str(run["databaseId"]), "--name", "drift", "--dir", place)
                names = names & silent(place)
    except (OSError, subprocess.CalledProcessError, ValueError, KeyError, TypeError) as error:
        print(f"::warning::how long {', '.join(sorted(names))} is out of reach cannot be said: {getattr(error, 'stderr', None) or error}")
        return set()     # what is out of reach closes no issue either way
    return names


def settle(found, failed="", proven=False, lasts=()):
    """(what a person must do, may an open issue close). What nobody could look at closes nothing."""
    # A website that differs is not named: the same run publishes it again, and says in failed when that did not work.
    left = [(r["name"], r["left"]) for r in found if r["state"] == "changed" and r["left"] and r["name"] != "website"]
    left += [(r["name"], r["left"]) for r in found if r["state"] == "unreachable" and r["name"] == "website"]
    left += [(r["name"], [f"{LOOKS} looks in a row could not reach it", *r["left"]]) for r in found if r["state"] == "unreachable" and r["name"] != "website" and r["name"] in lasts]
    if failed:
        left.append(("repair", [failed]))
    # Published is not enough: a newer commit may have taken the place of this one, and then nothing was read back here.
    open_still = any(r["state"] == "unreachable" or r["state"] == "changed" and (r["name"] == "website" or r["repaired"]) and not proven for r in found)
    return left, bool(found) and not left and not open_still


def text_of(left):
    """Each fault on a line of its own, as many as 2400 characters hold: an issue is read by people, and the run has them all."""
    def part(name, faults):
        said, room = [], 2400
        for fault in (" ".join(fault.split()) for fault in faults):
            said.append(fault if len(fault) <= 400 else "..." + fault[-400:])
            room -= len(said[-1])
            if room < 0:
                said.pop()
                break
        rest = len(faults) - len(said)
        return "\n  - ".join([f"- **{name}**", *said, *[f"and {rest} more in the report of the run"] * bool(rest)])
    lines = [part(name, faults) for name, faults in left]
    return "\n".join(lines) + "\n\n`tools/common/drift.py` says what each row means. This issue closes by itself when all is in step."


def main():
    if sys.argv[1] == "--repaired":
        print("".join(f"{pathspec(path)}\n" for row in json.loads(Path(sys.argv[2]).read_text()) for path in row["repaired"]), end="")
        return
    found, needs = [row for path in sys.argv[1:] if os.path.exists(path) for row in json.loads(Path(path).read_text())], json.loads(os.environ["NEEDS"])
    proven = needs.get("site", {}).get("outputs", {}).get("proven") == "yes"
    left, close = settle(found, failures(needs, os.environ["RUN"]), proven, lasting({r["name"] for r in found if r["state"] == "unreachable" and r["name"] != "website"}))
    having = [i["number"] for i in json.loads(gh("issue", "list", "--state", "open", "--search", f'in:title "{TITLE}"', "--json", "number,title")) if i["title"] == TITLE]
    if left and having:
        gh("issue", "edit", str(having[0]), "--body-file", "-", text=text_of(left))
    elif left:
        gh("issue", "create", "--title", TITLE, "--body-file", "-", text=text_of(left))
    elif having and close:
        gh("issue", "close", str(having[0]), "--comment", "All in step again.")


if __name__ == "__main__":
    main()
