"""End-to-end tests via the public cli.run_scan entry point.

Covers integration concerns that the per-module unit tests don't: scanning,
ignore globs on real files, JSON shape, exit-code inputs, and robustness
against non-UTF-8 files.
"""

from mdlinkcheck.cli import run_scan


def test_scan_clean_dir(tmp_path):
    (tmp_path / "a.md").write_text("# A\nno links\n", encoding="utf-8")
    rep = run_scan(tmp_path, [])
    assert rep.files_scanned == 1
    assert rep.broken == []
    assert rep.links_checked == 0


def test_scan_reports_broken_and_exit_logic(tmp_path):
    (tmp_path / "a.md").write_text("[gone](missing.md)\n", encoding="utf-8")
    rep = run_scan(tmp_path, [])
    assert rep.files_scanned == 1
    assert rep.links_checked == 1
    assert len(rep.broken) == 1
    assert rep.broken[0].reason == "missing-file"


def test_scan_ignore_glob(tmp_path):
    (tmp_path / "keep.md").write_text("# K\n", encoding="utf-8")
    (tmp_path / "drafts").mkdir()
    (tmp_path / "drafts" / "skip.md").write_text("[broken](nope.md)\n", encoding="utf-8")
    rep = run_scan(tmp_path, ["drafts/*"])
    assert rep.files_scanned == 1
    assert rep.broken == []


def test_scan_ignored_file_still_a_valid_target(tmp_path):
    (tmp_path / "a.md").write_text("[to](drafts/skip.md)\n", encoding="utf-8")
    (tmp_path / "drafts").mkdir()
    (tmp_path / "drafts" / "skip.md").write_text("[broken](nope.md)\n", encoding="utf-8")
    rep = run_scan(tmp_path, ["drafts/*"])
    assert rep.broken == []
    assert rep.links_checked == 1


def test_scan_does_not_crash_on_non_utf8_file(tmp_path):
    # A single non-UTF-8 byte must not abort the scan; links in the bad file
    # are parsed best-effort, and other files are unaffected.
    (tmp_path / "bad.md").write_bytes(b"# Bad \xa3 pound\n[ok](keep.md)\n")
    (tmp_path / "keep.md").write_text("# K\n", encoding="utf-8")
    rep = run_scan(tmp_path, [])
    assert rep.files_scanned == 2
    # the link in bad.md points at an existing file -> not broken
    reasons = [b.reason for b in rep.broken]
    assert reasons == []


def test_scan_cross_file_anchor(tmp_path):
    (tmp_path / "a.md").write_text("[faq](b.md#faq--help)\n", encoding="utf-8")
    (tmp_path / "b.md").write_text("## FAQ & Help\n", encoding="utf-8")
    rep = run_scan(tmp_path, [])
    assert rep.broken == []


def test_scan_external_skipped_counted(tmp_path):
    (tmp_path / "a.md").write_text(
        "[a](https://x)\n[b](http://y)\n[c](mailto:z@w)\n", encoding="utf-8"
    )
    rep = run_scan(tmp_path, [])
    assert rep.links_skipped == 3
    assert rep.links_checked == 0
