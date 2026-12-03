"""Unit tests for skills/manuscript-checker/scripts/check_citations.py."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import check_citations as cc  # noqa: E402


class TestCheckCitations(unittest.TestCase):
    def test_valid_appearance_order_and_ranges(self) -> None:
        text = (
            "Introduction\n"
            "First claim [1], second [2, 3], range [4-6].\n"
            "Array indexing arr[0] and data[99] must be ignored.\n\n"
            "References\n"
            "[1] Alpha A. 2020.\n"
            "[2] Beta B. 2021.\n"
            "[3] Gamma C. 2022.\n"
            "[4] Delta D. 2023.\n"
            "[5] Epsilon E. 2024.\n"
            "[6] Zeta F. 2025.\n"
        )
        res = cc.analyze_manuscript(text, style="appearance")
        self.assertEqual(res["issues"], [])
        self.assertEqual(res["first_appearance_order"], [1, 2, 3, 4, 5, 6])

    def test_descending_range_reported_as_error(self) -> None:
        text = (
            "Body text with bad range [5-3] and [1, 2].\n\n"
            "References\n"
            "[1] A.\n[2] B.\n[3] C.\n[4] D.\n[5] E.\n"
        )
        res = cc.analyze_manuscript(text, style="appearance")
        codes = [i["code"] for i in res["issues"]]
        self.assertIn("INVALID_CITATION_RANGE", codes)
        range_issue = next(i for i in res["issues"] if i["code"] == "INVALID_CITATION_RANGE")
        self.assertEqual(range_issue["line"], 1)
        self.assertIn("descending", range_issue["message"])

    def test_duplicate_bibliography_entries_detected(self) -> None:
        text = (
            "Text cites [1] and [2].\n\n"
            "References\n"
            "[1] First entry.\n"
            "[1] Duplicate entry.\n"
            "[2] Second entry.\n"
        )
        res = cc.analyze_manuscript(text, style="appearance")
        self.assertEqual(res["duplicate_numbers"], [1])
        codes = [i["code"] for i in res["issues"]]
        self.assertIn("DUPLICATE_REF_NUMBER", codes)

    def test_uncited_and_missing_and_gaps(self) -> None:
        text = (
            "Text cites [1] and [4].\n\n"
            "References\n"
            "[1] One.\n"
            "[3] Three (uncited, and [2] is missing).\n"
        )
        res = cc.analyze_manuscript(text, style="appearance")
        codes = {i["code"] for i in res["issues"]}
        self.assertIn("MISSING_REF_ENTRY", codes)
        self.assertIn("UNCITED_REF_ENTRY", codes)
        self.assertIn("NUMBERING_GAP", codes)
        self.assertIn("APPEARANCE_ORDER", codes)

    def test_alphabetical_style(self) -> None:
        text = (
            "Body cites [2] before [1].\n\n"
            "References\n"
            "[1] Adams, A. 2020.\n"
            "[2] Brown, B. 2021.\n"
        )
        res = cc.analyze_manuscript(text, style="alpha")
        self.assertEqual(res["issues"], [])

        bad_alpha = (
            "Body cites [1] and [2].\n\n"
            "References\n"
            "[1] Zebra, Z. 2020.\n"
            "[2] Adams, A. 2021.\n"
        )
        res_bad = cc.analyze_manuscript(bad_alpha, style="alpha")
        self.assertIn("ALPHA_ORDER", [i["code"] for i in res_bad["issues"]])

        initials_alpha = (
            "Body cites [1] and [2].\n\n"
            "References\n"
            "[1] Z. Adams. 2020.\n"
            "[2] A. Brown. 2021.\n"
        )
        res_initials = cc.analyze_manuscript(initials_alpha, style="alpha")
        self.assertEqual(res_initials["issues"], [])

    def test_large_gap_compact_range(self) -> None:
        text = (
            "Body cites [1000000000].\n\n"
            "References\n"
            "[1000000000] Huge label.\n"
        )
        res = cc.analyze_manuscript(text, style="appearance")
        gap_issue = next(i for i in res["issues"] if i["code"] == "NUMBERING_GAP")
        self.assertIn("[1]-[999999999]", gap_issue["message"])

    def test_missing_heading_raises(self) -> None:
        with self.assertRaises(ValueError):
            cc.analyze_manuscript("No references section here [1].")

    def test_malformed_numeric_citations_reported_without_array_false_positives(self) -> None:
        text = (
            "Text has malformed [1,,2], [1-], and [3;], plus valid [4].\n"
            "Code array indexing arr[1] and data[99] and separator [---] must be ignored.\n\n"
            "References\n"
            "[1] A.\n[2] B.\n[3] C.\n[4] D.\n"
        )
        res = cc.analyze_manuscript(text, style="appearance")
        malformed = [i for i in res["issues"] if i["code"] == "MALFORMED_CITATION"]
        self.assertEqual(len(malformed), 3)
        messages = " ".join(i["message"] for i in malformed)
        self.assertIn("[1,,2]", messages)
        self.assertIn("[1-]", messages)
        self.assertIn("[3;]", messages)
        # Valid numbers from [1,,2], [3;], and [4] are still tracked
        self.assertEqual(res["cited_count"], 4)


if __name__ == "__main__":
    unittest.main()
