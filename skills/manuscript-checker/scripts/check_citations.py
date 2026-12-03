#!/usr/bin/env python3
"""Check in-text numeric citations against a manuscript's reference list.

Supports numeric citations ordered by first appearance (IEEE, Vancouver) and
alphabetically ordered numbered reference lists (e.g. IAPGOS/APA-numbered).
"""

from __future__ import annotations

import argparse
import bisect
import json
import re
import sys
import unicodedata
from dataclasses import asdict, dataclass
from pathlib import Path

REF_HEADING_RE = re.compile(
    r"^\s*(References|Bibliography|Література|Список літератури|Список використаних джерел)\s*$",
    re.MULTILINE | re.IGNORECASE,
)

REF_ENTRY_RE = re.compile(
    r"^\s*(?:\[(\d+)\]|(\d+)\.)\s+(.+?)(?=^\s*(?:\[\d+\]|\d+\.)\s+|\Z)",
    re.MULTILINE | re.DOTALL,
)

# Match bracketed numeric lists/ranges not immediately preceded by an identifier
# character (avoids false positives on code/array indexing like arr[1], x[0]).
CITATION_BRACKET_RE = re.compile(r"(?<![A-Za-z0-9_])\[([\d\s,;\-–—]+)\]")
RANGE_RE = re.compile(r"^(\d+)\s*[-–—]\s*(\d+)$")


@dataclass
class Issue:
    severity: str  # CRITICAL, MAJOR, MINOR
    code: str
    message: str
    line: int | None = None
    context: str | None = None


def _line_offsets(text: str) -> list[int]:
    offsets = [0]
    for idx, ch in enumerate(text):
        if ch == "\n":
            offsets.append(idx + 1)
    return offsets


def _pos_to_line(offsets: list[int], pos: int) -> int:
    return bisect.bisect_right(offsets, pos)


def _snippet(text: str, start: int, end: int, radius: int = 25) -> str:
    lo = max(0, start - radius)
    hi = min(len(text), end + radius)
    return " ".join(text[lo:hi].split())


def expand_bracket_inner(inner: str) -> tuple[list[int] | None, list[str]]:
    """Expand a bracket's inner text into citation numbers and syntax/range errors."""
    if not re.search(r"\d", inner):
        return None, []
    out: list[int] = []
    errors: list[str] = []
    parts = [p.strip() for p in re.split(r"[,;]", inner)]
    if any(p == "" for p in parts):
        errors.append("malformed citation syntax (empty item or trailing separator)")

    for part in parts:
        if not part:
            continue
        rm = RANGE_RE.match(part)
        if rm:
            a, b = int(rm.group(1)), int(rm.group(2))
            if a <= 0 or b <= 0:
                errors.append(f"non-positive citation number in range [{part}]")
                continue
            if a > b:
                errors.append(f"invalid descending citation range [{part}]")
                continue
            if b - a > 200:
                errors.append(f"suspiciously large citation range [{part}]")
                continue
            out.extend(range(a, b + 1))
        elif part.isdigit():
            n = int(part)
            if n <= 0:
                errors.append(f"non-positive citation number [{part}]")
                continue
            out.append(n)
        else:
            errors.append(f"malformed citation syntax '{part}'")

    return (out if out else None), errors


