import base64
import json
import unittest

from agents.bhaga.scripts.adp_explore import _money, add_rate_outcome, decode_steps, rate_cards, refused


def b64(steps) -> str:
    return base64.urlsafe_b64encode(json.dumps(steps).encode()).decode().rstrip("=")


class TestAdpExplore(unittest.TestCase):
    def test_steps_round_trip_without_padding_or_commas(self):
        steps = [{"profile": "Cruz, Abril"}, {"try_click": "Add Pay Rate"}]
        token = b64(steps)
        self.assertNotIn(",", token)
        self.assertEqual(decode_steps(token), steps)

    def test_a_step_must_be_one_key(self):
        with self.assertRaises(ValueError):
            decode_steps(b64([{"click": "A", "wait": 1}]))

    def test_saving_controls_are_refused(self):
        for label in ("Save", "Save & close", "Submit", "Approve payroll", "Delete", "Done", "Yes"):
            self.assertTrue(refused(label), label)

    def test_navigation_is_allowed(self):
        for label in ("Add Pay Rate", "Company", "Payroll info", "Earnings", "Settings"):
            self.assertFalse(refused(label), label)


class TestAddRate(unittest.TestCase):
    CRUZ = [{"rate_text": "$15.2500", "label": "Default rate", "date_text": "effective from 10/29/2026"}]

    def test_cards_parse_with_default_flag(self):
        cards = self.CRUZ + [{"rate_text": "$16.2500", "label": "", "date_text": ""}, {"rate_text": "", "label": ""}]
        self.assertEqual(rate_cards(cards), [(15.25, True), (16.25, False)])

    def test_added_beside_the_default_is_ok(self):
        before = rate_cards(self.CRUZ)
        self.assertEqual(add_rate_outcome(before, before + [(16.25, False)], 16.25), "ok")

    def test_a_new_rate_that_became_the_default_fails(self):
        before = rate_cards(self.CRUZ)
        self.assertEqual(add_rate_outcome(before, [(15.25, False), (16.25, True)], 16.25), "default_changed")

    def test_a_save_that_did_not_land_fails(self):
        before = rate_cards(self.CRUZ)
        self.assertEqual(add_rate_outcome(before, before, 16.25), "rate_missing")


if __name__ == "__main__":
    unittest.main()


class TestMoney(unittest.TestCase):
    def test_masked_value_parses(self):
        self.assertEqual(_money("$16.25"), 16.25)

    def test_empty_never_matches_a_rate(self):
        self.assertFalse(abs(_money("") - 16.25) < 0.005)
