"""Link classification and validation (the only module that hits the fs).

Turns a :class:`LinkToken` into either "ok", "skipped", or a
:class:`BrokenLink`. See the design doc (ticket MDLC) section 6.3.
"""

from __future__ import annotations

from pathlib import Path

from .model import (
    REASON_EMPTY_TARGET,
    REASON_MISSING_ANCHOR,
    REASON_MISSING_FILE,
    REASON_UNDEFINED_REFERENCE,
    BrokenLink,
    LinkToken,
    ParsedFile,
)
from .parser import extract_anchors

# --------------------------------------------------------------------------- #
# External scheme detection (TASK.md.txt:44)                                 #
# --------------------------------------------------------------------------- #

EXTERNAL_SCHEMES = ("http:", "https:", "mailto:")


def is_external(target: str) -> bool:
    return target.lower().startswith(EXTERNAL_SCHEMES)


# --------------------------------------------------------------------------- #
# Target splitting                                                            #
# --------------------------------------------------------------------------- #


def split_anchor(target: str) -> tuple:
    """Split a target into (head, fragment).

    ``"a.md#sec" -> ("a.md", "sec")``; ``"#sec" -> ("", "sec")``;
    ``"a.md" -> ("a.md", "")``.
    """

    head, _sep, frag = target.partition("#")
    return head, frag


# --------------------------------------------------------------------------- #
# Lazy anchor cache (Decision D6)                                            #
# --------------------------------------------------------------------------- #


class AnchorCache:
    """Provides heading anchors for any resolved file path.

    Pre-seeded with anchors of all *scanned* files. When a target file was
    ignored by ``--ignore`` (so never scanned) but is referenced by an anchor
    link, its anchors are read + parsed on demand and cached. This is required
    by ``test_ignored_file_still_valid_as_target``.
    """

    def __init__(self, preloaded):
        # type: (dict[Path, set[str]]) -> None
        self._cache: dict = dict(preloaded)

    def anchors_for(self, path: Path) -> set:
        if path not in self._cache:
            if path.exists():
                try:
                    text = path.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    self._cache[path] = set()
                else:
                    self._cache[path] = extract_anchors(text)
            else:
                self._cache[path] = set()
        return self._cache[path]


# --------------------------------------------------------------------------- #
# Classification result                                                       #
# --------------------------------------------------------------------------- #


class Result:
    """Outcome of classifying one link token.

    Exactly one of ``broken`` / ``skipped`` / ``ok`` is meaningful:
      * ``skipped=True``        -> external link, counts toward links_skipped.
      * ``broken is not None``  -> broken link found.
      * otherwise               -> healthy, counts toward links_checked.
    """

    __slots__ = ("broken", "skipped")

    def __init__(self, broken=None, skipped: bool = False):
        self.broken = broken
        self.skipped = skipped


# --------------------------------------------------------------------------- #
# Classification (design doc section 6.3.4)                                   #
# --------------------------------------------------------------------------- #


def classify(token: LinkToken, pf: ParsedFile, cache: AnchorCache) -> Result:
    """Classify a single link token against its containing parsed file."""

    # 1) Reference links: resolve label -> target first.
    if token.kind == "reference":
        label = token.raw_target.lower()
        if label not in pf.refs:
            return Result(
                broken=BrokenLink(
                    file=pf.relpath,
                    line=token.line,
                    target=token.raw_target,
                    reason=REASON_UNDEFINED_REFERENCE,
                )
            )
        target = pf.refs[label]
        # The JSON "target" for reference links = the resolved target string
        # (Decision D4). Inline links report their literal parenthesized form.
        written = target
    else:
        target = token.raw_target
        written = target

    # 2) Empty target.
    if target == "":
        return Result(
            broken=BrokenLink(
                file=pf.relpath,
                line=token.line,
                target=written,
                reason=REASON_EMPTY_TARGET,
            )
        )

    # 3) External -> skip (never validated over the network).
    if is_external(target):
        return Result(skipped=True)

    # 4) Internal: split anchor, check file BEFORE anchor, then check anchor.
    head, frag = split_anchor(target)

    if head == "":
        target_file = pf.path  # same-file anchor
    else:
        target_file = (pf.directory / head).resolve()
        if not target_file.exists():
            return Result(
                broken=BrokenLink(
                    file=pf.relpath,
                    line=token.line,
                    target=written,
                    reason=REASON_MISSING_FILE,
                )
            )

    if frag == "":
        # Plain file or directory link, no anchor to check.
        return Result()

    # Anchor check.
    if frag in cache.anchors_for(target_file):
        return Result()
    return Result(
        broken=BrokenLink(
            file=pf.relpath,
            line=token.line,
            target=written,
            reason=REASON_MISSING_ANCHOR,
        )
    )
