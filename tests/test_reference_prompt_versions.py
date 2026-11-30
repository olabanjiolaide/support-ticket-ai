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
            # A self-candidate remains invalid with every prompt.
            extraction = {'reference': {'fragment_id': 'part-1', 'text': 'it'},
                          'candidates': [{'fragment_id': 'part-1', 'text': 'it'}]}
            return httpx.Response(200, json={'model': 'local:latest', 'done': True, 'done_reason': 'stop',
                'message': {'content': json.dumps(extraction)}})

        with patch('support_ticket_ai.proposals.httpx.Client', side_effect=lambda **kw:
                   original(transport=httpx.MockTransport(handler), **kw)):
            for version in (1, 2, 3):
                with self.subTest(version=version), self.assertRaises(ProposalFailure) as caught:
                    evaluate(OllamaProposer('local'), 'Cancel it.', prompt_version=version)
                self.assertEqual(caught.exception.diagnostics['rule'], 'candidate_not_preceding_reference')
                self.assertEqual(caught.exception.attempts, 1)
        self.assertEqual(len(calls), 3)
        for body, version in zip(calls, (1, 2, 3)):
            self.assertEqual(body['format'], resolution_schema(source_fragments('Cancel it.')))
            self.assertEqual(body['messages'][0]['content'], PROMPTS[version]+'\nJSON schema: '+json.dumps(body['format']))
            self.assertEqual(set(json.loads(body['messages'][1]['content'])), {'customer_message', 'source_fragments'})
        for other in calls[1:]:
            first = copy.deepcopy(calls[0])
            first['messages'][0] = other['messages'][0]
            self.assertEqual(first, other)  # Only the system message changes.

    def test_cli_records_selected_prompt_and_defaults_to_original(self):
        with tempfile.TemporaryDirectory() as directory:
            for version in (1, 2, 3):
                output = Path(directory)/f'report-{version}.json'
                args = ['reference_resolution', '--model', 'local', '--output', str(output)]
                if version != 1:
                    args += ['--prompt-version', str(version)]
                with patch('sys.argv', args), patch('support_ticket_ai.reference_resolution.OllamaProposer') as engine, \
                     patch('support_ticket_ai.reference_resolution.run', return_value=[]) as run, \
                     contextlib.redirect_stdout(io.StringIO()):
                    engine.return_value.status.return_value = {'available': True, 'model_digest': 'a'*64}
                    engine.return_value.model = 'local:latest'
                    self.assertEqual(main(), 0)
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

    def test_original_prompt_versions_remain_frozen(self):
        self.assertEqual(hashlib.sha256(PROMPTS[1].encode()).hexdigest(),
                         'eb7b83de83e2f9314eaca3b3f8656e5e30f261ad1785f18d4292bed4513040ba')
        self.assertEqual(hashlib.sha256(PROMPTS[2].encode()).hexdigest(),
                         '2f63c6b1c8340d04e48ed6c3b16b06647b91f86143af0d249bfef5b66d761424')

    def test_v3_audit_checks_prompt_identity_without_relabeling_outputs(self):
        fixture = audit_tests.AuditTests()
        with contextlib.redirect_stdout(io.StringIO()):
            fixture.setUp()
        report = copy.deepcopy(fixture.report)
        report.update(prompt_version=3, prompt_sha256=hashlib.sha256(PROMPTS[3].encode()).hexdigest())
        result = audit(report, fixture.raw)
        self.assertEqual(result['prompt_version'], 3)
        self.assertEqual(result['summary'], fixture.report['summary'])
        report['prompt_sha256'] = hashlib.sha256(PROMPTS[2].encode()).hexdigest()
        with self.assertRaises(ValueError):
            audit(report, fixture.raw)
