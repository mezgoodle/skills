#!/usr/bin/env python3
"""Verify bibliographic references against the Crossref REST API.

Requires network access to https://api.crossref.org unless mocked in tests.
Never treats a bibliographic search result without a DOI as definitive proof
of verification.
"""

from __future__ import annotations

import argparse
import json
import re
import socket
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Callable

USER_AGENT = "manuscript-checker/2.0 (https://github.com/mezgoodle/skills)"
CROSSREF_BASE = "https://api.crossref.org/works"

DOI_RE = re.compile(
    r"(?:https?://(?:dx\.)?doi\.org/|doi:\s*)?(10\.\d{4,9}/[^\s\"']+)",
    re.IGNORECASE,
)
URL_RE = re.compile(r"https?://[^\s\"<>]+", re.IGNORECASE)
STD_HINT_RE = re.compile(
    r"\b(?:ISO|IEC|IEEE\s+Std|RFC|ASTM|DIN|EN\s+\d|ДСТУ|ГОСТ|datasheet|manual|user\s+guide)\b",
    re.IGNORECASE,
)

STATUS_VERIFIED = "VERIFIED"
STATUS_METADATA_MISMATCH = "METADATA_MISMATCH"
STATUS_DOI_MISMATCH = "DOI_MISMATCH"
STATUS_NOT_FOUND = "NOT_FOUND"
STATUS_UNVERIFIABLE = "UNVERIFIABLE"
STATUS_NEEDS_MANUAL_REVIEW = "NEEDS_MANUAL_REVIEW"
STATUS_NETWORK_ERROR = "NETWORK_ERROR"


class CrossrefNetworkError(Exception):
    """Raised when Crossref cannot be reached or returns a transient/invalid response."""


class CrossrefNotFoundError(Exception):
    """Raised when Crossref returns HTTP 404 for a DOI."""


@dataclass
class VerificationResult:
    index: int
    raw_reference: str
    status: str
    source: str  # "doi", "search", "none"
    extracted_doi: str | None = None
    matched_doi: str | None = None
    title: str | None = None
    first_author: str | None = None
    year: int | None = None
    venue: str | None = None
    volume: str | None = None
    issue: str | None = None
    pages: str | None = None
    mismatches: list[str] = field(default_factory=list)
    notices: list[str] = field(default_factory=list)
    match_reasons: list[str] = field(default_factory=list)
    error: str | None = None


def normalize_text(value: str | None) -> str:
    """Normalize text for fuzzy comparison (strip accents and punctuation)."""
    if not value:
        return ""
    nfkd = unicodedata.normalize("NFKD", value)
    ascii_ish = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return re.sub(r"[^\w]+", " ", ascii_ish.lower()).strip()


def similarity(a: str | None, b: str | None) -> float:
    na, nb = normalize_text(a), normalize_text(b)
    if not na or not nb:
        return 0.0
    return SequenceMatcher(None, na, nb).ratio()


def extract_doi(ref: str) -> str | None:
    """Safely extract a DOI from a reference string, trimming trailing punctuation."""
    match = DOI_RE.search(ref)
    if not match:
        return None
    doi = match.group(1).strip()
    # Strip trailing sentence punctuation
    while doi and doi[-1] in ".,;:\"'":
        doi = doi[:-1]
    # Strip unmatched trailing ')' or ']'
    while doi.endswith(")") and doi.count(")") > doi.count("("):
        doi = doi[:-1]
    while doi.endswith("]") and doi.count("]") > doi.count("["):
        doi = doi[:-1]
    while doi.endswith(">") and doi.count(">") > doi.count("<"):
        doi = doi[:-1]
    while doi and doi[-1] in ".,;:\"'":
        doi = doi[:-1]
    if not re.match(r"^10\.\d{4,9}/\S+$", doi):
        return None
    return doi


