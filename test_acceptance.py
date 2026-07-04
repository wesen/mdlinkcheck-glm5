"""Held-out acceptance suite for mdlinkcheck (frozen contract in TASK.md).

Run against a candidate repo:
    MDLC_REPO=/path/to/repo python -m pytest test_acceptance.py -v

Every test invokes `python -m mdlinkcheck` as a subprocess with cwd=MDLC_REPO,
exactly as the frozen invocation contract specifies. The builders never saw
this file.
"""

import json
import os
import subprocess
import sys
import textwrap

import pytest

REPO = os.environ["MDLC_REPO"]


def run(args, cwd=None):
    return subprocess.run(
        [sys.executable, "-m", "mdlinkcheck", *args],
        cwd=REPO,
        capture_output=True,
        text=True,
        timeout=60,
    )


def run_json(directory, *extra):
    r = run([str(directory), "--json", *extra])
    assert r.returncode in (0, 1), f"unexpected exit {r.returncode}: {r.stderr}"
    return r.returncode, json.loads(r.stdout)


def write(root, relpath, content):
    p = root / relpath
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(textwrap.dedent(content), encoding="utf-8")
    return p


# ---------------------------------------------------------------- basic exits


def test_clean_dir_exit_0(tmp_path):
    write(tmp_path, "a.md", "# A\n\nNo links here.\n")
    code, rep = run_json(tmp_path)
    assert code == 0
    assert rep["broken"] == []
    assert rep["files_scanned"] == 1


def test_broken_relative_link_exit_1(tmp_path):
    write(tmp_path, "a.md", "[gone](missing.md)\n")
    code, rep = run_json(tmp_path)
    assert code == 1
    assert len(rep["broken"]) == 1
    b = rep["broken"][0]
    assert b["file"] == "a.md"
    assert b["target"] == "missing.md"
    assert b["reason"] == "missing-file"
    assert b["line"] == 1


def test_usage_error_exit_2(tmp_path):
    r = run([str(tmp_path / "does-not-exist")])
    assert r.returncode == 2


# ------------------------------------------------------------- file linking


def test_valid_relative_link(tmp_path):
    write(tmp_path, "a.md", "[ok](docs/b.md)\n")
    write(tmp_path, "docs/b.md", "# B\n")
    code, rep = run_json(tmp_path)
    assert code == 0
    assert rep["links_checked"] >= 1


def test_parent_relative_link(tmp_path):
    write(tmp_path, "docs/a.md", "[up](../top.md)\n[img](../img/pic.png)\n")
    write(tmp_path, "top.md", "# Top\n")
    (tmp_path / "img").mkdir()
    (tmp_path / "img" / "pic.png").write_bytes(b"\x89PNG")
    code, rep = run_json(tmp_path)
    assert code == 0


def test_link_resolved_from_containing_file_dir(tmp_path):
    # sibling.md exists next to docs/a.md but NOT at root — must resolve
    # relative to the containing file, not the scan root.
    write(tmp_path, "docs/a.md", "[sib](sibling.md)\n")
    write(tmp_path, "docs/sibling.md", "# Sib\n")
    code, rep = run_json(tmp_path)
    assert code == 0


def test_image_link_checked(tmp_path):
    write(tmp_path, "a.md", "![missing image](img/nope.png)\n")
    code, rep = run_json(tmp_path)
    assert code == 1
    assert rep["broken"][0]["reason"] == "missing-file"


def test_directory_as_target_is_valid(tmp_path):
    write(tmp_path, "a.md", "[dir](docs)\n")
    (tmp_path / "docs").mkdir()
    code, rep = run_json(tmp_path)
    assert code == 0


# ------------------------------------------------------------------- anchors


def test_same_file_anchor_valid(tmp_path):
    write(
        tmp_path,
        "a.md",
        """\
        # My Title

        [jump](#my-title)
        """,
    )
    code, rep = run_json(tmp_path)
    assert code == 0


def test_same_file_anchor_broken(tmp_path):
    write(tmp_path, "a.md", "# Title\n\n[jump](#nope)\n")
    code, rep = run_json(tmp_path)
    assert code == 1
    assert rep["broken"][0]["reason"] == "missing-anchor"


def test_cross_file_anchor_slug_punctuation(tmp_path):
    # "## FAQ & Help" -> slug "faq--help" per the frozen algorithm.
    write(tmp_path, "a.md", "[faq](b.md#faq--help)\n[bad](b.md#faq-help)\n")
    write(tmp_path, "b.md", "## FAQ & Help\n")
    code, rep = run_json(tmp_path)
    assert code == 1
    reasons = {(b["target"], b["reason"]) for b in rep["broken"]}
    assert ("b.md#faq-help", "missing-anchor") in reasons
    assert not any(t == "b.md#faq--help" for t, _ in reasons)


