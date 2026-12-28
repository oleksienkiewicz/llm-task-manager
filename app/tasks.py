"""Database operations for tasks."""

from datetime import date

from psycopg import Connection


def add_task(
    conn: Connection,
    title: str,
    due_date: date | None = None,
    priority: str = "medium",
    description: str | None = None,
) -> dict:
    """Add a task and return it."""
    return conn.execute(
        """
        INSERT INTO tasks (title, due_date, priority, description)
        VALUES (%s, %s, %s, %s)
        RETURNING *
        """,
        (title, due_date, priority, description),
    ).fetchone()


def get_task(conn: Connection, task_id: int) -> dict | None:
    """Return a task. Return None if it does not exist."""
    return conn.execute(
        "SELECT * FROM tasks WHERE id = %s",
        (task_id,),
    ).fetchone()

def list_tasks(
    conn: Connection,
    query: str | None = None,
    status: str | None = "todo",
    due_from: date | None = None,
    due_to: date | None = None,
    priority: str | None = None,
) -> list[dict]:
    """Return tasks matching the filters. status=None means any status."""
    conditions = []
    params = []

    if status is not None:
        conditions.append("status = %s")
        params.append(status)
    
    if query is not None:
        conditions.append("title ILIKE %s")
        params.append(f"%{query}%")
    
    if due_from is not None:
        conditions.append("due_date >= %s")
        params.append(due_from)
    
    if due_to is not None:
        conditions.append("due_date <= %s")
        params.append(due_to)
    
    if priority is not None:
        conditions.append("priority = %s")
        params.append(priority)

    sql = "SELECT * FROM tasks"
    if conditions:
        sql += " WHERE " + " AND ".join(conditions)

    sql += """
        ORDER BY
            CASE priority
                WHEN 'high' THEN 1
                WHEN 'medium' THEN 2
                ELSE 3        
            END,
            due_date ASC
    """

    return conn.execute(sql, params).fetchall()

def update_task(
    conn: Connection,
    task_id: int,
    title: str | None = None,
    due_date: date | None = None,
    priority: str | None = None,
    description: str | None = None,
    clear_due_date: bool = False,
) -> dict | None:
    """Update only the given fields. Return None if the task does not exist."""
    return conn.execute(
        """
        UPDATE tasks
        SET
            title = COALESCE(%s, title),
            priority = COALESCE(%s, priority),
            description = COALESCE(%s, description),
            due_date = CASE WHEN %s THEN NULL ELSE COALESCE(%s, due_date) END
        WHERE id = %s   
        RETURNING *
        """,
        (title, priority, description, clear_due_date, due_date, task_id),
    ).fetchone()


def complete_task(conn: Connection, task_id: int) -> dict | None:
    """Mark a task as done. Return None if it does not exist."""
    return conn.execute(
        """
        UPDATE tasks
        SET status = 'done', completed_at = COALESCE(completed_at, now())
        WHERE id = %s
        RETURNING *
        """,
        (task_id,),
    ).fetchone()


def reopen_task(conn: Connection, task_id: int) -> dict | None:
    """Mark a task as not done. Return None if it does not exist."""
    return conn.execute(
        """
        UPDATE tasks
        SET status = 'todo', completed_at = NULL
        WHERE id = %s
        RETURNING *
        """,
        (task_id,),
    ).fetchone()


def delete_task(conn: Connection, task_id: int) -> dict | None:
    """Delete a task and return it. Return None if it does not exist."""
    return conn.execute(
        "DELETE FROM tasks WHERE id = %s RETURNING *",
        (task_id,),
    ).fetchone()