def fetch_crossref_json(
    url: str,
    timeout: float = 20.0,
    max_retries: int = 2,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> dict[str, Any]:
    """Fetch JSON message from Crossref with timeout and 429/5xx retry handling."""
    attempt = 0
    while True:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                payload = json.load(resp)
                if not isinstance(payload, dict) or not isinstance(payload.get("message"), dict):
                    raise CrossrefNetworkError("Unexpected Crossref JSON structure")
                return payload["message"]
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                raise CrossrefNotFoundError(f"HTTP 404 for {url}") from exc
            if exc.code in (429, 500, 502, 503, 504) and attempt < max_retries:
                retry_after = exc.headers.get("Retry-After") if exc.headers else None
                delay = float(retry_after) if retry_after and retry_after.isdigit() else (1.5 * (2**attempt))
                sleep_fn(min(delay, 10.0))
                attempt += 1
                continue
            raise CrossrefNetworkError(f"HTTP {exc.code}: {exc.reason}") from exc
        except (urllib.error.URLError, TimeoutError, socket.timeout, json.JSONDecodeError) as exc:
            if attempt < max_retries:
                sleep_fn(1.0 * (2**attempt))
                attempt += 1
                continue
            raise CrossrefNetworkError(f"{type(exc).__name__}: {exc}") from exc


def _extract_year(work: dict[str, Any]) -> int | None:
    for key in ("issued", "published-print", "published-online", "created"):
        parts = ((work.get(key) or {}).get("date-parts") or [[]])[0]
        if parts and isinstance(parts[0], int):
            return parts[0]
    return None


def _classify_update_notices(work: dict[str, Any], title: str) -> tuple[list[str], bool]:
    """Distinguish retractions, expressions of concern, and corrections."""
    notices: list[str] = []
    requires_review = False

    if title.lower().startswith("retracted") or "[retracted]" in title.lower():
        notices.append("RETRACTION: title indicates retracted article")
        requires_review = True

    for field_name in ("updated-by", "update-to"):
        items = work.get(field_name) or []
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict):
                continue
            utype = str(item.get("type") or "").lower()
            label = str(item.get("label") or "").lower()
            combined = f"{utype} {label}".strip()
            doi_ref = item.get("DOI") or ""
            suffix = f" (related DOI: {doi_ref})" if doi_ref else ""

            if any(k in combined for k in ("retract", "withdraw")):
                notices.append(f"RETRACTION ({field_name}: {utype or label}){suffix}")
                requires_review = True
            elif "concern" in combined:
                notices.append(f"EXPRESSION_OF_CONCERN ({field_name}: {utype or label}){suffix}")
                requires_review = True
            elif any(k in combined for k in ("correct", "errat", "corrigend", "addend", "clarif")):
                notices.append(f"CORRECTION_OR_UPDATE ({field_name}: {utype or label}){suffix}")
                requires_review = True
            else:
                notices.append(f"UPDATE_NOTICE ({field_name}: {utype or label or 'unspecified'}){suffix}")
                requires_review = True

    return notices, requires_review


def _page_range_patterns(page_str: str) -> list[str]:
    """Return regex patterns matching a full or abbreviated page range (e.g. 101-110 or 101-10)."""
    norm = re.sub(r"[–—−]", "-", page_str.strip())
    parts = [p.strip() for p in norm.split("-", 1)]
    if len(parts) != 2 or not parts[0] or not parts[1]:
        return [rf"\b{re.escape(norm)}\b"]
    start, end = parts
    end_variants = [re.escape(end)]
    if start.isdigit() and end.isdigit() and len(start) == len(end):
        for i in range(1, len(end)):
            if start[:i] == end[:i]:
                end_variants.append(re.escape(end[i:]))
    end_group = "|".join(dict.fromkeys(end_variants))
    return [rf"\b{re.escape(start)}\s*-\s*(?:{end_group})\b"]


