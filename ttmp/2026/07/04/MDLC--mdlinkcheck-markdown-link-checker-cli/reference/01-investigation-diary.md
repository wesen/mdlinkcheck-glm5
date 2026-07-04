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
