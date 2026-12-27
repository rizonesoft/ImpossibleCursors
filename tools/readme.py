#!/usr/bin/env python3
"""See tools/common/readme.py. Here: how many pointers there are, and a picture of each in every set."""
import json
import sys

import changes
from common.readme import main
from common.shell import ROOT


def own():
    listed, home = json.loads((ROOT / "catalogue.json").read_bytes()), "https://cursors.impossibleos.co/"
    sizes = lambda t: ", ".join(map(str, sets[t]["sizes"][:-1])) + f" and {sets[t]['sizes'][-1]}"
    cursors, sets, names = listed["cursors"], listed["sets"], json.loads((ROOT / "cursors/names.json").read_bytes())
    more = sum(c["group"] == "draw" for c in cursors.values())     # these are only in the sets that catalogue.json names
    each = len(cursors) - more
    rows = "\n".join(f"| **[{s['title']}]({home}?set={t})** | {s['line']} | {s['licence']} |" for t, s in sets.items())
    said = "\n".join(f"| **{t}** | {', '.join(f'''[{c['title']}]({home}cursors/{n}/)''' for n, c in cursors.items() if c['group'] == g)} |" for g, t in listed["groups"])
    return {"badges": [["Version", changes.newest(ROOT).name, "https://github.com/rizonesoft/ImpossibleCursors/releases"], ["Sets", len(sets), home], ["Pointers", f"{len(cursors)}", home], ["Sizes", f"24 to {max(s['sizes'][-1] for s in sets.values())} px", home]],
            "counts": f"**{len(sets)} sets, {each} pointers in each, and {more} more for drawing in the three that are drawn here.** Those three come in {sizes('mac')} pixels, the Linux set in {sizes('linux')}. The {each} answer to {len(names)} names that programs ask for.",
            "sets": f"| Set | Looks like | Licence |\n| --- | --- | --- |\n{rows}",
            "cursors": f"| For | Pointers |\n| --- | --- |\n{said}"}


if __name__ == "__main__":
    sys.exit(main(own()))