def analyze_manuscript(text: str, style: str = "appearance") -> dict:
    """Analyze manuscript text and return structured findings."""
    issues: list[Issue] = []
    offsets = _line_offsets(text)

    heading_match = REF_HEADING_RE.search(text)
    if not heading_match:
        raise ValueError(
            "Reference list heading not found. Expected a standalone line: "
            "References, Bibliography, Література, Список літератури, or "
            "Список використаних джерел."
        )

    body = text[: heading_match.start()]
    refs = text[heading_match.end() :]
    refs_base_offset = heading_match.end()

    entries: dict[int, str] = {}
    entry_lines: dict[int, int] = {}
    duplicate_numbers: list[int] = []

    for em in REF_ENTRY_RE.finditer(refs):
        n = int(em.group(1) or em.group(2))
        line_no = _pos_to_line(offsets, refs_base_offset + em.start())
        entry_text = " ".join(em.group(3).split())
        if n in entries:
            duplicate_numbers.append(n)
            issues.append(
                Issue(
                    severity="CRITICAL",
                    code="DUPLICATE_REF_NUMBER",
                    message=(
                        f"Duplicate bibliography number [{n}] "
                        f"(previously defined at line {entry_lines[n]}): "
                        f"{entry_text[:80]}"
                    ),
                    line=line_no,
                )
            )
        else:
            entries[n] = entry_text
            entry_lines[n] = line_no

    first_pos: dict[int, int] = {}
    first_line: dict[int, int] = {}
    first_context: dict[int, str] = {}
    order: list[int] = []

    for cm in CITATION_BRACKET_RE.finditer(body):
        inner = cm.group(1).strip()
        if not inner:
            continue
        nums, range_errors = expand_bracket_inner(inner)
        line_no = _pos_to_line(offsets, cm.start())
        ctx = _snippet(body, cm.start(), cm.end())

        for err in range_errors:
            code = "MALFORMED_CITATION" if err.startswith("malformed citation syntax") else "INVALID_CITATION_RANGE"
            issues.append(
                Issue(
                    severity="MAJOR",
                    code=code,
                    message=f"{err} in {cm.group(0)}",
                    line=line_no,
                    context=ctx,
                )
            )

        if nums is None or not nums:
            continue

        if nums != sorted(nums):
            issues.append(
                Issue(
                    severity="MINOR",
                    code="UNSORTED_BRACKET",
                    message=f"Numbers not ascending inside {cm.group(0)}",
                    line=line_no,
                    context=ctx,
                )
            )

        for n in nums:
            if n not in first_pos:
                first_pos[n] = cm.start()
                first_line[n] = line_no
                first_context[n] = ctx
                order.append(n)

    cited = set(first_pos)
    listed = set(entries)

    for n in sorted(cited - listed):
        issues.append(
            Issue(
                severity="CRITICAL",
                code="MISSING_REF_ENTRY",
                message=f"[{n}] cited in text but missing from reference list",
                line=first_line[n],
                context=first_context[n],
            )
        )

    for n in sorted(listed - cited):
        issues.append(
            Issue(
                severity="MAJOR",
                code="UNCITED_REF_ENTRY",
                message=f"[{n}] in reference list but never cited: {entries[n][:80]}",
                line=entry_lines[n],
            )
        )

    if listed:
        sorted_listed = sorted(listed)
        gap_parts: list[str] = []
        prev = 0
        for n in sorted_listed:
            if n > prev + 1:
                lo, hi = prev + 1, n - 1
                gap_parts.append(f"[{lo}]" if lo == hi else f"[{lo}]-[{hi}]")
            prev = n
        if gap_parts:
            missing_str = ", ".join(gap_parts)
            issues.append(
                Issue(
                    severity="MAJOR",
                    code="NUMBERING_GAP",
                    message=f"Reference list numbering has gaps; missing: {missing_str}",
                    line=_pos_to_line(offsets, heading_match.start()),
                )
            )

    if style == "appearance":
        expected = 1
        for n in order:
            if n != expected:
                issues.append(
                    Issue(
                        severity="MAJOR",
                        code="APPEARANCE_ORDER",
                        message=(
                            f"First citation of [{n}] appears where [{expected}] "
                            "was expected (order of first appearance)"
                        ),
                        line=first_line[n],
                        context=first_context[n],
                    )
                )
            expected = max(expected, n + 1)
    elif style == "alpha":
        def sort_key(s: str) -> str:
            # Strip leading author initials (e.g., "Z. Adams" or "J. R. Smith") so
            # both initials-first and surname-first entries sort by surname.
            without_initials = re.sub(
                r"^(?:[A-Za-zА-Яа-яІіЇїЄєҐґ]{1,2}\.\s*)+", "", s.strip()
            )
            s_norm = unicodedata.normalize("NFKD", without_initials or s)
            return re.sub(r"[^\w ]", "", s_norm).lower()

        sorted_nums = sorted(entries)
        for a, b in zip(sorted_nums, sorted_nums[1:]):
            if sort_key(entries[a]) > sort_key(entries[b]):
                issues.append(
                    Issue(
                        severity="MAJOR",
                        code="ALPHA_ORDER",
                        message=(
                            f'Reference list not alphabetical: [{a}] "{entries[a][:40]}" '
                            f'precedes [{b}] "{entries[b][:40]}"'
                        ),
                        line=entry_lines[a],
                    )
                )
    else:
        raise ValueError(f"Unsupported style: {style}")

    return {
        "style": style,
        "listed_count": len(listed),
        "cited_count": len(cited),
        "duplicate_numbers": sorted(set(duplicate_numbers)),
        "first_appearance_order": order,
        "issues": [asdict(i) for i in issues],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Check in-text numeric citations against a manuscript's reference list.",
        epilog=(
            "Exit codes: 0 = no CRITICAL/MAJOR issues (or no issues with --strict), "
            "1 = issues found, 2 = input/usage error."
        ),
    )
    parser.add_argument("path", help="Path to plain-text manuscript file (UTF-8).")
    parser.add_argument(
        "--style",
        choices=("appearance", "alpha"),
        default="appearance",
        help="Citation ordering style (default: appearance).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Output structured JSON instead of human-readable text.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Also exit with code 1 on MINOR issues.",
    )
    args = parser.parse_args(argv)

    file_path = Path(args.path)
    if not file_path.is_file():
        print(f"ERROR: File not found: {file_path}", file=sys.stderr)
        return 2

    try:
        text = file_path.read_text(encoding="utf-8")
        result = analyze_manuscript(text, style=args.style)
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if args.as_json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(
            f"Reference list entries: {result['listed_count']}; "
            f"distinct numbers cited: {result['cited_count']}"
        )
        for issue in result["issues"]:
            loc = f"line {issue['line']}" if issue["line"] is not None else "unknown"
            ctx = f" | context: {issue['context']}" if issue["context"] else ""
            print(f"{issue['severity']} [{issue['code']}] ({loc}): {issue['message']}{ctx}")
        print(f"First-appearance order: {result['first_appearance_order']}")

    severities = {i["severity"] for i in result["issues"]}
    if "CRITICAL" in severities or "MAJOR" in severities:
        return 1
    if args.strict and "MINOR" in severities:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
