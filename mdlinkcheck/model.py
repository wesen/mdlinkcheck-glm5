"""Data structures shared across parser / resolver / reporter.

Kept intentionally small and plain so they are trivial to test and serialize.
See the design doc (ticket MDLC) section 6.1.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

# The four frozen reason strings (TASK.md.txt:85).
REASON_MISSING_FILE = "missing-file"
REASON_MISSING_ANCHOR = "missing-anchor"
REASON_UNDEFINED_REFERENCE = "undefined-reference"
REASON_EMPTY_TARGET = "empty-target"


@dataclass
class LinkToken:
    """One detected link occurrence, before classification.

    ``raw_target`` is the target as written for inline links, or the
    *reference label* for reference links (the label is resolved to a target
    later, during classification, so we can report ``undefined-reference``).
    """

    line: int
    raw_target: str
    kind: str  # "inline" | "reference"


@dataclass
class ParsedFile:
    """Output of parsing a single .md file. Filesystem-free result."""

    relpath: str  # repo-relative posix path (the JSON "file" key)
    directory: Path  # absolute containing dir (for link resolution)
    anchors: set = field(default_factory=set)  # heading slugs of THIS file
    refs: dict = field(default_factory=dict)  # lowercased label -> target
    links: list = field(default_factory=list)  # list[LinkToken]
    path: Path = field(default_factory=lambda: Path())  # absolute file path


@dataclass
class BrokenLink:
    file: str
    line: int
    target: str
    reason: str


@dataclass
class Report:
    files_scanned: int
    links_checked: int
    links_skipped: int
    broken: list = field(default_factory=list)

    def to_dict(self) -> dict:
        """Serialize to the frozen JSON schema (TASK.md.txt:73).

        ``broken`` is sorted by (file, line) ascending at this chokepoint so
        the ordering invariant cannot be forgotten (TASK.md.txt:88).
        """

        return {
            "files_scanned": self.files_scanned,
            "links_checked": self.links_checked,
            "links_skipped": self.links_skipped,
            "broken": [
                {
                    "file": b.file,
                    "line": b.line,
                    "target": b.target,
                    "reason": b.reason,
                }
                for b in sorted(self.broken, key=lambda b: (b.file, b.line))
            ],
        }
