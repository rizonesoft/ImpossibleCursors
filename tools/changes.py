"""The version of the cursors, which CHANGELOG.md says and nothing else does, and the names and digests of its files."""
import datetime
import hashlib
import re
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
SUMS = "SHA256SUMS"
HEAD = re.compile(r"## ((?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)) \((\d{4}-\d{2}-\d{2})\)")


class Version(NamedTuple):
    name: str
    date: datetime.date
    notes: str

    @property
    def number(self):
        return tuple(map(int, self.name.split(".")))

    @property
    def day(self):
        """12 March 2027, as the page writes it."""
        return f"{self.date.day} {self.date:%B %Y}"


def versions(text):
    """Every version, the newest first. A heading that is not one, no notes, or a wrong order is an error."""
    for line in text.splitlines():      # one space too many must not hide the newest
        if re.match(r"\s*#+\s*\[?v?\d", line) and not HEAD.fullmatch(line.rstrip()):
            raise ValueError(f'CHANGELOG.md: "{line.strip()}" is not "## <number>.<number>.<number> (<year>-<month>-<day>)"')
    found = []
    for part in re.split(r"(?m)^(?=## )", text)[1:]:
        line, _, notes = part.partition("\n")
        said = HEAD.fullmatch(line.strip())
        if not said:
            raise ValueError(f'CHANGELOG.md: "{line.strip()}" is not "## <number>.<number>.<number> (<year>-<month>-<day>)"')
        try:
            date = datetime.date.fromisoformat(said[2])
        except ValueError:
            raise ValueError(f"CHANGELOG.md: {said[2]} is no date") from None
        if not notes.strip():
            raise ValueError(f"CHANGELOG.md: {said[1]} does not say what changed")
        found.append(Version(said[1], date, notes.strip() + "\n"))
    if not found:
        raise ValueError("CHANGELOG.md names no version")
    for newer, older in zip(found, found[1:]):
        if newer.number <= older.number or newer.date < older.date:
            raise ValueError(f"CHANGELOG.md: {newer.name} stands above {older.name}, and the newest has to be first")
    return found


def newest(root=ROOT):
    return versions((root / "CHANGELOG.md").read_text(encoding="utf-8"))[0]


def file_name(version, theme, kind):
    return f"impossible-cursors-{version}-{theme}-{kind}"


def sums(files):
    """What sha256sum -c reads."""
    return "".join(f"{hashlib.sha256(data).hexdigest()}  {name}\n" for name, data in sorted(files.items())).encode()
