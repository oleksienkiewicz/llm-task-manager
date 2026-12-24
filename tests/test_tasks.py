"""Tests for database operations on tasks."""

from datetime import date

import psycopg
import pytest

from app import tasks


def titles(rows):
    return [row["title"] for row in rows]


def test_add_task_sets_defaults(conn):
    task = tasks.add_task(conn, "Learn Python")

    assert task["status"] == "todo"
    assert task["priority"] == "medium"
    assert task["due_date"] is None


def test_add_task_rejects_blank_title(conn):
    with pytest.raises(psycopg.errors.CheckViolation):
        tasks.add_task(conn, "   ")


def test_list_tasks_hides_done_by_default(conn):
    tasks.add_task(conn, "Open")
    done = tasks.add_task(conn, "Done")
    tasks.complete_task(conn, done["id"])

    assert titles(tasks.list_tasks(conn)) == ["Open"]
    assert titles(tasks.list_tasks(conn, status="done")) == ["Done"]
    assert len(tasks.list_tasks(conn, status=None)) == 2


def test_list_tasks_searches_title_ignoring_case(conn):
    tasks.add_task(conn, "Learn Python")
    tasks.add_task(conn, "Shopping")

    assert titles(tasks.list_tasks(conn, query="python")) == ["Learn Python"]


def test_list_tasks_includes_both_range_dates(conn):
    for day in (1, 2, 3, 4):
        tasks.add_task(conn, f"Day {day}", date(2026, 1, day))

    rows = tasks.list_tasks(conn, due_from=date(2026, 1, 2), due_to=date(2026, 1, 3))

    assert titles(rows) == ["Day 2", "Day 3"]


def test_list_tasks_filters_by_priority(conn):
    tasks.add_task(conn, "Urgent", priority="high")
    tasks.add_task(conn, "Later", priority="low")

    assert titles(tasks.list_tasks(conn, priority="high")) == ["Urgent"]


def test_list_tasks_sorts_by_priority_then_due_date(conn):
    tasks.add_task(conn, "Low", date(2026, 1, 1), "low")
    tasks.add_task(conn, "Medium", date(2026, 1, 1), "medium")
    tasks.add_task(conn, "High without date", priority="high")
    tasks.add_task(conn, "High later", date(2026, 1, 9), "high")
    tasks.add_task(conn, "High sooner", date(2026, 1, 2), "high")

    assert titles(tasks.list_tasks(conn)) == [
        "High sooner",
        "High later",
        "High without date",
        "Medium",
        "Low",
    ]


def test_update_task_changes_only_given_fields(conn):
    task = tasks.add_task(conn, "Shopping", date(2026, 1, 1), "low", "Milk")

    updated = tasks.update_task(conn, task["id"], priority="high")

    assert updated == {**task, "priority": "high"}


def test_update_task_clears_due_date(conn):
    task = tasks.add_task(conn, "Shopping", date(2026, 1, 1))

    updated = tasks.update_task(conn, task["id"], clear_due_date=True)

    assert updated["due_date"] is None


def test_complete_and_reopen_task(conn):
    task = tasks.add_task(conn, "Shopping")

    done = tasks.complete_task(conn, task["id"])
    assert done["status"] == "done"
    assert done["completed_at"] is not None

    reopened = tasks.reopen_task(conn, task["id"])
    assert reopened["status"] == "todo"
    assert reopened["completed_at"] is None


def test_complete_task_keeps_first_completion_date(conn):
    task = tasks.add_task(conn, "Shopping")
    conn.execute(
        "UPDATE tasks SET status = 'done', completed_at = '2026-01-01' WHERE id = %s",
        (task["id"],),
    )

    done = tasks.complete_task(conn, task["id"])

    assert done["completed_at"].date() == date(2026, 1, 1)


def test_delete_task_removes_it(conn):
    task = tasks.add_task(conn, "Shopping")

    deleted = tasks.delete_task(conn, task["id"])

    assert deleted["title"] == "Shopping"
    assert tasks.list_tasks(conn, status=None) == []


@pytest.mark.parametrize(
    "operation",
    [tasks.update_task, tasks.complete_task, tasks.reopen_task, tasks.delete_task],
)
def test_missing_task_returns_none(conn, operation):
    assert operation(conn, 999) is None
