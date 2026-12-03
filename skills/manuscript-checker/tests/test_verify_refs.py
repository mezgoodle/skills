"""Unit tests for skills/manuscript-checker/scripts/verify_refs.py (all Crossref calls mocked)."""

from __future__ import annotations

import io
import json
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import verify_refs as vr  # noqa: E402


SAMPLE_WORK = {
    "DOI": "10.1109/TIM.2023.1234567",
    "title": ["Precision Frequency Measurement Using Digital Signal Processing"],
    "author": [{"family": "Smith", "given": "John"}],
    "issued": {"date-parts": [[2023]]},
    "container-title": ["IEEE Transactions on Instrumentation and Measurement"],
    "short-container-title": ["IEEE Trans. Instrum. Meas."],
    "volume": "72",
    "issue": "4",
    "page": "101-110",
}


class TestVerifyRefs(unittest.TestCase):
    def test_doi_extraction(self) -> None:
        self.assertEqual(
            vr.extract_doi("See https://doi.org/10.1109/TIM.2023.1234567."),
            "10.1109/TIM.2023.1234567",
        )
        self.assertEqual(
            vr.extract_doi("(doi: 10.1002/(SICI)1097-0258(19980130)17:2<101::AID-SIM747>3.0.CO;2-K)."),
            "10.1002/(SICI)1097-0258(19980130)17:2<101::AID-SIM747>3.0.CO;2-K",
        )
        self.assertIsNone(vr.extract_doi("ISO/IEC 17025:2017 General requirements."))

    def test_valid_doi_and_correct_metadata(self) -> None:
        ref = (
            "J. Smith, Precision Frequency Measurement Using Digital Signal Processing, "
            "IEEE Trans. Instrum. Meas., vol. 72, no. 4, pp. 101-110, 2023, "
            "doi: 10.1109/TIM.2023.1234567."
        )
        res = vr.verify_reference(1, ref, fetcher=lambda _url: SAMPLE_WORK)
        self.assertEqual(res.status, vr.STATUS_VERIFIED)
        self.assertEqual(res.mismatches, [])

    def test_invalid_doi_not_found(self) -> None:
        def fake_fetcher(url: str) -> dict:
            if "query.bibliographic" in url:
                return {"items": []}
            raise vr.CrossrefNotFoundError("404")

        ref = "J. Smith, Nonexistent Paper, 2023, doi: 10.1109/FAKE.2023.0000000"
        res = vr.verify_reference(1, ref, fetcher=fake_fetcher)
        self.assertEqual(res.status, vr.STATUS_NOT_FOUND)

    def test_doi_resolves_to_wrong_paper(self) -> None:
        ref = "A. Doe, Completely Unrelated Topic on Quantum Optics, Nature, 2021, doi: 10.1109/TIM.2023.1234567"
        res = vr.verify_reference(1, ref, fetcher=lambda _url: SAMPLE_WORK)
        self.assertEqual(res.status, vr.STATUS_DOI_MISMATCH)

    def test_incorrect_title_author_year(self) -> None:
        ref_bad_year = (
            "J. Smith, Precision Frequency Measurement Using Digital Signal Processing, "
            "IEEE Trans. Instrum. Meas., vol. 72, no. 4, pp. 101-110, 2019, "
            "doi: 10.1109/TIM.2023.1234567."
        )
        res_y = vr.verify_reference(1, ref_bad_year, fetcher=lambda _url: SAMPLE_WORK)
        self.assertEqual(res_y.status, vr.STATUS_METADATA_MISMATCH)
        self.assertTrue(any("year 2023" in m for m in res_y.mismatches))

        ref_bad_author = (
            "J. Doe, Precision Frequency Measurement Using Digital Signal Processing, "
            "IEEE Trans. Instrum. Meas., vol. 72, no. 4, pp. 101-110, 2023, "
            "doi: 10.1109/TIM.2023.1234567."
        )
        res_a = vr.verify_reference(1, ref_bad_author, fetcher=lambda _url: SAMPLE_WORK)
        self.assertEqual(res_a.status, vr.STATUS_METADATA_MISMATCH)
        self.assertTrue(any('first author "Smith"' in m for m in res_a.mismatches))

    def test_standard_without_doi_is_unverifiable(self) -> None:
        ref = "ISO/IEC 17025:2017. General requirements for the competence of testing and calibration laboratories."
        res = vr.verify_reference(1, ref, fetcher=lambda _url: {})
        self.assertEqual(res.status, vr.STATUS_UNVERIFIABLE)

    def test_search_without_doi_never_auto_verified(self) -> None:
        ref = (
            "J. Smith, Precision Frequency Measurement Using Digital Signal Processing, "
            "IEEE Trans. Instrum. Meas., vol. 72, no. 4, pp. 101-110, 2023."
        )
        res = vr.verify_reference(1, ref, fetcher=lambda _url: {"items": [SAMPLE_WORK]})
        self.assertEqual(res.status, vr.STATUS_NEEDS_MANUAL_REVIEW)

    def test_correction_vs_retraction_notices(self) -> None:
        corrected = dict(SAMPLE_WORK)
        corrected["updated-by"] = [{"type": "correction", "DOI": "10.1109/TIM.2024.999"}]
        ref = (
            "J. Smith, Precision Frequency Measurement Using Digital Signal Processing, "
            "IEEE Trans. Instrum. Meas., vol. 72, no. 4, pp. 101-110, 2023, "
            "doi: 10.1109/TIM.2023.1234567."
        )
        res_corr = vr.verify_reference(1, ref, fetcher=lambda _url: corrected)
        self.assertEqual(res_corr.status, vr.STATUS_NEEDS_MANUAL_REVIEW)
        self.assertTrue(any("CORRECTION_OR_UPDATE" in n for n in res_corr.notices))
        self.assertFalse(any("RETRACTION" in n for n in res_corr.notices))

        retracted = dict(SAMPLE_WORK)
        retracted["updated-by"] = [{"type": "retraction", "DOI": "10.1109/TIM.2024.888"}]
        res_ret = vr.verify_reference(1, ref, fetcher=lambda _url: retracted)
        self.assertEqual(res_ret.status, vr.STATUS_NEEDS_MANUAL_REVIEW)
        self.assertTrue(any("RETRACTION" in n for n in res_ret.notices))

    def test_coauthor_volume_issue_and_page_range_checks(self) -> None:
        multi_author = dict(SAMPLE_WORK)
        multi_author["author"] = [{"family": "Smith"}, {"family": "Doe"}]
        ref_wrong_coauthor = (
            "J. Smith and A. Roe, Precision Frequency Measurement Using Digital Signal Processing, "
            "IEEE Trans. Instrum. Meas., vol. 72, no. 4, pp. 101-110, 2023, "
            "doi: 10.1109/TIM.2023.1234567."
        )
        res_ca = vr.verify_reference(1, ref_wrong_coauthor, fetcher=lambda _url: multi_author)
        self.assertEqual(res_ca.status, vr.STATUS_METADATA_MISMATCH)
        self.assertTrue(any('co-author "Doe"' in m for m in res_ca.mismatches))

        ref_swapped_vi = (
            "J. Smith, Precision Frequency Measurement Using Digital Signal Processing, "
            "IEEE Trans. Instrum. Meas., vol. 4, no. 72, pp. 101-110, 2023, "
            "doi: 10.1109/TIM.2023.1234567."
        )
        res_vi = vr.verify_reference(1, ref_swapped_vi, fetcher=lambda _url: SAMPLE_WORK)
        self.assertEqual(res_vi.status, vr.STATUS_METADATA_MISMATCH)

        ref_bad_end_page = (
            "J. Smith, Precision Frequency Measurement Using Digital Signal Processing, "
            "IEEE Trans. Instrum. Meas., vol. 72, no. 4, pp. 101-999, 2023, "
            "doi: 10.1109/TIM.2023.1234567."
        )
        res_pg = vr.verify_reference(1, ref_bad_end_page, fetcher=lambda _url: SAMPLE_WORK)
        self.assertEqual(res_pg.status, vr.STATUS_METADATA_MISMATCH)

        ref_abbr_page = (
            "J. Smith, Precision Frequency Measurement Using Digital Signal Processing, "
            "IEEE Trans. Instrum. Meas., vol. 72, no. 4, pp. 101-10, 2023, "
            "doi: 10.1109/TIM.2023.1234567."
        )
        res_abbr = vr.verify_reference(1, ref_abbr_page, fetcher=lambda _url: SAMPLE_WORK)
        self.assertEqual(res_abbr.status, vr.STATUS_VERIFIED)

    def test_network_error_and_rate_limit_retry(self) -> None:
        def failing_fetcher(_url: str) -> dict:
            raise vr.CrossrefNetworkError("TimeoutError: timed out")

        res = vr.verify_reference(1, "J. Smith, Title, 2023, doi: 10.1109/TIM.2023.1234567", fetcher=failing_fetcher)
        self.assertEqual(res.status, vr.STATUS_NETWORK_ERROR)

        # Non-dict message in Crossref payload must raise CrossrefNetworkError
        class BadMsgResp:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return json.dumps({"message": ["bad"]}).encode("utf-8")

        with patch("urllib.request.urlopen", return_value=BadMsgResp()):
            with self.assertRaises(vr.CrossrefNetworkError):
                vr.fetch_crossref_json("https://api.crossref.org/works/x", max_retries=0)

        # Test HTTP 429 retry logic in fetch_crossref_json using mocked urlopen
        calls = {"n": 0}

        class FakeResp:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return json.dumps({"message": SAMPLE_WORK}).encode("utf-8")

        def fake_urlopen(_req, timeout=20.0):
            calls["n"] += 1
            if calls["n"] == 1:
                raise urllib.error.HTTPError(
                    url="https://api.crossref.org/works/x",
                    code=429,
                    msg="Too Many Requests",
                    hdrs={"Retry-After": "1"},
                    fp=io.BytesIO(b""),
                )
            return FakeResp()

        with patch("urllib.request.urlopen", side_effect=fake_urlopen):
            msg = vr.fetch_crossref_json("https://api.crossref.org/works/x", max_retries=2, sleep_fn=lambda _s: None)
            self.assertEqual(msg["DOI"], SAMPLE_WORK["DOI"])
            self.assertEqual(calls["n"], 2)

    def test_multiple_candidates_ranks_correct_below_wrong_first(self) -> None:
        wrong_first = {
            "DOI": "10.9999/WRONG.1",
            "title": ["Unrelated Quantum Computing Survey"],
            "author": [{"family": "Other"}],
            "issued": {"date-parts": [[2018]]},
            "container-title": ["Journal of Unrelated Studies"],
        }
        ref = (
            "J. Smith, Precision Frequency Measurement Using Digital Signal Processing, "
            "IEEE Trans. Instrum. Meas., vol. 72, no. 4, pp. 101-110, 2023."
        )
        res = vr.verify_reference(
            1,
            ref,
            fetcher=lambda _url: {"items": [wrong_first, SAMPLE_WORK]},
        )
        self.assertEqual(res.status, vr.STATUS_NEEDS_MANUAL_REVIEW)
        self.assertEqual(res.matched_doi, SAMPLE_WORK["DOI"])
        self.assertTrue(any("exact title match" in r for r in res.match_reasons))

    def test_unrelated_top_candidate_is_not_found_not_metadata_mismatch(self) -> None:
        unrelated = {
            "DOI": "10.9999/UNRELATED.1",
            "title": ["Completely Different Topic on Marine Biology"],
            "author": [{"family": "Ocean"}],
            "issued": {"date-parts": [[2010]]},
            "container-title": ["Marine Ecology"],
        }
        ref = "A. Researcher, Novel Neural Architecture for Signal Denoising, IEEE Access, 2024."
        res = vr.verify_reference(1, ref, fetcher=lambda _url: {"items": [unrelated]})
        self.assertEqual(res.status, vr.STATUS_NOT_FOUND)
        self.assertIsNone(res.matched_doi)

    def test_similar_title_different_authors_is_manual_review(self) -> None:
        other_author_work = {
            "DOI": "10.1109/OTHER.2023.1",
            "title": ["Precision Frequency Measurement Using Digital Signal Processing"],
            "author": [{"family": "Johnson"}],
            "issued": {"date-parts": [[2023]]},
            "container-title": ["IEEE Transactions on Instrumentation and Measurement"],
        }
        ref = (
            "J. Smith, Precision Frequency Measurement Using Digital Signal Processing, "
            "IEEE Trans. Instrum. Meas., 2023."
        )
        res = vr.verify_reference(1, ref, fetcher=lambda _url: {"items": [other_author_work]})
        self.assertEqual(res.status, vr.STATUS_NEEDS_MANUAL_REVIEW)

    def test_same_author_different_year_or_venue_ranking(self) -> None:
        cand_2021 = {
            "DOI": "10.1109/TIM.2021.111",
            "title": ["Precision Frequency Measurement Using Digital Signal Processing"],
            "author": [{"family": "Smith"}],
            "issued": {"date-parts": [[2021]]},
            "container-title": ["Sensors"],
        }
        cand_2023_right_venue = dict(SAMPLE_WORK)
        ref = (
            "J. Smith, Precision Frequency Measurement Using Digital Signal Processing, "
            "IEEE Trans. Instrum. Meas., vol. 72, no. 4, pp. 101-110, 2023."
        )
        res = vr.verify_reference(
            1,
            ref,
            fetcher=lambda _url: {"items": [cand_2021, cand_2023_right_venue]},
        )
        self.assertEqual(res.matched_doi, SAMPLE_WORK["DOI"])
        self.assertEqual(res.status, vr.STATUS_NEEDS_MANUAL_REVIEW)

        # Same title, different venue when only wrong venue exists
        res_diff_venue = vr.verify_reference(
            1,
            "J. Smith, Precision Frequency Measurement Using Digital Signal Processing, IEEE Trans. Instrum. Meas., 2021.",
            fetcher=lambda _url: {"items": [cand_2021]},
        )
        self.assertEqual(res_diff_venue.status, vr.STATUS_METADATA_MISMATCH)
        self.assertTrue(any("venue" in m for m in res_diff_venue.mismatches))

    def test_missing_metadata_and_uncertain_tie_return_manual_review(self) -> None:
        incomplete_work = {
            "DOI": "10.1109/INC.1",
            "title": ["Precision Frequency Measurement Using Digital Signal Processing"],
            # missing author and year
        }
        ref = "J. Smith, Precision Frequency Measurement Using Digital Signal Processing, 2023."
        res_inc = vr.verify_reference(1, ref, fetcher=lambda _url: {"items": [incomplete_work]})
        self.assertEqual(res_inc.status, vr.STATUS_NEEDS_MANUAL_REVIEW)

        # Close tie between two candidates
        cand_a = {
            "DOI": "10.1109/A.1",
            "title": ["Precision Frequency Measurement Using Digital Signal Processing"],
            "author": [{"family": "Smith"}],
            "issued": {"date-parts": [[2023]]},
            "container-title": ["Conference A"],
        }
        cand_b = {
            "DOI": "10.1109/B.2",
            "title": ["Precision Frequency Measurement Using Digital Signal Processing"],
            "author": [{"family": "Smith"}],
            "issued": {"date-parts": [[2023]]},
            "container-title": ["Conference B"],
        }
        res_tie = vr.verify_reference(1, ref, fetcher=lambda _url: {"items": [cand_a, cand_b]})
        self.assertEqual(res_tie.status, vr.STATUS_NEEDS_MANUAL_REVIEW)
        self.assertTrue(any("ambiguous" in n for n in res_tie.notices))

    def test_no_crossref_results_without_doi(self) -> None:
        res = vr.verify_reference(
            1,
            "A. Author, Unknown Local Paper, 2024.",
            fetcher=lambda _url: {"items": []},
        )
        self.assertEqual(res.status, vr.STATUS_NOT_FOUND)


if __name__ == "__main__":
    unittest.main()
