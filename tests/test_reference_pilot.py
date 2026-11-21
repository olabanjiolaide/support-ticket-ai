import json
import unittest
from unittest.mock import patch
import httpx
from support_ticket_ai.reference_pilot import validate_fixture,score,run,summarize
from support_ticket_ai.resources import data_path
from support_ticket_ai.proposals import OllamaProposer
from support_ticket_ai.clarification_representation import SYSTEM

class ReferencePilotTests(unittest.TestCase):
    def pairs(self):return validate_fixture(json.loads(data_path('needs_reference_contrasts.json').read_bytes()))

    def test_provisional_pairs_are_source_aligned(self):
        pairs=self.pairs();self.assertEqual(len(pairs),6)
        self.assertEqual(sum(c['expected_kind']=='unresolved_target' for p in pairs for c in p['cases']),5)
        self.assertEqual([c['expected_kind'] for c in pairs[-1]['cases']],['none','none'])

    def test_wrong_ask_and_missing_question_are_visible(self):
        unresolved=self.pairs()[0]['cases'][0];clear=self.pairs()[0]['cases'][1]
        none={'representation':{'kind':'none','quotes':[]},'decision':{'decision':'none'}}
        ask={'representation':{'kind':'unresolved_target','quotes':[{'text':'refund'}]},'decision':{'decision':'ask'}}
        self.assertEqual(score(unresolved,none)['missing_reference_question'],1)
        self.assertEqual(score(clear,ask)['unexpected_question'],1)
        self.assertEqual(score(unresolved,ask)['exact_reference_quote_error'],1)

    def test_single_calls_no_labels_unchanged_prompt_failures_not_matching(self):
        original=httpx.Client;calls=[]
        def handler(request):
            if request.url.path=='/api/tags':return httpx.Response(200,json={'models':[{'name':'local:latest','digest':'a'*64,'details':{'format':'gguf'}}]})
            calls.append(json.loads(request.content))
            return httpx.Response(200,json={'model':'local:latest','done':True,'done_reason':'length' if len(calls)==1 else 'stop',
                'message':{'content':json.dumps({'kind':'none','quotes':[]})}})
        with patch('support_ticket_ai.proposals.httpx.Client',side_effect=lambda **kw:original(transport=httpx.MockTransport(handler),**kw)):
            rows=run(OllamaProposer('local'),self.pairs()[:1],'a'*64)
        self.assertEqual(len(calls),2)
        for body in calls:
            self.assertEqual(body['messages'][0]['content'],SYSTEM+'\nJSON schema: '+json.dumps(body['format']))
            self.assertEqual(set(json.loads(body['messages'][1]['content'])),{'customer_message','source_fragments'})
        self.assertIsNone(rows[0]['both_kind_labels_match'])
        totals=summarize(rows)
        self.assertEqual(totals['failed_cases'],1)
        self.assertEqual(totals['pairs_with_both_kind_labels_matching'],0)
