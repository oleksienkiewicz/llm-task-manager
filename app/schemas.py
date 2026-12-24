"""Tool arguments sent by the model."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Priority = Literal["low", "medium", "high"]


class ToolArgs(BaseModel):
    """Base for all tool arguments. Unknown fields are rejected."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class AddTaskArgs(ToolArgs):
    title: str = Field(min_length=1, max_length=120)
    due_date: date | None = None
    priority: Priority = "medium"
    description: str | None = Field(default=None, max_length=200)


class ListTasksArgs(ToolArgs):
    query: str | None = None
    status: Literal["todo", "done", "all"] = "todo"
    due_from: date | None = None
    due_to: date | None = None
    priority: Priority | None = None


class UpdateTaskArgs(ToolArgs):
    task_id: int
    title: str | None = Field(default=None, min_length=1, max_length=120)
    due_date: date | None = None
    priority: Priority | None = None
    description: str | None = Field(default=None, max_length=200)
    clear_due_date: bool = False 


class TaskIdArgs(ToolArgs):
    task_id: int