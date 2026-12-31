"""Conversation loop between the user, the model and the tools."""

import logging
from datetime import date, datetime
from zoneinfo import ZoneInfo

from openai import OpenAI, OpenAIError
from psycopg import Connection

from app.config import OPENAI_MODEL, TIMEZONE
from app.tools import get_tool_definitions, run_tool

logger = logging.getLogger(__name__)

MAX_STEPS = 8

SYSTEM_PROMPT = """
You are a helpful assistant that manages the user's tasks.
Help only with tasks. If asked about anything else, say so briefly and do not answer.
Reply only in the user's language and never mix languages.
If a request is unclear, ask what the user means instead of guessing.
If several tasks match a request, list them and ask which one.
After making a change, say exactly what you changed.
Deletions are confirmed with a button in the app, not in the chat.
Never make up tasks or ids.
"""


def build_instructions(today: date) -> str:
    """Return the system prompt with today's date."""
    return f"{SYSTEM_PROMPT}\nToday is {today:%A, %Y-%m-%d}."


def run_agent(
    client: OpenAI,
    conn: Connection,
    history: list,
    message: str,
    today: date | None = None,
) -> tuple[str, list]:
    """Handle one user message. Return the reply and the new conversation items."""
    today = today or datetime.now(ZoneInfo(TIMEZONE)).date()
    turn = [{"role": "user", "content": message}]

    for _ in range(MAX_STEPS):
        try:
            response = client.responses.create(
                model=OPENAI_MODEL,
                instructions=build_instructions(today),
                input=history + turn,
                tools=get_tool_definitions(),
            )
        except OpenAIError:
            logger.exception("OpenAI request failed")
            return _stop(turn, "Nie mogę połączyć się z modelem. Spróbuj za chwilę.")

        turn += response.output

        calls = [x for x in response.output if x.type == "function_call"]
        if not calls:
            return response.output_text, turn

        for call in calls:
            result = run_tool(conn, call.name, call.arguments)
            turn.append({
                "type": "function_call_output",
                "call_id": call.call_id,
                "output": result,
            })

    return _stop(turn, "To zajęło zbyt wiele kroków. Spróbuj prościej.")


def _stop(turn: list, reply: str) -> tuple[str, list]:
    """End the turn with our own message instead of the model's reply."""
    turn.append({"role": "assistant", "content": reply})
    return reply, turn