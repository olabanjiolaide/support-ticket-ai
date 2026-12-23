from contextlib import redirect_stderr, redirect_stdout
from datetime import date
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from support_ticket_ai.knowledge_check import inspect, main
from support_ticket_ai.support_knowledge import Collection, Knowledge
from test_support_knowledge import article, corpus


class KnowledgeCheckTests(unittest.TestCase):
    def test_report_matches_live_eligibility_at_date_boundaries(self):
        collection = Collection.model_validate(corpus(
            article('active'), article('unapproved', approved=False, reviewed_on=''),
            article('future', reviewed_on='2027-01-01'),
            article('expired', expires_on='2026-12-22'),
            article('expires-today', expires_on='2026-12-23'),
            article('expires-later', expires_on='2027-01-23'),
        ))
        day = date(2026, 12, 23)
        report = inspect(collection, day)
        rows = {row['id']: row for row in report['articles']}
        self.assertEqual({row['id'] for row in report['articles'] if row['eligible']},
                         {a.id for a in Knowledge(collection).available(day)})
        self.assertEqual(report['eligible_articles'], 3)
        self.assertEqual(rows['unapproved']['exclusion_reasons'], ['not_approved', 'missing_review_date'])
        self.assertEqual(rows['future']['exclusion_reasons'], ['future_review'])
        self.assertEqual(rows['expired']['exclusion_reasons'], ['expired'])
        self.assertTrue(rows['expires-today']['expires_soon'])
        self.assertFalse(rows['expires-later']['expires_soon'])
        self.assertIn('payment', report['topics_without_eligible_articles'])
        self.assertNotIn(collection.articles[0].text, json.dumps(report))

    def test_cli_saves_blocked_report_and_protects_input_and_invalid_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'knowledge.json'
            source.write_text(json.dumps(corpus(article(approved=False))), encoding='utf-8')
            output = root / 'reports' / 'check.json'
            argv = ['knowledge_check', '--knowledge-base', str(source), '--output', str(output)]
            with patch('sys.argv', argv), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                self.assertEqual(main(), 1)
            self.assertFalse(json.loads(output.read_text())['has_eligible_guidance'])
            original = source.read_bytes()
            for extra in [['--output', str(source)], ['--expires-within', '-1']]:
                with patch('sys.argv', [*argv, *extra]), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
                    main()
                self.assertEqual(error.exception.code, 2)
                self.assertEqual(source.read_bytes(), original)
            output.unlink()
            source.write_text('{invalid private text', encoding='utf-8')
            with patch('sys.argv', argv), redirect_stderr(io.StringIO()) as errors, self.assertRaises(SystemExit):
                main()
            self.assertFalse(output.exists())
            self.assertNotIn('private text', errors.getvalue())
