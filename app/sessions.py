"""Conversations kept in server memory."""

import json
from dataclasses import dataclass, field
from uuid import uuid4

MAX_TURNS = 10


@dataclass
class PendingDelete:
    """A deletion waiting for the user's confirmation."""

    id: str
    task_id: int
    title: str


@dataclass
class Session:
    """One conversation and its pending deletion."""

    turns: list[list] = field(default_factory=list)
    pending_delete: PendingDelete | None = None

    def get_history(self) -> list:
        """Return the items of the last turns as one flat list."""
        last_turns = self.turns[-MAX_TURNS:]
        return [item for turn in last_turns for item in turn]

    def add_note(self, text: str) -> None:
        """Tell the model what happened outside the chat."""
        self.turns[-1].append({"role": "developer", "content": text})

    def take_pending_delete(self, pending_delete_id: str) -> PendingDelete | None:
        """Return the pending deletion and clear it. Return None for a wrong id."""
        pending_delete = self.pending_delete
        if (pending_delete is None) or (pending_delete.id != pending_delete_id):
            return None
        else:
            self.pending_delete = None
            return pending_delete


_sessions: dict[str, Session] = {}


def get_session(session_id: str) -> Session:
    """Return the session, creating it on first use."""
    return _sessions.setdefault(session_id, Session())


def find_pending_delete(turn: list) -> PendingDelete | None:
    """Return the deletion requested in this turn, if any."""
    pending = None
    for item in turn:
        if not isinstance(item, dict) or item.get("type") != "function_call_output":
            continue
        data = json.loads(item["output"])
        if data.get("status") == "waiting_for_confirmation":
            pending = PendingDelete(
                id=str(uuid4()),
                task_id=data["task"]["id"],
                title=data["task"]["title"],
            )    
    return pending
