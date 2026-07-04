---
Title: Investigation diary
Ticket: MDLC
Status: active
Topics:
    - python
    - cli
    - markdown
    - testing
DocType: reference
Intent: long-term
Owners: []
RelatedFiles:
    - Path: TASK.md.txt
      Note: Spec analyzed during investigation
    - Path: TASK.md.txt:Source spec analyzed for requirements
    - Path: mdlinkcheck/cli.py
      Note: argparse + run_scan + exit codes 0/1/2 (commit eb049a3)
    - Path: mdlinkcheck/parser.py
      Note: Slug algo + fences + inline/reference parsing (commit eb049a3)
    - Path: mdlinkcheck/resolver.py
      Note: Classification + lazy AnchorCache; non-UTF-8 robustness fix (commit eb049a3)
    - Path: test_acceptance.py:Held-out suite mapped rule-by-rule
    - Path: ttmp/2026/07/04/MDLC--mdlinkcheck-markdown-link-checker-cli/design-doc/01-mdlinkcheck-design-and-implementation-guide.md:Primary deliverable produced this step
ExternalSources: []
Summary: Chronological record of ticket setup, evidence gathering, and design-doc authoring for mdlinkcheck.
LastUpdated: 2026-07-04T17:05:00-04:00
WhatFor: Resume point for ticket MDLC; captures what was decided and why.
WhenToUse: Read before continuing MDLC work.
---





# Diary

## Goal

Produce a docmgr ticket (MDLC) containing an intern-ready design and
implementation guide for `mdlinkcheck`, plus this diary, then deliver the bundle
to reMarkable.

## Step 1: Ticket setup, evidence extraction, and design-doc authoring

This step bootstrapped the ticket workspace and produced the primary
deliverable: a self-contained design and implementation guide for a new intern.
The work consisted of reading the frozen spec and the held-out acceptance suite,
extracting every rule and mapping it to its enforcing test, deciding on a
module architecture that satisfies the "parsing/resolution/reporting separable"
quality bar, and writing the design doc with pseudocode, diagrams, decision
records, a rule→test reference table, and a phased plan.

### Prompt Context

**User prompt (verbatim):** "Create a new docmgr ticket to implement @TASK.md.txt . Create a detailed analysis / design / implementation guide that is for a new intern, explaining all the parts of the system needed to understand what it is, with prose paragraphs and bullet point sand pseudocode and diagrams and api references and file references. It should be very clear and technical. Store in the ticket and the nupload to remarkable. Keep a diary as you work and commit at appropriate intervals."

**Assistant interpretation:** Stand up docmgr ticket MDLC for the mdlinkcheck task; write an exhaustive, intern-facing design/implementation guide (prose + bullets + pseudocode + diagrams + API/file references); keep a diary; commit at intervals; upload the final docs to reMarkable.

**Inferred user intent:** A junior engineer should be able to implement the tool from scratch and pass the held-out acceptance suite using only this ticket's docs, with all the tricky rules (slug algorithm, fence exclusion, reference links, containing-dir resolution, ignore semantics, exit codes, JSON schema) explained and justified.

**Commit (code):** `a4f6e15` — "Add task spec and held-out acceptance suite" (baseline given files, committed before ticket creation).

### What I did
- Read `TASK.md.txt` (frozen invocation/exit/slug/JSON contract) and
  `test_acceptance.py` (26 held-out tests) end to end.
- Created ticket `MDLC` with topics `python,cli,markdown`:
  `docmgr ticket create-ticket --ticket MDLC --title "mdlinkcheck: Markdown link checker CLI" --topics python,cli,markdown`
- Added a `design-doc` ("mdlinkcheck Design and Implementation Guide") and a
  `reference` ("Investigation diary") document.
- Extended the vocabulary with topics `python`, `cli`, `markdown`, `testing`
  (the seeded vocab only had chat/backend/websocket).
- Committed the given baseline (`TASK.md.txt`, `test_acceptance.py`) at
  `a4f6e15` before touching the ticket, to keep a clean starting point.
- Mapped every contract rule to its enforcing acceptance test (design-doc §7).
- Wrote the design doc (14 sections): executive summary, problem, frozen
  contract, architecture (module + data-flow diagrams), glossary, per-component
  design with pseudocode, classification decision tree, rule→test table, six
  decision records (D1–D6), edge cases, file layout, phased plan, testing
  strategy, risks/open questions, references.

### Why
- An intern has no prior context; the guide must be self-contained and
  evidence-backed so it cannot drift from the frozen contract.
- Recording decisions (fence heuristic D2, reference-form support D3, JSON
  target for refs D4, lazy anchor cache D6) prevents a future implementer from
  re-litigating choices that are already justified against the test suite.
- Committing the baseline first means later commits are cleanly attributable to
  ticket work.