def _compare_metadata(ref: str, work: dict[str, Any]) -> tuple[list[str], float, bool]:
    """Compare available Crossref metadata fields against the raw reference string."""
    mismatches: list[str] = []
    ref_norm = normalize_text(ref)

    title = (work.get("title") or [""])[0] or ""
    title_norm = normalize_text(title)
    title_in_ref = bool(title_norm and title_norm in ref_norm)
    title_sim = 1.0 if title_in_ref else similarity(title, ref)
    if title_norm and not title_in_ref:
        words = title_norm.split()
        if len(words) >= 4:
            prefix = " ".join(words[: min(8, len(words))])
            if prefix not in ref_norm and title_sim < 0.45:
                mismatches.append(f'title differs (Crossref: "{title}")')
        elif title_sim < 0.5:
            mismatches.append(f'title differs (Crossref: "{title}")')

    authors = work.get("author") or []
    author_families = [
        str(a.get("family") or "").strip()
        for a in authors
        if isinstance(a, dict) and str(a.get("family") or "").strip()
    ]
    authors_incomplete = False
    if not author_families:
        authors_incomplete = True
    else:
        first_author = author_families[0]
        if normalize_text(first_author) not in ref_norm:
            mismatches.append(f'first author "{first_author}" not found in reference')
        has_et_al = bool(re.search(r"\b(?:et\s+al\.?|та\s+ін\.?|і\s+др\.?)", ref, re.IGNORECASE))
        if len(author_families) > 1:
            if has_et_al:
                authors_incomplete = True
            else:
                for coauthor in author_families[1:]:
                    if normalize_text(coauthor) not in ref_norm:
                        mismatches.append(f'co-author "{coauthor}" not found in reference')

    ref_no_doi_url = URL_RE.sub(" ", DOI_RE.sub(" ", ref))

    year = _extract_year(work)
    if year is not None and str(year) not in ref_no_doi_url:
        mismatches.append(f"year {year} not found in reference")

    venue = (work.get("container-title") or [""])[0] or ""
    short_venue = (work.get("short-container-title") or [""])[0] or ""
    if venue:
        v_tokens = [t for t in normalize_text(venue).split() if len(t) > 2]
        sv_tokens = [t for t in normalize_text(short_venue).split() if len(t) > 2]
        has_venue = any(t in ref_norm for t in v_tokens) or any(t in ref_norm for t in sv_tokens)
        if not has_venue and len(v_tokens) > 0:
            mismatches.append(f'venue "{venue}" not matched in reference')

    # Field-scoped volume & issue extraction
    vol_pattern = r"(?:\bvol\.?\s*|\bvolume\s+|\bтом\s+|\bт\.?\s*)([A-Za-z0-9]+)"
    iss_pattern = r"(?:\bno\.?\s*|\bissue\s+|\biss\.?\s*|№\s*|\bвип\.?\s*)([A-Za-z0-9\-]+)"
    compact_vi = re.findall(r"\b(\d+)\s*\(\s*([A-Za-z0-9\-]+)\s*\)", ref_no_doi_url)

    extracted_vols = re.findall(vol_pattern, ref_no_doi_url, re.IGNORECASE) + [v for v, _ in compact_vi]
    extracted_issues = re.findall(iss_pattern, ref_no_doi_url, re.IGNORECASE) + [i for _, i in compact_vi]

    volume = work.get("volume")
    if volume:
        vol_str = str(volume)
        if extracted_vols:
            if vol_str not in extracted_vols:
                mismatches.append(f"volume {volume} does not match extracted volume(s) {extracted_vols}")
        else:
            ref_without_issues = re.sub(iss_pattern, " ", ref_no_doi_url, flags=re.IGNORECASE)
            if not re.search(rf"\b{re.escape(vol_str)}\b", ref_without_issues):
                mismatches.append(f"volume {volume} not found in reference")

    issue = work.get("issue")
    if issue:
        iss_str = str(issue)
        if extracted_issues:
            if iss_str not in extracted_issues:
                mismatches.append(f"issue {issue} does not match extracted issue(s) {extracted_issues}")
        else:
            ref_without_vols = re.sub(vol_pattern, " ", ref_no_doi_url, flags=re.IGNORECASE)
            if not re.search(rf"\b{re.escape(iss_str)}\b", ref_without_vols):
                mismatches.append(f"issue {issue} not found in reference")

    pages = work.get("page") or work.get("article-number")
    if pages:
        page_str = str(pages)
        ref_pages_norm = re.sub(r"[–—−]", "-", ref_no_doi_url)
        patterns = _page_range_patterns(page_str)
        if not any(re.search(pat, ref_pages_norm) for pat in patterns):
            mismatches.append(f"pages/article '{page_str}' not found in reference")

    return mismatches, (1.0 if title_in_ref else title_sim), authors_incomplete


