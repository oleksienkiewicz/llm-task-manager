"""Tools available to the model."""

import json

from psycopg import Connection
from pydantic import BaseModel, ValidationError

from app import tasks
from app.schemas import AddTaskArgs, ListTasksArgs, TaskIdArgs, UpdateTaskArgs

TOOLS = {
    "add_task": (AddTaskArgs, "Add task to database."),
    "list_tasks": (
        ListTasksArgs,
        "List tasks, by default only unfinished ones. "
        "Use query to find a task by a word from its title. " 
        "For today's tasks set only due_to, so overdue tasks are included. "
    ),
    "update_task": (
        UpdateTaskArgs,
        "Change the given fields of a task. " 
        "To remove the due date, set clear_due_date. "
        "Use list_tasks first to find the task id."
    ),
    "complete_task": (  
        TaskIdArgs,
        "Mark a task as done. Use list_tasks first to find the task id.",
    ),
    "reopen_task": (TaskIdArgs, "Change status from complete to todo. Use list_tasks first to find the task id."),
    "delete_task": (
        TaskIdArgs,
        "Ask the user to confirm deleting a task. "
        "The task is not deleted yet, so never say it was. "
        "Use list_tasks first to find the task id.",
    ),
}

UPDATE_OPERATIONS = {
    "update_task": tasks.update_task,
    "complete_task": tasks.complete_task,
    "reopen_task": tasks.reopen_task,
}


def get_tool_definitions() -> list[dict]:
    """Return the tools in the OpenAI Responses API format."""
    return [
        {
            "type": "function",
            "name": name,
            "description": description,
            "parameters": schema.model_json_schema(),
            "strict": False,
        }
        for name, (schema, description) in TOOLS.items()
    ]


def run_tool(conn: Connection, name: str, arguments: str) -> str:
    """Validate the arguments, run the tool and return the result as JSON."""
    if name not in TOOLS:
        result = {"error": f"Unknown tool: {name}"}
    else:
        schema, _ = TOOLS[name]
        try:
            args = schema.model_validate_json(arguments)
            result = _execute(conn, name, args)
        except ValidationError as error:
            result = {"error": error.errors(include_url=False, include_input=False)}

    return json.dumps(result, default=str, ensure_ascii=False)


def _execute(conn: Connection, name: str, args: BaseModel) -> dict:
    """Run the operation behind a tool."""
    if name == "add_task":
        task = tasks.add_task(conn, **args.model_dump())
        return {"task": _to_output(task)}

    if name == "list_tasks":
        filters = args.model_dump()
        if filters["status"] == "all":
            filters["status"] = None
        tasks_temp = tasks.list_tasks(conn, **filters)
        return {"tasks": [_to_output(task) for task in tasks_temp]}

    if name == "delete_task":
        task = tasks.get_task(conn, **args.model_dump())
        if task is None:
            return {"error": f"Task {args.task_id} not found"}

        task = tasks.get_task(conn, **args.model_dump())
        return {"status": "waiting_for_confirmation", "task": _to_output(task)}

    task = UPDATE_OPERATIONS[name](conn, **args.model_dump())
    if task is None:
        return {"error": f"Task {args.task_id} not found"}
    return {"task": _to_output(task)}


def _to_output(task: dict) -> dict:
    """Return only the fields the model needs."""
    return {
        "id": task["id"],
        "title": task["title"],
        "description": task["description"],
        "due_date": task["due_date"],
        "status": task["status"],
        "priority": task["priority"],
        "completed_at": task["completed_at"],
    }
