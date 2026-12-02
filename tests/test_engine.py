import unittest
from decimal import Decimal
from pathlib import Path
from engine import index, anchors_from_ratings, adjusted, load_anchors, report, RANKS

PATH = Path(__file__).resolve().parents[1] / 'data' / 'reference_anchors.csv'

class TestCEI(unittest.TestCase):
    def test_reference(self):
        periods, _ = load_anchors(PATH)
        old, base = index(periods['1971-07']), index(periods['2026-01'])
        self.assertEqual(old, Decimal('2537.25'))
        self.assertEqual(base, Decimal('2678.15'))
        self.assertEqual(adjusted(2760, old, base), Decimal('2900.90'))
        self.assertEqual(adjusted(2840, base, base), Decimal('2840'))
        self.assertEqual(len(report(PATH)['periods']), 2)
    def test_ties_and_positions(self):
        self.assertEqual(anchors_from_ratings([2600]*100), {r:2600 for r in RANKS})
    def test_partial(self):
        with self.assertRaises(ValueError): anchors_from_ratings([2600]*99)
        with self.assertRaises(ValueError): index({5:2600})
    def test_order(self):
        anchors = {r:2600 for r in RANKS}; anchors[10] = 2700
        with self.assertRaises(ValueError): index(anchors)
    def test_iterator(self):
        self.assertEqual(anchors_from_ratings(iter([2600]*100)), {r:2600 for r in RANKS})

if __name__ == '__main__': unittest.main()
