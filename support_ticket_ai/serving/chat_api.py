"""Guided support conversations; no model-generated claims or external actions."""
import logging
import sqlite3
from typing import Annotated, Literal
from uuid import UUID
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator
from .chat_store import ChatStore
from .request_store import RequestMissing, StoreConflict

logger = logging.getLogger("support_ticket_ai.chat_api")


class ChatTurn(BaseModel):
    model_config = ConfigDict(extra='forbid')
    revision: Annotated[int, Field(strict=True, ge=0)]
    client_turn_id: UUID
    action: Literal['message', 'choose_topic', 'new_issue', 'select_issue', 'resolved', 'need_more_help', 'handoff']
    text: Annotated[str, Field(strict=True, max_length=2000)] = ''
    topic: Literal['account', 'payment', 'delivery', 'refund', 'subscription', 'other'] | None = None

    need_id: UUID | None = None

    @model_validator(mode='after')
    def meaningful_turn(self):
        if (self.action == 'select_issue') != (self.need_id is not None):
            raise ValueError('Choose an issue ID only when switching an issue.')
        if self.action == 'message':
            if not self.text.strip() or self.topic is not None:
                raise ValueError('Enter a message without an action topic.')
        elif self.text or (self.action in {'choose_topic', 'new_issue'}) != (self.topic is not None):
            raise ValueError('Choose a topic only for a topic action; send text as a message.')
        return self


def register_chat_routes(application):
    def call(operation, request_id, **kwargs):
        repository = application.state.request_store
        if repository is None:
            raise HTTPException(503, 'Local request storage is unavailable.')
        knowledge = application.state.support_knowledge
        if knowledge is None and operation == 'turn' and kwargs.get('action') not in {'handoff','need_more_help','select_issue','resolved'}:
            raise HTTPException(503, 'Support knowledge is unavailable. Ask the local operator to check its configuration.')
        try:
            return getattr(ChatStore(repository, knowledge), operation)(str(request_id), **kwargs)
        except RequestMissing as error:
            raise HTTPException(404, str(error)) from error
        except StoreConflict as error:
            raise HTTPException(409, str(error)) from error
        except (sqlite3.Error, OSError) as error:
            logger.error('Conversation storage failed (%s)', type(error).__name__)
            raise HTTPException(503, 'Conversation storage could not complete the operation. Keep your message and retry.') from error

    @application.get('/requests/{request_id}/conversation')
    def conversation(request_id: UUID):
        return call('get', request_id)

    @application.get('/requests/{request_id}/conversation/handoff')
    def handoff_packet(request_id: UUID):
        return call('packet', request_id)

    @application.post('/requests/{request_id}/conversation')
    def turn(request_id: UUID, body: ChatTurn):
        return call('turn', request_id, **body.model_dump())
