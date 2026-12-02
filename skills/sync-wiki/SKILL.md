---
name: sync-wiki
description: >-
  Inspect codebase modifications and prepare synchronized documentation updates for a GitHub Wiki
  repository with diff inspection and explicit user approval before committing or pushing. Use
  when updating project wiki pages after architecture, API, or setup changes.
license: MIT
compatibility: >-
  Requires `git` and read/write access to the target `<owner>/<repo>.wiki.git` repository.
---

# Sync Project Wiki

Synchronize codebase changes with a project's GitHub Wiki repository (`<REPO>.wiki.git`) safely, without assuming branch names or pushing unreviewed changes.

> **Git & Approval Rules**:
> - Preserve all uncommitted user changes in the main repository.
> - Never use `git add .` — stage only the specific, intended Markdown documentation files.
> - Never commit or push to the Wiki repository automatically; always inspect the diff and require **explicit user confirmation** first.
> - Never include temporary files, scratch data, or secrets/tokens.

## Step-by-Step Procedure

### 1. Discover Remote, Branch & Wiki Availability
1. Determine the main repository's remote URL (`git remote get-url origin`) to derive `<OWNER>/<REPO>.wiki.git` (or use the user-provided Wiki URL).
2. Check whether the Wiki repository exists and is accessible before cloning:
   ```bash
   git ls-remote <wiki_url>
   ```
   If the Wiki repository does not exist or is inaccessible, report this clearly and stop (GitHub Wikis must be initialized in the GitHub UI if never created).
3. Detect the actual default branch of the Wiki repository (do **not** assume `master` — it may be `main` or `master`):
   ```bash
   git ls-remote --symref <wiki_url> HEAD
   ```

### 2. Clone or Update Wiki Working Copy
Use a clean working directory outside the main repository's tracked tree (e.g., a scratch directory):
- If not cloned yet: `git clone <wiki_url> <wiki_path>`
- If already cloned:
  1. Confirm the worktree is clean (`git -C <wiki_path> status --porcelain`); stop if uncommitted changes exist.
  2. Check out the detected default branch (`git -C <wiki_path> checkout <default_branch>`); stop if it cannot be selected safely.
  3. Pull latest changes (`git -C <wiki_path> pull --ff-only origin <default_branch>`).

### 3. Inspect Codebase Changes
Inspect recent commits and/or working tree changes in the main repository without altering them:
- **APIs & Endpoints**: Added, modified, or deprecated routes and schemas.
- **Architecture & Services**: New modules, workflows, or data flows.
- **Configuration & Setup**: Environment variables, dependencies, build/run commands.

### 4. Update & Verify Wiki Pages
Update only the relevant Wiki pages (e.g., `Home.md`, `_Sidebar.md`, `Architecture.md`, `API-Reference.md`, `Setup-and-Deployment.md`):
- Verify GitHub-Flavored Markdown syntax, Mermaid diagram syntax, and Wiki relative links (`[Page](Page)`).
- Confirm no secrets, local paths, or temporary files were introduced.

### 5. Inspect Diff & Request Approval
1. Check `git -C <wiki_path> status` and `git -C <wiki_path> diff`.
2. Also inspect any existing unpublished commits on `<default_branch>` (`git -C <wiki_path> log origin/<default_branch>..HEAD --oneline` and their diff). Never reset or discard existing commits.
3. Present a clear summary of modified/created pages, any pending unpublished commits (or pause to ask how to proceed), and the proposed commit message to the user.
4. **Wait for explicit user confirmation** before staging specific files, committing, or pushing:
   ```bash
   git -C <wiki_path> add <file1.md> <file2.md>
   git -C <wiki_path> diff --staged
   git -C <wiki_path> commit -m "docs(wiki): <concise summary>"
   git -C <wiki_path> push origin <default_branch>
   ```
