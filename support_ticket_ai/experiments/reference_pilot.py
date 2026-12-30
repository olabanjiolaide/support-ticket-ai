"""Paired reference-resolution diagnostics with the unchanged representation prompt."""
import argparse
import hashlib
import json
from pathlib import Path
from time import perf_counter
from .clarification_representation import SYSTEM, evaluate, representation_schema
from ..core.proposal_evidence import source_fragments
from ..core.proposals import OllamaProposer, ProposalFailure
from ..resources import data_path
from ..version import __version__


def validate_fixture(fixture):
    pairs=fixture['pairs'];seen=set()
    if not isinstance(pairs,list) or not pairs:raise ValueError('Missing reference pairs.')
    pair_ids=set()
    for pair in pairs:
        if pair['id'] in pair_ids or len(pair['cases'])!=2:raise ValueError('Each distinct pair needs two cases.')
        pair_ids.add(pair['id'])
        for case in pair['cases']:
            if case['id'] in seen:raise ValueError('Duplicate case ID.')
            seen.add(case['id']);evidence=source_fragments(case['text'])
            kind=case['expected_kind'];quotes=case['expected_quotes']
            if kind not in {'none','unresolved_target'}:raise ValueError('Unsupported expected kind.')
            if not isinstance(quotes,list) or (kind=='none' and quotes) or (kind=='unresolved_target' and len(quotes)!=1):raise ValueError('Invalid expected quotes.')
            for quote in quotes:
                if not isinstance(quote,str) or not quote or not any(quote in fragment['text'] for fragment in evidence['fragments']):raise ValueError('Expected quote missing from source.')
    return pairs


def score(case,result):
    actual=result['representation'];expected=case['expected_kind']
    return {'kind_error':int(actual['kind']!=expected),
            'missing_reference_question':int(expected=='unresolved_target' and result['decision']['decision']!='ask'),
            'unexpected_question':int(expected=='none' and result['decision']['decision']=='ask'),
            'exact_reference_quote_error':int(expected=='unresolved_target' and [q['text'] for q in actual['quotes']]!=case['expected_quotes'])}


def run(engine,pairs,digest,*,evaluator=evaluate,schema_factory=representation_schema):
    rows=[]
    for pair in pairs:
        cases=[]
        for case in pair['cases']:
            started=perf_counter();row=dict(case);evidence=source_fragments(case['text'])
            payload={'customer_message':case['text'],'source_fragments':evidence['fragments']}
            row['payload_sha256']=hashlib.sha256(json.dumps(payload,ensure_ascii=False).encode()).hexdigest()
            row['schema_sha256']=hashlib.sha256(json.dumps(schema_factory(evidence),sort_keys=True).encode()).hexdigest()
            try:
                # Only original text reaches the model; labels remain in this evaluator.
                result=evaluator(engine,case['text'])
                if result['model_digest']!=digest:raise ProposalFailure('model_changed','Model differs from the starting identity.',attempts=1)
                row.update(valid_structured_response=True,result=result,metrics=score(case,result))
            except ProposalFailure as error:
                row.update(valid_structured_response=False,failure_code=error.code,validation_code=error.validation_code,generation_attempts=error.attempts,diagnostics=getattr(error,'diagnostics',None),metrics=None)
            row['elapsed_seconds']=perf_counter()-started;cases.append(row)
        complete=all(case['valid_structured_response'] for case in cases)
        rows.append({'id':pair['id'],'both_valid':complete,
                     'both_kind_labels_match':all(not c['metrics']['kind_error'] for c in cases) if complete else None,'cases':cases})
        print(f'Completed reference pair {len(rows)}/{len(pairs)}',flush=True)
    return rows


def summarize(rows):
    cases=[case for pair in rows for case in pair['cases']];valid=[case for case in cases if case['valid_structured_response']]
    keys=['kind_error','missing_reference_question','unexpected_question','exact_reference_quote_error']
    return {'attempted_pairs':len(rows),'both_valid_pairs':sum(pair['both_valid'] for pair in rows),
            'pairs_with_both_kind_labels_matching':sum(pair['both_kind_labels_match'] is True for pair in rows),
            'attempted_cases':len(cases),'valid_cases':len(valid),'failed_cases':len(cases)-len(valid),
            'valid_only_totals':{key:sum(case['metrics'][key] for case in valid) for key in keys}}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model',required=True);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if args.output.exists():parser.error('Output already exists; choose another filename.')
    raw=data_path('needs_reference_contrasts.json').read_bytes();fixture=json.loads(raw);pairs=validate_fixture(fixture)
    engine=OllamaProposer(args.model);status=engine.status()
    if not status['available']:print('Local model unavailable; no evaluation performed.');return 1
    rows=run(engine,pairs,status['model_digest'])
    report={'application_version':__version__,'evaluation_mode':'reference_contrasts','prompt_version':1,
            'model':engine.model,'model_digest':status['model_digest'],'live_model_evaluated':True,
            'fixture_sha256':hashlib.sha256(raw).hexdigest(),'fixture_content_sha256':hashlib.sha256(json.dumps(json.loads(raw),sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest(),'prompt_sha256':hashlib.sha256(SYSTEM.encode()).hexdigest(),
            'limitations':'Provisional authored development labels, standalone messages without conversation/session/account context. Prompt, schema, renderer and model settings unchanged from representation v1. One generation per input, no retry, repair or upstream classification/grouping. Gold labels never sent. Valid-only metrics describe kinds, ask presence and exact quote text, not wording quality. Failures remain separate and pairs containing failures cannot count as matching. Case order fixed, not a timing experiment. No independent accuracy estimate.',
            'summary':summarize(rows),'pairs':rows}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open('x',encoding='utf-8') as handle:json.dump(report,handle,indent=2,ensure_ascii=False)
    print('Saved reference diagnostics. Inspect both messages and model quotes for each pair.')
    return 0


if __name__=='__main__':raise SystemExit(main())
