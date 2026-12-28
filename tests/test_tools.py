"""Tests for the tools available to the model."""

import json

import pytest

from app import tasks
from app.tools import get_tool_definitions, run_tool


def call(conn, name, **arguments):
    """Call a tool the way the model does: JSON in, JSON out."""
    return json.loads(run_tool(conn, name, json.dumps(arguments)))


def test_model_sees_six_tools():
    names = [tool["name"] for tool in get_tool_definitions()]

    assert names == [
        "add_task",
        "list_tasks",
        "update_task",
        "complete_task",
        "reopen_task",
        "delete_task",
    ]


def test_add_task_returns_only_selected_fields(conn):
    result = call(conn, "add_task", title="Shopping", due_date="2026-01-02")

    assert result["task"]["due_date"] == "2026-01-02"
    assert result["task"]["priority"] == "medium"
    assert "created_at" not in result["task"]


def test_list_tasks_applies_filters(conn):
    tasks.add_task(conn, "Shopping")
    tasks.add_task(conn, "Learn Python")

    result = call(conn, "list_tasks", query="python")

    assert [task["title"] for task in result["tasks"]] == ["Learn Python"]


def test_list_tasks_status_all_includes_done(conn):
    task = tasks.add_task(conn, "Shopping")
    tasks.complete_task(conn, task["id"])

    assert len(call(conn, "list_tasks")["tasks"]) == 0
    assert len(call(conn, "list_tasks", status="all")["tasks"]) == 1


def test_complete_task_changes_status(conn):
    task = tasks.add_task(conn, "Shopping")

    result = call(conn, "complete_task", task_id=task["id"])

    assert result["task"]["status"] == "done"


def test_delete_task_only_asks_for_confirmation(conn):
    task = tasks.add_task(conn, "Shopping")

    result = call(conn, "delete_task", task_id=task["id"])

    assert result["status"] == "waiting_for_confirmation"
    assert tasks.get_task(conn, task["id"]) is not None


@pytest.mark.parametrize(
    "name", ["update_task", "complete_task", "reopen_task", "delete_task"]
)
def test_missing_task_returns_error(conn, name):
    assert call(conn, name, task_id=999) == {"error": "Task 999 not found"}


@pytest.mark.parametrize(
    "arguments",
    [
        '{"title": "Shopping", "priority": "urgent"}',
        '{"title": "Shopping", "due_date": "tomorrow"}',
        '{"title": "Shopping", "color": "red"}',
        "{}",
        "not json",
    ],
)
def test_invalid_arguments_return_error(conn, arguments):
    assert "error" in json.loads(run_tool(conn, "add_task", arguments))
    assert tasks.list_tasks(conn) == []


def test_unknown_tool_returns_error(conn):
    assert call(conn, "drop_table") == {"error": "Unknown tool: drop_table"}
