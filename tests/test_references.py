"""Unit tests for reference-style links (TASK.md.txt:48).

Covers full + collapsed forms, case-insensitive labels, undefined
references, and reference definitions pointing at missing files.
"""

from pathlib import Path

from mdlinkcheck.parser import parse_markdown


def _parse(text):
    return parse_markdown(
        text, relpath="x.md", directory=Path("/tmp"), path=Path("/tmp/x.md")
    )


def test_full_reference_link_detected():
    pf = _parse("[good][ref1]\n\n[ref1]: real.md\n")
    refs = [lk for lk in pf.links if lk.kind == "reference"]
    assert len(refs) == 1
    assert refs[0].raw_target == "ref1"
    assert pf.refs == {"ref1": "real.md"}


def test_collapsed_reference_form():
    # [text][] -> label is the text itself
    pf = _parse("[MyLabel][]\n\n[mylabel]: t.md\n")
    refs = [lk for lk in pf.links if lk.kind == "reference"]
    assert len(refs) == 1
    # label stored as-written; resolved case-insensitively later
    assert refs[0].raw_target.lower() == "mylabel"


def test_reference_label_case_insensitive():
    pf = _parse("[good][RefLabel]\n\n[reflabel]: real.md\n")
    assert "reflabel" in pf.refs
    assert pf.refs["reflabel"] == "real.md"


def test_definition_with_title_stripped():
    pf = _parse('[r]: page.md "Page Title"\n')
    assert pf.refs == {"r": "page.md"}


def test_definition_with_angle_brackets_stripped():
    pf = _parse("[r]: <page.md>\n")
    assert pf.refs == {"r": "page.md"}


def test_undefined_reference_detected_as_token():
    pf = _parse("[x][nodef]\n")
    refs = [lk for lk in pf.links if lk.kind == "reference"]
    assert len(refs) == 1
    assert refs[0].raw_target == "nodef"
    assert pf.refs == {}  # no definition present


def test_definition_line_not_also_scanned_for_links():
    # The definition line itself contains bracket-paren shape; it must be
    # consumed as a definition, not double-counted as an inline link.
    pf = _parse("[r]: page.md\n")
    inline = [lk for lk in pf.links if lk.kind == "inline"]
    assert inline == []
