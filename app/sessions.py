"""Conversations kept in server memory."""

import json
from dataclasses import dataclass, field
from uuid import uuid4

MAX_TURNS = 10


@dataclass
class PendingDelete:
    """Tasks waiting for the user to confirm their deletion."""

    id: str
    tasks: dict[int, str]  # task id -> title

    def titles(self) -> str:
        """Return the titles as text."""
        return ", ".join(f"„{title}”" for title in self.tasks.values())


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

    def request_deletion(self, tasks: dict[int, str]) -> None:
        """Add tasks to the pending deletion. A new id makes old buttons invalid."""
        waiting = self.pending_delete.tasks if self.pending_delete else {}
        self.pending_delete = PendingDelete(str(uuid4()), waiting | tasks)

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


def find_deletions(turn: list) -> dict[int, str]:
    """Return the tasks the model asked to delete in this turn."""
    found = {}
    for item in turn:
        if not isinstance(item, dict) or item.get("type") != "function_call_output":
            continue
        data = json.loads(item["output"])
        if data.get("status") == "waiting_for_confirmation":
            found[data["task"]["id"]] = data["task"]["title"]
    return found