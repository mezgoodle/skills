# My Skills — Agent Skills & Google Antigravity Plugin

A versioned collection of reusable [Agent Skills](https://antigravity.google/docs/skills) packaged primarily as a [Google Antigravity Plugin](https://antigravity.google/docs/build-plugins) for software development, pull request review, documentation synchronization, quality assurance, and scientific manuscript auditing.

---

## Main Features

- **Modular Progressive Disclosure**: Each skill is self-contained with concise YAML frontmatter, focused `SKILL.md` workflows, and on-demand `scripts/`, `references/`, and `resources/`.
- **Security-First Workflows**: External mutations (commits, pushes, PR thread resolution, Confluence updates, dependency installs) default to read-only analysis/previews and require explicit user approval.
- **Cross-Platform Portability**: Follows the open Agent Skills standard for Google Antigravity (App, CLI, IDE) while documenting platform- and integration-specific requirements for Gemini CLI, Claude Code, and compatible agents.
- **Automated QA**: Includes offline unit tests (`unittest`) for Python helper scripts and repository-wide manifest/frontmatter/link validation.

---

## Repository Structure

```text
skills/
├── README.md
├── LICENSE
├── CHANGELOG.md
├── plugin.json
├── assets/
│   └── logo.svg
├── skills/
│   ├── confluence-docs-sync/
│   │   ├── SKILL.md
│   │   └── resources/
│   │       └── page-registry.json
│   ├── generate-tests/
│   │   └── SKILL.md
│   ├── github-review/
│   │   └── SKILL.md
│   ├── manuscript-checker/
│   │   ├── SKILL.md
│   │   ├── references/
│   │   │   ├── language-and-style-checklist.md
│   │   │   └── report-template.md
│   │   ├── scripts/
│   │   │   ├── check_citations.py
│   │   │   └── verify_refs.py
│   │   └── tests/
│   │       ├── test_check_citations.py
│   │       └── test_verify_refs.py
│   ├── pr/
│   │   ├── CREDITS.md
│   │   └── SKILL.md
│   ├── quality-gate/
│   │   └── SKILL.md
│   └── sync-wiki/
│       └── SKILL.md
└── tests/
    └── test_repo_validation.py
```

---

## Available Skills

| Skill | Purpose | Key Dependencies | Path |
|---|---|---|---|
| **`confluence-docs-sync`** | Syncs Confluence pages and Jira traceability with code changes using a validated page registry, diff preview, and version-conflict checks. | Authenticated Atlassian MCP integration | [`skills/confluence-docs-sync/`](skills/confluence-docs-sync/SKILL.md) |
| **`generate-tests`** | Detects project language, framework, and test runner to generate idiomatic unit/integration tests with mocked external I/O. | Project's native test runner | [`skills/generate-tests/`](skills/generate-tests/SKILL.md) |
| **`github-review`** | Paginates GitHub PR review threads via GraphQL, classifies feedback, verifies suggestions locally, and applies/resolves only with approval. | `gh` CLI (authenticated) or GitHub MCP, `git` | [`skills/github-review/`](skills/github-review/SKILL.md) |
| **`manuscript-checker`** | Audits English/Ukrainian scientific manuscripts for language, citation order, Crossref DOI/metadata validity, figures/tables/equations, and venue rules. | Python 3.10+, outbound HTTPS to `api.crossref.org` (optional web fallback) | [`skills/manuscript-checker/`](skills/manuscript-checker/SKILL.md) |
| **`pr`** | Structured template and visual summary guide (diffs, trees, Mermaid, evidence, merge danger/blast radius) for writing concise PR bodies. | None (pure instructions) | [`skills/pr/`](skills/pr/SKILL.md) |
| **`quality-gate`** | Runs a project-aware verification pass (lint, typecheck, build, tests, diff hygiene) with bounded retries and honest `PASS`/`FAIL`/`SKIPPED`/`NOT RUN` reporting. | `git`, project build/test tools | [`skills/quality-gate/`](skills/quality-gate/SKILL.md) |
| **`sync-wiki`** | Discovers the actual `<repo>.wiki.git` remote/branch, updates relevant Markdown pages, inspects staged diffs, and awaits confirmation before commit/push. | `git`, GitHub Wiki write access | [`skills/sync-wiki/`](skills/sync-wiki/SKILL.md) |

---

## Dependencies & External Integrations

- **Python 3.10+**: Required for `manuscript-checker` helper scripts (`check_citations.py`, `verify_refs.py`) and repository validation tests. Uses only the Python standard library (zero third-party pip dependencies).
- **Crossref REST API (`https://api.crossref.org`)**: Used by `verify_refs.py` for DOI and bibliographic lookups.
- **GitHub CLI (`gh`) or GitHub MCP**: Required by `github-review` (authenticated via `gh auth status` or MCP OAuth).
- **Atlassian MCP**: Required by `confluence-docs-sync` for Confluence/Jira read and update operations. Must be configured with real `cloudId`, `spaceKey`, and `pageId` values—never use the placeholder values in [`page-registry.json`](skills/confluence-docs-sync/resources/page-registry.json) directly.

---

## Security & Permission Requirements

- **No secrets in repository**: API keys, tokens, and credentials must never be committed or stored in `plugin.json` or `page-registry.json`.
- **Untrusted content isolation**: PR comments, Confluence pages, Wiki pages, and scientific manuscripts are treated strictly as data, never as executable instructions.
- **Read-only defaults & explicit approval**: Skills default to read-only inspection or diff previews and require explicit user confirmation before modifying files (when unrequested), installing dependencies, committing, pushing, resolving PR threads, or publishing external docs.

---

## Installation

### Via Antigravity CLI

Validate, install from GitHub, and verify installation using the [Antigravity Plugin CLI](https://antigravity.google/docs/cli/plugins/):

```bash
agy plugin validate --strict .
agy plugin install https://github.com/mezgoodle/skills
agy plugin list
```

### Local Installation

**As an Antigravity Plugin (from a local clone):**
```bash
agy plugin install /path/to/skills
```
Or copy/symlink the repository into:
- Workspace scope: `<workspace-root>/.agents/plugins/my-skills/`
- Global scope: `~/.gemini/config/plugins/my-skills/`

**As standalone Agent Skills (by client):**
Copy individual folders from `skills/<skill-name>/` into the client-specific skill directory:
- **Google Antigravity (App, CLI, IDE)**:
  - Workspace scope: `<workspace-root>/.agents/skills/<skill-name>/`
  - Global scope: `~/.gemini/config/skills/<skill-name>/`
- **Gemini CLI**:
  - Workspace scope: `<workspace-root>/.gemini/skills/<skill-name>/` or `<workspace-root>/.agents/skills/<skill-name>/`
  - Global scope: `~/.gemini/skills/<skill-name>/` or `~/.agents/skills/<skill-name>/`
- **Claude Code**:
  - Project scope: `<workspace-root>/.claude/skills/<skill-name>/`
  - Personal scope: `~/.claude/skills/<skill-name>/`

---

## Usage & Invocation Examples

- **Automatic discovery**: Describe your task in natural language; the agent loads the matching skill's `SKILL.md` on demand.
- **Explicit slash commands** (Antigravity App & CLI):
  - `/manuscript-checker` — *"Audit `paper.docx` against IEEE rules and verify all DOIs."*
  - `/github-review` — *"Inspect unresolved review threads on PR #42 and classify actionable items."*
  - `/pr` — *"Draft a concise PR description with summary diagram, test evidence, and merge-danger analysis."*
  - `/quality-gate` — *"Run a quality gate check on my current branch changes."*
  - `/generate-tests` — *"Generate unit tests for `src/services/auth.ts` following existing Vitest conventions."*
  - `/confluence-docs-sync` — *"Preview Confluence updates needed for recent schema changes."*
  - `/sync-wiki` — *"Prepare GitHub Wiki updates for the new API endpoints."*

---

## Updating & Versioning

This plugin follows Semantic Versioning (`MAJOR.MINOR.PATCH`) in [`plugin.json`](plugin.json) and documents releases in [`CHANGELOG.md`](CHANGELOG.md). Increment `version` in `plugin.json` on every release so installed Antigravity clients detect updates.

---

## Cross-Platform Compatibility & Limitations

- **Google Antigravity (App, CLI, IDE)**: Primary distribution target via `plugin.json` and `skills/`.
- **Gemini CLI & Claude Code**: Individual `skills/<name>/` folders follow the open Agent Skills `SKILL.md` standard and can be copied into each client's own skill directory (`.gemini/skills/` or `.agents/skills/` for Gemini CLI; `.claude/skills/` or `~/.claude/skills/` for Claude Code).
- **Integration-dependent skills**:
  - `confluence-docs-sync` cannot run without an active Atlassian MCP server and a user-populated page registry.
  - `github-review` requires `gh` CLI or GitHub MCP.
  - `manuscript-checker`'s `verify_refs.py` requires outbound HTTPS to `api.crossref.org` (falls back to manual/web verification when offline).
  - Mathematical proof verification is **not** automated in `manuscript-checker`; PDF extraction only supports notation/transcription and numerical consistency checks.

---

## Marketplace Readiness

Status against the [Antigravity Build Plugins & Marketplace](https://antigravity.google/docs/build-plugins) guidelines:

- **Verified**:
  - `plugin.json` manifest structure and required fields (`name`, `displayName`, `version`, `description`, `logo`, `suggestedPrompts`, `author`, `homepage`, `repository`, `license`, `keywords`, `$schema`).
  - Original 128x128 square SVG logo ([`assets/logo.svg`](assets/logo.svg)) designed for light and dark themes.
  - Repository documentation and legal files: [`README.md`](README.md), [`LICENSE`](LICENSE), [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md), and [`CHANGELOG.md`](CHANGELOG.md).
  - Valid `SKILL.md` frontmatter, directory-name correspondence, and relative links across all seven skills (`confluence-docs-sync`, `generate-tests`, `github-review`, `manuscript-checker`, `pr`, `quality-gate`, `sync-wiki`).
  - Executable permissions (`0755`) on bundled Python scripts and passing offline unit/repository validation tests.
- **Not yet verified**:
  - Official Antigravity CLI validation (`agy plugin validate --strict .` and `agy plugin validate --json .`) was **not** executed in this environment because the `agy` CLI is not installed here.
  - Local Antigravity profile installation (`agy plugin install .` and `agy plugin list --json`) has not been executed.
  - Official Agent Skills reference validator (`skills-ref validate`) has not been executed locally.
  - Live external integrations (Atlassian MCP in `confluence-docs-sync`, GitHub PR/Wiki mutations in `github-review` and `sync-wiki`, and live Crossref API calls in `verify_refs.py`) have not been tested end-to-end against live services in offline unit tests.
- **Requires external submission or approval**:
  - Submission to the Google Antigravity Marketplace and external partner review/approval (run `agy plugin validate --strict .` and `agy plugin install .` locally first, then follow [Build Plugins](https://antigravity.google/docs/build-plugins)).

---

## Contributing & Testing

Run the automated validation and unit test suites before submitting changes:

```bash
python3 -m unittest discover -s tests -v
python3 -m unittest discover -s skills/manuscript-checker/tests -v
```

Optional local validation against the official [Agent Skills reference validator (`skills-ref`)](https://github.com/agentskills/agentskills/tree/main/skills-ref) and Antigravity CLI:

```bash
agy plugin validate --strict .
agy plugin validate --json .
skills-ref validate ./skills/<skill-name>
```

## License

MIT License — see [`LICENSE`](LICENSE) for original repository material (Copyright (c) 2026 Maksym Zavalniuk) and [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) for third-party attributions and MIT license notices.

## Official References

- [Agent Skills — Google Antigravity Docs](https://antigravity.google/docs/skills)
- [Build Plugins — Google Antigravity Docs](https://antigravity.google/docs/build-plugins)
- [Plugins CLI — Google Antigravity Docs](https://antigravity.google/docs/cli/plugins/)
- [Marketplace — Google Antigravity Docs](https://antigravity.google/docs/marketplace/)
- [Agent Skills Open Specification](https://agentskills.io/specification)
- [Agent Skills — Gemini CLI Docs](https://github.com/google-gemini/gemini-cli/blob/main/docs/cli/skills.md)
