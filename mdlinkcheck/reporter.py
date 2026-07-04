"""Output rendering. Two pure functions; the caller owns stdout/stderr.

See the design doc (ticket MDLC) section 6.4.
"""

from __future__ import annotations

import json

from .model import Report


def render_json(report: Report) -> str:
    """Emit the frozen JSON report schema (TASK.md.txt:73)."""

    return json.dumps(report.to_dict(), indent=2)


def render_human(report: Report) -> str:
    """Emit a human-readable report. Exact wording is implementer's choice
    (TASK.md.txt:98); must name broken targets somewhere on stdout."""

    broken = sorted(report.broken, key=lambda b: (b.file, b.line))
    lines = [
        "mdlinkcheck: scanned {f} file(s); {c} link(s) checked, "
        "{s} skipped, {b} broken.".format(
            f=report.files_scanned,
            c=report.links_checked,
            s=report.links_skipped,
            b=len(broken),
        )
    ]
    for b in broken:
        lines.append("  {file}:{line}: {reason}: {target}".format(**vars(b)))
    if broken:
        lines.append("")  # trailing newline gap before exit
    return "\n".join(lines)
