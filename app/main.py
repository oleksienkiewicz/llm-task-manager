"""HTTP API for the task manager."""

from collections.abc import Iterator
from functools import lru_cache
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from openai import OpenAI
from psycopg import Connection
from pydantic import BaseModel, Field

from app import tasks
from app.agent import run_agent
from app.database import get_connection
from app.sessions import PendingDelete, Session, find_pending_delete, get_session

app = FastAPI(title="LLM Task Manager")


class ChatRequest(BaseModel):
    session_id: str
    message: str = Field(min_length=1, max_length=1000)


class ChatResponse(BaseModel):
    reply: str
    pending_delete: PendingDelete | None


class DeletionRequest(BaseModel):
    session_id: str


class DeletionResponse(BaseModel):
    message: str


def get_conn() -> Iterator[Connection]:
    """Give the endpoint a connection. Commit when it finishes without an error."""
    with get_connection() as conn:
        yield conn


@lru_cache
def get_client() -> OpenAI:
    """Create the OpenAI client once."""
    return OpenAI()


Conn = Annotated[Connection, Depends(get_conn, scope="function")]
Client = Annotated[OpenAI, Depends(get_client)]


@app.post("/chat")
def chat(request: ChatRequest, conn: Conn, client: Client) -> ChatResponse:
    """Handle one user message."""
    session = get_session(request.session_id)

    reply, turn = run_agent(client, conn, session.get_history(), request.message)
    session.turns.append(turn)

    pending = find_pending_delete(turn)
    if pending is not None:
        session.pending_delete = pending

    return ChatResponse(reply=reply, pending_delete=session.pending_delete)


@app.post("/deletions/{pending_delete_id}/confirm")
def confirm_deletion(
    pending_delete_id: str, request: DeletionRequest, conn: Conn
) -> DeletionResponse:
    """Delete the task after the user's confirmation."""
    session = get_session(request.session_id)
    pending = _take_or_404(session, pending_delete_id)
    tasks.delete_task(conn, pending.task_id)
    session.add_note(f'The user confirmed. Task "{pending.title}" was deleted.')
    return DeletionResponse(message=f"Potwierdzono. Zadanie {pending.title} usunięto.")


@app.post("/deletions/{pending_delete_id}/cancel")
def cancel_deletion(
    pending_delete_id: str, request: DeletionRequest
) -> DeletionResponse:
    """Keep the task and forget the pending deletion."""
    session = get_session(request.session_id)
    pending = _take_or_404(session, pending_delete_id)
    session.add_note(f'The user cancelled. Task "{pending.title}" was not deleted.')
    return DeletionResponse(message=f"Anulowano. Zadanie „{pending.title}” zostaje.")


def _take_or_404(session: Session, pending_delete_id: str) -> PendingDelete:
    """Return the pending deletion or stop with a 404 error."""
    pending = session.take_pending_delete(pending_delete_id)
    if pending is None:
        raise HTTPException(404, "Nie ma takiego usunięcia do potwierdzenia.")
    return pending
