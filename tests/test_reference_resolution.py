import json
import unittest
from unittest.mock import patch
import httpx
from support_ticket_ai.reference_resolution import expand_resolution,evaluate,resolution_schema,SYSTEM
from support_ticket_ai.reference_pilot import run
from support_ticket_ai.proposal_evidence import source_fragments
from support_ticket_ai.proposals import ProposalFailure,OllamaProposer

def quote(text,ident='part-1'):return {'fragment_id':ident,'text':text}

class ResolutionTests(unittest.TestCase):
    def test_candidate_count_derives_all_statuses(self):
        text='Orders A21 and B21 are active. Cancel that order.'
        evidence=source_fragments(text);ref=quote('that order','part-2')
        for candidates,status,decision in [([], 'no_candidate','ask'),([quote('A21')],'unique_candidate','none'),
                                           ([quote('A21'),quote('B21')],'multiple_candidates','ask')]:
            result=expand_resolution({'reference':ref,'candidates':candidates},evidence)
            self.assertEqual(result['resolution_status'],status)
            self.assertEqual(result['decision']['decision'],decision)
            for q in result['grounded_candidates']+[result['grounded_reference']]:
                self.assertEqual(text[q['start']:q['end']],q['text'])

    def test_no_reference_is_distinct_from_missing_antecedent(self):
        evidence=source_fragments('Cancel it.')
        missing=expand_resolution({'reference':quote('it'),'candidates':[]},evidence)
        absent=expand_resolution({'reference':None,'candidates':[]},evidence)
        self.assertEqual(missing['resolution_status'],'no_candidate')
        self.assertEqual(absent['resolution_status'],'no_reference')
        self.assertEqual(absent['decision']['decision'],'none')
        self.assertTrue(absent['requires_human_review'])

    def test_invalid_source_order_overlap_and_shapes_rejected(self):
        evidence=source_fragments('Order A21 is active. Cancel that order. Order B21 arrived.')
        ref=quote('that order','part-2')
        for raw in [
            {'reference':ref,'candidates':[quote('B21','part-3')]},
            {'reference':ref,'candidates':[quote('A21'),quote('A21')]},
            {'reference':ref,'candidates':[quote('Order A21'),quote('A21')]},
            {'reference':ref,'candidates':[quote('Z99')]},
            {'reference':None,'candidates':[quote('A21')]},
            {'reference':ref,'candidates':[],'status':'resolved'}]:
            with self.subTest(raw=raw),self.assertRaises(ProposalFailure):expand_resolution(raw,evidence)

    def test_source_valid_but_incompatible_candidate_is_not_certified(self):
        evidence=source_fragments('Yesterday was busy. Cancel it.')
        raw={'reference':quote('it','part-2'),'candidates':[quote('Yesterday')]}
        result=expand_resolution(raw,evidence)
        self.assertEqual(result['resolution_status'],'unique_candidate')
        self.assertEqual(result['extraction'],raw)
        self.assertTrue(result['requires_human_review'])

    def test_runner_uses_new_schema_and_source_only_once_per_case(self):
        original=httpx.Client;calls=[]
        pairs=[{'id':'probe','cases':[{'id':'probe-a','text':'Cancel it.','expected_kind':'unresolved_target','expected_quotes':['it']},
                                    {'id':'probe-b','text':'Order A21 is active. Cancel it.','expected_kind':'none','expected_quotes':[]}]}]
        outputs=[{'reference':quote('it'),'candidates':[]},
                 {'reference':quote('it','part-2'),'candidates':[quote('Order A21')]}]
        def handler(request):
            if request.url.path=='/api/tags':return httpx.Response(200,json={'models':[{'name':'local:latest','digest':'a'*64,'details':{'format':'gguf'}}]})
            calls.append(json.loads(request.content))
            return httpx.Response(200,json={'model':'local:latest','done':True,'done_reason':'stop','message':{'content':json.dumps(outputs[len(calls)-1])}})
        with patch('support_ticket_ai.proposals.httpx.Client',side_effect=lambda **kw:original(transport=httpx.MockTransport(handler),**kw)):
            rows=run(OllamaProposer('local'),pairs,'a'*64,evaluator=evaluate,schema_factory=resolution_schema)
        self.assertEqual(len(calls),2)
        self.assertTrue(rows[0]['both_kind_labels_match'])
        for body,case in zip(calls,pairs[0]['cases']):
            self.assertEqual(body['format'],resolution_schema(source_fragments(case['text'])))
            self.assertEqual(set(json.loads(body['messages'][1]['content'])),{'customer_message','source_fragments'})
            self.assertEqual(body['messages'][0]['content'],SYSTEM+'\nJSON schema: '+json.dumps(body['format']))