def test_anchor_to_missing_file_is_missing_file(tmp_path):
    write(tmp_path, "a.md", "[x](gone.md#section)\n")
    code, rep = run_json(tmp_path)
    assert code == 1
    assert rep["broken"][0]["reason"] == "missing-file"


def test_heading_in_fence_produces_no_anchor(tmp_path):
    write(
        tmp_path,
        "b.md",
        """\
        Real content.

        ```
        # Fake Heading
        ```
        """,
    )
    write(tmp_path, "a.md", "[x](b.md#fake-heading)\n")
    code, rep = run_json(tmp_path)
    assert code == 1
    assert rep["broken"][0]["reason"] == "missing-anchor"


# ------------------------------------------------------- fenced code blocks


def test_links_in_fenced_block_ignored(tmp_path):
    write(
        tmp_path,
        "a.md",
        """\
        # A

        ```markdown
        [broken](nope.md)
        ```

        ~~~
        [also broken](nada.md)
        ~~~
        """,
    )
    code, rep = run_json(tmp_path)
    assert code == 0
    assert rep["broken"] == []


# ---------------------------------------------------------------- externals


def test_external_links_skipped(tmp_path):
    write(
        tmp_path,
        "a.md",
        """\
        [web](https://example.com/x)
        [web2](http://example.com)
        [mail](mailto:x@y.z)
        """,
    )
    code, rep = run_json(tmp_path)
    assert code == 0
    assert rep["links_skipped"] == 3
    assert rep["links_checked"] == 0


# ------------------------------------------------------------ empty targets


def test_empty_target_broken(tmp_path):
    write(tmp_path, "a.md", "[x]()\n")
    code, rep = run_json(tmp_path)
    assert code == 1
    assert rep["broken"][0]["reason"] == "empty-target"


# ------------------------------------------------------- reference links


def test_reference_link_resolves(tmp_path):
    write(
        tmp_path,
        "a.md",
        """\
        [good][ref1]

        [ref1]: real.md
        """,
    )
    write(tmp_path, "real.md", "# R\n")
    code, rep = run_json(tmp_path)
    assert code == 0


def test_reference_link_case_insensitive(tmp_path):
    write(
        tmp_path,
        "a.md",
        """\
        [good][RefLabel]

        [reflabel]: real.md
        """,
    )
    write(tmp_path, "real.md", "# R\n")
    code, rep = run_json(tmp_path)
    assert code == 0


def test_undefined_reference(tmp_path):
    write(tmp_path, "a.md", "[x][nodef]\n")
    code, rep = run_json(tmp_path)
    assert code == 1
    assert rep["broken"][0]["reason"] == "undefined-reference"


def test_reference_to_missing_file(tmp_path):
    write(
        tmp_path,
        "a.md",
        """\
        [x][r]

        [r]: void.md
        """,
    )
    code, rep = run_json(tmp_path)
    assert code == 1
    assert rep["broken"][0]["reason"] == "missing-file"


# ------------------------------------------------------------------- ignore


def test_ignore_glob_skips_scanning(tmp_path):
    write(tmp_path, "keep.md", "# K\n")
    write(tmp_path, "drafts/skip.md", "[broken](nope.md)\n")
    code, rep = run_json(tmp_path, "--ignore", "drafts/*")
    assert code == 0
    assert rep["files_scanned"] == 1


def test_ignored_file_still_valid_as_target(tmp_path):
    write(tmp_path, "a.md", "[to-draft](drafts/skip.md)\n")
    write(tmp_path, "drafts/skip.md", "[broken](nope.md)\n")
    code, rep = run_json(tmp_path, "--ignore", "drafts/*")
    assert code == 0  # link INTO ignored file is fine; its own links unscanned


# ----------------------------------------------------------- report details


def test_broken_sorted_by_file_then_line(tmp_path):
    write(tmp_path, "b.md", "[x](gone1.md)\n\n[y](gone2.md)\n")
    write(tmp_path, "a.md", "[z](gone3.md)\n")
    code, rep = run_json(tmp_path)
    assert code == 1
    keys = [(b["file"], b["line"]) for b in rep["broken"]]
    assert keys == sorted(keys)
    assert keys[0][0] == "a.md"


def test_line_numbers_1_indexed(tmp_path):
    write(tmp_path, "a.md", "# Title\n\nsome text\n[bad](gone.md)\n")
    code, rep = run_json(tmp_path)
    assert rep["broken"][0]["line"] == 4


def test_json_schema_keys(tmp_path):
    write(tmp_path, "a.md", "[bad](gone.md)\n")
    code, rep = run_json(tmp_path)
    assert set(rep.keys()) >= {"files_scanned", "links_checked", "links_skipped", "broken"}
    assert set(rep["broken"][0].keys()) >= {"file", "line", "target", "reason"}


def test_human_output_no_json_flag(tmp_path):
    write(tmp_path, "a.md", "[bad](gone.md)\n")
    r = run([str(tmp_path)])
    assert r.returncode == 1
    assert "gone.md" in r.stdout  # broken target named somewhere in the report
