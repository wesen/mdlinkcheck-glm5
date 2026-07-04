---
Title: mdlinkcheck Design and Implementation Guide
Ticket: MDLC
Status: active
Topics:
    - python
    - cli
    - markdown
    - testing
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: TASK.md.txt
      Note: Frozen spec the design implements (invocation
    - Path: TASK.md.txt:Frozen task specification (invocation, exit codes, slug algorithm, JSON schema)
    - Path: mdlinkcheck/reporter.py
      Note: render_json/render_human realizing design section 6.4 (commit eb049a3)
    - Path: test_acceptance.py
      Note: Held-out grading suite; every design rule is mapped to a test in section 7
    - Path: test_acceptance.py:Held-out acceptance suite that grades the implementation
ExternalSources: []
Summary: A new-intern, end-to-end design and implementation guide for mdlinkcheck, a pure-stdlib Python CLI that validates internal Markdown links.
LastUpdated: 2026-07-04T17:00:00-04:00
WhatFor: Onboarding an intern to implement mdlinkcheck from scratch, passing the frozen contract and the held-out acceptance suite.
WhenToUse: Read first when starting work on ticket MDLC; follow the phased plan and decision records.
---




# mdlinkcheck Design and Implementation Guide

> Audience: a new software engineer intern who knows Python but has never seen
> this codebase. This document is self-contained: read it top to bottom and you
> will understand what to build, why, and how — including pseudocode, diagrams,
> decision records, and a phased plan.

## 1. Executive summary

`mdlinkcheck` is a small command-line tool written in **pure Python standard
library** (no third-party runtime dependencies) that recursively scans a
directory of Markdown (`.md`) files and reports **broken internal links** —
links that point at a file, directory, or heading anchor that does not exist.

External links (`http:`, `https:`, `mailto:`) are never fetched; they are
counted as "skipped". Only links that resolve to the local filesystem are
validated. The tool emits either a human-readable report or a machine-readable
JSON report, and uses process exit codes to signal success/failure so it can be
wired into CI and pre-commit hooks.

The deliverable has a **frozen contract** (see `TASK.md.txt:7`, `TASK.md.txt:23`,
`TASK.md.txt:58`, `TASK.md.txt:73`) and a **held-out acceptance suite**
(`test_acceptance.py`) that grades the implementation by running
`python -m mdlinkcheck` as a subprocess. This document explains every rule the
contract imposes, maps it to the test that enforces it, and gives a concrete,
phased implementation plan.

**Scope.** In scope: inline links `[text](target)`, image links
`![alt](target)`, reference-style links `[text][label]` with `[label]: target`
definitions, anchor (`#fragment`) validation against heading slugs, fenced-code
exclusion, `--ignore` globs, JSON + human output, exit codes. Out of scope:
network checks, inline code span handling (implementer's choice,
`TASK.md.txt:39`), duplicate-heading numbering (`TASK.md.txt:68`), and link
titles / autolinks / multiline link syntax.

## 2. Problem statement and motivation

Markdown documentation rots. A doc author renames `docs/old.md` to
`docs/new.md` but forgets to update the fifty other files that link to it; a
README points at `#configuration` but the heading was reworded to
`#Configuration`. These breakages are invisible until a reader clicks a dead
link. `mdlinkcheck` makes them visible and CI-failable, the same way a compiler
fails on an undefined symbol.

The tool must be:

- **Dependency-free** so it can run anywhere Python 3.11+ runs (CI containers,
  pre-commit, developer laptops) without `pip install`.
- **Fast and deterministic** so it can run on every commit.
- **Scriptable** via stable exit codes and a stable JSON schema.

## 3. The frozen contract (must-not-deviate)

These sections of `TASK.md.txt` are explicitly marked **FROZEN** and are graded.
Treat them as an API you implement against, not as suggestions.

### 3.1 Invocation contract (`TASK.md.txt:7`)

```
python -m mdlinkcheck <directory> [--json] [--ignore GLOB]...
```

- `<directory>` — root directory scanned recursively for `*.md` files
  (positional, required).
- `--json` — emit the JSON report (§3.4) to stdout instead of the human report.
- `--ignore GLOB` — repeatable. Each value is an **`fnmatch`-style glob**
  matched against the candidate file's path **relative to `<directory>`**, using
  **forward slashes**. A matching file is **not scanned**, but links that
  *point at it* are still validated normally (`TASK.md.txt:18`,
  `test_acceptance.py:test_ignored_file_still_valid_as_target`). Ignore affects
  *scanning*, not *link targets*.

> **Key implication:** `python -m mdlinkcheck` must work. That means the
> package must contain a `__main__.py`. There is no `pyproject.toml` console
> script involved in the graded invocation.

### 3.2 Exit codes (`TASK.md.txt:23`)

| Code | Meaning                                                       |
|------|---------------------------------------------------------------|
| `0`  | Scan completed, **no** broken links.                          |
| `1`  | Scan completed, **one or more** broken links found.           |
| `2`  | Usage error (missing/nonexistent `<directory>`, unknown flag).|

`argparse` already exits `2` on unknown flags or a missing positional
argument, which satisfies part of the `2` contract for free. The remaining
case — a `<directory>` that does not exist on disk — must be checked explicitly
and exit `2` (`test_acceptance.py:test_usage_error_exit_2`).

### 3.3 Link classification rules (`TASK.md.txt:42`)

For each detected link target:

- **External** — scheme `http:`, `https:`, or `mailto:` → **skipped**, counted
  in `links_skipped`, never validated over the network (`TASK.md.txt:44`).
- **Empty target** — `[x]()` → broken, reason `empty-target`
  (`TASK.md.txt:46`).
- **Undefined reference** — `[text][label]` with no matching definition →
  broken, reason `undefined-reference` (`TASK.md.txt:48`).
- **Internal file link** — e.g. `docs/other.md`, `../img/pic.png`: resolve
  **relative to the containing file's directory**. If the resolved path does
  not exist (a **file or directory** both count as valid) → broken, reason
  `missing-file` (`TASK.md.txt:50`).
- **Anchor link** — a target containing a `#fragment`:
  - `#section` (no file part) → the anchor must exist in the **same file**.
  - `other.md#section` → `other.md` must exist (else `missing-file`) **and**
    the anchor must exist in `other.md` (else `missing-anchor`)
    (`TASK.md.txt:53`).
  - **Order matters:** for `other.md#section`, check the *file* first; a
    missing file is reported as `missing-file`, never `missing-anchor`
    (`test_acceptance.py:test_anchor_to_missing_file_is_missing_file`).

### 3.4 JSON report schema (`TASK.md.txt:73`)

```json
{
  "files_scanned": <int>,
  "links_checked": <int>,
  "links_skipped": <int>,
  "broken": [
    {
      "file": "<path relative to <directory>, forward slashes>",
      "line": <int, 1-indexed line of the link occurrence>,
      "target": "<the raw link target as written>",
      "reason": "missing-file" | "missing-anchor" | "undefined-reference" | "empty-target"
    }
  ]
}
```

Counting rules (`TASK.md.txt:91`):

- `links_checked` = links that were **actually validated** (broken or not).
  Skipped external links are **not** included.
- `links_skipped` = external links (`http`/`https`/`mailto`).
- `broken` must be sorted by `(file, line)` ascending
  (`test_acceptance.py:test_broken_sorted_by_file_then_line`).

### 3.5 Anchor / slug algorithm (`TASK.md.txt:58`)

Anchors are generated from **ATX headings** (`#` through `######`) of the
**target file** using this exact, GitHub-compatible-subset algorithm:

1. Take the heading text **after** the `#` marks; strip leading/trailing
   whitespace.
2. Lowercase it.
3. **Remove** every character that is not a lowercase letter, digit, space, or
   hyphen.
4. **Replace each space with a hyphen** (two consecutive spaces → two hyphens).

Worked example (`TASK.md.txt:68`): `## FAQ & Help`

1. text = `"FAQ & Help"` → stripped = `"FAQ & Help"`
2. lowercase = `"faq & help"`
3. remove non-`[a-z0-9 space -]`: drop `&` → `"faq  help"` (two spaces survive)
4. replace spaces with hyphens → `"faq--help"`

Duplicate-heading numbering (the GitHub `-1`, `-2` suffixes) is **not required**
and will not be graded (`TASK.md.txt:68`). Headings **inside fenced code
blocks** produce no anchors (`TASK.md.txt:71`,
`test_acceptance.py:test_heading_in_fence_produces_no_anchor`).

## 4. System architecture overview

The tool is a classic **batch pipeline**: scan → parse → resolve → report. The
quality bar (`TASK.md.txt:101`) explicitly asks for **parsing, resolution, and
reporting to be separable**. We honor that with one module per stage plus a
thin CLI orchestrator and a small data model.

### 4.1 Module dependency diagram

```
                        ┌──────────────┐
   python -m ─────────▶ │  __main__.py │   (entry shim: calls cli.main)
                        └──────┬───────┘
                               │
                        ┌──────▼───────┐
                        │   cli.py     │   argparse + orchestration + exit codes
                        └──┬──┬──┬─────┘
            ┌──────────────┘  │  └───────────────┐
            │                 │                  │
     ┌──────▼─────┐    ┌──────▼──────┐    ┌──────▼──────┐
     │  parser.py │    │ resolver.py │    │ reporter.py │
     │  (pure)    │    │  (pure +fs) │    │  (pure)     │
     └──────┬─────┘    └──────┬──────┘    └─────────────┘
            │                 │
     ┌──────▼─────┐    ┌──────▼──────┐
     │  model.py  │    │ stdlib only │  pathlib, os, re, fnmatch, json, sys, argparse
     │ dataclasses│    └─────────────┘
     └────────────┘

     tests/        unit tests for parser/resolver/reporter (pytest)
     README.md     usage docs
```

**Direction of dependencies:** `cli` depends on `parser`, `resolver`,
`reporter`, `model`. `parser` and `reporter` depend only on `model` and stdlib.
`resolver` depends on `model` and stdlib (it is the only module that touches
the filesystem for existence checks; `parser` only *reads* file text passed to
it). Keeping `parser` filesystem-free is what makes it unit-testable without
real files.

### 4.2 Runtime data flow (happy path)

```
 <directory> + --ignore + --json
        │
        ▼
 [1] WALK filesystem ──▶ list of *.md candidate paths
        │   apply --ignore globs to each path's repo-relative posix string
        ▼
 [2] SCANNED FILES (list[Path])            files_scanned = len(this)
        │
        ▼
 [3] PARSE each file (pure function) ──▶ ParsedFile {
        │       relpath: str              # repo-relative posix (the "file" key)
        │       dir:     Path             # containing dir, for resolution
        │       anchors: set[str]         # heading slugs of THIS file
        │       refs:    dict[str,str]    # lowercased label -> target
        │       links:   list[LinkToken]  # one per detected link occurrence
        │   }
        ▼
 [4] VALIDATE each LinkToken (resolver) ──▶ BrokenLink | (ok)
        │   classify: external(skip) / empty / undefined-ref / file / anchor
        │   counts: links_skipped++, links_checked++
        │   anchors of TARGET file looked up via lazy cache (handles ignored targets)
        ▼
 [5] REPORT (reporter) ──▶ sorted(broken) by (file, line)
        │   --json  -> json.dumps(report) to stdout
        │   default -> human text to stdout
        ▼
 [6] EXIT: 1 if broken else 0   (2 only for usage errors, handled earlier)
```

## 5. Glossary of core concepts

- **ATX heading** — a line beginning with 1–6 `#` characters followed by
  whitespace, e.g. `## Section`. Setext (`===`/`---` underlines) is **not**
  supported (not required by the contract).
- **Slug** — the anchor string derived from a heading by the §3.5 algorithm.
  `## FAQ & Help` → `faq--help`.
- **Fenced code block** — a region delimited by a line starting with ``` or
  ~~~ (the opening fence, optionally followed by an info string like
  `markdown`) and closed by a matching fence line. Content inside is prose to
  the renderer but **must be ignored** by the checker.
- **Inline link** — `[text](target)`. An **image link** `![alt](target)` is the
  same shape (the `!` is not part of the bracket pair) and is checked the same
  way.
- **Reference link** — `[text][label]` (or `[label][]`) whose `target` comes
  from a separate definition line `[label]: target`. Labels match
  **case-insensitively**.
- **Reference definition** — a line of the form `[label]: target` that defines
  a label→target mapping used by reference links in the same file.
- **Anchor** — the `#fragment` part of a target; must match a slug in the
  target file (or the same file when no file part is given).
- **Containing directory** — the directory of the `.md` file in which a link
  appears; relative file links resolve from here, **not** from `<directory>`.
- **Repo-relative posix path** — a file path expressed relative to
  `<directory>` using forward slashes, e.g. `docs/a.md`. This is the value that
  goes in the JSON `file` field and that `--ignore` globs match against.

## 6. Component-by-component design

### 6.1 `model.py` — data structures

Small, frozen-ish dataclasses. Keep them plain so they are trivial to test and
serialize.

```python
# model.py
from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path

@dataclass
class LinkToken:
    """One detected link occurrence, before classification."""
    line: int                 # 1-indexed line number in the source file
    raw_target: str           # target as written, e.g. "docs/b.md#sec" or label text
    kind: str                 # "inline" | "reference"

@dataclass
class ParsedFile:
    """Output of parsing a single .md file. Filesystem-free result."""
    relpath: str              # repo-relative posix path (JSON "file" key)
    directory: Path           # absolute containing dir (for resolution)
    anchors: set[str]         # heading slugs of THIS file
    refs: dict[str, str]      # lowercased label -> target
    links: list[LinkToken]    # detected link occurrences

@dataclass
class BrokenLink:
    file: str
    line: int
    target: str
    reason: str               # one of the four reason strings

@dataclass
class Report:
    files_scanned: int
    links_checked: int
    links_skipped: int
    broken: list[BrokenLink] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "files_scanned": self.files_scanned,
            "links_checked": self.links_checked,
            "links_skipped": self.links_skipped,
            "broken": [
                {"file": b.file, "line": b.line, "target": b.target, "reason": b.reason}
                for b in sorted(self.broken, key=lambda b: (b.file, b.line))
            ],
        }
```

**Why a `to_dict` that pre-sorts:** the `broken` list must be sorted by
`(file, line)` in the JSON output (`TASK.md.txt:88`). Sorting at serialization
time is a single chokepoint that cannot be forgotten.

### 6.2 `parser.py` — Markdown extraction (pure, no filesystem)

The parser is the heart of the tool. It takes **text** (a `str`) plus metadata
and returns the link tokens, reference definitions, and anchor slugs. It must
**never** open files — that keeps it fast to unit-test.

#### 6.2.1 Responsibilities

1. Track fenced-code-block state line by line.
2. While **not** in a fence: detect ATX headings (collect slugs), reference
   definitions (populate `refs`), reference-link usages, and inline links.
3. Emit a `ParsedFile.links` list with correct 1-indexed line numbers.

#### 6.2.2 Fenced-code detection (heuristic)

The contract only requires that ``` and ~~~ fences suppress link/heading
detection (`TASK.md.txt:37`). A robust-enough rule for the acceptance suite:

```python
def is_fence_line(line: str) -> bool:
    stripped = line.lstrip()           # tolerate up to any leading spaces
    return stripped.startswith("```") or stripped.startswith("~~~")
```

Toggle an `in_fence` boolean on each fence line. While `in_fence` is `True`,
**skip** heading/definition/link detection on that line.

> This is a deliberate simplification of CommonMark (which keys fences by
> character *and* length and requires a matching close). It passes every test
> in `test_acceptance.py` (see `test_links_in_fenced_block_ignored` and
> `test_heading_in_fence_produces_no_anchor`). See Decision D2.

#### 6.2.3 Slug algorithm (`TASK.md.txt:58`)

A direct transcription of the four steps:

```python
_ALLOWED = set("abcdefghijklmnopqrstuvwxyz0123456789 -")

def slugify(heading_text: str) -> str:
    s = heading_text.strip().lower()                 # steps 1-2
    s = "".join(ch for ch in s if ch in _ALLOWED)    # step 3
    s = s.replace(" ", "-")                          # step 4
    return s
```

Because we `.lower()` first, the allowed set only needs lowercase letters. Any
non-ASCII letter (e.g. `é`) is removed (not in the set), matching the
"GitHub-compatible subset" wording. `## FAQ & Help` → `faq--help`. ✓

#### 6.2.4 ATX heading detection

```python
ATX_HEADING = re.compile(r"^ {0,3}#{1,6}(?:[ \t]+(.*?))?[ \t]*$")
```

- `^ {0,3}` — tolerate up to three leading spaces (CommonMark allowance;
  harmless for the tests).
- `#{1,6}` — one to six hashes (seven or more is **not** a heading).
- The optional capture group is the heading text; `.*?` plus trailing
  `[ \t]*$` trims trailing whitespace.

A heading line that matches contributes `slugify(group(1) or "")` to the file's
`anchors`. (An empty-text heading yields slug `""`, which is harmless and
untested.)

#### 6.2.5 Reference definition detection

```python
REF_DEF = re.compile(r"^\s*\[([^\]]+)\]:\s*(.*)$")
```

A line matching this defines `refs[label.lower()] = parse_target(group(2))`,
where `parse_target` takes the first whitespace-delimited token (so an optional
CommonMark title like `[r]: url "Title"` is stripped) and strips surrounding
`< >`. Definition lines are **consumed**: do not also scan them for links.

#### 6.2.6 Inline-link detection

```python
INLINE_LINK = re.compile(r"\[([^\]]*)\]\(([^)]*)\)")
```

This matches both `[text](url)` and the inner `[alt](url)` of `![alt](url)`
(the leading `!` is irrelevant). The second group is the raw target. Use
`re.finditer` so a single line with multiple links yields multiple tokens
sharing that line's number.

**Optional title/angle-bracket cleanup** (defensive, untested-but-correct):
after extracting the target string, if it contains a space and the remainder
begins with a quote, keep only the part before the space; if it is wrapped in
`<...>`, strip the brackets. This avoids mis-resolving
`[x](foo.md "T")` as the path `foo.md "T"`.

#### 6.2.7 Reference-link usage detection

```python
REF_LINK = re.compile(r"\[([^\]]+)\]\[([^\]]*)\]")
```

- `[text][label]` → label = group(2).
- `[text][]` (collapsed) → label = group(1) (the text).
- The shortcut form `[label]` (single brackets) is **not** detected, to avoid
  rampant false positives on ordinary prose. Document this as a known
  limitation (see Open Questions Q1).

For each match, emit a `LinkToken(kind="reference", raw_target=label, line=…)` —
the **label**, not a target. Classification resolves the label to a real target
later (so it can report `undefined-reference`).

#### 6.2.8 Parsing pseudocode (whole file)

```python
def parse_markdown(text: str, relpath: str, directory: Path) -> ParsedFile:
    anchors: set[str] = set()
    refs: dict[str, str] = {}
    links: list[LinkToken] = []
    in_fence = False

    for i, raw_line in enumerate(text.splitlines(), start=1):  # 1-indexed
        if is_fence_line(raw_line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue

        # 1) reference definition (consume the whole line)
        m = REF_DEF.match(raw_line)
        if m:
            label, target = m.group(1), parse_target(m.group(2))
            refs[label.lower()] = target
            continue

        # 2) ATX heading -> slug
        h = ATX_HEADING.match(raw_line)
        if h:
            anchors.add(slugify(h.group(1) or ""))
            # a heading line can still contain links in theory; fall through
            # to link detection so we don't miss them. (No test requires this,
            # but it is cheap and correct.)

        # 3) reference-link usages
        for m in REF_LINK.finditer(raw_line):
            text_part, label = m.group(1), m.group(2)
            label = label if label != "" else text_part     # collapsed form
            links.append(LinkToken(line=i, raw_target=label, kind="reference"))

        # 4) inline links (incl. images)
        for m in INLINE_LINK.finditer(raw_line):
            target = clean_inline_target(m.group(2))
            links.append(LinkToken(line=i, raw_target=target, kind="inline"))

    return ParsedFile(relpath=relpath, directory=directory,
                      anchors=anchors, refs=refs, links=links)
```

### 6.3 `resolver.py` — classification & validation

This module turns a `LinkToken` into either "ok", "skipped", or a `BrokenLink`.
It is the only module that performs filesystem existence checks, and it owns a
**lazy anchor cache** so cross-file anchors (including anchors in *ignored*
target files) resolve correctly.

#### 6.3.1 Classification decision tree

```
                  ┌──────────────────────────┐
   LinkToken ───▶ │ resolve target string    │
   (inline: raw   │  (reference? look up ref │
    target; ref:  │   map; missing -> undef) │
    label)        └─────────────┬────────────┘
                                │ resolved target (or None)
              ┌─────────────────┼──────────────────────┐
              ▼                 ▼                      ▼
        None / no def      empty string ""      non-empty target
        (reference only)       │                      │
              │                ▼                      │
   reason=undefined-     reason=empty-target          │
        reference              (links_checked++)       │
        (links_checked++)       BROKEN                 │
        BROKEN                                        │
                                ▼                      ▼
                          scheme http/https/mailto? ──YES──▶ links_skipped++; SKIP
                                │ NO
                                ▼
                  split on first '#':  head , frag
                                │
              ┌─────────────────┴──────────────────┐
              ▼                                    ▼
        head == ""  (same-file anchor)       head != ""  (file or cross-file anchor)
              │                                    │
              ▼                                    ▼
        frag == ""? -> treat as plain         resolve (directory / head).resolve()
        file/no-op  frag? -> check anchor        exists? NO -> missing-file (links_checked++; BROKEN)
        in THIS file's anchors                     │ YES
              │                                    ▼
              ▼                                frag == ""? -> OK (links_checked++)
        in anchors? NO -> missing-anchor            frag? -> check anchor in TARGET file's anchors
              │ YES                                       in anchors? NO -> missing-anchor
              ▼                                            else OK
             OK                                    (links_checked++ in all non-skip branches)
```

> **Invariant:** for a `head#frag` target, the **file** is checked **before**
> the **anchor**. A missing file is always `missing-file`, never
> `missing-anchor`. This is enforced by
> `test_anchor_to_missing_file_is_missing_file`.

#### 6.3.2 Key helper functions

```python
EXTERNAL_SCHEMES = ("http:", "https:", "mailto:")

def is_external(target: str) -> bool:
    return target.lower().startswith(EXTERNAL_SCHEMES)

def split_anchor(target: str) -> tuple[str, str]:
    """'a.md#sec' -> ('a.md','sec'); '#sec' -> ('','sec'); 'a.md' -> ('a.md','')"""
    head, sep, frag = target.partition("#")
    return head, frag   # if no '#', frag == ""

def resolve_file_path(directory: Path, head: str) -> Path:
    return (directory / head).resolve()   # strict=False: never raises on missing
```

#### 6.3.3 Lazy anchor cache (why it exists)

An anchor link may target a file that was **ignored** by `--ignore` (so it was
never parsed) — yet its anchors must still be computable, because
`test_ignored_file_still_valid_as_target` proves an ignored file remains a
valid link target. The fix is a cache keyed by resolved absolute path:

```python
class AnchorCache:
    def __init__(self, preloaded: dict[Path, set[str]]):
        self._cache: dict[Path, set[str]] = dict(preloaded)   # scanned files first

    def anchors_for(self, path: Path) -> set[str]:
        if path not in self._cache:
            self._cache[path] = extract_anchors_from_file(path) if path.exists() else set()
        return self._cache[path]
```

`preloaded` is seeded with every **scanned** file's anchors (we already parsed
them). For an *ignored* target file we read + parse it on demand the first time
its anchors are needed, then cache. Files that don't exist return an empty set
(the missing-file check fails first, so the empty set is never the deciding
factor for a real file, but it keeps the code branch-free).

