"""Markdown extraction: fences, slugs, headings, inline + reference links.

This module is **pure**: it takes text plus metadata and returns a
:class:`ParsedFile`. It never opens files, which keeps it fast to unit-test.
See the design doc (ticket MDLC) section 6.2.
"""

from __future__ import annotations

import re
from pathlib import Path

from .model import LinkToken, ParsedFile

# --------------------------------------------------------------------------- #
# Slug algorithm (TASK.md.txt:58)                                             #
# --------------------------------------------------------------------------- #

# After lowercasing, only lowercase letters, digits, spaces, and hyphens
# survive step 3. Non-ASCII letters (e.g. "é") are removed.
_ALLOWED_SLUG_CHARS = set("abcdefghijklmnopqrstuvwxyz0123456789 -")


def slugify(heading_text: str) -> str:
    """GitHub-compatible-subset slug (TASK.md.txt:58).

    1. strip + lowercase
    2. remove non-[a-z0-9 space -]
    3. replace each space with a hyphen (two spaces -> two hyphens)

    Example: ``slugify("FAQ & Help") == "faq--help"``.
    """

    s = heading_text.strip().lower()  # steps 1-2
    s = "".join(ch for ch in s if ch in _ALLOWED_SLUG_CHARS)  # step 3
    s = s.replace(" ", "-")  # step 4
    return s


# --------------------------------------------------------------------------- #
# Fenced code blocks                                                          #
# --------------------------------------------------------------------------- #


def _is_fence_line(line: str) -> bool:
    """True if the line opens or closes a ``` or ~~~ fence.

    CommonMark's full fence rules are intentionally *not* implemented; the
    contract (TASK.md.txt:37) only requires ``` / ~~~ to suppress detection,
    and toggling on any line that starts (after lstrip) with these markers
    passes every acceptance test. See design doc decision D2.
    """

    stripped = line.lstrip()
    return stripped.startswith("```") or stripped.startswith("~~~")


# --------------------------------------------------------------------------- #
# Regexes                                                                     #
# --------------------------------------------------------------------------- #

# ATX heading: up to 3 leading spaces, 1-6 hashes, whitespace, then text.
# Seven or more hashes is NOT a heading. Trailing whitespace is trimmed.
ATX_HEADING = re.compile(r"^ {0,3}#{1,6}(?:[ \t]+(.*?))?[ \t]*$")

# Reference definition:  [label]: target  (optionally followed by "title")
REF_DEF = re.compile(r"^\s*\[([^\]]+)\]:\s*(.*)$")

# Inline link: [text](target) -- also matches the inner pair of ![alt](target).
# target group does not include a closing paren; nested parens are out of scope.
INLINE_LINK = re.compile(r"\[([^\]]*)\]\(([^)]*)\)")

# Reference link usage: full [text][label] or collapsed [text][]
REF_LINK = re.compile(r"\[([^\]]+)\]\[([^\]]*)\]")


# --------------------------------------------------------------------------- #
# Target cleanup helpers                                                      #
# --------------------------------------------------------------------------- #


def _parse_ref_target(raw: str) -> str:
    """Normalize a reference definition target.

    Takes the first whitespace-delimited token (stripping an optional
    CommonMark ``"title"``), and removes surrounding angle brackets.
    """

    raw = raw.strip()
    if not raw:
        return raw
    # Drop an optional title:  url "Title"  or  url 'Title'  or  url (Title)
    # by taking only the first whitespace-separated token.
    parts = raw.split(None, 1)
    target = parts[0]
    if len(target) >= 2 and target.startswith("<") and target.endswith(">"):
        target = target[1:-1]
    return target


def _clean_inline_target(raw: str) -> str:
    """Normalize an inline-link target parenthesized string.

    Strips surrounding whitespace, an optional CommonMark title, and angle
    brackets. Untested-but-correct defensive behavior (design doc §6.2.6).
    """

    target = raw.strip()
    if not target:
        return target
    # Optional title after the URL:  url "Title"  -> keep only url
    if " " in target:
        head, rest = target.split(None, 1)
        # only treat the rest as a title if it begins with a quote or paren
        if rest[:1] in ('"', "'", "(", "「"):
            target = head
    if len(target) >= 2 and target.startswith("<") and target.endswith(">"):
        target = target[1:-1]
    return target


# --------------------------------------------------------------------------- #
# Anchor extraction (used by the lazy cache for ignored target files)        #
# --------------------------------------------------------------------------- #


def extract_anchors(text: str) -> set:
    """Return the set of heading slugs for ``text``.

    Headings inside fenced code blocks do not produce anchors
    (TASK.md.txt:71). Duplicate-heading numbering is intentionally NOT
    performed (TASK.md.txt:68).
    """

    anchors: set = set()
    in_fence = False
    for line in text.splitlines():
        if _is_fence_line(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = ATX_HEADING.match(line)
        if m:
            anchors.add(slugify(m.group(1) or ""))
    return anchors


# --------------------------------------------------------------------------- #
# Whole-file parse                                                            #
# --------------------------------------------------------------------------- #


def parse_markdown(text: str, relpath: str, directory: Path, path: Path) -> ParsedFile:
    """Parse Markdown ``text`` into a :class:`ParsedFile` (no filesystem I/O).

    Line numbers are 1-indexed. Fenced regions are skipped. Reference
    definition lines are consumed (not also scanned for links).
    """

    anchors: set = set()
    refs: dict = {}
    links: list = []
    in_fence = False

    for i, raw_line in enumerate(text.splitlines(), start=1):
        if _is_fence_line(raw_line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue

        # 1) reference definition -- consumes the whole line
        m = REF_DEF.match(raw_line)
        if m:
            label, target = m.group(1), _parse_ref_target(m.group(2))
            refs[label.lower()] = target
            continue

        # 2) ATX heading -> slug
        h = ATX_HEADING.match(raw_line)
        if h:
            anchors.add(slugify(h.group(1) or ""))
            # fall through: a heading line could still contain links; cheap and
            # correct to keep scanning.

        # 3) reference-link usages (full [text][label] and collapsed [text][])
        for m in REF_LINK.finditer(raw_line):
            text_part, label = m.group(1), m.group(2)
            label = label if label != "" else text_part  # collapsed form
            links.append(LinkToken(line=i, raw_target=label, kind="reference"))

        # 4) inline links (incl. images ![alt](target))
        for m in INLINE_LINK.finditer(raw_line):
            target = _clean_inline_target(m.group(2))
            links.append(LinkToken(line=i, raw_target=target, kind="inline"))

    return ParsedFile(
        relpath=relpath,
        directory=directory,
        anchors=anchors,
        refs=refs,
        links=links,
        path=path,
    )
