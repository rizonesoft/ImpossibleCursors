"""One issue for the drift that needs a person: opened, renewed and closed by drift.yml. python3 issue.py <report>...

--repaired <report> prints the files that a repair wrote, one in a line, for the patch that drift.yml hands on.
"""
import json
import os
import subprocess
import sys

TITLE = "Something here is no longer what its source says"


def gh(*words, text=None):
    return subprocess.run(["gh", *words, "--repo", os.environ["GITHUB_REPOSITORY"]], input=text, capture_output=True, text=True, check=True).stdout


def failures(needs, run):
    """Which part of the run itself broke off. A part that was not needed is skipped, and that is no fault."""
    return "; ".join(f"the part {name} of the run did not end well, see {run}" for name, job in needs.items() if job["result"] in ("failure", "cancelled"))


def settle(found, failed=""):
    """(what a person must do, may an open issue close). What nobody could look at closes nothing."""
    # A website that differs is not named: the same run publishes it again, and says in failed when that did not work.
    left = [(r["name"], r["left"]) for r in found if r["state"] == "changed" and r["left"] and r["name"] != "website"]
    left += [(r["name"], r["left"]) for r in found if r["state"] == "unreachable" and r["name"] == "website"]
    if failed:
        left.append(("repair", [failed]))
    return left, bool(found) and not left and not any(r["state"] == "unreachable" for r in found)


def main():
    if sys.argv[1] == "--repaired":
        print("".join(f"{path}\n" for row in json.load(open(sys.argv[2])) for path in row["repaired"]), end="")
        return
    found = [row for path in sys.argv[1:] if os.path.exists(path) for row in json.load(open(path))]
    left, close = settle(found, failures(json.loads(os.environ["NEEDS"]), os.environ["RUN"]))
    having = [i["number"] for i in json.loads(gh("issue", "list", "--state", "open", "--search", f'in:title "{TITLE}"', "--json", "number,title")) if i["title"] == TITLE]
    body = "\n".join(f"- **{name}**: " + "; ".join(faults[:5]) for name, faults in left) + "\n\n`tools/common/drift.py` says what each row means. This issue closes by itself when all is in step."
    if left and having:
        gh("issue", "edit", str(having[0]), "--body-file", "-", text=body)
    elif left:
        gh("issue", "create", "--title", TITLE, "--body-file", "-", text=body)
    elif having and close:
        gh("issue", "close", str(having[0]), "--comment", "All in step again.")


if __name__ == "__main__":
    main()
