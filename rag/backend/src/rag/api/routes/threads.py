import uuid
from uuid import UUID

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel

from rag.api import db
from rag.api.deps import Chat, Pool
from rag.contracts import ChatMessage

router = APIRouter(prefix="/threads", tags=["threads"])


class ThreadCreate(BaseModel):
    id: UUID | None = None
    title: str | None = None


class ThreadPatch(BaseModel):
    title: str | None = None
    archived: bool | None = None


def not_found(thread_id: UUID) -> HTTPException:
    return HTTPException(status_code=404, detail=f"Wątek {thread_id} nie istnieje.")


async def require_thread(pool, thread_id: UUID) -> db.Thread:
    thread = await db.get_thread(pool, thread_id)
    if thread is None:
        raise not_found(thread_id)
    return thread


@router.get("", response_model=list[db.Thread])
async def list_threads(pool: Pool, archived: bool = False) -> list[db.Thread]:
    return await db.list_threads(pool, archived)


@router.post("", response_model=db.Thread, status_code=status.HTTP_201_CREATED)
async def create_thread(pool: Pool, response: Response, body: ThreadCreate | None = None) -> db.Thread:
    body = body or ThreadCreate()
    thread, created = await db.create_thread(pool, body.id or uuid.uuid4(), body.title)
    if not created:
        response.status_code = status.HTTP_200_OK
    return thread


@router.get("/{thread_id}", response_model=db.Thread)
async def get_thread(pool: Pool, thread_id: UUID) -> db.Thread:
    return await require_thread(pool, thread_id)


@router.patch("/{thread_id}", response_model=db.Thread)
async def patch_thread(pool: Pool, thread_id: UUID, body: ThreadPatch) -> db.Thread:
    changes = body.model_dump(exclude_unset=True)
    if changes.get("archived", False) is None:
        raise HTTPException(status_code=422, detail="Pole archived nie może być null.")
    thread = await db.update_thread(pool, thread_id, changes)
    if thread is None:
        raise not_found(thread_id)
    return thread


@router.delete("/{thread_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_thread(pool: Pool, chat: Chat, thread_id: UUID) -> Response:
    await require_thread(pool, thread_id)
    # Najpierw checkpointy: gdy to się nie uda, wątek zostaje widoczny i można ponowić.
    await chat.delete_thread(str(thread_id))
    await db.delete_thread(pool, thread_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{thread_id}/messages", response_model=list[ChatMessage])
async def get_messages(pool: Pool, chat: Chat, thread_id: UUID) -> list[ChatMessage]:
    await require_thread(pool, thread_id)
    return await chat.get_messages(str(thread_id))
