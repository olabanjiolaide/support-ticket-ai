from datetime import date
import unittest

from support_ticket_ai.evaluate_support import Suite, compare, evaluate
from support_ticket_ai.resources import data_path
from support_ticket_ai.support_knowledge import Collection, Knowledge, strict_json
from test_support_knowledge import article, corpus


class SupportEvaluationTests(unittest.TestCase):
    def test_packaged_cases_pass_and_old_dates_exclude_unreviewed_sources(self):
        suite = Suite.model_validate(strict_json(data_path('store_support_evaluation.json').read_bytes()))
        knowledge = Knowledge.load(data_path('store_support_knowledge.example.json'))
        result = evaluate(knowledge, suite, date(2026, 12, 19))
        self.assertEqual(result['counts']['passed'], result['cases'])
        result_before_approval = evaluate(knowledge, suite, date(2026, 12, 15))
        self.assertGreater(result_before_approval['counts']['missing_guidance'], 0)
        self.assertNotIn(suite.cases[0].question, str(result))

    def test_conflict_is_detected_behind_identical_top_passages(self):
        collection = Collection.model_validate(corpus(
            article(), article('identical-copy'),
            article('contradictory-source', text='Contact support to obtain a new link.'),
        ))
        self.assertEqual(Knowledge(collection).retrieve('My recovery link expired', 'account'),
                         (None, 'conflicting_sources'))

    def test_collection_comparison_flags_stale_versions_and_regressions(self):
        suite = Suite.model_validate({'cases': [
            {'id': 'expired-link', 'question': 'My recovery link expired', 'active_topic': 'account',
             'expected_outcome': 'guidance', 'expected_source': 'account-expired', 'expected_source_version': 2},
            {'id': 'unknown-payment', 'question': 'How much is the refund fee?', 'active_topic': 'refund',
             'expected_outcome': 'needs_source'},
        ]})
        previous = Knowledge(Collection.model_validate(corpus(article())))
        updated = Knowledge(Collection.model_validate(corpus(
            article(version=2),
            article('refund-fee', topic='refund', questions=['How much is the refund fee?']),
        )))
        day = date(2026, 12, 21)
        before = evaluate(previous, suite, day)
        after = evaluate(updated, suite, day)
        summary = compare(after, before)
        self.assertEqual(before['results'][0]['result'], 'wrong_source')
        self.assertEqual(summary['fixed_case_ids'], ['expired-link'])
        self.assertEqual(summary['regressed_case_ids'], ['unknown-payment'])
        self.assertEqual(summary['net_pass_change'], 0)
        self.assertEqual(after['metrics']['guidance_precision'], .5)
        self.assertEqual(after['metrics']['guidance_recall'], 1)
