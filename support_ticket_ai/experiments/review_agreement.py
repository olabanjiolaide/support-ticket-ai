"""Compare two blinded review sessions on the frozen audit partition.

This is label agreement, not a model evaluation or proof of independent annotation.
Original review sessions and customer text are never emitted in the output.
"""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

from .freeze_review import verify_manifest
from .review_cases import load_cases, validate_progress


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def agreement(cases_path: Path, manifest_path: Path, first_path: Path, second_path: Path) -> dict:
    reservation = verify_manifest(cases_path, manifest_path)
    cases = load_cases(cases_path)
    audit = set(reservation['partition_case_ids']['audit'])
    sessions = [json.loads(path.read_text(encoding='utf-8-sig'))
                for path in (first_path, second_path)]
    reviewers = []
    reviewed = []
    for session in sessions:
        if not isinstance(session, dict):
            raise ValueError('Expected review object.')
        reviewer = session.get('reviewer')
        if not isinstance(reviewer, str) or not reviewer.strip():
            raise ValueError('Reviewer identifier required.')
        if (session.get('status') != 'human_annotation_pilot_not_adjudicated'
                or session.get('model_predictions_shown') is not False):
            raise ValueError('Expected a blinded, unreconciled human review session.')
        validate_progress(session, cases_path, reviewer, cases)
        rows = {row['case_id']: row for row in session['records']}
        if not audit.issubset(rows):
            raise ValueError('Both reviewers must label every reserved audit case.')
        reviewers.append(reviewer.strip().casefold())
        reviewed.append(rows)
    if reviewers[0] == reviewers[1]:
        raise ValueError('Two distinct reviewer identifiers required.')
    if not audit:
        raise ValueError('Empty audit partition.')

    a, b = reviewed
    count_a, count_b = Counter(), Counter()
    by_family = {}
    disagreements = []
    kind_matches = exact_matches = 0
    for key in sorted(audit):
        left, right = a[key], b[key]
        kind_a, kind_b = left['kind'], right['kind']
        count_a[kind_a] += 1
        count_b[kind_b] += 1
        kind_match = kind_a == kind_b
        label_match = kind_match and set(left['categories']) == set(right['categories'])
        kind_matches += kind_match
        exact_matches += label_match
        family = by_family.setdefault(left['family_id'], {'rows': 0, 'kind_matches': 0, 'exact_matches': 0})
        family['rows'] += 1
        family['kind_matches'] += kind_match
        family['exact_matches'] += label_match
        if not label_match:
            disagreements.append({'case_id': key, 'kind_agrees': kind_match})

    n = len(audit)
    # Discrete form avoids numerical cancellation at the degenerate expected-agreement=1 case.
    expected_numerator = sum(count_a[k] * count_b[k] for k in count_a)
    kappa = ((kind_matches * n - expected_numerator) / (n*n - expected_numerator)
             if expected_numerator != n*n else None)
    return {
        'schema_version': 1,
        'experiment': 'blinded_audit_partition_reviewer_agreement',
        'canonical_cases_sha256': reservation['canonical_cases_sha256'],
        'reservation_sha256': digest(manifest_path),
        'review_sha256': [digest(first_path), digest(second_path)],
        'partition': 'audit',
        'audit_rows': n,
        'kind_agreement': {'numerator': kind_matches, 'denominator': n, 'cohen_kappa': kappa},
        'exact_kind_and_category_set_agreement': {'numerator': exact_matches, 'denominator': n},
        'by_family': by_family,
        'unresolved_cases': disagreements,
        'model_evaluated': False,
        'independently_adjudicated': False,
        'limitations': [
            'Identifier and blind-status checks cannot authenticate reviewer independence.',
            'The reservation groups known scenario families, not semantic paraphrases.',
            'Unresolved disagreements are not ground truth and require separate adjudication.',
            'No fitted model, threshold, prediction, note, reviewer name or ticket text is exported.',
            'Agreement is not model accuracy or evidence of real-world generalization.'
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('cases', 'manifest', 'review_a', 'review_b', 'output'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    try:
        report = agreement(args.cases, args.manifest, args.review_a, args.review_b)
        with args.output.open('x', encoding='utf-8') as handle:
            json.dump(report, handle, indent=2, allow_nan=False)
            handle.write('\n')
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f'Error: {exc}', file=sys.stderr)
        return 1
    print(json.dumps({'audit_rows': report['audit_rows'],
                      'kind_agreement': report['kind_agreement'],
                      'exact_kind_and_category_set_agreement': report['exact_kind_and_category_set_agreement'],
                      'unresolved_cases': len(report['unresolved_cases'])}, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
