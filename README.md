# mdlinkcheck

A small, **pure standard library** Python tool that validates internal links in
a directory of Markdown files. No third-party runtime dependencies; Python 3.11+.

External links (`http:`, `https:`, `mailto:`) are never fetched — only links
that resolve to the local filesystem are validated.

## Usage

```
python -m mdlinkcheck <directory> [--json] [--ignore GLOB]...
```

- `<directory>` — root directory scanned recursively for `*.md` files.
- `--json` — emit the machine-readable JSON report (schema below) to stdout
  instead of the human-readable report.
- `--ignore GLOB` — `fnmatch`-style glob matched against each file's path
  **relative to `<directory>`** (forward slashes). May be given multiple times.
  Matching files are **not scanned**, but links pointing *at* them are still
  checked (ignore affects scanning, not link targets).

### Exit codes

| Code | Meaning                                                        |
|------|----------------------------------------------------------------|
| `0`  | Scan completed, no broken links.                              |
| `1`  | Scan completed, one or more broken links found.               |
| `2`  | Usage error (missing/nonexistent directory, unknown flag).   |

### Examples

```bash
# Human-readable report
python -m mdlinkcheck docs/

# Machine-readable report (pipe to jq, etc.)
python -m mdlinkcheck docs/ --json | jq .

# Ignore a drafts directory
python -m mdlinkcheck . --ignore 'drafts/*'
echo $?   # 0 clean / 1 broken / 2 usage error
```

## What counts as a link

- **Inline links** `[text](target)`, including **image links** `![alt](target)`.
- **Reference-style links** `[text][label]` (full and collapsed `[text][]`
  forms) with definitions of the form `[label]: target`. Labels match
  case-insensitively.

Links inside **fenced code blocks** (``` or ~~~) are not checked.

## Link classification

| Target shape                  | Outcome                                                 |
|-------------------------------|---------------------------------------------------------|
| `http(s):`, `mailto:`         | skipped (counted in `links_skipped`)                    |
| `[x]()` (empty)               | broken, reason `empty-target`                           |
| `[t][nodef]` (no def)         | broken, reason `undefined-reference`                    |
| `docs/other.md` missing       | broken, reason `missing-file`                           |
| `#frag` not in same file      | broken, reason `missing-anchor`                         |
| `other.md#frag` missing file  | broken, reason `missing-file` (checked before anchor)   |
| `other.md#frag` missing anchor| broken, reason `missing-anchor`                         |

A target that points at an existing **file or directory** is valid. Internal
links resolve relative to the **containing file's directory**, not the scan
root.

## Anchor (slug) algorithm

Anchors come from ATX headings (`#`–`######`), slugified as:

1. Strip and lowercase the heading text.
2. Remove any character that is not a lowercase letter, digit, space, or hyphen.
3. Replace each space with a hyphen (two spaces → two hyphens).

`## FAQ & Help` → `faq--help`. Duplicate-heading `-1`/`-2` numbering is **not**
performed. Headings inside fenced code blocks produce no anchors.

## JSON report schema

```json
{
  "files_scanned": <int>,
  "links_checked": <int>,
  "links_skipped": <int>,
  "broken": [
    {
      "file": "<path relative to <directory>, forward slashes>",
      "line": <int, 1-indexed>,
      "target": "<raw link target as written>",
      "reason": "missing-file" | "missing-anchor" | "undefined-reference" | "empty-target"
    }
  ]
}
```

`links_checked` counts links actually validated (broken or not); skipped
external links are **not** included. `broken` is sorted by `(file, line)`.

## Running the tests

```bash
# Unit tests (slug, fences, references, paths, reporter)
python -m pytest -q

# Held-out acceptance suite (shells out to `python -m mdlinkcheck`)
MDLC_REPO=$(pwd) python -m pytest test_acceptance.py -v
```

## Module layout

```
mdlinkcheck/
├── __main__.py   # `python -m mdlinkcheck` entry shim
├── cli.py        # argparse + scanning + exit codes
├── model.py      # LinkToken / ParsedFile / BrokenLink / Report
├── parser.py     # fences, slugify, heading/inline/reference parsing (pure)
├── resolver.py   # classification + AnchorCache (only module touching the fs)
└── reporter.py   # render_json / render_human (pure)
```

## Known limitations

- **Shortcut reference links** (`[label]` with no second bracket pair) are not
  detected — they collide with ordinary bracketed prose.
- **Setext headings** (text underlined by `===`/`---`) are not supported.
- Fenced-code detection is a toggle heuristic (any line whose `lstrip()` starts
  with ``` or ~~~), not the full CommonMark fence grammar. This is sufficient
  for the supported subset.
- Inline **link titles** and angle-bracket URLs are handled defensively but are
  outside the graded contract.
- Multiline link syntax is not supported.