@dataclass
class _CandidateEvaluation:
    work: dict[str, Any]
    score: float
    title_score: float
    first_author_matched: bool
    year_matched: bool
    venue_matched: bool
    missing_core_metadata: bool
    mismatches: list[str]
    authors_incomplete: bool
    reasons: list[str]


def _score_candidate(ref: str, work: dict[str, Any]) -> _CandidateEvaluation:
    """Score a Crossref candidate work against a raw reference string."""
    ref_no_doi_url = URL_RE.sub(" ", DOI_RE.sub(" ", ref))
    ref_norm = normalize_text(ref_no_doi_url)
    ref_words = set(ref_norm.split())

    title = (work.get("title") or [""])[0] or ""
    title_norm = normalize_text(title)
    reasons: list[str] = []

    if title_norm and title_norm in ref_norm:
        title_score = 1.0
        reasons.append("exact title match")
    elif title_norm:
        title_words = [w for w in title_norm.split() if len(w) > 2] or title_norm.split()
        token_recall = (
            sum(1 for w in title_words if w in ref_words) / len(title_words)
            if title_words
            else 0.0
        )
        seq_sim = similarity(title, ref_no_doi_url)
        title_score = max(seq_sim, token_recall * 0.90)
        if title_score >= 0.45:
            reasons.append(f"title similarity {title_score:.2f}")
    else:
        title_score = 0.0

    authors = work.get("author") or []
    author_families = [
        str(a.get("family") or "").strip()
        for a in authors
        if isinstance(a, dict) and str(a.get("family") or "").strip()
    ]
    if author_families:
        first_author_matched = normalize_text(author_families[0]) in ref_norm
        matched_count = sum(1 for fam in author_families if normalize_text(fam) in ref_norm)
        author_ratio = matched_count / len(author_families)
        author_score = (0.7 if first_author_matched else 0.0) + (0.3 * author_ratio)
        if first_author_matched:
            reasons.append(f"first author '{author_families[0]}' matched")
    else:
        first_author_matched = False
        author_score = 0.0

    year = _extract_year(work)
    ref_years = set(re.findall(r"\b(?:19|20)\d{2}\b", ref_no_doi_url))
    year_matched = False
    if year is not None:
        if str(year) in ref_years:
            year_score = 1.0
            year_matched = True
            reasons.append(f"year {year} matched")
        elif ref_years:
            year_score = -0.5
        else:
            year_score = 0.0
    else:
        year_score = 0.0

    venue = (work.get("container-title") or [""])[0] or ""
    short_venue = (work.get("short-container-title") or [""])[0] or ""
    v_tokens = [t for t in normalize_text(venue).split() if len(t) > 2]
    sv_tokens = [t for t in normalize_text(short_venue).split() if len(t) > 2]
    venue_matched = False
    if v_tokens or sv_tokens:
        v_ratio = sum(1 for t in v_tokens if t in ref_words) / len(v_tokens) if v_tokens else 0.0
        sv_ratio = sum(1 for t in sv_tokens if t in ref_words) / len(sv_tokens) if sv_tokens else 0.0
        venue_score = max(v_ratio, sv_ratio)
        if venue_score >= 0.4:
            venue_matched = True
            reasons.append(f"venue matched ({venue or short_venue})")
    else:
        venue_score = 0.0

    mismatches, _, authors_incomplete = _compare_metadata(ref, work)
    missing_core_metadata = not title_norm or not author_families or year is None

    score = (
        0.45 * title_score
        + 0.30 * author_score
        + 0.15 * year_score
        + 0.10 * venue_score
        - 0.02 * len(mismatches)
    )
    if work.get("DOI") and reasons:
        reasons.append(f"candidate DOI {work['DOI']}")

    return _CandidateEvaluation(
        work=work,
        score=score,
        title_score=title_score,
        first_author_matched=first_author_matched,
        year_matched=year_matched,
        venue_matched=venue_matched,
        missing_core_metadata=missing_core_metadata,
        mismatches=mismatches,
        authors_incomplete=authors_incomplete,
        reasons=reasons,
    )


