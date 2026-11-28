import copy
import hashlib
import json
import unittest
from support_ticket_ai.reference_audit import audit
from support_ticket_ai.reference_resolution import expand_resolution,resolution_schema,SYSTEM
from support_ticket_ai.reference_pilot import run,summarize,validate_fixture
from support_ticket_ai.proposal_evidence import source_fragments
from support_ticket_ai.resources import data_path

class AuditTests(unittest.TestCase):
    def setUp(self):
        self.raw=data_path('needs_reference_contrasts.json').read_bytes()
        pairs=validate_fixture(json.loads(self.raw));self.labels={c['text']:c for p in pairs for c in p['cases']}
        def authored(engine,text):
            evidence=source_fragments(text);label=self.labels[text];ref=None
            if label['expected_quotes']:
                quote=label['expected_quotes'][0];fragment=next(p for p in evidence['fragments'] if quote in p['text'])
                ref={'fragment_id':fragment['id'],'text':quote}
            return {**expand_resolution({'reference':ref,'candidates':[]},evidence),'evidence':evidence,'model_digest':'a'*64}
        rows=run(None,pairs,'a'*64,evaluator=authored,schema_factory=resolution_schema)
        self.report={'evaluation_mode':'dedicated_reference_resolution','fixture_sha256':hashlib.sha256(self.raw).hexdigest(),
            'prompt_sha256':hashlib.sha256(SYSTEM.encode()).hexdigest(),'model_digest':'a'*64,'pairs':rows,'summary':summarize(rows)}

    def test_no_error_report_still_does_not_certify_semantics(self):
        result=audit(self.report,self.raw)
        self.assertTrue(result['integrity_checks_passed'])
        self.assertFalse(result['independent_accuracy_established'])
        self.assertFalse(result['human_wording_review_verified'])
        self.assertEqual(result['experimental_promotion_status'],'independent_evaluation_and_human_review_still_required')

    def test_tampering_is_rejected(self):
        for target in ['summary','source','decision','metrics','payload','digest','coverage','extraction']:
            report=copy.deepcopy(self.report);row=report['pairs'][0]['cases'][0]
            if target=='summary':report['summary']['valid_cases']=999
            if target=='source':row['text']='Changed source'
            if target=='decision':row['result']['decision']['text']='Changed question'
            if target=='metrics':row['metrics']['kind_error']=7
            if target=='payload':row['payload_sha256']='changed'
            if target=='digest':row['result']['model_digest']='b'*64
            if target=='coverage':report['pairs'].pop()
            if target=='extraction':row['result']['extraction']['reference']['text']='not in source'
            with self.subTest(target=target),self.assertRaises(ValueError):audit(report,self.raw)

    def test_failure_is_retained_and_blocks_promotion(self):
        report=copy.deepcopy(self.report);pair=report['pairs'][0];row=pair['cases'][0]
        row.update(valid_structured_response=False,failure_code='invalid_output',metrics=None)
        del row['result'];pair.update(both_valid=False,both_kind_labels_match=None)
        report['summary']=summarize(report['pairs'])
        result=audit(report,self.raw)
        self.assertEqual(result['summary']['failed_cases'],1)
        self.assertEqual(result['experimental_promotion_status'],'blocked_by_observed_failures')

    def test_only_exact_lf_crlf_variants_are_accepted(self):
        report=copy.deepcopy(self.report)
        crlf=self.raw.replace(b'\r\n',b'\n').replace(b'\n',b'\r\n')
        report['fixture_sha256']=hashlib.sha256(crlf).hexdigest()
        self.assertEqual(audit(report,self.raw)['fixture_line_endings'],'CRLF')
        report['fixture_sha256']=hashlib.sha256(self.raw+b' ').hexdigest()
        with self.assertRaises(ValueError):audit(report,self.raw)

    def test_content_hash_if_present_must_match(self):
        report=copy.deepcopy(self.report);report['fixture_content_sha256']='wrong'
        with self.assertRaises(ValueError):audit(report,self.raw)

    def test_boolean_cannot_masquerade_as_metric_count(self):
        report=copy.deepcopy(self.report)
        report['pairs'][0]['cases'][0]['metrics']['kind_error']=False
        with self.assertRaises(ValueError):audit(report,self.raw)
