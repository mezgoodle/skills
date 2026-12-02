---
name: quality-gate
description: >-
  Run a project-aware quality audit and verification pass (linting, typechecking, build, tests,
  and diff review) after completing features, bugfixes, or refactoring. Use before declaring work
  complete or opening a pull request.
license: MIT
compatibility: >-
  Cross-platform across Agent Skills environments. Requires git and the project's native build,
  lint, and test tools in the shell.
---

# Quality Gate & Post-Implementation Verification

Run a project-aware verification pass tailored to the repository's actual languages, frameworks, package managers, and tooling.

> **Integrity & Approval Rules**:
> - Never invent or prepopulate passing results. Every `PASS` status must correspond to a command actually executed with exit code 0 in this session.
> - Ask for user approval before modifying files if automated repair was not explicitly requested.
> - Preserve existing uncommitted user work.

## 1. Inspect Repository Structure & Changes

1. Detect **all** modified and untracked files without altering the working tree—combine committed branch changes relative to the base branch with uncommitted/untracked working-tree changes:
   ```bash
   git status --porcelain
   git diff --name-only HEAD
   git diff --name-only <base-branch>...HEAD
   ```
2. Identify languages, frameworks, workspaces, and package managers from root and workspace manifests:
   - **Node / JS / TS**: `package.json`, `pnpm-workspace.yaml`, `turbo.json`, `nx.json`, `tsconfig.json` (`npm`, `pnpm`, `yarn`, `bun`).
   - **Python**: `pyproject.toml`, `setup.cfg`, `requirements*.txt`, `uv.lock`, `poetry.lock` (`pytest`, `unittest`, `ruff`, `mypy`, `pyright`).
   - **Go**: `go.mod` (`go test`, `go vet`, `golangci-lint`).
   - **Rust**: `Cargo.toml` (`cargo check`, `cargo test`, `cargo clippy`).
   - **Java / Kotlin / .NET**: `pom.xml`, `build.gradle*`, `*.sln`, `*.csproj`.

## 2. Select & Run Relevant Checks

Inspect the project's actual configuration (`scripts` in `package.json`, `Makefile`, CI workflows, `pyproject.toml`) to identify available **lint**, **typecheck**, **build**, and **test** commands. Run only checks relevant to the touched files/workspaces and capture real stdout/stderr and exit codes.

### Bounded Self-Correction Policy
- If a check fails and the user authorized fixes, limit repair attempts to **at most 2–3 iterations**.
- Do **not** modify unrelated code or make broad architectural changes merely to silence a check.
- Distinguish **pre-existing failures** (present on the base branch/unrelated files) from **regressions** introduced by the current changes.
- If a failure persists after the retry limit, or if repair was not authorized, stop and report the exact failure output.

## 3. Diff & Code Quality Audit

Review the full change scope—both the base-relative diff (`git diff <base-branch>...HEAD`), any uncommitted diff (`git diff HEAD`), and untracked files listed by `git status --porcelain`—for issues appropriate to the detected stack:
- **Type safety & static checks**: Unjustified type suppressions (`@ts-ignore`, `# type: ignore`, `as any`) where the project forbids them.
- **Security**: Hardcoded secrets, tokens, unsafe command execution, or unvalidated untrusted input.
- **Hygiene**: Leftover debug prints, temporary files, or unintended edits to unrelated files/docstrings.

## 4. Verification Report Template

Use explicit statuses (`PASS`, `FAIL`, `SKIPPED`, `NOT RUN`) and **never** prepopulate `[x]` checkboxes:

```markdown
### Quality Gate Verification Report

- **Scope**: <files/workspaces inspected>
- **Detected Stack**: <languages, frameworks, package manager>

#### 1. Mechanical Checks

| Check | Command | Status | Notes / Output Summary |
|---|---|---|---|
| Linting | `<cmd>` | PASS / FAIL / SKIPPED / NOT RUN | |
| Typecheck | `<cmd>` | PASS / FAIL / SKIPPED / NOT RUN | |
| Build | `<cmd>` | PASS / FAIL / SKIPPED / NOT RUN | |
| Tests | `<cmd>` | PASS / FAIL / SKIPPED / NOT RUN | |

#### 2. Diff & Hygiene Audit
- **Regressions vs. Pre-existing Failures**: <details>
- **Security & Secret Scan**: <PASS / FAIL / NOT RUN>
- **Unrelated Changes / Debug Artifacts**: <details>
```