def _select_best_candidate(
    ref: str, items: list[dict[str, Any]]
) -> tuple[_CandidateEvaluation | None, bool]:
    """Evaluate and rank all Crossref candidates; return (best_or_none, is_ambiguous)."""
    if not items:
        return None, False
    ranked = sorted(
        (_score_candidate(ref, item) for item in items if isinstance(item, dict)),
        key=lambda c: c.score,
        reverse=True,
    )
    if not ranked:
        return None, False
    best = ranked[0]
    # Reject clearly unrelated top candidates
    if best.score < 0.40:
        return None, False
    if best.title_score < 0.45 and not (best.first_author_matched and best.title_score >= 0.35):
        return None, False
    is_ambiguous = (
        len(ranked) > 1
        and ranked[1].score >= 0.45
        and (best.score - ranked[1].score) < 0.08
    )
    return best, is_ambiguous


def verify_reference(
    index: int,
    ref: str,
    fetcher: Callable[[str], dict[str, Any]] = fetch_crossref_json,
) -> VerificationResult:
    """Verify a single reference string using Crossref."""
    extracted_doi = extract_doi(ref)
    source = "none"
    work: dict[str, Any] | None = None
    best_eval: _CandidateEvaluation | None = None
    is_ambiguous = False
    search_item_count = 0

    if extracted_doi:
        doi_url = f"{CROSSREF_BASE}/{urllib.parse.quote(extracted_doi, safe='')}"
        try:
            work = fetcher(doi_url)
            source = "doi"
        except CrossrefNotFoundError:
            # DOI not found: try bibliographic search to check if work exists with a different DOI
            q = urllib.parse.quote(ref[:300])
            search_url = f"{CROSSREF_BASE}?rows=3&query.bibliographic={q}"
            try:
                msg = fetcher(search_url)
                items = msg.get("items") or []
            except CrossrefNetworkError as exc:
                return VerificationResult(
                    index=index,
                    raw_reference=ref,
                    status=STATUS_NETWORK_ERROR,
                    source="doi",
                    extracted_doi=extracted_doi,
                    error=str(exc),
                )
            best_eval, _ = _select_best_candidate(ref, items)
            if best_eval is not None and best_eval.title_score >= 0.55 and len(best_eval.mismatches) <= 2:
                best = best_eval.work
                return VerificationResult(
                    index=index,
                    raw_reference=ref,
                    status=STATUS_DOI_MISMATCH,
                    source="search",
                    extracted_doi=extracted_doi,
                    matched_doi=best.get("DOI"),
                    title=(best.get("title") or [None])[0],
                    first_author=(best.get("author") or [{}])[0].get("family"),
                    year=_extract_year(best),
                    venue=(best.get("container-title") or [None])[0],
                    volume=best.get("volume"),
                    issue=best.get("issue"),
                    pages=best.get("page") or best.get("article-number"),
                    mismatches=[f"DOI {extracted_doi} returned 404; possible DOI is {best.get('DOI')}"]
                    + best_eval.mismatches,
                    match_reasons=best_eval.reasons,
                )
            return VerificationResult(
                index=index,
                raw_reference=ref,
                status=STATUS_NOT_FOUND,
                source="doi",
                extracted_doi=extracted_doi,
                mismatches=[f"DOI {extracted_doi} not found in Crossref"],
            )
        except CrossrefNetworkError as exc:
            return VerificationResult(
                index=index,
                raw_reference=ref,
                status=STATUS_NETWORK_ERROR,
                source="doi",
                extracted_doi=extracted_doi,
                error=str(exc),
            )
    else:
        # No DOI present: check if it's a standard/datasheet/URL-only reference
        if STD_HINT_RE.search(ref) or (URL_RE.search(ref) and not re.search(r"\b(?:19|20)\d{2}\b", ref)):
            return VerificationResult(
                index=index,
                raw_reference=ref,
                status=STATUS_UNVERIFIABLE,
                source="none",
                notices=["No DOI; appears to be a standard, datasheet, or web resource — verify URL/edition manually"],
            )

        q = urllib.parse.quote(ref[:300])
        search_url = f"{CROSSREF_BASE}?rows=3&query.bibliographic={q}"
        try:
            msg = fetcher(search_url)
            items = msg.get("items") or []
            search_item_count = len(items)
            source = "search"
            best_eval, is_ambiguous = _select_best_candidate(ref, items)
            work = best_eval.work if best_eval is not None else None
        except CrossrefNetworkError as exc:
            return VerificationResult(
                index=index,
                raw_reference=ref,
                status=STATUS_NETWORK_ERROR,
                source="search",
                error=str(exc),
            )

    if not work:
        status = STATUS_UNVERIFIABLE if (URL_RE.search(ref) or STD_HINT_RE.search(ref)) else STATUS_NOT_FOUND
        notice_msg = (
            f"No sufficiently close Crossref match found among {search_item_count} candidate(s)"
            if search_item_count > 0
            else "No Crossref match found"
        )
        return VerificationResult(
            index=index,
            raw_reference=ref,
            status=status,
            source=source,
            notices=[notice_msg],
        )

    title = (work.get("title") or [""])[0] or ""
    authors = work.get("author") or []
    first_author = authors[0].get("family") if authors and isinstance(authors[0], dict) else None
    year = _extract_year(work)
    venue = (work.get("container-title") or [None])[0]
    volume = work.get("volume")
    issue = work.get("issue")
    pages = work.get("page") or work.get("article-number")
    matched_doi = work.get("DOI")

    if best_eval is not None:
        mismatches = list(best_eval.mismatches)
        title_score = best_eval.title_score
        authors_incomplete = best_eval.authors_incomplete
        match_reasons = list(best_eval.reasons)
    else:
        mismatches, title_score, authors_incomplete = _compare_metadata(ref, work)
        match_reasons = [f"DOI {extracted_doi} resolved directly"] if extracted_doi else []

    notices, notice_requires_review = _classify_update_notices(work, title)
    if authors_incomplete:
        notices.append("Author list comparison incomplete (missing Crossref authors or 'et al.'); verify authors manually")

    if source == "doi":
        # Check if DOI resolves to a completely different work
        has_title_mismatch = any(m.startswith("title differs") for m in mismatches)
        has_author_mismatch = any(m.startswith("first author") for m in mismatches)
        if has_title_mismatch and has_author_mismatch:
            status = STATUS_DOI_MISMATCH
        elif notice_requires_review or (authors_incomplete and not mismatches):
            status = STATUS_NEEDS_MANUAL_REVIEW
        elif mismatches:
            status = STATUS_METADATA_MISMATCH
        else:
            status = STATUS_VERIFIED
    else:
        # Never treat a bibliographic search result without a DOI as VERIFIED
        assert best_eval is not None
        uncertain = (
            is_ambiguous
            or best_eval.missing_core_metadata
            or best_eval.score < 0.65
            or (not best_eval.first_author_matched and title_score < 0.85)
        )
        if notice_requires_review:
            status = STATUS_NEEDS_MANUAL_REVIEW
        elif uncertain:
            status = STATUS_NEEDS_MANUAL_REVIEW
            reason_note = "ambiguous/close candidates" if is_ambiguous else "incomplete or moderate candidate match"
            notices.append(f"Uncertain Crossref search match ({reason_note}); verify manually")
        elif mismatches:
            status = STATUS_METADATA_MISMATCH
            notices.append("Matched via bibliographic search without DOI; verify manually")
        else:
            status = STATUS_NEEDS_MANUAL_REVIEW
            notices.append("Strong metadata match via bibliographic search (no DOI in reference); confirm manually")

    return VerificationResult(
        index=index,
        raw_reference=ref,
        status=status,
        source=source,
        extracted_doi=extracted_doi,
        matched_doi=matched_doi,
        title=title or None,
        first_author=first_author,
        year=year,
        venue=venue,
        volume=volume,
        issue=issue,
        pages=pages,
        mismatches=mismatches,
        notices=notices,
        match_reasons=match_reasons,
    )


