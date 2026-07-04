"""Unit tests for the reporter (JSON schema keys, sorting, counting)."""

import json

from mdlinkcheck.model import BrokenLink, Report
from mdlinkcheck.reporter import render_human, render_json


def _report(broken=None, scanned=1, checked=0, skipped=0):
    return Report(
        files_scanned=scanned,
        links_checked=checked,
        links_skipped=skipped,
        broken=broken or [],
    )


def test_json_has_required_top_level_keys():
    rep = _report()
    keys = set(json.loads(render_json(rep)).keys())
    assert keys >= {"files_scanned", "links_checked", "links_skipped", "broken"}


def test_json_broken_has_required_keys():
    rep = _report(broken=[BrokenLink("a.md", 3, "x.md", "missing-file")], checked=1)
    broken = json.loads(render_json(rep))["broken"][0]
    assert set(broken.keys()) >= {"file", "line", "target", "reason"}


def test_json_broken_sorted_by_file_then_line():
    rep = _report(
        broken=[
            BrokenLink("b.md", 2, "t", "missing-file"),
            BrokenLink("a.md", 5, "t", "missing-file"),
            BrokenFile := BrokenLink("a.md", 1, "t", "missing-file"),
        ]
    )
    broken = json.loads(render_json(rep))["broken"]
    keys = [(b["file"], b["line"]) for b in broken]
    assert keys == sorted(keys)
    assert keys[0] == ("a.md", 1)


def test_human_report_names_broken_target():
    rep = _report(broken=[BrokenLink("a.md", 1, "gone.md", "missing-file")])
    out = render_human(rep)
    assert "gone.md" in out
    assert "missing-file" in out


def test_human_summary_includes_counts():
    rep = _report(scanned=7, checked=3, skipped=2, broken=[])
    out = render_human(rep)
    assert "7" in out and "3" in out and "2" in out


def test_to_dict_does_not_mutate_broken_list():
    raw = [
        BrokenLink("b.md", 2, "t", "missing-file"),
        BrokenLink("a.md", 1, "t", "missing-file"),
    ]
    rep = _report(broken=raw, checked=2)
    d = rep.to_dict()
    # the source list order is unchanged; only the serialized copy is sorted
    assert [b.file for b in rep.broken] == ["b.md", "a.md"]
    assert [(b["file"], b["line"]) for b in d["broken"]] == [("a.md", 1), ("b.md", 2)]
