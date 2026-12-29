import unittest

from support_ticket_ai.http_benchmark import PAIRS, summarize


class RoutingMetrics(unittest.TestCase):
    def test_abstention_counts_as_missed_label(self):
        result = summarize([("a", "a"), ("a", None), ("b", "a"), ("b", "b")])
        self.assertEqual(result["coverage"], .75)
        self.assertEqual(result["wrong_suggestions"], 1)
        self.assertEqual(result["abstained"], 1)
        self.assertAlmostEqual(result["macro_f1"], (.5 + 2 / 3) / 2)

    def test_all_withheld(self):
        result = summarize([(label, None) for label, _, _ in PAIRS])
        self.assertEqual(result["coverage"], 0)
        self.assertEqual(result["macro_f1"], 0)

    def test_parallel_cases(self):
        self.assertEqual(len({label for label, _, _ in PAIRS}), 11)
        for column in (1, 2):
            self.assertEqual(len({pair[column] for pair in PAIRS}), 22)


class PairedReview(unittest.TestCase):
    def test_translation_outcomes(self):
        from support_ticket_ai.http_benchmark import paired_outcomes
        en = [('A', x) for x in ('A', 'A', None, 'B')]
        fr = [('A', x) for x in ('A', 'B', 'A', None)]
        report = paired_outcomes(en, fr)
        self.assertEqual(report['counts'], dict(both_correct=1, english_only=1,
                                                french_only=1, neither_correct=1))
        self.assertEqual([row['pair'] for row in report['review']], [2, 3, 4])
        self.assertIsNone(report['review'][-1]['fr'])
        for bad in (fr[:-1], [('B', 'B')] + fr[1:]):
            with self.assertRaises(ValueError):
                paired_outcomes(en, bad)
