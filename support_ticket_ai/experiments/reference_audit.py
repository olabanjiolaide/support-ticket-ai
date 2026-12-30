"""Recompute reference-report bookkeeping offline; never certify model semantics."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
from .clarification_representation import SYSTEM as REPRESENTATION_SYSTEM, expand_representation, representation_schema
from .reference_resolution import SYSTEM as RESOLUTION_SYSTEM, PROMPTS, expand_resolution, resolution_schema
from ..core.proposal_evidence import source_fragments
from .reference_pilot import score,summarize,validate_fixture
from ..core.proposals import ProposalFailure
from ..resources import data_path


def check(condition,message):
    if not condition:raise ValueError(message)


def same_json(actual,expected):
    # Python considers True == 1; saved JSON accounting must preserve types.
    return json.dumps(actual,sort_keys=True,allow_nan=False)==json.dumps(expected,sort_keys=True,allow_nan=False)


def audit(report,fixture_raw):
    fixture=json.loads(fixture_raw);pairs=validate_fixture(fixture)
    contracts={'reference_contrasts':(REPRESENTATION_SYSTEM,representation_schema,expand_representation),
               'dedicated_reference_resolution':(RESOLUTION_SYSTEM,resolution_schema,expand_resolution)}
    mode=report.get('evaluation_mode');check(mode in contracts,'Unsupported reference report format.')
    system,schema_factory,expand=contracts[mode]
    prompt_version=report.get('prompt_version',1)
    supported=sorted(PROMPTS) if mode=='dedicated_reference_resolution' else [1]
    check(type(prompt_version) is int and prompt_version in supported,'Unsupported reference prompt version.')
    if mode=='dedicated_reference_resolution':system=PROMPTS[prompt_version]
    # Git checkouts may change LF to CRLF; permit only those exact byte variants.
    lf=fixture_raw.replace(b'\r\n',b'\n')
    fixture_hashes={hashlib.sha256(lf).hexdigest():'LF',hashlib.sha256(lf.replace(b'\n',b'\r\n')).hexdigest():'CRLF'}
    fixture_hashes.setdefault(hashlib.sha256(fixture_raw).hexdigest(),'native')
    check(report.get('fixture_sha256') in fixture_hashes,'Fixture identity differs.')
    content_hash=hashlib.sha256(json.dumps(fixture,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
    if 'fixture_content_sha256' in report:check(report['fixture_content_sha256']==content_hash,'Fixture content identity differs.')
    check(report.get('prompt_sha256')==hashlib.sha256(system.encode()).hexdigest(),'Prompt identity differs from the supported contract.')
    digest=report.get('model_digest')
    check(isinstance(digest,str) and re.fullmatch(r'[0-9a-f]{64}',digest) is not None,'Invalid model digest.')
    rows=report.get('pairs');check(isinstance(rows,list) and len(rows)==len(pairs),'Pair coverage differs.')
    for actual,pair in zip(rows,pairs):
        check(actual.get('id')==pair['id'],'Pair identity or order differs.')
        cases=actual.get('cases');check(isinstance(cases,list) and len(cases)==2,'Case coverage differs.')
        for row,case in zip(cases,pair['cases']):
            check(all(row.get(key)==case[key] for key in ['id','text','expected_kind','expected_quotes']),'Source text, labels or case order differ.')
            flag=row.get('valid_structured_response');check(type(flag) is bool,'Invalid validity flag.')
            elapsed=row.get('elapsed_seconds');check(type(elapsed) in (int,float) and math.isfinite(elapsed) and elapsed>=0,'Invalid elapsed time.')
            evidence=source_fragments(case['text']);payload={'customer_message':case['text'],'source_fragments':evidence['fragments']}
            check(row.get('payload_sha256')==hashlib.sha256(json.dumps(payload,ensure_ascii=False).encode()).hexdigest(),'Payload identity differs.')
            check(row.get('schema_sha256')==hashlib.sha256(json.dumps(schema_factory(evidence),sort_keys=True).encode()).hexdigest(),'Schema identity differs.')
            if flag:
                result=row.get('result');check(isinstance(result,dict),'Missing validated result.')
                check(result.get('model_digest')==digest,'Per-case model identity differs.')
                check(same_json(result.get('evidence'),evidence),'Saved source evidence differs.')
                raw=result.get('extraction') if mode=='dedicated_reference_resolution' else result.get('representation')
                try:expanded=expand(raw,evidence)
                except ProposalFailure:raise ValueError('Saved extraction fails validation.') from None
                check(all(same_json(result.get(key),value) for key,value in expanded.items()),'Saved derived decision or source quotes differ from extraction.')
                check(same_json(row.get('metrics'),score(case,result)),'Per-case metrics differ.')
                check(not row.get('failure_code'),'Valid result also claims failure.')
            else:
                check(row.get('metrics') is None and 'result' not in row,'Failure incorrectly contains scored or validated output.')
                check(isinstance(row.get('failure_code'),str) and bool(row['failure_code']),'Missing failure code.')
        complete=all(c['valid_structured_response'] for c in cases)
        check(type(actual.get('both_valid')) is bool and actual['both_valid']==complete,'Pair validity differs.')
        matched=all(c['metrics']['kind_error']==0 for c in cases) if complete else None
        check(actual.get('both_kind_labels_match') is matched,'Pair label-match accounting differs.')
    summary=summarize(rows);check(same_json(report.get('summary'),summary),'Reported summary differs from recomputed cases.')
    by_expected_kind = {}
    cases = [case for pair in rows for case in pair['cases']]
    for kind in ('none', 'unresolved_target'):
        subset = [case for case in cases if case['expected_kind'] == kind]
        valid = [case for case in subset if case['valid_structured_response']]
        by_expected_kind[kind] = {
            'attempted': len(subset), 'valid': len(valid), 'failed': len(subset) - len(valid),
            'correct_kind': sum(case['metrics']['kind_error'] == 0 for case in valid),
            'wrong_kind': sum(case['metrics']['kind_error'] != 0 for case in valid),
        }
    totals=summary['valid_only_totals']
    blocked=summary['failed_cases']>0 or any(totals.values())
    return {'schema_version':1,'evaluation_mode':mode,'prompt_version':prompt_version,'audit_scope':'Offline integrity, source alignment, derived decisions and metric accounting only.',
            'integrity_checks_passed':True,'fixture_line_endings':fixture_hashes[report['fixture_sha256']],
            'fixture_content_sha256':content_hash,'summary':summary,'by_expected_kind':by_expected_kind,
            'experimental_promotion_status':'blocked_by_observed_failures' if blocked else 'independent_evaluation_and_human_review_still_required',
            'human_wording_review_verified':False,'independent_accuracy_established':False,
            'limitations':'Checks report self-consistency against the packaged fixture and supported prompt/schema. Does not prove that a model was actually run, validate semantic antecedents, authenticate report provenance, certify a system, or authorize public hosting. Failed cases remain failures, not correct predictions.'}


def load_report(raw):
    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('Duplicate JSON key.')
            result[key] = value
        return result

    def invalid_constant(value):
        raise ValueError('Non-finite JSON number.')

    return json.loads(raw, object_pairs_hook=unique_object, parse_constant=invalid_constant)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if args.output.exists():parser.error('Output already exists; choose another filename.')
    try:
        if args.report.stat().st_size>10*1024*1024:raise ValueError('Report too large.')
        with args.report.open('rb') as handle:raw=handle.read(10*1024*1024+1)
        if len(raw)>10*1024*1024:raise ValueError('Report too large.')
        result=audit(load_report(raw),data_path('needs_reference_contrasts.json').read_bytes())
        result['report_sha256']=hashlib.sha256(raw).hexdigest()
        args.output.parent.mkdir(parents=True,exist_ok=True)
        with args.output.open('x',encoding='utf-8') as handle:json.dump(result,handle,indent=2)
    except (OSError,ValueError,KeyError,TypeError,AttributeError,RecursionError,OverflowError):
        # Report fixed context only; exception text may contain untrusted submitted values.
        parser.error('Report audit failed: invalid structure, identity, source alignment or accounting; no audit result saved.')
    print('Saved offline evidence audit. '+result['experimental_promotion_status'])
    return 0


if __name__=='__main__':raise SystemExit(main())
