import copy
import csv
import json
from pathlib import Path
import tempfile
import unittest

from support_ticket_ai.experiments.freeze_review import build_manifest
from support_ticket_ai.experiments.review_cases import load_cases, new_review
from support_ticket_ai.experiments.review_agreement import agreement


class ReviewAgreementTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.cases = root / 'cases.csv'
        with self.cases.open('w', encoding='utf-8', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=['case_id', 'family_id', 'text'])
            writer.writeheader()
            writer.writerows([{'case_id': f'id{i}-{j}', 'family_id': f'family{i}',
                               'text': f'Fictional request {i} variant {j}'}
                              for i in range(12) for j in range(2)])
        self.manifest = root / 'manifest.json'
        data = build_manifest(self.cases)
        self.manifest.write_text(json.dumps(data), encoding='utf-8')
        self.audit = sorted(data['partition_case_ids']['audit'])
        self.a, self.b = root / 'a.json', root / 'b.json'
        self.first = new_review(self.cases, 'reviewer-a')
        by_id = {r['case_id']: r for r in load_cases(self.cases)}
        for key in self.audit:
            self.first['records'].append({'case_id': key, 'family_id': by_id[key]['family_id'],
                'kind': 'multiple_intents', 'categories': ['PAYMENT','ACCOUNT'],
                'note': 'Private note', 'reviewed_at_utc': '2027-01-01T00:00:00Z'})
        self.second = copy.deepcopy(self.first)
        self.second['reviewer'] = 'reviewer-b'

    def run_report(self):
        self.a.write_text(json.dumps(self.first), encoding='utf-8')
        self.b.write_text(json.dumps(self.second), encoding='utf-8')
        return agreement(self.cases, self.manifest, self.a, self.b)

    def test_category_order_is_not_disagreement(self):
        self.second['records'][0]['categories'].reverse()
        report = self.run_report()
        self.assertEqual(report['exact_kind_and_category_set_agreement']['numerator'], 4)
        self.assertIsNone(report['kind_agreement']['cohen_kappa'])
        payload = json.dumps(report)
        for value in ('Private note', 'Fictional request', 'reviewer-a', 'reviewer-b'):
            self.assertNotIn(value, payload)

    def test_distinct_kind_and_category_errors(self):
        self.second['records'][0]['categories'] = ['ORDER','PAYMENT']
        self.second['records'][1].update(kind='insufficient_context', categories=[])
        report = self.run_report()
        self.assertEqual(report['kind_agreement']['numerator'], 3)
        self.assertEqual(report['exact_kind_and_category_set_agreement']['numerator'], 2)
        self.assertEqual(len(report['unresolved_cases']), 2)
        self.assertTrue(report['unresolved_cases'][0]['kind_agrees'])
        self.assertFalse(report['unresolved_cases'][1]['kind_agrees'])
        self.assertFalse(report['independently_adjudicated'])

    def test_incomplete_or_reconciled_reviewer_rejected(self):
        original = copy.deepcopy(self.second)
        self.second['records'].pop()
        with self.assertRaisesRegex(ValueError, 'every reserved audit'):
            self.run_report()
        self.second = original
        self.second['model_predictions_shown'] = True
        with self.assertRaisesRegex(ValueError, 'blinded'):
            self.run_report()

    def test_same_reviewer_rejected(self):
        self.second['reviewer'] = ' REVIEWER-A '
        with self.assertRaisesRegex(ValueError, 'distinct'):
            self.run_report()


if __name__ == '__main__':
    unittest.main()
