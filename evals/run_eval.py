"""Run conversations with the real model and measure how often it does the right thing."""

import argparse
import json
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

from openai import OpenAI

from app import tasks
from app.agent import run_agent
from app.config import OPENAI_MODEL
from app.database import get_connection
from app.tools import TOOLS

CASES_PATH = Path(__file__).parent / "cases.json"
SCHEMA_PATH = Path(__file__).parent.parent / "db" / "schema.sql"
TODAY = date(2026, 12, 30)  # Wednesday


def run_case(client: OpenAI, case: dict) -> list[str]:
    """Run one conversation. Return the problems found, empty if it passed."""
    with get_connection() as conn:
        # A temporary table hides the real one, so real tasks stay untouched.
        conn.execute("SET search_path TO pg_temp")
        conn.execute(SCHEMA_PATH.read_text(encoding="utf-8"))
        add_tasks(conn, case["tasks"])

        history = []
        for message in case["messages"]:
            reply, turn = run_agent(client, conn, history, message, TODAY)
            history += turn

        titles = {task["id"]: task["title"] for task in case_tasks(conn, case)}
        conn.rollback()

    if isinstance(history[-1], dict):
        return [f"conversation stopped: {reply}"]
    return find_problems(case, get_changes(history, titles), reply)


def add_tasks(conn, rows: list[dict]) -> None:
    """Create the tasks the conversation starts with."""
    for row in rows:
        task = tasks.add_task(
            conn, row["title"], row.get("due_date"), row.get("priority", "medium")
        )
        if row.get("status") == "done":
            tasks.complete_task(conn, task["id"])


def case_tasks(conn, case: dict) -> list[dict]:
    """Return all tasks, with starting titles for those that existed at the start."""
    rows = sorted(tasks.list_tasks(conn, status=None), key=lambda row: row["id"])
    for row, start in zip(rows, case["tasks"]):
        row["title"] = start["title"]
    return rows


def get_changes(history: list, titles: dict[int, str]) -> list[dict]:
    """Return successful tool calls that change something, without repeats."""
    outputs = {
        item["call_id"]: json.loads(item["output"])
        for item in history
        if isinstance(item, dict) and item.get("type") == "function_call_output"
    }
    changes = []
    for item in history:
        if isinstance(item, dict) or item.type != "function_call":
            continue
        if item.name == "list_tasks" or "error" in outputs[item.call_id]:
            continue
        schema, _ = TOOLS[item.name]
        args = schema.model_validate_json(item.arguments)
        args = args.model_dump(mode="json", exclude_defaults=True)
        change = {"tool": item.name}
        if "task_id" in args:
            change["task"] = titles[args.pop("task_id")]
        change["args"] = args
        if change not in changes:
            changes.append(change)
    return changes


def find_problems(case: dict, changes: list[dict], reply: str) -> list[str]:
    """Compare what the model did and said with what the case expects."""
    problems = []
    remaining = list(changes)
    for expected in case["expected"]:
        match = next((c for c in remaining if is_match(expected, c)), None)
        if match is None:
            problems.append(f"missing: {expected}")
        else:
            remaining.remove(match)
    problems += [f"unexpected: {change}" for change in remaining]

    if case.get("asks") and "?" not in reply:
        problems.append("did not ask")
    for text in case.get("reply_contains", []):
        if text.casefold() not in reply.casefold():
            problems.append(f"reply without: {text}")
    for text in case.get("reply_excludes", []):
        if text.casefold() in reply.casefold():
            problems.append(f"reply with: {text}")
    if any("\u0400" <= char <= "\u04ff" for char in reply):
        problems.append("mixed languages")
    return problems and problems + [f"reply: {reply}"]


def is_match(expected: dict, change: dict) -> bool:
    """Compare one expected change with what the model did."""
    wanted, given = dict(expected.get("args", {})), dict(change["args"])
    wanted_title, given_title = wanted.pop("title", None), given.pop("title", None)
    return (
        expected["tool"] == change["tool"]
        and has_text(expected.get("task"), change.get("task"))
        and wanted == given
        and has_text(wanted_title, given_title)
    )


def has_text(wanted: str | None, given: str | None) -> bool:
    """Check that the title contains the wanted text, ignoring case."""
    if wanted is None or given is None:
        return wanted is given
    return wanted.casefold() in given.casefold()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--case", help="run only the case with this id")
    options = parser.parse_args()

    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    cases = [case for case in cases if options.case in (None, case["id"])]
    todo = [case["id"] for case in cases if case["expected"] == "TODO"]
    if todo:
        print("Skipped, expected is still TODO:", ", ".join(todo), "\n")
        cases = [case for case in cases if case["id"] not in todo]

    client = OpenAI()
    jobs = [case for case in cases for _ in range(options.runs)]
    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(lambda case: run_case(client, case), jobs))

    by_case, by_category = defaultdict(list), defaultdict(list)
    for case, problems in zip(jobs, results):
        by_case[case["id"]].append(problems)
        by_category[case["category"]].append(problems)

    for case_id, runs in by_case.items():
        print(f"{runs.count([])}/{len(runs)}  {case_id}")
        for problems in runs:
            for problem in problems:
                print(f"       {problem}")

    print(f"\nModel: {OPENAI_MODEL}")
    for category, runs in by_category.items():
        print(f"{category}: {runs.count([])}/{len(runs)}")
    if results:
        passed = results.count([])
        print(f"Total: {passed}/{len(results)} ({passed / len(results):.0%})")


if __name__ == "__main__":
    main()
