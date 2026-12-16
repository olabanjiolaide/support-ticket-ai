"""Explicitly saved guided conversations attached to immutable original requests."""
from contextlib import closing
import json
from uuid import uuid4, uuid5, UUID
from .chat_guides import GUIDES, source, topics
from .request_store import RequestMissing, StoreConflict, lifecycle, now, payload_hash


class ChatStore:
    def __init__(self, repository):
        self.repository = repository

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

    def response(self, db, request):
        row = db.execute('SELECT document_json FROM request_conversations WHERE request_id=?', (request['id'],)).fetchone()
        document = json.loads(row[0]) if row else self.initial(request)
        return {**document, 'request_id': request['id'], 'request_version': request['version'],
                'request_status': request['status'], 'read_only': request['status'] == 'resolved',
                'topics': [{'id': key, 'title': title} for key, (title, _) in GUIDES.items()],
                'guidance_scope': 'Demonstration guidance. No live account access or business actions. Human review remains required.'}

    def get(self, request_id):
        with closing(self.repository.connect()) as db, db:
            db.execute('BEGIN')
            request = db.execute('SELECT * FROM requests WHERE id=?', (request_id,)).fetchone()
            if request is None:
                raise RequestMissing('Saved request not found.')
            return self.response(db, request)

    def turn(self, request_id, *, revision, client_turn_id, action, text='', topic=None):
        digest = payload_hash({'revision': revision, 'action': action, 'text': text, 'topic': topic})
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
            document = json.loads(state[0]) if state else self.initial(request)
            if document['revision'] != revision:
                raise StoreConflict('The conversation changed in another tab. Reload the conversation; your unsent message is kept.')
            if len(document['messages']) >= 120:
                raise StoreConflict('The conversation reached its 120-message limit. Review the saved transcript before continuing in a new request.')
            active = next((need for need in document['needs'] if need['topic'] == document['active_topic']), None)
            if action == 'choose_topic':
                if topic not in GUIDES:
                    raise StoreConflict('Choose a supported topic.')
                active = next((need for need in document['needs'] if need['topic'] == topic), None)
                if active is None:
                    active = {'topic': topic, 'title': GUIDES[topic][0], 'status': 'guidance_offered'}
                    document['needs'].append(active)
                else:
                    active['status'] = 'guidance_offered'
                document['active_topic'] = topic
                self.add(document, 'customer', 'Help with: '+GUIDES[topic][0])
                guide = source(topic)
                self.add(document, 'assistant', guide['text'], [guide])
            elif action == 'message':
                self.add(document, 'customer', text)
                document['suggested_topics'] = topics(text)
                self.add(document, 'assistant', 'Your details are saved. Choose the issue you want guidance for, or request human help for an answer based on these details. Use “This helped” only if the issue is fixed.')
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
