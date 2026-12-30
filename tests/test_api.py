"""Tests for the HTTP API, with a fake model instead of OpenAI."""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from app import sessions, tasks
from app.main import app, get_client, get_conn
from tests.test_agent import FakeModel, calls, says


@pytest.fixture
def api(conn, monkeypatch):
    """Give the test an API client that uses the test database."""
    monkeypatch.setattr(sessions, "_sessions", {})
    app.dependency_overrides[get_conn] = lambda: conn
    yield TestClient(app)
    app.dependency_overrides.clear()


def use_model(*responses):
    model = FakeModel(*responses)
    app.dependency_overrides[get_client] = lambda: model
    return model


def send(api, message, session_id="s1"):
    response = api.post("/chat", json={"session_id": session_id, "message": message})
    assert response.status_code == 200
    return response.json()


def ask_to_delete(api, conn):
    task = tasks.add_task(conn, "Shopping")
    model = use_model(
        calls("delete_task", task_id=task["id"]), says("Confirm?"), says("Ok.")
    )
    return task, model, send(api, "Delete shopping")["pending_delete"]


def test_chat_remembers_conversation(api):
    model = use_model(says("Hello!"), says("Fine."))

    assert send(api, "Hi") == {"reply": "Hello!", "pending_delete": None}
    send(api, "How are you?")

    assert model.requests[1]["input"][0] == {"role": "user", "content": "Hi"}


def test_sessions_are_separate(api):
    model = use_model(says("Hello!"), says("Hello!"))

    send(api, "Hi", "s1")
    send(api, "Hey", "s2")

    assert model.requests[1]["input"] == [{"role": "user", "content": "Hey"}]


def test_confirm_deletes_task_and_tells_model(api, conn):
    task, model, pending = ask_to_delete(api, conn)
    assert tasks.get_task(conn, task["id"]) is not None

    response = api.post(f"/deletions/{pending['id']}/confirm", json={"session_id": "s1"})
    send(api, "Done?")

    assert response.status_code == 200
    assert tasks.get_task(conn, task["id"]) is None
    assert "Shopping" in model.requests[2]["input"][-2]["content"]


def test_cancel_keeps_task(api, conn):
    task, _, pending = ask_to_delete(api, conn)

    response = api.post(f"/deletions/{pending['id']}/cancel", json={"session_id": "s1"})

    assert response.status_code == 200
    assert tasks.get_task(conn, task["id"]) is not None
    assert send(api, "What now?")["pending_delete"] is None


@pytest.mark.parametrize("pending_id, session_id", [("wrong", "s1"), (None, "s2")])
def test_wrong_id_or_session_deletes_nothing(api, conn, pending_id, session_id):
    task, _, pending = ask_to_delete(api, conn)

    response = api.post(
        f"/deletions/{pending_id or pending['id']}/confirm",
        json={"session_id": session_id},
    )

    assert response.status_code == 404
    assert tasks.get_task(conn, task["id"]) is not None


def test_confirmation_works_only_once(api, conn):
    _, _, pending = ask_to_delete(api, conn)
    url = f"/deletions/{pending['id']}/confirm"

    assert api.post(url, json={"session_id": "s1"}).status_code == 200
    assert api.post(url, json={"session_id": "s1"}).status_code == 404


def test_history_keeps_only_last_turns():
    session = sessions.Session(turns=[[n, n] for n in range(sessions.MAX_TURNS + 3)])

    history = session.get_history()

    assert history[0] == 3
    assert len(history) == 2 * sessions.MAX_TURNS


def test_tasks_endpoint_returns_unfinished_tasks(api, conn):
    tasks.add_task(conn, "Shopping", date(2026, 1, 2), "high")
    done = tasks.add_task(conn, "Done")
    tasks.complete_task(conn, done["id"])

    assert api.get("/tasks").json() == [
        {"title": "Shopping", "priority": "high", "due_date": "2026-01-02"}
    ]


def test_deletions_wait_together(api, conn):
    first, second, third = (tasks.add_task(conn, title) for title in "ABC")
    use_model(
        calls("delete_task", task_id=first["id"]),
        calls("delete_task", task_id=second["id"]),
        says("Confirm?"),
        calls("delete_task", task_id=third["id"]),
        says("Confirm?"),
    )

    old = send(api, "Delete A and B")["pending_delete"]
    new = send(api, "Delete C too")["pending_delete"]
    assert list(new["tasks"].values()) == ["A", "B", "C"]

    data = {"session_id": "s1"}
    assert api.post(f"/deletions/{old['id']}/confirm", json=data).status_code == 404
    assert api.post(f"/deletions/{new['id']}/confirm", json=data).status_code == 200
    assert tasks.list_tasks(conn) == []