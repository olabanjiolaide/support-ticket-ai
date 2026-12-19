"""Validated, versioned support passages with conservative extractive retrieval."""
from datetime import date
import hashlib
import json
from pathlib import Path
import re
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator
from .chat_guides import GUIDES, source, topics

Topic = Literal['account', 'payment', 'delivery', 'refund', 'subscription', 'other']


class Article(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    id: Annotated[str, Field(pattern=r'^[a-z][a-z0-9-]{1,79}$')]
    topic: Topic
    title: Annotated[str, Field(min_length=1, max_length=160)]
    version: Annotated[int, Field(ge=1)]
    text: Annotated[str, Field(min_length=1, max_length=1800)]
    questions: Annotated[list[Annotated[str, Field(min_length=3, max_length=200)]], Field(min_length=1, max_length=12)]
    approved: bool = False
    approved_by: Annotated[str, Field(max_length=80)] = ''
    reviewed_on: str = ''
    expires_on: str | None = None

    @model_validator(mode='after')
    def approval(self):
        if not self.title.strip() or not self.text.strip() or any(not q.strip() for q in self.questions):
            raise ValueError('Support content cannot be blank.')
        if self.approved and (not self.approved_by.strip() or not self.reviewed_on):
            raise ValueError('Approved content needs a reviewer and review date.')
        reviewed = date.fromisoformat(self.reviewed_on) if self.reviewed_on else None
        expiry = date.fromisoformat(self.expires_on) if self.expires_on else None
        if reviewed and expiry and expiry < reviewed:
            raise ValueError('Expiry precedes review date.')
        return self


class Collection(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    schema_version: Literal[1]
    name: Annotated[str, Field(min_length=1, max_length=80)]
    scope: Literal['demonstration', 'organization']
    articles: Annotated[list[Article], Field(min_length=1, max_length=100)]

    @model_validator(mode='before')
    @classmethod
    def version_type(cls, value):
        if isinstance(value, dict) and type(value.get('schema_version')) is not int:
            raise ValueError('Knowledge schema version must be an integer.')
        return value

    @model_validator(mode='after')
    def unique_ids(self):
        if not self.name.strip(): raise ValueError('Knowledge name cannot be blank.')
        if len({a.id for a in self.articles}) != len(self.articles):
            raise ValueError('Duplicate article ID.')
        return self


STOP = set('a an the i my me it this that is are was were be been to for of on in and or do does did how what when where can could would please with you your have has help need still'.split())


NEGATION = {'not', 'never'}


def tokens(text):
    normalized = re.sub(r"\b(?:cannot|dont|[a-z]+n['’]t)\b", 'not', text.casefold())
    return set(re.findall(r'[^\W_]+', normalized)) - STOP


def strict_json(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result: raise ValueError('Duplicate JSON key.')
            result[key] = value
        return result
    return json.loads(raw, object_pairs_hook=pairs)


class Knowledge:
    def __init__(self, collection=None):
        self.collection = collection

    @classmethod
    def load(cls, path):
        with Path(path).open('rb') as handle: raw = handle.read(512*1024+1)
        if len(raw) > 512*1024: raise ValueError('Knowledge collection too large.')
        return cls(Collection.model_validate(strict_json(raw)))

    def available(self, as_of=None):
        today = as_of or date.today()
        return [a for a in self.collection.articles if a.approved and
                date.fromisoformat(a.reviewed_on) <= today and
                (not a.expires_on or date.fromisoformat(a.expires_on) >= today)] if self.collection else []

    @property
    def scope(self):
        if self.collection:
            return f'{self.collection.name} · {self.collection.scope} guidance. No live account access or business actions.'
        return 'Demonstration guidance. No live account access or business actions. Human review remains required.'

    def snapshot(self, article):
        record = article.model_dump()
        return {'id':article.id, 'topic':article.topic, 'version':article.version, 'title':article.title, 'text':article.text,
                'scope':f'{self.collection.name} · {self.collection.scope} content, approved by {article.approved_by} on {article.reviewed_on}.',
                'sha256':hashlib.sha256(json.dumps(record,sort_keys=True,ensure_ascii=False).encode()).hexdigest(),
                'approved_by':article.approved_by, 'reviewed_on':article.reviewed_on, 'expires_on':article.expires_on}

    def guide(self, topic):
        if not self.collection: return source(topic)
        articles = [a for a in self.available() if a.topic == topic]
        return self.snapshot(articles[0]) if len(articles) == 1 else None

    def questions(self, topic):
        if not self.collection:
            return {'account':['My recovery link expired','I cannot reset my password'],
                    'payment':['I was charged twice'], 'delivery':['Where is my order?'],
                    'refund':['How do I check my refund?'], 'subscription':['How do I cancel my subscription?']}.get(topic, [])
        return [q for a in self.available() if a.topic == topic for q in a.questions][:4]

    def retrieve(self, text, active_topic, *, as_of=None):
        """Return one complete approved passage, never a generated policy claim."""
        mentioned = topics(text)
        # Multiple issues or disagreement with selected context require explicit topic selection.
        if len(mentioned) > 1: return None, 'choose_issue'
        selected = mentioned[0] if mentioned else active_topic
        if not selected: return None, 'choose_issue'
        if not self.collection:
            words = tokens(text)
            # Default guides cannot answer arbitrary policy/account questions.
            if selected == 'account' and 'expired' in words and not words & NEGATION:
                record = {'id':'demo-account-expired', 'topic':'account', 'version':1,
                          'title':'Expired recovery link',
                          'text':'Request a fresh recovery link from the official sign-in page. Use the most recent link you receive. If that link also fails, save the error message for a support reviewer. Never share the recovery link, passwords or one-time codes in this conversation.',
                          'scope':'Demonstration guidance; not an organization-approved support policy.'}
                record['sha256'] = hashlib.sha256(json.dumps(record,sort_keys=True).encode()).hexdigest()
                return record, 'guidance'
            if selected == 'account' and words & {'reset','recover','recovery','password','login'}:
                return source(selected), 'guidance'
            if any(text.casefold().strip().rstrip('?.!') == q.casefold().rstrip('?.!') for q in self.questions(selected)):
                return source(selected), 'guidance'
            return None, 'needs_source'
        query = tokens(text)
        scored = []
        for article in self.available(as_of):
            if article.topic != selected: continue
            score = 0.0
            for question in article.questions:
                expected = tokens(question)
                if bool(query & NEGATION) != bool(expected & NEGATION):
                    continue
                overlap = len((query & expected) - NEGATION)
                if overlap >= 2 or (selected == active_topic and len(query) == 1 and overlap == 1):
                    score = max(score, .8 if len(query) == 1 and selected == active_topic else overlap/max(len(query),len(expected),1))
            if score >= .65: scored.append((score,article))
        scored.sort(key=lambda item:item[0], reverse=True)
        if not scored: return None, 'needs_source'
        best_score, best_article = scored[0]
        if any(best_score - score < .1 and article.text != best_article.text
               for score, article in scored[1:]):
            return None, 'conflicting_sources'
        return self.snapshot(best_article), 'guidance'
