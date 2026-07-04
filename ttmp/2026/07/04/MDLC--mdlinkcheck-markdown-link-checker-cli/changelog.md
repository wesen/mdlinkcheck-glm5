# Changelog

## 2026-07-04

- Initial workspace created


## 2026-07-04

Created ticket MDLC and authored intern-ready design & implementation guide (14 sections: contract, architecture, pseudocode, decision records D1-D6, rule->test map, phased plan). Baseline committed at a4f6e15.

### Related Files

- /home/manuel/code/wesen/2026-07-04--mdlint-glm5/ttmp/2026/07/04/MDLC--mdlinkcheck-markdown-link-checker-cli/design-doc/01-mdlinkcheck-design-and-implementation-guide.md — Primary deliverable


## 2026-07-04

Uploaded design + diary bundle to reMarkable at /ai/2026/07/04/MDLC (dry-run then real upload; verified via cloud ls). Committed docs at 87ba7c8.

### Related Files

- /home/manuel/code/wesen/2026-07-04--mdlint-glm5/ttmp/2026/07/04/MDLC--mdlinkcheck-markdown-link-checker-cli/design-doc/01-mdlinkcheck-design-and-implementation-guide.md — Uploaded PDF source


## 2026-07-04

Implemented mdlinkcheck: 6-module pure-stdlib package (parser/resolver/cli/reporter/model/__main__), 47 unit/integration tests + README. All 26 held-out acceptance tests pass (73 total). Fixed non-UTF-8 robustness (UnicodeDecodeError is ValueError not OSError). Commits eb049a3, 4cd4abd.

### Related Files

- /home/manuel/code/wesen/2026-07-04--mdlint-glm5/mdlinkcheck/cli.py — run_scan + exit codes (commit eb049a3)

