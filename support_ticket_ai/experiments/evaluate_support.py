"""Run labeled questions against a support collection and report retrieval errors."""
import argparse
from collections import Counter
from datetime import date
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..resources import data_path
from ..core.support_knowledge import Collection, Knowledge, Topic, strict_json
from ..version import __version__

Outcome = Literal['guidance', 'needs_source', 'choose_issue', 'conflicting_sources']


class Case(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    id: Annotated[str, Field(pattern=r'^[a-z][a-z0-9-]{1,79}$')]
    question: Annotated[str, Field(min_length=1, max_length=2000)]
    active_topic: Topic | None = None
    expected_outcome: Outcome
    expected_source: Annotated[str, Field(pattern=r'^[a-z][a-z0-9-]{1,79}$')] | None = None

    expected_source_version: Annotated[int, Field(ge=1)] | None = None

    @model_validator(mode='after')
    def valid_expectation(self):
        if not self.question.strip():
            raise ValueError('Question cannot be blank.')
        if (self.expected_source is not None) != (self.expected_outcome == 'guidance'):
            raise ValueError('Only guidance cases require a source ID.')
        if self.expected_source_version is not None and self.expected_source is None:
            raise ValueError('An expected version requires a source ID.')
        return self


class Suite(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    cases: Annotated[list[Case], Field(min_length=1, max_length=1000)]

    @model_validator(mode='after')
    def unique_cases(self):
        if len({case.id for case in self.cases}) != len(self.cases):
            raise ValueError('Case IDs must be unique.')
        return self


def read_input(path):
    with path.open('rb') as handle:
        data = handle.read(512 * 1024 + 1)
    if len(data) > 512 * 1024:
        raise ValueError('Evaluation inputs must be at most 512 KiB.')
    return data


def evaluate(knowledge, suite, as_of, *, require_expected_sources=True):
    article_ids = {article.id for article in knowledge.collection.articles}
    if require_expected_sources and any(
        case.expected_source and case.expected_source not in article_ids for case in suite.cases
    ):
        raise ValueError('An expected source is absent from the collection.')
    counts = Counter({name: 0 for name in (
        'passed', 'unexpected_guidance', 'wrong_source', 'missing_guidance', 'wrong_fallback'
    )})
    results = []
    for case in suite.cases:
        passage, outcome = knowledge.retrieve(case.question, case.active_topic, as_of=as_of)
        source_id = passage['id'] if passage else None
        source_version = passage['version'] if passage else None
        version_matches = case.expected_source_version in (None, source_version)
        if (outcome, source_id) == (case.expected_outcome, case.expected_source) and version_matches:
            result = 'passed'
        elif outcome == 'guidance':
            result = 'wrong_source' if case.expected_outcome == 'guidance' else 'unexpected_guidance'
        elif case.expected_outcome == 'guidance':
            result = 'missing_guidance'
        else:
            result = 'wrong_fallback'
        counts[result] += 1
        results.append({'id': case.id, 'expected_outcome': case.expected_outcome,
                        'expected_source': case.expected_source, 'actual_outcome': outcome,
                        'expected_source_version': case.expected_source_version,
                        'actual_source': source_id, 'actual_source_version': source_version,
                        'actual_source_sha256': passage['sha256'] if passage else None,
                        'result': result})
    expected_guidance = sum(row['expected_outcome'] == 'guidance' for row in results)
    returned_guidance = sum(row['actual_outcome'] == 'guidance' for row in results)
    correct_guidance = sum(row['actual_outcome'] == 'guidance' and row['result'] == 'passed' for row in results)
    metrics = {
        'expected_guidance': expected_guidance,
        'returned_guidance': returned_guidance,
        'correct_guidance': correct_guidance,
        'guidance_coverage': returned_guidance / len(results),
        'guidance_precision': correct_guidance / returned_guidance if returned_guidance else None,
        'guidance_recall': correct_guidance / expected_guidance if expected_guidance else None,
    }
    return {'as_of': as_of.isoformat(), 'cases': len(results), 'counts': dict(counts),
            'metrics': metrics, 'results': results}


def compare(current, baseline):
    fixed = []
    regressed = []
    for new, old in zip(current['results'], baseline['results'], strict=True):
        if new['id'] != old['id']:
            raise ValueError('Comparison requires the same ordered evaluation cases.')
        if old['result'] != 'passed' and new['result'] == 'passed':
            fixed.append(new['id'])
        elif old['result'] == 'passed' and new['result'] != 'passed':
            regressed.append(new['id'])
    return {'fixed_case_ids': fixed, 'regressed_case_ids': regressed,
            'net_pass_change': current['counts']['passed'] - baseline['counts']['passed'],
            'baseline_counts': baseline['counts'], 'baseline_metrics': baseline['metrics'],
            'baseline_results': baseline['results']}


def save_report(path, report, inputs):
    """Replace a complete report atomically, without overwriting an input file."""
    target = path.resolve()
    for source in inputs:
        if target == source.resolve() or (target.exists() and target.samefile(source)):
            raise ValueError('The output must be different from every input file.')
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', newline='\n',
                                         dir=target.parent, delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(json.dumps(report, indent=2) + '\n')
        os.replace(temporary, target)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--knowledge-base', type=Path, default=data_path('store_support_knowledge.example.json'))
    parser.add_argument('--baseline-knowledge-base', type=Path, help='Compare an earlier collection using the same cases and review date')
    parser.add_argument('--cases', type=Path, default=data_path('store_support_evaluation.json'))
    parser.add_argument('--output', type=Path, help='Save JSON to this file, creating parent folders')
    parser.add_argument('--as-of', type=date.fromisoformat, default=date.today(), help='Review and expiry date for the evaluation')
    args = parser.parse_args()
    try:
        collection_raw = read_input(args.knowledge_base)
        cases_raw = read_input(args.cases)
        knowledge = Knowledge(Collection.model_validate(strict_json(collection_raw)))
        suite = Suite.model_validate(strict_json(cases_raw))
        baseline = None
        if args.baseline_knowledge_base:
            baseline_raw = read_input(args.baseline_knowledge_base)
            baseline = Knowledge(Collection.model_validate(strict_json(baseline_raw)))
            known_sources = {article.id for collection in (knowledge, baseline)
                             for article in collection.collection.articles}
            if any(case.expected_source and case.expected_source not in known_sources for case in suite.cases):
                raise ValueError('An expected source is absent from both collections.')
        report = evaluate(knowledge, suite, args.as_of, require_expected_sources=baseline is None)
        report['application_version'] = __version__
        report['collection_sha256'] = hashlib.sha256(collection_raw).hexdigest()
        report['cases_sha256'] = hashlib.sha256(cases_raw).hexdigest()
        if baseline is not None:
            baseline_report = evaluate(baseline, suite, args.as_of, require_expected_sources=False)
            report['comparison'] = compare(report, baseline_report)
            report['comparison']['baseline_sha256'] = hashlib.sha256(baseline_raw).hexdigest()
    except (OSError, ValueError, RecursionError):
        parser.error('Invalid collection or evaluation cases. Check JSON, source IDs, and file size.')
    if args.output:
        inputs = [args.knowledge_base, args.cases]
        if args.baseline_knowledge_base:
            inputs.append(args.baseline_knowledge_base)
        try:
            save_report(args.output, report, inputs)
        except (OSError, ValueError):
            parser.error('Cannot save report. Choose a writable output path different from every input file.')
        print(f'Saved evaluation report to {args.output}', file=sys.stderr)
    else:
        print(json.dumps(report, indent=2))
    return int(report['counts']['passed'] != report['cases'])


if __name__ == '__main__':
    raise SystemExit(main())