def verify_file(
    path: Path,
    delay: float = 0.2,
    fetcher: Callable[[str], dict[str, Any]] = fetch_crossref_json,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> list[VerificationResult]:
    results: list[VerificationResult] = []
    lines = path.read_text(encoding="utf-8").splitlines()
    for idx, raw_line in enumerate(lines, 1):
        ref = raw_line.strip()
        if not ref:
            continue
        results.append(verify_reference(idx, ref, fetcher=fetcher))
        if delay > 0:
            sleep_fn(delay)
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verify bibliographic references against the Crossref REST API.",
        epilog=(
            "Requires outbound network access to api.crossref.org. "
            "Exit codes: 0 = all verified or unverifiable/manual-review only, "
            "1 = mismatches/not-found/network errors detected, 2 = usage/input error."
        ),
    )
    parser.add_argument(
        "path",
        help="Path to UTF-8 text file containing one reference per line (strip leading numbers).",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0.2,
        help="Polite delay in seconds between Crossref API requests (default: 0.2).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Output structured JSON instead of human-readable text.",
    )
    args = parser.parse_args(argv)

    file_path = Path(args.path)
    if not file_path.is_file():
        print(f"ERROR: File not found: {file_path}", file=sys.stderr)
        return 2

    try:
        results = verify_file(file_path, delay=args.delay)
    except (OSError, UnicodeDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if args.as_json:
        print(json.dumps([asdict(r) for r in results], ensure_ascii=False, indent=2))
    else:
        for r in results:
            meta = f"{r.first_author or '?'} {r.year or '?'}. {r.title or '?'} // {r.venue or '?'}"
            if r.volume or r.issue or r.pages:
                meta += f" {r.volume or ''}({r.issue or ''}) {r.pages or ''}".strip()
            if r.matched_doi:
                meta += f" doi:{r.matched_doi}"
            print(f"[{r.index}] {r.status} via {r.source}: {meta}")
            if r.match_reasons:
                print(f"      - REASONS: {'; '.join(r.match_reasons)}")
            for m in r.mismatches:
                print(f"      - MISMATCH: {m}")
            for n in r.notices:
                print(f"      - NOTICE: {n}")
            if r.error:
                print(f"      - ERROR: {r.error}")

    bad_statuses = {
        STATUS_METADATA_MISMATCH,
        STATUS_DOI_MISMATCH,
        STATUS_NOT_FOUND,
        STATUS_NETWORK_ERROR,
    }
    return 1 if any(r.status in bad_statuses for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
