import contextlib
import copy
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import httpx
from support_ticket_ai.proposal_evidence import source_fragments
from support_ticket_ai.proposals import OllamaProposer, ProposalFailure
from support_ticket_ai.reference_resolution import PROMPTS, evaluate, main, resolution_schema
import test_reference_audit as audit_tests
from support_ticket_ai.reference_audit import audit


class PromptVersionTests(unittest.TestCase):
    def test_versions_change_only_system_message_and_keep_rejection_without_retry(self):
        original = httpx.Client
        calls = []

        def handler(request):
            if request.url.path == '/api/tags':
                return httpx.Response(200, json={'models': [{'name': 'local:latest', 'digest': 'a'*64,
                                                           'details': {'format': 'gguf'}}]})
            calls.append(json.loads(request.content))
            # A self-candidate remains invalid with either prompt.
            extraction = {'reference': {'fragment_id': 'part-1', 'text': 'it'},
                          'candidates': [{'fragment_id': 'part-1', 'text': 'it'}]}
            return httpx.Response(200, json={'model': 'local:latest', 'done': True, 'done_reason': 'stop',
                'message': {'content': json.dumps(extraction)}})

        with patch('support_ticket_ai.proposals.httpx.Client', side_effect=lambda **kw:
                   original(transport=httpx.MockTransport(handler), **kw)):
            for version in (1, 2):
                with self.subTest(version=version), self.assertRaises(ProposalFailure) as caught:
                    evaluate(OllamaProposer('local'), 'Cancel it.', prompt_version=version)
                self.assertEqual(caught.exception.diagnostics['rule'], 'candidate_not_preceding_reference')
                self.assertEqual(caught.exception.attempts, 1)
        self.assertEqual(len(calls), 2)
        for body, version in zip(calls, (1, 2)):
            self.assertEqual(body['format'], resolution_schema(source_fragments('Cancel it.')))
            self.assertEqual(body['messages'][0]['content'], PROMPTS[version]+'\nJSON schema: '+json.dumps(body['format']))
            self.assertEqual(set(json.loads(body['messages'][1]['content'])), {'customer_message', 'source_fragments'})
        first, second = copy.deepcopy(calls)
        first['messages'][0] = second['messages'][0]
        self.assertEqual(first, second)  # Model, decoding settings, payload and schema stay fixed.

    def test_cli_records_selected_prompt_and_defaults_to_original(self):
        with tempfile.TemporaryDirectory() as directory:
            for explicit in (False, True):
                output = Path(directory)/f'report-{explicit}.json'
                args = ['reference_resolution', '--model', 'local', '--output', str(output)]
                if explicit:
                    args += ['--prompt-version', '2']
                with patch('sys.argv', args), patch('support_ticket_ai.reference_resolution.OllamaProposer') as engine, \
                     patch('support_ticket_ai.reference_resolution.run', return_value=[]) as run, \
                     contextlib.redirect_stdout(io.StringIO()):
                    engine.return_value.status.return_value = {'available': True, 'model_digest': 'a'*64}
                    engine.return_value.model = 'local:latest'
                    self.assertEqual(main(), 0)
                version = 2 if explicit else 1
                report = json.loads(output.read_bytes())
                self.assertEqual(report['prompt_version'], version)
                self.assertEqual(report['prompt_sha256'], hashlib.sha256(PROMPTS[version].encode()).hexdigest())
                self.assertEqual(run.call_args.kwargs['evaluator'].keywords, {'prompt_version': version})

    def test_auditor_requires_matching_version_and_hash_and_keeps_original_metrics(self):
        # Reuse authored fixture setup; this tests report accounting, not live model quality.
        fixture = audit_tests.AuditTests()
        with contextlib.redirect_stdout(io.StringIO()):
            fixture.setUp()
        baseline = audit(fixture.report, fixture.raw)
        report = copy.deepcopy(fixture.report)
        report.update(prompt_version=2, prompt_sha256=hashlib.sha256(PROMPTS[2].encode()).hexdigest())
        candidate = audit(report, fixture.raw)
        self.assertEqual(candidate['prompt_version'], 2)
        self.assertEqual(candidate['summary'], baseline['summary'])
        self.assertEqual(candidate['by_expected_kind'], baseline['by_expected_kind'])
        for version in (1, 3, True, '2'):
            report['prompt_version'] = version
            with self.subTest(version=version), self.assertRaises(ValueError):
                audit(report, fixture.raw)