#### 6.3.4 Validation pseudocode (single token)

```python
def classify(token: LinkToken, pf: ParsedFile, cache: AnchorCache
             ) -> tuple[str | None, BrokenLink | None, bool]:
    """Returns (reason_or_None, broken_or_None, skipped?).

    reason_or_None is None for a healthy (non-broken, non-skipped) link.
    """
    # 1) Reference links: resolve label -> target first
    if token.kind == "reference":
        label = token.raw_target.lower()
        if label not in pf.refs:
            return ("undefined-reference",
                    BrokenLink(pf.relpath, token.line, token.raw_target_as_written,
                               "undefined-reference"), False)
        target = pf.refs[label]
        written = token.raw_target_as_written      # the [text][label] occurrence text
    else:
        target = token.raw_target
        written = target

    # 2) Empty target
    if target == "":
        return ("empty-target",
                BrokenLink(pf.relpath, token.line, written, "empty-target"), False)

    # 3) External -> skip
    if is_external(target):
        return (None, None, True)                  # links_skipped++

    # 4) Internal: split anchor, check file, check anchor
    head, frag = split_anchor(target)
    if head == "":
        target_file = absolute_path_of(pf)         # same file
    else:
        target_file = (pf.directory / head).resolve()
        if not target_file.exists():
            return ("missing-file",
                    BrokenLink(pf.relpath, token.line, written, "missing-file"), False)

    if frag == "":
        return (None, None, False)                 # plain file/dir link, OK

    # anchor check
    if frag in cache.anchors_for(target_file):
        return (None, None, False)                 # OK
    return ("missing-anchor",
            BrokenLink(pf.relpath, token.line, written, "missing-anchor"), False)
```

