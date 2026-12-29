"""Tests for the conversation loop, with a fake model instead of OpenAI."""

import json
from types import SimpleNamespace

from openai import OpenAIError

from app import tasks
from app.agent import MAX_STEPS, run_agent


class FakeModel:
    """Return prepared responses and remember what was sent."""

    def __init__(self, *responses):
        self.pending = list(responses)
        self.requests = []
        self.responses = self

    def create(self, **request):
        self.requests.append(request)
        response = self.pending.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def says(text):
    return SimpleNamespace(output=[SimpleNamespace(type="message")], output_text=text)


def calls(name, **arguments):
    call = SimpleNamespace(
        type="function_call",
        id="item_1",
        call_id="call_1",
        name=name,
        arguments=json.dumps(arguments),
    )
    return SimpleNamespace(output=[call], output_text="")


def test_reply_without_tools(conn):
    model = FakeModel(says("Hello!"))

    reply, turn = run_agent(model, conn, [], "Hi")

    assert reply == "Hello!"
    assert turn[0] == {"role": "user", "content": "Hi"}


def test_tool_runs_and_result_goes_back_to_model(conn):
    model = FakeModel(calls("add_task", title="Shopping"), says("Added."))

    reply, _ = run_agent(model, conn, [], "Add shopping")

    result = model.requests[1]["input"][-1]
    assert reply == "Added."
    assert tasks.list_tasks(conn)[0]["title"] == "Shopping"
    assert result["call_id"] == "call_1"
    assert "Shopping" in result["output"]


def test_history_is_sent_before_new_message(conn):
    model = FakeModel(says("Hello!"), says("Fine."))

    _, history = run_agent(model, conn, [], "Hi")
    run_agent(model, conn, history, "How are you?")

    sent = model.requests[1]["input"]
    assert sent[: len(history)] == history
    assert sent[-1] == {"role": "user", "content": "How are you?"}


def test_tool_error_does_not_stop_conversation(conn):
    model = FakeModel(calls("complete_task", task_id=999), says("No such task."))

    reply, _ = run_agent(model, conn, [], "Complete task 999")

    assert reply == "No such task."
    assert "error" in model.requests[1]["input"][-1]["output"]


def test_loop_stops_at_step_limit(conn):
    model = FakeModel(*[calls("list_tasks") for _ in range(MAX_STEPS + 5)])

    reply, turn = run_agent(model, conn, [], "Loop")

    assert len(model.requests) == MAX_STEPS
    assert turn[-1] == {"role": "assistant", "content": reply}


def test_api_error_gives_readable_reply(conn):
    model = FakeModel(OpenAIError("no connection"))

    reply, turn = run_agent(model, conn, [], "Hi")

    assert "no connection" not in reply
    assert turn[-1] == {"role": "assistant", "content": reply}