### What worked
- `docmgr ticket create-ticket` generated the full workspace
  (`index.md`, `tasks.md`, `changelog.md`, README, doc-type subdirs) in one go.
- Reading the acceptance suite *before* writing the design caught subtle rules:
  file-before-anchor ordering, resolve-from-containing-dir, ignore-affects-
  scanning-only, image links == file links, directories as valid targets.
- The slug algorithm transcribed directly to ~3 lines of Python; verified
  `## FAQ & Help → faq--help` by hand-tracing.

### What didn't work
- Nothing failed. Minor friction: the parallel `find ttmp` ran before the two
  `doc add` calls finished writing files, so the first directory listing missed
  the new docs; a follow-up `docmgr doc list --ticket MDLC` confirmed both docs
  existed at their real paths under `design-doc/` and `reference/`.

### What I learned
- The contract is narrow on purpose: a regex+line-scan parser is sufficient and
  lower-risk than a full CommonMark parser. Every "implementer's choice" note
  in the spec is a signal to keep it simple, not a gap to fill.
- `python -m mdlinkcheck` requires a `__main__.py`; there is no console-script
  story for the graded invocation.
- `argparse` already yields exit code 2 for unknown flags and missing positional
  args — only the "directory does not exist" case needs a manual `return 2`.

### What was tricky to build
- **Reference-link `target` field semantics.** The schema says "raw target as
  written" but a reference link's target lives in a separate definition line.
  Resolved via Decision D4 (report the resolved target; no test constrains the
  reference-link `target` string, only `reason`).
- **Anchors for ignored target files.** An `--ignore`d file is never scanned,
  yet `test_ignored_file_still_valid_as_target` requires it to remain a valid
  link target. Solved with a lazy `AnchorCache` seeded by scanned-file anchors
  and backfilled on demand for ignored targets (D6).
- **fnmatch `*` crosses `/`.** `drafts/*` matches `drafts/skip.md`; this is
  intended, not a bug, and must be documented so an implementer doesn't
  "fix" it.

### What warrants a second pair of eyes
- The classification decision tree in design-doc §6.3.1, especially the
  file-before-anchor ordering and the external-scheme check happening *after*
  empty-target (so `[x]()` is `empty-target`, never misclassified).
- The `links_checked` counting rule: external→skipped; everything else
  (including empty-target and undefined-reference)→checked. Confirm this matches
  the schema note at `TASK.md.txt:91`.
- Decision D4 (reference-link `target` = resolved target): confirm reviewers are
  OK with inline vs reference links reporting different "rawness."

### What should be done in the future
- Implement the tool per the phased plan (Phases 0–7) and run the held-out
  suite with `MDLC_REPO=$(pwd) python -m pytest test_acceptance.py -v`.
- Revisit open questions Q1–Q3 (shortcut references, setext headings, link
  titles) only if the real target repo needs them.
- Add a `pyproject.toml` only if a console-script / packaging story is later
  desired; it is not needed for the graded `python -m` invocation.

### Code review instructions
- Start at the design doc:
  `ttmp/2026/07/04/MDLC--mdlinkcheck-markdown-link-checker-cli/design-doc/01-mdlinkcheck-design-and-implementation-guide.md`.
- Focus review on §6.3 (resolver pseudocode + decision tree), §8 (decision
  records D1–D6), and §7 (rule→test table — verify every row maps to a real
  test in `test_acceptance.py`).
- Validate the guide is self-contained: a reader with only Python knowledge
  should be able to reach a green acceptance run without asking questions.

### Technical details
- Ticket path:
  `ttmp/2026/07/04/MDLC--mdlinkcheck-markdown-link-checker-cli`
- Design doc:
  `…/design-doc/01-mdlinkcheck-design-and-implementation-guide.md`
- Diary (this file):
  `…/reference/01-investigation-diary.md`
- Slug reference impl (transcribed in design §6.2.3):
  `slugify("FAQ & Help") == "faq--help"`.
- Acceptance run (to be used in Phase 6):
  `MDLC_REPO=$(pwd) python -m pytest test_acceptance.py -v`.

## Step 2: Implement the tool per the design (Phases 0-7)

This step turned the design doc into working code. Following the phased plan
verbatim, I built the six-module package, wrote unit tests for the four tricky
areas the quality bar names (slug, fences, references, path resolution), added
integration tests via `cli.run_scan`, and validated against the held-out
acceptance suite. The implementation passed all 26 acceptance tests on the
first run, before any unit tests existed.

### Prompt Context

**User prompt (verbatim):** "Implement"

**Assistant interpretation:** Implement the mdlinkcheck tool end to end per the design doc in ticket MDLC (the phased plan in section 11), including unit tests, README, and validation against the held-out acceptance suite.

**Inferred user intent:** Produce a passing, dependency-free implementation of the frozen contract that a reviewer can validate with `MDLC_REPO=$(pwd) python -m pytest test_acceptance.py`.

