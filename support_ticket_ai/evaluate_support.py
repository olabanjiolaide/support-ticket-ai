"""Run labeled questions against a support collection and report retrieval errors."""
import argparse
from collections import Counter
from datetime import date
import hashlib
import json
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .resources import data_path
from .support_knowledge import Collection, Knowledge, Topic, strict_json

Outcome = Literal['guidance', 'needs_source', 'choose_issue', 'conflicting_sources']


class Case(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    id: Annotated[str, Field(pattern=r'^[a-z][a-z0-9-]{1,79}$')]
    question: Annotated[str, Field(min_length=1, max_length=2000)]
    active_topic: Topic | None = None
    expected_outcome: Outcome
    expected_source: Annotated[str, Field(pattern=r'^[a-z][a-z0-9-]{1,79}$')] | None = None

    @model_validator(mode='after')
    def valid_expectation(self):
        if not self.question.strip():
            raise ValueError('Question cannot be blank.')
        if (self.expected_source is not None) != (self.expected_outcome == 'guidance'):
            raise ValueError('Only guidance cases require a source ID.')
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


def evaluate(knowledge, suite, as_of):
    article_ids = {article.id for article in knowledge.collection.articles}
    if any(case.expected_source and case.expected_source not in article_ids for case in suite.cases):
        raise ValueError('An expected source is absent from the collection.')
    counts = Counter({name: 0 for name in (
        'passed', 'unexpected_guidance', 'wrong_source', 'missing_guidance', 'wrong_fallback'
    )})
    results = []
    for case in suite.cases:
        passage, outcome = knowledge.retrieve(case.question, case.active_topic, as_of=as_of)
        source_id = passage['id'] if passage else None
        if (outcome, source_id) == (case.expected_outcome, case.expected_source):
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
                        'actual_source': source_id, 'result': result})
    return {'as_of': as_of.isoformat(), 'cases': len(results), 'counts': dict(counts), 'results': results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--knowledge-base', type=Path, default=data_path('store_support_knowledge.example.json'))
    parser.add_argument('--cases', type=Path, default=data_path('store_support_evaluation.json'))
    parser.add_argument('--as-of', type=date.fromisoformat, default=date.today(), help='Review and expiry date for the evaluation')
    args = parser.parse_args()
    try:
        collection_raw = read_input(args.knowledge_base)
        cases_raw = read_input(args.cases)
        knowledge = Knowledge(Collection.model_validate(strict_json(collection_raw)))
        suite = Suite.model_validate(strict_json(cases_raw))
        report = evaluate(knowledge, suite, args.as_of)
        report['collection_sha256'] = hashlib.sha256(collection_raw).hexdigest()
        report['cases_sha256'] = hashlib.sha256(cases_raw).hexdigest()
    except (OSError, ValueError, RecursionError):
        parser.error('Invalid collection or evaluation cases. Check JSON, source IDs, and file size.')
    print(json.dumps(report, indent=2))
    return int(report['counts']['passed'] != report['cases'])


if __name__ == '__main__':
    raise SystemExit(main())
