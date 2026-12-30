"""Inspect support knowledge eligibility without starting a server or model."""
import argparse
from datetime import date
import hashlib
import json
from pathlib import Path
import sys
from typing import get_args

from ..experiments.evaluate_support import read_input, save_report
from ..resources import data_path
from .support_knowledge import Collection, Knowledge, Topic, strict_json
from ..version import __version__


def inspect(collection, as_of, *, expires_within=30):
    knowledge = Knowledge(collection)
    available = {article.id for article in knowledge.available(as_of)}
    articles = []
    for article in collection.articles:
        reasons = []
        if not article.approved:
            reasons.append('not_approved')
        if not article.reviewed_on:
            reasons.append('missing_review_date')
        elif date.fromisoformat(article.reviewed_on) > as_of:
            reasons.append('future_review')
        remaining = (date.fromisoformat(article.expires_on) - as_of).days if article.expires_on else None
        if remaining is not None and remaining < 0:
            reasons.append('expired')
        articles.append({'id': article.id, 'topic': article.topic, 'version': article.version,
                         'eligible': article.id in available, 'exclusion_reasons': reasons,
                         'expires_in_days': remaining,
                         'expires_soon': article.id in available and remaining is not None
                         and 0 <= remaining <= expires_within})
    topic_counts = {topic: sum(a['eligible'] and a['topic'] == topic for a in articles)
                    for topic in get_args(Topic)}
    return {'schema_version': 1, 'application_version': __version__, 'as_of': as_of.isoformat(),
            'scope': collection.scope, 'articles': articles, 'total_articles': len(articles),
            'eligible_articles': len(available), 'excluded_articles': len(articles) - len(available),
            'eligible_by_topic': topic_counts,
            'topics_without_eligible_articles': [topic for topic, count in topic_counts.items() if not count],
            'expiry_warning_days': expires_within,
            'has_eligible_guidance': bool(available),
            'requires_answer_evaluation': True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--knowledge-base', type=Path, default=data_path('store_support_knowledge.example.json'))
    parser.add_argument('--as-of', type=date.fromisoformat, default=date.today())
    parser.add_argument('--expires-within', type=int, default=30, help='Expiry warning window in days (0–365)')
    parser.add_argument('--output', type=Path, help='Save JSON, creating parent folders')
    args = parser.parse_args()
    if not 0 <= args.expires_within <= 365:
        parser.error('--expires-within must be between 0 and 365.')
    try:
        raw = read_input(args.knowledge_base)
        collection = Collection.model_validate(strict_json(raw))
        report = inspect(collection, args.as_of, expires_within=args.expires_within)
        report['collection_sha256'] = hashlib.sha256(raw).hexdigest()
    except (OSError, ValueError, RecursionError):
        parser.error('Invalid knowledge collection. Check JSON, approval metadata, dates, and file size.')
    if args.output:
        try:
            save_report(args.output, report, [args.knowledge_base])
        except (OSError, ValueError):
            parser.error('Cannot save report. Choose a writable output path different from the knowledge file.')
        print(f'Saved knowledge check to {args.output}', file=sys.stderr)
    else:
        print(json.dumps(report, indent=2))
    return int(not report['has_eligible_guidance'])


if __name__ == '__main__':
    raise SystemExit(main())