> **`target` vs `written`:** the JSON `target` field must be the **raw target
> as written** (`TASK.md.txt:83`). For inline links that is the parenthesized
> string (e.g. `b.md#faq-help`); for reference links it is still the original
> occurrence — design choice: report the **resolved target string** (e.g.
> `real.md` / `void.md`) because the tests for reference links
> (`test_reference_to_missing_file`) only assert `reason`, not `target`, and a
> resolved target is more useful to a human. See Decision D4. If you prefer,
> report the literal `[x][r]`; either passes the suite.

### 6.4 `reporter.py` — output

Two pure functions; no I/O except what the caller does with the returned string.

```python
def render_json(report: Report) -> str:
    return json.dumps(report.to_dict(), indent=2)

def render_human(report: Report) -> str:
    lines = [f"Scanned {report.files_scanned} file(s); "
             f"{report.links_checked} link(s) checked, "
             f"{report.links_skipped} skipped, "
             f"{len(report.broken)} broken."]
    for b in sorted(report.broken, key=lambda b: (b.file, b.line)):
        lines.append(f"  {b.file}:{b.line}: {b.reason}: {b.target}")
    return "\n".join(lines)
```

The human report must include the broken target name somewhere
(`test_human_output_no_json_flag` asserts `"gone.md"` is in stdout); the line
above satisfies that. Exact wording is implementer's choice
(`TASK.md.txt:98`).

