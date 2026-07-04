"""CLI orchestration: argparse, scanning, exit codes.

See the design doc (ticket MDLC) sections 6.5 and 3.2.
"""

from __future__ import annotations

import argparse
import fnmatch
import sys
from pathlib import Path

from .model import ParsedFile, Report
from .parser import parse_markdown
from .reporter import render_human, render_json
from .resolver import AnchorCache, classify


def _iter_markdown_files(root: Path, ignore_globs):
    """Yield ``*.md`` paths under ``root`` not matching any ignore glob.

    Suffix matching is case-insensitive (Decision D5). The glob is matched
    against the path RELATIVE to ``root`` using forward slashes (the same
    string that becomes the JSON ``file`` key).
    """

    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        if not p.name.lower().endswith(".md"):
            continue
        rel = p.relative_to(root).as_posix()
        if any(fnmatch.fnmatch(rel, g) for g in ignore_globs):
            continue
        yield p


def run_scan(root: Path, ignore_globs) -> Report:
    """Run the full pipeline (design doc section 4.2): walk, parse, validate."""

    scanned = list(_iter_markdown_files(root, ignore_globs))

    # Parse all scanned files; preload the anchor cache with their anchors.
    parsed: list = []
    preloaded: dict = {}
    for p in scanned:
        rel = p.relative_to(root).as_posix()
        try:
            # errors="replace" so one undecodable byte (UnicodeDecodeError is a
            # ValueError, not OSError) can't crash the whole scan.
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            text = ""
        pf = parse_markdown(text, relpath=rel, directory=p.parent, path=p.resolve())
        parsed.append(pf)
        preloaded[p.resolve()] = pf.anchors

    cache = AnchorCache(preloaded)

    report = Report(files_scanned=len(scanned), links_checked=0, links_skipped=0)
    for pf in parsed:
        for token in pf.links:
            result = classify(token, pf, cache)
            if result.skipped:
                report.links_skipped += 1
            else:
                report.links_checked += 1
                if result.broken is not None:
                    report.broken.append(result.broken)
    return report


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mdlinkcheck",
        description="Validate internal links in a directory of Markdown files.",
    )
    parser.add_argument("directory", help="root directory to scan recursively")
    parser.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="emit the machine-readable JSON report to stdout",
    )
    parser.add_argument(
        "--ignore",
        action="append",
        default=[],
        metavar="GLOB",
        help="fnmatch glob (relative path) of files to skip; may repeat",
    )
    return parser


def main(argv=None) -> int:
    """Entry point. Returns the process exit code (TASK.md.txt:23).

    argparse exits 2 on unknown flags or a missing positional argument. We
    additionally return 2 when ``<directory>`` does not exist on disk.
    """

    parser = _build_parser()
    args = parser.parse_args(argv)  # exits 2 on usage error

    root = Path(args.directory)
    if not root.is_dir():
        print(
            "mdlinkcheck: error: not a directory: {0}".format(args.directory),
            file=sys.stderr,
        )
        return 2

    report = run_scan(root, args.ignore or [])

    out = render_json(report) if args.as_json else render_human(report)
    print(out)
    return 1 if report.broken else 0
