# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [2.0.1] - 2026-12-03

### Added
- `THIRD_PARTY_NOTICES.md` preserving upstream MIT copyright notices and full license texts for `mattpocock/skills` (`pr`) and `humanlayer/skills` (`show-me`).
- `.github/workflows/ci.yml` running Python syntax checks, `plugin.json` parsing, repository validation tests, and `manuscript-checker` unit tests across Python 3.10–3.13.
- Unit tests for multi-candidate Crossref ranking, false-positive avoidance, uncertain match handling, and malformed numeric citations (`[1,,2]`, `[1-]`, `[3;]`).

### Changed
- **`pr`**: Flattened frontmatter `metadata` to a string-to-string map, expanded `description`, added `license: MIT`, made `GLOSSARY.md` optional with codebase/documentation fallback, and aligned `skills/pr/CREDITS.md` with both `mattpocock/skills` and `humanlayer/skills`.
- **`manuscript-checker`**:
  - `verify_refs.py`: Evaluates and ranks all returned Crossref candidates by title similarity, author match, publication year, and venue; returns `NEEDS_MANUAL_REVIEW` for uncertain matches; avoids reporting `METADATA_MISMATCH` on unrelated papers; records `match_reasons`.
  - `check_citations.py`: Reports `MALFORMED_CITATION` diagnostics for malformed numeric citation syntax (`[1,,2]`, `[1-]`, `[3;]`) while preserving array-indexing exclusions (`arr[1]`).
  - `SKILL.md`: Clarifies status semantics and explicitly notes that `NOT_FOUND` in Crossref does not prove nonexistence.
- **`tests/test_repo_validation.py`**: Strengthened frontmatter, `metadata` string-map, `compatibility`, optional-field, `README.md` consistency, and JSON validation checks (using `PyYAML` when available, with an indentation-aware fallback).
- **`README.md` & `CHANGELOG.md`**: Corrected skill count to 7, added `/pr` usage example, updated `Marketplace Readiness` into Verified / Not yet verified / External submission categories, and corrected historical release date notes.

## [2.0.0] - 2026-12-02

### Added
- Original 128x128 square SVG plugin logo in `assets/logo.svg` designed for light and dark themes.
- Marketplace-ready metadata in `plugin.json` (`logo`, `suggestedPrompts`, `author`, `homepage`, `repository`, `license`, `keywords`).
- Executable Python scripts extracted for `manuscript-checker`:
  - `skills/manuscript-checker/scripts/check_citations.py` (`--style`, `--json`, `--strict`, `--help`).
  - `skills/manuscript-checker/scripts/verify_refs.py` (`--delay`, `--json`, `--help`).
- Reference documentation for `manuscript-checker`:
  - `skills/manuscript-checker/references/language-and-style-checklist.md`
  - `skills/manuscript-checker/references/report-template.md`
- Automated unit test suites:
  - `skills/manuscript-checker/tests/test_check_citations.py`
  - `skills/manuscript-checker/tests/test_verify_refs.py` (with mocked Crossref HTTP requests)
  - `tests/test_repo_validation.py` (plugin manifest, skill frontmatter, relative links, template checks, Python syntax/CLI checks)
- `CHANGELOG.md` and comprehensive `README.md` with Antigravity CLI, cross-platform compatibility, security rules, and Marketplace Readiness sections.
- `pr` skill (`skills/pr/SKILL.md` and `skills/pr/CREDITS.md`) for structured PR body authoring (adapted from `mattpocock/skills`, with visual summary guidance originally from `humanlayer/skills` `show-me`).

### Changed
- **`manuscript-checker`**: Removed embedded Python appendices from `SKILL.md`; fixed descending citation range detection (`[5-3]`), duplicate bibliography number detection, numbering gap reporting, and code/array false positives (`arr[1]`); upgraded Crossref verification with safe DOI extraction, full metadata comparison (title, author, year, venue, volume, issue, pages), explicit statuses (`VERIFIED`, `METADATA_MISMATCH`, `DOI_MISMATCH`, `NOT_FOUND`, `UNVERIFIABLE`, `NEEDS_MANUAL_REVIEW`, `NETWORK_ERROR`), 429/timeout retries, and distinction between retractions and corrections; separated formula transcription, numerical consistency, and mathematical proof levels.
- **`generate-tests`**: Replaced Python/`pytest`-only assumptions with a language- and framework-agnostic workflow and explicit approval before installing dependencies.
- **`github-review`**: Added GraphQL cursor pagination for review threads/comments, large PR guidance, feedback classification, local code verification, read-only default, untrusted-content protections, and explicit approval gates before edits, commits, pushes, or resolving threads.
- **`confluence-docs-sync`**: Added page registry placeholder validation, MCP tool discovery, pre-update version retrieval, diff preview, version conflict handling, and explicit approval before publishing. Marked `resources/page-registry.json` explicitly as `_template: true`.
- **`quality-gate`**: Replaced hardcoded NestJS/Nuxt/`backend/`/`frontend/` assumptions with project-aware stack detection, bounded self-correction (max 2-3 retries), regression vs. pre-existing failure distinction, and `PASS` / `FAIL` / `SKIPPED` / `NOT RUN` reporting without prepopulated checkboxes.
- **`sync-wiki`**: Replaced hardcoded `origin master` and `git add .` with remote/branch discovery, Wiki existence checks, selective file staging, diff inspection, and explicit confirmation before commit/push.

## [1.0.0] - Unreleased (Historical)

*(Exact release date unrecorded: initial repository commits span 2026-11-02 to 2026-11-30 with no Git tag or GitHub Release.)*

### Added
- Initial collection of `my-skills` with `confluence-docs-sync`, `generate-tests`, `github-review`, `manuscript-checker`, `quality-gate`, and `sync-wiki`.
