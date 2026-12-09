from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sse_starlette import EventSourceResponse

from rag.api import db
from rag.api.deps import Chat, Pool
from rag.api.routes.threads import not_found
from rag.api.sse import chat_event_response
from rag.contracts import FiltersIn

router = APIRouter(prefix="/threads", tags=["chat"])


class ChatRequest(BaseModel):
    message: str
    filters: FiltersIn = FiltersIn()


@router.post("/{thread_id}/chat", response_class=EventSourceResponse)
async def chat(pool: Pool, chat: Chat, thread_id: UUID, body: ChatRequest) -> EventSourceResponse:
    message = body.message.strip()
    if not message:
        raise HTTPException(status_code=422, detail="Wiadomość nie może być pusta.")
    if await db.touch_for_chat(pool, thread_id, message) is None:
        raise not_found(thread_id)
    return chat_event_response(chat.stream(str(thread_id), message, body.filters), str(thread_id))
