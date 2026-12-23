"""One issue for the drift that needs a person: opened, renewed and closed by drift.yml. python3 issue.py <report>"""
import json
import os
import subprocess
import sys

TITLE = "Something here is no longer what its source says"


def gh(*words, text=None):
    return subprocess.run(["gh", *words, "--repo", os.environ["GITHUB_REPOSITORY"]], input=text, capture_output=True, text=True, check=True).stdout


def main():
    found = json.load(open(sys.argv[1]))
    # The website is published again by the same run, and what cannot be reached now is asked again in six hours.
    left = [r for r in found if r["state"] == "changed" and not r["repaired"] and r["name"] != "website"]
    having = [i["number"] for i in json.loads(gh("issue", "list", "--state", "open", "--search", f'in:title "{TITLE}"', "--json", "number,title")) if i["title"] == TITLE]
    body = "\n".join(f"- **{r['name']}**: " + "; ".join(r["faults"][:5]) for r in left) + "\n\n`tools/common/drift.py` says what each row means. This issue closes by itself when all is in step."
    if left and having:
        gh("issue", "edit", str(having[0]), "--body-file", "-", text=body)
    elif left:
        gh("issue", "create", "--title", TITLE, "--body-file", "-", text=body)
    elif having:
        gh("issue", "close", str(having[0]), "--comment", "All in step again.")


if __name__ == "__main__":
    main()