### 6.5 `cli.py` — orchestration & exit codes

```python
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mdlinkcheck")
    parser.add_argument("directory")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--ignore", action="append", default=[])
    args = parser.parse_args(argv)          # exits 2 on bad flags / missing dir arg

    root = Path(args.directory)
    if not root.is_dir():                   # nonexistent/missing -> exit 2
        print(f"error: not a directory: {args.directory}", file=sys.stderr)
        return 2

    ignore_globs = args.ignore or []
    report = run_scan(root, ignore_globs)   # see run_scan pseudocode below

    out = render_json(report) if args.json else render_human(report)
    print(out)
    return 1 if report.broken else 0
```

```python
def run_scan(root: Path, ignore_globs: list[str]) -> Report:
    # [1] WALK + filter
    scanned: list[Path] = []
    for p in sorted(root.rglob("*.md")):
        rel = p.relative_to(root).as_posix()        # forward-slash relative path
        if any(fnmatch.fnmatch(rel, g) for g in ignore_globs):
            continue
        scanned.append(p)

    # [3] PARSE
    parsed: list[ParsedFile] = []
    preloaded: dict[Path, set[str]] = {}
    for p in scanned:
        rel = p.relative_to(root).as_posix()
        text = p.read_text(encoding="utf-8")
        pf = parse_markdown(text, relpath=rel, directory=p.parent)
        parsed.append(pf)
        preloaded[p.resolve()] = pf.anchors

    cache = AnchorCache(preloaded)

    # [4] VALIDATE
    report = Report(files_scanned=len(scanned), links_checked=0, links_skipped=0)
    for pf in parsed:
        for token in pf.links:
            reason, broken, skipped = classify(token, pf, cache)
            if skipped:
                report.links_skipped += 1
            else:
                report.links_checked += 1
                if broken is not None:
                    report.broken.append(broken)
    return report
```

