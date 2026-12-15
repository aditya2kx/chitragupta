import base64
import json
import unittest

from agents.bhaga.scripts.adp_explore import decode_steps, refused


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


if __name__ == "__main__":
    unittest.main()
