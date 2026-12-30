"""HTTP API for the task manager."""

from collections.abc import Iterator
from datetime import date
from functools import lru_cache
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from openai import OpenAI
from psycopg import Connection
from pydantic import BaseModel, Field

from app import tasks
from app.agent import run_agent
from app.database import get_connection
from app.sessions import PendingDelete, Session, find_deletions, get_session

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


class TaskResponse(BaseModel):
    title: str
    priority: str
    due_date: date | None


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


@app.get("/tasks")
def get_tasks(conn: Conn) -> list[TaskResponse]:
    """Return unfinished tasks."""
    return tasks.list_tasks(conn)


@app.post("/chat")
def chat(request: ChatRequest, conn: Conn, client: Client) -> ChatResponse:
    """Handle one user message."""
    session = get_session(request.session_id)

    reply, turn = run_agent(client, conn, session.get_history(), request.message)
    session.turns.append(turn)

    deletions = find_deletions(turn)
    if deletions:
        session.request_deletion(deletions)

    return ChatResponse(reply=reply, pending_delete=session.pending_delete)


@app.post("/deletions/{pending_delete_id}/confirm")
def confirm_deletion(
    pending_delete_id: str, request: DeletionRequest, conn: Conn
) -> DeletionResponse:
    """Delete the task after the user's confirmation."""
    session = get_session(request.session_id)
    pending = _take_or_404(session, pending_delete_id)
    for task_id in pending.tasks:
        tasks.delete_task(conn, task_id)
    session.add_note(f"The user confirmed. Deleted tasks: {pending.titles()}.")
    return DeletionResponse(message=f"Usunięto: {pending.titles()}.")


@app.post("/deletions/{pending_delete_id}/cancel")
def cancel_deletion(
    pending_delete_id: str, request: DeletionRequest
) -> DeletionResponse:
    """Keep the task and forget the pending deletion."""
    session = get_session(request.session_id)
    pending = _take_or_404(session, pending_delete_id)
    session.add_note(f"The user cancelled. Not deleted: {pending.titles()}.")
    return DeletionResponse(message=f"Anulowano. Zostają: {pending.titles()}.")


def _take_or_404(session: Session, pending_delete_id: str) -> PendingDelete:
    """Return the pending deletion or stop with a 404 error."""
    pending = session.take_pending_delete(pending_delete_id)
    if pending is None:
        raise HTTPException(404, "Nie ma takiego usunięcia do potwierdzenia.")
    return pending