"""Unit tests for relative-path resolution + classification (TASK.md.txt:50).

Covers: resolve from the *containing* dir (not root), parent ``../``
traversal, directory targets, file-before-anchor ordering, external skip,
empty target, and counting.
"""

from pathlib import Path

from mdlinkcheck.parser import parse_markdown
from mdlinkcheck.resolver import AnchorCache, classify, is_external, split_anchor


def _classify_file(tmp_text, tmp_dir, anchors=None):
    pf = parse_markdown(tmp_text, relpath="x.md", directory=tmp_dir,
                        path=(tmp_dir / "x.md").resolve())
    cache = AnchorCache({pf.path: anchors if anchors is not None else pf.anchors})
    return [classify(t, pf, cache) for t in pf.links], pf


def test_resolve_from_containing_dir(tmp_path):
    # sibling.md exists next to x.md but not at tmp root parent.
    (tmp_path / "sibling.md").write_text("# Sib\n", encoding="utf-8")
    results, _ = _classify_file("[sib](sibling.md)\n", tmp_path)
    assert results[0].broken is None
    assert not results[0].skipped


def test_parent_traversal(tmp_path):
    (tmp_path / "top.md").write_text("# Top\n", encoding="utf-8")
    sub = tmp_path / "docs"
    sub.mkdir()
    results, _ = _classify_file("[up](../top.md)\n", sub)
    assert results[0].broken is None


def test_missing_relative_file(tmp_path):
    results, _ = _classify_file("[gone](missing.md)\n", tmp_path)
    assert results[0].broken is not None
    assert results[0].broken.reason == "missing-file"


def test_directory_target_is_valid(tmp_path):
    (tmp_path / "docs").mkdir()
    results, _ = _classify_file("[dir](docs)\n", tmp_path)
    assert results[0].broken is None


def test_file_before_anchor_ordering(tmp_path):
    # gone.md#section with no file -> missing-file, NOT missing-anchor.
    results, _ = _classify_file("[x](gone.md#section)\n", tmp_path)
    assert results[0].broken.reason == "missing-file"


def test_same_file_anchor_present(tmp_path):
    results, _ = _classify_file("# Title\n\n[jump](#title)\n", tmp_path)
    assert results[0].broken is None


def test_same_file_anchor_missing(tmp_path):
    results, _ = _classify_file("# Title\n\n[jump](#nope)\n", tmp_path)
    assert results[0].broken.reason == "missing-anchor"


def test_empty_target(tmp_path):
    results, _ = _classify_file("[x]()\n", tmp_path)
    assert results[0].broken.reason == "empty-target"


def test_external_is_skipped(tmp_path):
    results, _ = _classify_file(
        "[a](https://e.com)\n[b](http://e.com)\n[c](mailto:x@y.z)\n", tmp_path
    )
    assert all(r.skipped for r in results)
    assert all(r.broken is None for r in results)


def test_helpers_is_external_and_split():
    assert is_external("https://x")
    assert is_external("HTTP://X")  # case-insensitive scheme
    assert is_external("mailto:a@b.c")
    assert not is_external("docs/x.md")
    assert split_anchor("a.md#s") == ("a.md", "s")
    assert split_anchor("#s") == ("", "s")
    assert split_anchor("a.md") == ("a.md", "")
