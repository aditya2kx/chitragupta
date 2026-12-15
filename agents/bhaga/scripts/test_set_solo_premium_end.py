"""Unit tests for set_solo_premium_end — no BigQuery."""
from __future__ import annotations

import contextlib
import io
import unittest
from unittest import mock

from agents.bhaga.scripts import set_solo_premium_end as S


class ApplyEndDateTests(unittest.TestCase):
    def run_main(self, argv, current=None):
        with mock.patch.object(S, "get_config", return_value=current) as get, \
             mock.patch.object(S, "set_config") as put, \
             contextlib.redirect_stdout(io.StringIO()):
            S.main(argv)
        return get, put

    def test_sets_date_for_both_stores_and_keeps_previous_in_notes(self):
        _, put = self.run_main(["2027-01-04"], current="2027-03-01")
        self.assertEqual([c.args[:3] for c in put.call_args_list],
                         [("palmetto", S.KEY, "2027-01-04"), ("houston", S.KEY, "2027-01-04")])
        self.assertIn("was 2027-03-01", put.call_args.kwargs["notes"])

    def test_clear_writes_blank_for_one_store(self):
        _, put = self.run_main(["clear", "--store", "houston"])
        put.assert_called_once()
        self.assertEqual(put.call_args.args[:3], ("houston", S.KEY, ""))
        self.assertIn("was open-ended", put.call_args.kwargs["notes"])

    def test_rejects_an_invalid_date_before_writing(self):
        with mock.patch.object(S, "set_config") as put, self.assertRaises(ValueError):
            S.apply_end_date("palmetto", "2027-02-30", "t")
        put.assert_not_called()


if __name__ == "__main__":
    unittest.main()
