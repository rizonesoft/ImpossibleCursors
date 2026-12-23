"""One issue for the drift that needs a person: opened, renewed and closed by drift.yml. python3 issue.py <report>..."""
import json
import os
import subprocess
import sys

TITLE = "Something here is no longer what its source says"


def gh(*words, text=None):
    return subprocess.run(["gh", *words, "--repo", os.environ["GITHUB_REPOSITORY"]], input=text, capture_output=True, text=True, check=True).stdout


def settle(found, failed=""):
    """(what a person must do, may an open issue close). What nobody could look at closes nothing."""
    # The website is not named: the same run publishes it again, and is red when that fails.
    left = [(r["name"], r["left"]) for r in found if r["state"] == "changed" and r["left"] and r["name"] != "website"]
    if failed:
        left.append(("repair", [failed]))
    return left, not left and not any(r["state"] == "unreachable" for r in found)


def main():
    left, close = settle([row for path in sys.argv[1:] for row in json.load(open(path))], os.environ.get("FAILED", ""))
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