**Commit (code):** `eb049a3` — "Implement mdlinkcheck: pure-stdlib Markdown link checker CLI"; `4cd4abd` — "Add .gitignore; untrack Python bytecode caches".

### What I did
- Created the package exactly as laid out in design section 10:
  `mdlinkcheck/{__init__,__main__,cli,model,parser,resolver,reporter}.py`.
- Transcribed the slug algorithm, classification decision tree, and
  `run_scan`/`main` orchestration directly from the design pseudocode.
- Wrote 47 unit/integration tests across `tests/test_{slug,fences,references,paths,reporter,cli}.py`.
- Wrote `README.md` (usage, exit codes, JSON schema, link forms, limitations).
- Added a `.gitignore` for `__pycache__`/`.pyc` and untracked bytecode I had
  accidentally committed in `eb049a3`.

### Why
- The design doc was already evidence-backed and decision-justified, so the
  implementation was a faithful transcription rather than a fresh design pass.
- Writing unit tests per tricky area is required by `TASK.md.txt:104`.

### What worked
- All 26 held-out acceptance tests passed on the first run, before unit tests
  were written — confirming the design's rule->test mapping was accurate.
- Full suite: 73 passing (47 unit/integration + 26 acceptance) in ~1.3s.
- Manual smoke test confirmed exit 1 (broken), sorted broken list, JSON mode,
  and exit 2 for a nonexistent directory.

### What didn't work
- I accidentally committed `__pycache__/` bytecode in `eb049a3`. Fixed in
  `4cd4abd` by adding `.gitignore` and `git rm --cached` the artifacts.
- A manual smoke test scanning all of `/tmp` hit a non-UTF-8 file and crashed
  with `UnicodeDecodeError` (a `ValueError`, not `OSError`, so my `except
  OSError` missed it). See "What was tricky" below.

### What I learned
- `UnicodeDecodeError` inherits from `ValueError`, not `OSError` — a classic
  Python gotcha. Catching `OSError` alone is not enough around `read_text`.
- The acceptance suite only ever feeds clean UTF-8 (via `write_text(...,
  encoding="utf-8")`), so the encoding bug was invisible to it and only
  surfaced under a real-world smoke test. Unit tests for robustness matter.
- `python -m mdlinkcheck` resolves the package from `cwd`, so running the
  acceptance suite with `MDLC_REPO=$(pwd)` works with no install step.

### What was tricky to build
- **Non-UTF-8 file robustness.** Symptom: scanning `/tmp` crashed with
  `UnicodeDecodeError: 'utf-8' codec can't decode byte 0xa3`. Cause: a stray
  `.md`-suffixed file in `/tmp` contained a Latin-1 byte, and
  `Path.read_text(encoding="utf-8")` raised a `ValueError` subclass that my
  `except OSError` did not catch. Fix: switched both read sites
  (`cli.run_scan` and `resolver.AnchorCache.anchors_for`) to
  `read_text(encoding="utf-8", errors="replace")` so one bad byte cannot abort
  a scan. Added `tests/test_cli.py::test_scan_does_not_crash_on_non_utf8_file`
  to lock the behavior in.
- **`broken` sorting at one chokepoint.** Implemented once in
  `Report.to_dict` (and again in `render_human`) so the invariant cannot be
  forgotten regardless of call path.

### What warrants a second pair of eyes
- `resolver.classify`: confirm the file-before-anchor ordering holds for every
  branch, and that external-scheme detection happens *after* the empty-target
  check (so `[x]()` is `empty-target`, never skipped as a malformed external).
- `parser._is_fence_line`: the toggle heuristic mishandles a fence opened with
  ``` and "closed" with `~~~` (they'd cancel each other). Accepted per
  decision D2; document if real repos hit it.
- Decision D4 (reference-link JSON `target` = resolved target): confirm
  reviewers accept inline vs reference links reporting different "rawness."

### What should be done in the future
- Optionally support shortcut reference links (`[label]`) and setext headings
  if the real target repo needs them (open questions Q1/Q2).
- Consider a `pyproject.toml` / console script only if a packaging story is
  later desired; not needed for the graded `python -m` invocation.

### Code review instructions
- Start at `mdlinkcheck/cli.py` (`main` + `run_scan`) for the end-to-end flow.
- Then `mdlinkcheck/parser.py` (`slugify`, `parse_markdown`) and
  `mdlinkcheck/resolver.py` (`classify`, `AnchorCache`).
- Validate: `MDLC_REPO=$(pwd) python -m pytest test_acceptance.py -v` (26)
  and `python -m pytest tests/ -q` (47).

### Technical details
- Package version: `mdlinkcheck.__version__ == "1.0.0"`.
- Test counts: 47 unit/integration + 26 acceptance = 73 total.
- Commits: `eb049a3` (implementation), `4cd4abd` (gitignore/pycache cleanup).
