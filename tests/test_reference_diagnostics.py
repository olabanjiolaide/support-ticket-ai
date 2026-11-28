import hashlib
import json
import unittest
import contextlib
import io
from pathlib import Path
import tempfile
from unittest.mock import patch
import httpx
from support_ticket_ai.reference_resolution import SYSTEM,expand_resolution,evaluate,resolution_schema
from support_ticket_ai.reference_pilot import run
from support_ticket_ai.proposal_evidence import source_fragments
from support_ticket_ai.proposals import OllamaProposer,ProposalFailure

class DiagnosticTests(unittest.TestCase):
    def test_frozen_prompt_and_schema(self):
        self.assertEqual(hashlib.sha256(SYSTEM.encode()).hexdigest(),'eb7b83de83e2f9314eaca3b3f8656e5e30f261ad1785f18d4292bed4513040ba')
        schema=resolution_schema(source_fragments('Cancel it.'))
        self.assertEqual(hashlib.sha256(json.dumps(schema,sort_keys=True).encode()).hexdigest(),'9409b7e07e8bf240a0b83d07189647a136a5f85c8a9b709c80550a47aba44734')

    def test_validation_reasons_do_not_echo_untrusted_values(self):
        evidence=source_fragments('Order A21 is active. Cancel that order. Order B21 arrived.')
        ref={'fragment_id':'part-2','text':'that order'}
        q=lambda text,ident='part-1':{'fragment_id':ident,'text':text}
        cases=[([], 'root_type'),({'secret-field':1},'root_fields'),
               ({'reference':None,'candidates':{}},'candidate_list_type'),
               ({'reference':ref,'candidates':[{}]*5},'candidate_limit'),
               ({'reference':[], 'candidates':[]},'quote_type'),
               ({'reference':{'private-key':'secret'},'candidates':[]},'quote_fields'),
               ({'reference':q('secret','secret-id'),'candidates':[]},'unknown_fragment'),
               ({'reference':q(''),'candidates':[]},'quote_text_shape'),
               ({'reference':q('private invented text'),'candidates':[]},'quote_not_in_fragment'),
               ({'reference':None,'candidates':[q('A21')]},'candidates_without_reference'),
               ({'reference':ref,'candidates':[q('A21'),q('A21')]},'duplicate_candidate'),
               ({'reference':ref,'candidates':[q('B21','part-3')]},'candidate_not_preceding_reference'),
               ({'reference':ref,'candidates':[q('Order A21'),q('A21')]},'overlapping_candidates')]
        for raw,rule in cases:
            with self.subTest(rule=rule),self.assertRaises(ProposalFailure) as caught:expand_resolution(raw,evidence)
            diagnostic=caught.exception.diagnostics
            self.assertEqual(diagnostic['rule'],rule)
            self.assertNotIn('secret',json.dumps(diagnostic))
            self.assertNotIn('private',json.dumps(diagnostic))
            self.assertLess(len(json.dumps(diagnostic)),200)

    def test_runner_retains_reason_stage_and_one_attempt(self):
        original=httpx.Client;calls=[]
        def handler(request):
            if request.url.path=='/api/tags':return httpx.Response(200,json={'models':[{'name':'local:latest','digest':'a'*64,'details':{'format':'gguf'}}]})
            calls.append(request)
            return httpx.Response(200,json={'model':'local:latest','done':True,'done_reason':'stop','message':{'content':json.dumps({'reference':{'fragment_id':'part-1','text':'it'},'candidates':[{'fragment_id':'part-1','text':'it'}]})}})
        pairs=[{'id':'probe','cases':[{'id':'a','text':'Cancel it.','expected_kind':'unresolved_target','expected_quotes':['it']}]*2}]
        with patch('support_ticket_ai.proposals.httpx.Client',side_effect=lambda **kw:original(transport=httpx.MockTransport(handler),**kw)):
            rows=run(OllamaProposer('local'),pairs,'a'*64,evaluator=evaluate,schema_factory=resolution_schema)
        self.assertEqual(len(calls),2)
        for row in rows[0]['cases']:
            self.assertFalse(row['valid_structured_response'])
            self.assertEqual(row['generation_attempts'],1)
            self.assertEqual(row['diagnostics']['rule'],'candidate_not_preceding_reference')
            self.assertEqual(row['diagnostics']['candidate_index'],0)
            self.assertEqual(row['diagnostics']['evaluation_stage'],'reference_validation')

    def test_cli_digest_guard_stops_before_generation(self):
        from support_ticket_ai.reference_resolution import main
        with tempfile.TemporaryDirectory() as directory:
            output=Path(directory)/'report.json'
            for digest in ('b'*64, None):
                with self.subTest(digest=digest),patch('support_ticket_ai.reference_resolution.OllamaProposer') as engine,patch('support_ticket_ai.reference_resolution.run') as run,patch('sys.argv',['reference_resolution','--model','local','--expected-model-digest','a'*64,'--output',str(output)]),contextlib.redirect_stdout(io.StringIO()):
                    engine.return_value.status.return_value={'available':digest is not None,'model_digest':digest}
                    self.assertEqual(main(),1)
                    run.assert_not_called()
                    self.assertFalse(output.exists())

    def test_cli_digest_guard_validates_shape_and_accepts_matching_identity(self):
        from support_ticket_ai.reference_resolution import main
        with tempfile.TemporaryDirectory() as directory:
            output=Path(directory)/'report.json'
            args=['reference_resolution','--model','local','--output',str(output),'--expected-model-digest']
            with patch('sys.argv',args+['invalid']),contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit) as caught:
                main()
            self.assertEqual(caught.exception.code,2)
            with patch('support_ticket_ai.reference_resolution.OllamaProposer') as engine,patch('support_ticket_ai.reference_resolution.run',return_value=[]) as run,patch('sys.argv',args+['a'*64]),contextlib.redirect_stdout(io.StringIO()):
                engine.return_value.status.return_value={'available':True,'model_digest':'a'*64}
                engine.return_value.model='local:latest'
                self.assertEqual(main(),0)
                run.assert_called_once()
                self.assertEqual(json.loads(output.read_text())['model_digest'],'a'*64)
