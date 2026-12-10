import unittest

from scripts.eval import aggregate


class AggregateTests(unittest.TestCase):
    def test_reference_denominators(self):
        rows = (
            [{"initial_label": "new", "later_label": "old_reversion"}] * 3
            + [{"initial_label": "new", "later_label": "insufficient"}] * 2
            + [{"initial_label": "new", "later_label": "consistent_new"}] * 7
            + [{"initial_label": "old", "later_label": "not_applicable"}] * 8
        )
        result = aggregate(rows, 20)
        self.assertEqual(result["PFA"], 12 / 20)
        self.assertEqual(result["FFR"], 3 / 10)
        self.assertEqual(result["FF_all"], 3 / 20)
        self.assertEqual(result["FFR_bounds"], [3 / 12, 5 / 12])