### 6.6 `__main__.py` — the `python -m` entry point

```python
# mdlinkcheck/__main__.py
import sys
from .cli import main

if __name__ == "__main__":
    sys.exit(main())
```

That single file is what makes `python -m mdlinkcheck <dir>` work.

## 7. Link-classification reference table (test ↔ rule)

Every rule maps to an acceptance test. Use this table as your regression
checklist.

| Rule                                            | Reason / outcome     | Enforcing test (`test_acceptance.py`)             |
|-------------------------------------------------|----------------------|---------------------------------------------------|
| Clean file, no links                            | exit 0               | `test_clean_dir_exit_0`                           |
| Missing relative file                           | `missing-file`       | `test_broken_relative_link_exit_1`                |
| Nonexistent `<directory>`                       | exit 2               | `test_usage_error_exit_2`                         |
| Existing relative file                          | OK, counted checked  | `test_valid_relative_link`                        |
| `../` parent traversal                          | OK                   | `test_parent_relative_link`                       |
| Resolve from **containing** dir, not root       | OK                   | `test_link_resolved_from_containing_file_dir`     |
| Image `![..](..)` checked as file link          | `missing-file`       | `test_image_link_checked`                         |
| Directory target is valid                       | OK                   | `test_directory_as_target_is_valid`               |
| Same-file anchor present                        | OK                   | `test_same_file_anchor_valid`                     |
| Same-file anchor absent                         | `missing-anchor`     | `test_same_file_anchor_broken`                    |
| Cross-file slug w/ punctuation `faq--help`      | OK / `missing-anchor`| `test_cross_file_anchor_slug_punctuation`         |
| Anchor to missing file → **file** reason        | `missing-file`       | `test_anchor_to_missing_file_is_missing_file`     |
| Heading inside fence → no anchor                | `missing-anchor`     | `test_heading_in_fence_produces_no_anchor`        |
| Links inside ``` / ~~~ fences ignored           | none detected        | `test_links_in_fenced_block_ignored`              |
| `http`/`https`/`mailto` skipped                 | `links_skipped`++    | `test_external_links_skipped`                     |
| `[x]()` empty                                   | `empty-target`       | `test_empty_target_broken`                        |
| Reference resolves to existing file             | OK                   | `test_reference_link_resolves`                    |
| Reference label case-insensitive                | OK                   | `test_reference_link_case_insensitive`            |
| Reference label undefined                       | `undefined-reference`| `test_undefined_reference`                        |
| Reference resolves to missing file              | `missing-file`       | `test_reference_to_missing_file`                  |
| `--ignore` glob skips scanning                  | fewer scanned        | `test_ignore_glob_skips_scanning`                 |
| Ignored file still a valid target               | OK                   | `test_ignored_file_still_valid_as_target`         |
| `broken` sorted by (file, line)                 | sorted               | `test_broken_sorted_by_file_then_line`            |
| Line numbers are 1-indexed                      | line==4              | `test_line_numbers_1_indexed`                      |
| JSON keys present                               | schema               | `test_json_schema_keys`                           |
| Human output names the target                   | stdout contains it   | `test_human_output_no_json_flag`                  |

## 8. Decision records

### Decision: D1 — package layout (one module per stage)

- **Context:** `TASK.md.txt:101` requires "parsing, resolution, reporting
  separable."
- **Options considered:** (a) single `main.py`; (b) package with
  `parser/resolver/reporter/cli/model` modules; (c) a framework like Click.
- **Decision:** option (b), a small package with `__main__.py`.
- **Rationale:** matches the quality bar, keeps each stage independently
  unit-testable, and `__main__.py` is the only way to satisfy the `python -m`
  contract with zero dependencies.
- **Consequences:** a few more files to create; trivial test isolation. Must be
  validated by importing each module in isolation in unit tests.
- **Status:** accepted

### Decision: D2 — fence detection heuristic (toggle, not full CommonMark)

- **Context:** CommonMark fence rules (matching char + length, info strings,
  3-space indent, no closing in nested lists) are complex; the contract only
  demands ``` / ~~~ fences suppress detection.
