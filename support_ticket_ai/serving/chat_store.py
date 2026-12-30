"""Explicitly saved guided conversations attached to immutable original requests."""
from contextlib import closing
import json
from uuid import uuid4, uuid5, UUID
from ..core.chat_guides import GUIDES, topics
from ..core.support_knowledge import Knowledge
from .request_store import RequestMissing, StoreConflict, lifecycle, now, payload_hash


class ChatStore:
    def __init__(self, repository, knowledge=...):
        self.repository = repository
        self.knowledge = Knowledge() if knowledge is ... else knowledge

    @staticmethod
    def add(document, role, text, sources=None):
        document['messages'].append({'id': str(uuid4()), 'role': role, 'text': text,
                                     'sources': sources or [], 'created_at': now()})

    def initial(self, request):
        document = {'revision': 0, 'active_topic': None, 'needs': [], 'messages': [],
                    'suggested_topics': topics(request['message']), 'handoff_requested': False}
        self.add(document, 'customer', request['message'])
        self.add(document, 'assistant', 'Which issue would you like help with first? Choose a topic below. You can address more than one issue in this conversation.')
        for index, message in enumerate(document['messages']):
            message['id'] = str(uuid5(UUID(request['id']), f'initial-chat-{index}'))
            message['created_at'] = request['created_at']
        return document

    @staticmethod
    def identify(document, request_id):
        for index, need in enumerate(document['needs']):
            need.setdefault('id', str(uuid5(UUID(request_id), f'chat-issue-{index}')))
        if 'active_need_id' not in document:
            active = next((n for n in document['needs'] if n['topic'] == document['active_topic']), None)
            document['active_need_id'] = active['id'] if active else None
        return document

    def response(self, db, request):
        row = db.execute('SELECT document_json FROM request_conversations WHERE request_id=?', (request['id'],)).fetchone()
        document = self.identify(json.loads(row[0]) if row else self.initial(request), request['id'])
        return {**document, 'request_id': request['id'], 'request_version': request['version'],
                'request_status': request['status'], 'read_only': request['status'] == 'resolved',
                'topics': [{'id': key, 'title': title} for key, (title, _) in GUIDES.items()],
                'knowledge_available': self.knowledge is not None,
                'suggested_questions': self.knowledge.questions(document['active_topic']) if self.knowledge else [],
                'guidance_scope': self.knowledge.scope if self.knowledge else 'Guidance unavailable. The saved transcript and human handoff remain available.'}

    def get(self, request_id):
        with closing(self.repository.connect()) as db, db:
            db.execute('BEGIN')
            request = db.execute('SELECT * FROM requests WHERE id=?', (request_id,)).fetchone()
            if request is None:
                raise RequestMissing('Saved request not found.')
            return self.response(db, request)

    def turn(self, request_id, *, revision, client_turn_id, action, text='', topic=None, need_id=None):
        payload = {'revision': revision, 'action': action, 'text': text, 'topic': topic}
        if need_id is not None: payload['need_id'] = str(need_id)
        digest = payload_hash(payload)
        with closing(self.repository.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            request = db.execute('SELECT * FROM requests WHERE id=?', (request_id,)).fetchone()
            if request is None:
                raise RequestMissing('Saved request not found.')
            old = db.execute('SELECT payload_hash FROM conversation_turn_keys WHERE request_id=? AND client_turn_id=?',
                             (request_id, str(client_turn_id))).fetchone()
            if old:
                if old[0] != digest:
                    raise StoreConflict('This send key was already used for another message.')
                return self.response(db, request)
            if request['status'] == 'resolved':
                raise StoreConflict('Reopen the resolved request before adding conversation messages.')
            state = db.execute('SELECT document_json FROM request_conversations WHERE request_id=?', (request_id,)).fetchone()
            document = self.identify(json.loads(state[0]) if state else self.initial(request), request_id)
            if document['revision'] != revision:
                raise StoreConflict('The conversation changed in another tab. Reload the conversation; your unsent message is kept.')
            if document['handoff_requested'] and action == 'handoff':
                raise StoreConflict('Human help has already been requested; the saved transcript is in the request history.')
            if len(document['messages']) >= 120 and action != 'handoff':
                raise StoreConflict('The conversation reached its 120-message limit. Review the saved transcript before continuing in a new request.')
            active = next((need for need in document['needs'] if need['id'] == document['active_need_id']), None)
            if action == 'select_issue':
                selected = next((n for n in document['needs'] if n['id'] == str(need_id)), None)
                if selected is None: raise StoreConflict('This issue is not part of the saved conversation.')
                document['active_need_id'] = selected['id']; document['active_topic'] = selected['topic']
                self.add(document, 'customer', 'Continue with: '+selected['title'])
                self.add(document, 'assistant', 'Now discussing '+selected['title']+'. Ask a follow-up question or request human help.')
            elif action in {'choose_topic','new_issue'}:
                if topic not in GUIDES:
                    raise StoreConflict('Choose a supported topic.')
                candidates = [need for need in document['needs'] if need['topic'] == topic]
                if action == 'new_issue':
                    active = None
                elif active is None or active['topic'] != topic:
                    if len(candidates) > 1:
                        raise StoreConflict('Several saved issues have this topic. Select one under Your issues.')
                    active = candidates[0] if candidates else None
                existing = active is not None
                if active is None:
                    if len(document['needs']) >= 12: raise StoreConflict('A conversation supports up to twelve issues; start a new request for additional issues.')
                    count = sum(n['topic'] == topic for n in document['needs']) + 1
                    active = {'id':str(uuid4()), 'topic': topic, 'title': GUIDES[topic][0]+(f' ({count})' if count > 1 else ''), 'status': 'guidance_offered'}
                    document['needs'].append(active)
                document['active_topic'] = topic
                document['active_need_id'] = active['id']
                self.add(document, 'customer', 'Help with: '+GUIDES[topic][0])
                if existing:
                    self.add(document, 'assistant', 'Now discussing '+active['title']+'. Your recorded outcome is kept. Ask a follow-up question or request human help.')
                else:
                    guide = self.knowledge.guide(topic)
                    if guide:
                        self.add(document, 'assistant', guide['text'], [guide])
                    else:
                        active['status'] = 'needs_followup'
                        self.add(document, 'assistant', 'Choose a suggested question to look for relevant approved guidance, or request human help. I cannot assume a store policy.')
            elif action == 'message':
                self.add(document, 'customer', text)
                document['suggested_topics'] = topics(text)
                mentioned = topics(text)
                alternatives = [n for n in document['needs'] if mentioned and n['topic'] == mentioned[0]]
                if len(alternatives) > 1 and document['active_topic'] != mentioned[0]:
                    guide, outcome = None, 'choose_issue'
                else:
                    guide, outcome = self.knowledge.retrieve(text, document['active_topic'])
                document['last_response_kind'] = outcome
                if guide:
                    selected = guide.get('topic') or guide['id'].removeprefix('demo-')
                    need = active if active and active['topic'] == selected else next((n for n in document['needs'] if n['topic'] == selected), None)
                    if need is None:
                        if len(document['needs']) >= 12: raise StoreConflict('A conversation supports up to twelve issues; start a new request for additional issues.')
                        need = {'id':str(uuid4()), 'topic': selected, 'title': GUIDES[selected][0], 'status':'guidance_offered'}
                        document['needs'].append(need)
                    need['status'] = 'guidance_offered'
                    document['active_topic'] = selected
                    document['active_need_id'] = need['id']
                    self.add(document, 'assistant', guide['text'], [guide])
                elif outcome == 'choose_issue':
                    self.add(document, 'assistant', 'Which issue does this question concern? Choose one issue below so I can look for relevant guidance. Your details are saved.')
                else:
                    if (active and active['status'] != 'customer_reports_fixed'
                            and (not mentioned or mentioned == [active['topic']])):
                        active['status'] = 'needs_followup'
                    reason = 'The matching sources disagree.' if outcome == 'conflicting_sources' else 'I could not find an approved answer for this question.'
                    self.add(document, 'assistant', reason+' Your details are saved. Try a suggested question, choose another issue, or request human help. I cannot check live accounts or assume a store policy.')
            elif action == 'need_more_help':
                if active is None:
                    raise StoreConflict('Choose an issue before recording that you still need help.')
                active['status'] = 'needs_followup'
                self.add(document, 'customer', 'I still need help with: '+active['title'])
                self.add(document, 'assistant', 'What happened when you tried the guidance? Describe the result without passwords or payment-card details, or request human help. This issue remains open.')
            elif action == 'resolved':
                if active is None or active['status'] != 'guidance_offered':
                    raise StoreConflict('Choose an issue and read its guidance before recording an outcome.')
                active['status'] = 'customer_reports_fixed'
                self.add(document, 'customer', 'This helped: '+active['title'])
                self.add(document, 'assistant', 'Recorded that this guidance helped with '+active['title']+'. Choose another issue if you need help with it. The saved request still needs human review before formal closure.')
            elif action == 'handoff':
                document['handoff_requested'] = True
                for need in document['needs']:
                    if need['status'] != 'customer_reports_fixed':
                        need['status'] = 'human_help_requested'
                self.add(document, 'customer', 'I need human help with this request.')
                self.add(document, 'assistant', 'Human help requested. This request and its saved conversation are now in the local review queue. No message has been sent to an external support team.')
                before = lifecycle(request)
                timestamp = now()
                db.execute("UPDATE requests SET status='needs_clarification',review_state='pending',confirmed_category=NULL,version=version+1,updated_at=? WHERE id=?", (timestamp, request_id))
                updated = db.execute('SELECT * FROM requests WHERE id=?', (request_id,)).fetchone()
                self.repository.event(db, request_id, 'Customer chat', 'chat_handoff', 'Human help requested; review the saved conversation.', before, lifecycle(updated), timestamp)
                request = updated
            else:
                raise StoreConflict('Unknown conversation action.')
            document['revision'] += 1
            db.execute('INSERT INTO request_conversations VALUES(?,?) ON CONFLICT(request_id) DO UPDATE SET document_json=excluded.document_json',
                       (request_id, json.dumps(document, ensure_ascii=False)))
            db.execute('INSERT INTO conversation_turn_keys VALUES(?,?,?)', (request_id, str(client_turn_id), digest))
            return self.response(db, request)

    def packet(self, request_id):
        document = self.get(request_id)
        # Export is a faithful transcript snapshot, not a generated interpretation.
        sources = {s['id']+':'+s['sha256']:s for m in document['messages'] for s in m['sources']}
        return {'schema_version':1, 'kind':'support_handoff_snapshot', 'request_id':request_id,
                'request_version':document['request_version'], 'conversation_revision':document['revision'],
                'request_status':document['request_status'], 'handoff_requested':document['handoff_requested'],
                'original_message':document['messages'][0]['text'], 'issues':document['needs'],
                'active_topic':document['active_topic'], 'active_need_id':document['active_need_id'], 'transcript':document['messages'],
                'sources':list(sources.values()), 'external_team_notified':False,
                'requires_human_review':True, 'generated_at':now()}
