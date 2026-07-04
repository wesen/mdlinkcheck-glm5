"""Unit tests for fenced-code-block exclusion (TASK.md.txt:37).

Links and headings inside ``` or ~~~ fences must be ignored.
"""

from pathlib import Path

from mdlinkcheck.parser import extract_anchors, parse_markdown


def _parse(text):
    return parse_markdown(
        text, relpath="x.md", directory=Path("/tmp"), path=Path("/tmp/x.md")
    )


def test_backtick_fence_hides_links():
    pf = _parse(
        "```markdown\n[broken](nope.md)\n```\n[real](real.md)\n"
    )
    assert len(pf.links) == 1
    assert pf.links[0].raw_target == "real.md"


def test_tilde_fence_hides_links():
    pf = _parse("~~~\n[broken](nope.md)\n~~~\n")
    assert pf.links == []


def test_fence_hides_headings_no_anchor():
    pf = _parse("```\n# Fake Heading\n```\n# Real\n")
    assert pf.anchors == {"real"}
    assert "fake-heading" not in pf.anchors


def test_extract_anchors_skips_fenced_headings():
    text = "# Outside\n\n```\n# Inside\n```\n## Also Outside\n"
    assert extract_anchors(text) == {"outside", "also-outside"}


def test_unfenced_after_fence_still_parsed():
    pf = _parse("# A\n```\n# B\n```\n# C\n[link](x.md)\n")
    assert pf.anchors == {"a", "c"}
    assert len(pf.links) == 1


def test_link_before_first_fence_still_parsed():
    pf = _parse("[ok](a.md)\n```\n[nope](b.md)\n```\n")
    assert [lk.raw_target for lk in pf.links] == ["a.md"]