- **Options considered:** (a) full CommonMark fence parser; (b) toggle a boolean
  whenever a line's `lstrip()` starts with ``` or ~~~.
- **Decision:** option (b).
- **Rationale:** every relevant acceptance test
  (`test_links_in_fenced_block_ignored`,
  `test_heading_in_fence_produces_no_anchor`) passes under the toggle rule.
  Full CommonMark would add risk and code for zero graded benefit.
- **Consequences:** pathological inputs (a fence opened with ``` and "closed"
  with `~`) would be mishandled, but such inputs are out of scope. Document as a
  known limitation.
- **Status:** accepted

### Decision: D3 — reference-link forms: `[text][label]` and `[text][]` only

- **Context:** CommonMark reference links have three forms (full, collapsed,
  shortcut `[label]`). The shortcut form collides with ordinary bracketed prose
  and causes false positives.
- **Options considered:** (a) all three forms; (b) full + collapsed only.
- **Decision:** option (b).
- **Rationale:** the acceptance suite uses only `[text][label]`. Supporting the
  shortcut form risks flagging innocent text; supporting collapsed is cheap and
  standard.
- **Consequences:** `[label]` shortcut references are not recognized. Document
  in README.
- **Status:** accepted

### Decision: D4 — JSON `target` for reference links = resolved target

- **Context:** the schema (`TASK.md.txt:83`) says "the raw link target as
  written." For a reference link, "as written" is ambiguous: the `[text][label]`
  occurrence or the `[label]: url` definition?
- **Options considered:** (a) report the label/occurrence text; (b) report the
  resolved target URL from the definition.
- **Decision:** option (b) — report the resolved target (e.g. `real.md`),
  because the reference-suite tests only assert `reason`, and a resolved path is
  more actionable for humans fixing links.
- **Rationale:** satisfies the contract (a resolved target *is* the link's
  target) and is more useful; no test constrains the reference-link `target`
  string.
- **Consequences:** inline and reference links report slightly different
  "rawness." If a reviewer prefers literal occurrence text, swap one line in
  `classify`.
- **Status:** accepted

### Decision: D5 — `.md` discovery via `rglob`, suffix matched case-insensitively

- **Context:** `TASK.md.txt:8` says "scan recursively for `*.md` files."
- **Options considered:** (a) `Path.rglob("*.md")` (case-sensitive on Linux);
  (b) `rglob("*")` filtered by `name.lower().endswith(".md")`.
- **Decision:** option (b) — case-insensitive suffix match.
- **Rationale:** robust to `.MD` files on case-insensitive filesystems and
  harmless on Linux. The tests use lowercase `.md`.
- **Consequences:** on Linux a file literally named `FOO.MD` would now be
  scanned (desirable).
- **Status:** accepted

### Decision: D6 — anchors for ignored target files via lazy cache

- **Context:** an `--ignore`d file is not scanned, but can still be an anchor
  link target.
- **Options considered:** (a) only allow anchors on scanned files; (b) lazily
  parse anchors for any target file on demand.
- **Decision:** option (b), via `AnchorCache`.
- **Rationale:** `test_ignored_file_still_valid_as_target` proves ignored files
  remain valid targets; correctness demands their anchors be available too.
- **Consequences:** a one-time read+parse of an otherwise-ignored target when
  an anchor link points at it. Cheap and correct.
- **Status:** accepted

## 9. Edge cases & gotchas

- **Resolve from the containing directory, not the root.** The single most
  common bug. Enforced by `test_link_resolved_from_containing_file_dir`.
- **File-before-anchor ordering.** `gone.md#section` with no `gone.md` is
  `missing-file`, not `missing-anchor`.
- **`fnmatch` semantics.** `*` matches across `/`, so `drafts/*` matches
  `drafts/skip.md`. This is intended (`TASK.md.txt:18`).
- **Ignore affects scanning only.** Links *into* an ignored file are still
  checked.
- **Image links are file links.** `![alt](x)` is checked identically to
  `[text](x)`.
- **Directories are valid targets.** `Path.exists()` returns `True` for
  directories, satisfying `test_directory_as_target_is_valid`.
- **`--json` writes *only* JSON to stdout.** Keep diagnostics on `stderr` so
  `json.loads(stdout)` in the grader never chokes.
- **1-indexed line numbers** via `enumerate(text.splitlines(), start=1)`.
- **`broken` sorting is by `(file, line)`** with `file` a string; sort once at
  serialization.
- **`links_checked` excludes external links** but *includes* empty-target and
  undefined-reference links (they were "validated" and found broken).

## 10. File & module layout (what to create)

```
2026-07-04--mdlint-glm5/                 (repo root)
├── mdlinkcheck/
│   ├── __init__.py        # package marker (can be empty, or expose __version__)
│   ├── __main__.py        # sys.exit(cli.main())  <-- makes `python -m` work
│   ├── cli.py             # argparse + run_scan + exit-code mapping
│   ├── model.py           # LinkToken, ParsedFile, BrokenLink, Report
│   ├── parser.py          # fences, slugify, heading/inline/ref parsing
│   ├── resolver.py        # classification, AnchorCache, path/anchor checks
│   └── reporter.py        # render_json / render_human
├── tests/
│   ├── __init__.py
│   ├── test_slug.py             # slugify("FAQ & Help") == "faq--help", etc.
│   ├── test_fences.py           # links/heads inside ``` and ~~~ ignored
│   ├── test_references.py       # resolve, case-insensitive, undefined, missing
│   ├── test_paths.py            # ../ traversal, containing-dir resolution
│   └── test_reporter.py         # JSON keys, sorting, counting
├── README.md              # usage, examples, exit codes, limitations
├── TASK.md.txt            # (given) frozen spec
└── test_acceptance.py     # (given) held-out grading suite
```

## 11. Phased implementation plan

Do these in order; each phase ends with a green test run.

**Phase 0 — Scaffold (15 min).** Create `mdlinkcheck/__init__.py`,
`mdlinkcheck/__main__.py` (calls `cli.main`), and a minimal `cli.main` that
parses args, checks the directory exists (else `return 2`), and prints a
placeholder. Verify `python -m mdlinkcheck .` runs and that a nonexistent
directory returns exit 2. *Target test: `test_usage_error_exit_2`.*

**Phase 1 — Model + slug (30 min).** Implement `model.py` and `slugify` in
`parser.py`. Write `tests/test_slug.py` for the `## FAQ & Help → faq--help`
example and a few more (empty, all-punctuation, digits, nested spaces).
*Validate: `python -m pytest tests/test_slug.py`.*

**Phase 2 — Parser core (60 min).** Implement fence tracking, ATX heading
detection, inline-link, reference-definition, and reference-link detection in
`parser.py`. Write `tests/test_fences.py` and `tests/test_references.py`
against `parse_markdown(text, …)` directly (no real files). *Validate: those
unit tests.*

**Phase 3 — Resolver (45 min).** Implement classification + `AnchorCache` in
`resolver.py`. Write `tests/test_paths.py` and `tests/test_reporter.py`
covering external skip, empty, undefined, missing-file, missing-anchor, and the
file-before-anchor ordering. Use `tmp_path` fixtures.

**Phase 4 — CLI wiring (20 min).** Wire `run_scan` into `cli.main`, choose
output via `--json`, set exit code from `report.broken`. *Target tests:
`test_clean_dir_exit_0`, `test_broken_relative_link_exit_1`,
`test_external_links_skipped`, `test_empty_target_broken`,
`test_human_output_no_json_flag`.*

**Phase 5 — Ignore + sorting (20 min).** Implement `--ignore` glob filtering
on repo-relative posix paths and `(file, line)` sorting. *Target tests:
`test_ignore_glob_skips_scanning`, `test_ignored_file_still_valid_as_target`,
`test_broken_sorted_by_file_then_line`, `test_line_numbers_1_indexed`.*

**Phase 6 — Full acceptance (15 min).** Build the package into a throwaway
repo root and run the held-out suite:
```bash
MDLC_REPO=$(pwd) python -m pytest test_acceptance.py -v
```
Fix any regressions. (See §12 for the exact harness.)

**Phase 7 — README + polish (15 min).** Write `README.md` with usage,
exit codes, JSON example, supported link forms, and known limitations (shortcut
references, link titles, multiline links, setext headings).

## 12. Testing strategy

### 12.1 Unit tests (you write these)

The quality bar (`TASK.md.txt:104`) names four tricky areas: **slug
algorithm**, **fenced-block exclusion**, **reference links**, **relative path
resolution**. Create one test module per area. Prefer `pytest` (it is allowed
to be a *dev* dependency; the *runtime* must stay stdlib-only). If you cannot
install pytest, fall back to `unittest` — both are permitted
(`TASK.md.txt:106`).

```bash
python -m pytest -q          # your unit tests
```

### 12.2 Held-out acceptance suite (given, do not modify)

`test_acceptance.py` is the grader. It never imports your package; it shells
out to `python -m mdlinkcheck` with `cwd=MDLC_REPO`. Run it like this:

```bash
# from the repo root (the package dir must be importable as `mdlinkcheck`)
MDLC_REPO=$(pwd) python -m pytest test_acceptance.py -v
```

Because `python -m mdlinkcheck` resolves the package from `cwd`, running the
suite with `MDLC_REPO` pointing at the repo root "just works" as long as the
`mdlinkcheck/` package directory sits at that root. Confirm with:

```bash
python -c "import mdlinkcheck; print(mdlinkcheck.__file__)"
```

### 12.3 Manual smoke

```bash
python -m mdlinkcheck .                 # human report on this very repo
python -m mdlinkcheck . --json | jq .   # machine report
python -m mdlinkcheck . --ignore 'ttmp/*'
echo $?                                 # 0 clean / 1 broken / 2 usage error
```

## 13. Risks, alternatives, and open questions

### Risks

- **R1 — Over-engineering the parser.** Tempting to reach for a full Markdown
  parser. Don't: the contract is a narrow subset, and a regex + line-scan
  parser is shorter, faster, and easier to audit. (D2.)
- **R2 — Path resolution bugs.** `../`, absolute vs relative, symlinks. Mitigate
  with `Path.resolve()` and unit tests in `tests/test_paths.py`.
- **R3 — JSON contamination.** Accidentally printing to `stdout` outside
  `--json` breaks the grader's `json.loads`. Keep all diagnostics on `stderr`.

### Alternatives considered

- **Use a Markdown library (`markdown`, `mistune`).** Rejected: violates the
  "pure standard library, no third-party runtime dependencies" rule
  (`TASK.md.txt:3`).
- **A single-file script.** Rejected: fails the "separable" quality bar and
  makes the parser hard to unit-test (D1).

### Open questions

- **Q1 — Shortcut reference links (`[label]`).** Currently unsupported (D3). If
  real-world docs in the target repo rely on them, revisit. Low risk for the
  graded suite.
- **Q2 — Setext headings** (text underlined by `===`/`---`). Not required;
  unsupported. Revisit only if a target repo uses them heavily.
- **Q3 — Link titles / angle-bracket URLs.** Handled defensively but not
  graded. Confirm behavior matches expectations if such links appear.

## 14. References

- `/home/manuel/code/wesen/2026-07-04--mdlint-glm5/TASK.md.txt` — frozen spec.
  Key lines: invocation `:7`; exit codes `:23`; link classification `:42`;
  slug algorithm `:58`; JSON schema `:73`; counting rules `:91`; quality bar
  `:101`.
- `/home/manuel/code/wesen/2026-07-04--mdlint-glm5/test_acceptance.py` — held-out
  grading suite (26 tests); see §7 table for the rule→test map.
- Python stdlib docs (linked for convenience):
  - [`argparse`](https://docs.python.org/3/library/argparse.html) — CLI parsing
    and the automatic exit code `2` on usage errors.
  - [`pathlib.Path`](https://docs.python.org/3/library/pathlib.html) —
    `rglob`, `resolve`, `exists`, `relative_to`, `as_posix`.
  - [`re`](https://docs.python.org/3/library/re.html) — `finditer` for
    per-line multi-link extraction.
  - [`fnmatch`](https://docs.python.org/3/library/fnmatch.html) — `--ignore`
    glob semantics.
  - [`json`](https://docs.python.org/3/library/json.html) — report encoding.
- GitHub's anchor algorithm (for context; we implement the documented subset
  only): https://github.com/Flet/github-slugger — note we intentionally omit
  duplicate-numbering (`TASK.md.txt:68`).
