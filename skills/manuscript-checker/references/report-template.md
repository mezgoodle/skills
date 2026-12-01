# Manuscript Audit Report Template

Reply in the user's language. Every finding **must** include concrete evidence and a navigable location (`Section name + paragraph number` or `page/line` + short verbatim quote for `Ctrl+F`).

```markdown
## Manuscript Audit Verdict

- **Overall Verdict**: Ready | Ready after minor fixes | Needs major work
- **Findings Summary**: Critical: <N> | Major: <N> | Minor: <N>
- **Manuscript / Venue**: <Title or filename> | <Target venue & guidelines version, or "None specified">

---

## 1. Critical Issues (Desk-Reject Risks & Factual/Integrity Errors)

| # | Location (Section, Para/Line, Quote) | Evidence & Problem | Concrete Fix |
|---|---|---|---|
| 1 | | | |

---

## 2. Major Issues (Likely Reviewer Objections)

| # | Location (Section, Para/Line, Quote) | Evidence & Problem | Concrete Fix |
|---|---|---|---|
| 1 | | | |

---

## 3. Minor Issues (Editorial & Style Patterns)

Group recurring patterns rather than listing every instance.

- **Pattern**: <Description> — **Examples**: <Locations + quotes> — **Fix**: <Correction>

---

## 4. Reference Verification Table

| № | Status | Evidence / Metadata Notes |
|---|---|---|
| [1] | VERIFIED / METADATA_MISMATCH / DOI_MISMATCH / NOT_FOUND / UNVERIFIABLE / NEEDS_MANUAL_REVIEW / NETWORK_ERROR | |

---

## 5. Venue Checklist

| Requirement | Status | Location / Notes |
|---|---|---|
| | OK / NOT OK / COULD NOT CHECK | |

---

## 6. Scope Limitations & What Was Not Checked

Explicitly list what could not be verified and why:
- **Mathematical proofs vs. transcription**: e.g., PDF formula text extraction is unreliable; only notation consistency was checked, not independent derivation.
- **Paywalled / offline sources**: e.g., Relevance judged from titles/abstracts only where full text was unavailable.
- **External dependencies**: e.g., Crossref API unavailable or rate-limited.
```
