"""Chat interface for the task manager."""

import os
from datetime import date, datetime
from uuid import uuid4
from zoneinfo import ZoneInfo

import requests
import streamlit as st

API_URL = os.getenv("API_URL", "http://127.0.0.1:8001")
PRIORITY_ICONS = {"high": "🔴", "medium": "🟡", "low": "🟢"}
AVATAR_COLORS = """
<style>
[data-testid="stChatMessageAvatarUser"] { background-color: #4da8e0; }
[data-testid="stChatMessageAvatarAssistant"] { background-color: #2e9e6b; }
</style>
"""


def init_state() -> None:
    """Set the values that must survive a rerun."""
    st.session_state.setdefault("session_id", str(uuid4()))
    st.session_state.setdefault("messages", [])
    st.session_state.setdefault("pending_delete", None)
    st.session_state.setdefault("error", None)


def call_api(method: str, path: str, **payload):
    """Call the API. Return None and save a message for the user if it fails."""
    try:
        response = requests.request(
            method, f"{API_URL}{path}", json=payload or None, timeout=120
        )
        response.raise_for_status()
        return response.json()
    except requests.HTTPError:
        st.session_state.error = "Serwer nie mógł wykonać tego polecenia."
    except requests.RequestException:
        st.session_state.error = "Brak połączenia z serwerem. Sprawdź, czy API działa."
    return None


def add_message(role: str, text: str) -> None:
    """Add a message to the visible conversation."""
    st.session_state.messages.append({"role": role, "text": text})


def send_message(text: str) -> None:
    """Send the user's message and save the reply."""
    data = call_api(
        "POST", "/chat", session_id=st.session_state.session_id, message=text
    )
    if data is not None:
        add_message("assistant", data["reply"])
        st.session_state.pending_delete = data["pending_delete"]


def resolve_deletion(action: str) -> None:
    """Confirm or cancel the pending deletion."""
    pending = st.session_state.pending_delete
    st.session_state.pending_delete = None
    data = call_api(
        "POST",
        f"/deletions/{pending['id']}/{action}",
        session_id=st.session_state.session_id,
    )
    if data is not None:
        add_message("assistant", data["message"])


def show_tasks() -> None:
    """Show unfinished tasks in the sidebar."""
    st.sidebar.header("Do zrobienia")
    tasks = call_api("GET", "/tasks")
    if tasks is None:
        return
    if not tasks:
        st.sidebar.caption("Brak zadań.")

    today = datetime.now(ZoneInfo("Europe/Warsaw")).date()
    for task in tasks:
        st.sidebar.markdown(f"{PRIORITY_ICONS[task['priority']]} **{task['title']}**")
        if task["due_date"]:
            due_date = date.fromisoformat(task["due_date"])
            overdue = " · zaległe" if due_date < today else ""
            st.sidebar.caption(f"{due_date:%d.%m.%Y}{overdue}")


def show_conversation() -> None:
    """Show the messages and the buttons for a pending deletion."""
    for message in st.session_state.messages:
        st.chat_message(message["role"]).markdown(message["text"])

    pending = st.session_state.pending_delete
    if pending is not None:
        titles = ", ".join(f"„{title}”" for title in pending["tasks"].values())
        st.warning(f"Do usunięcia ({len(pending['tasks'])}): {titles}. Na pewno?")
        left, right = st.columns(2)
        left.button(
            "Usuń",
            type="primary",
            width="stretch",
            on_click=resolve_deletion,
            args=("confirm",),
        )
        right.button(
            "Anuluj", width="stretch", on_click=resolve_deletion, args=("cancel",)
        )


st.set_page_config(page_title="LLM Task Manager", page_icon="🤖")
st.html(AVATAR_COLORS)
st.title("LLM Task Manager")

init_state()
show_tasks()
show_conversation()

if st.session_state.error:
    st.error(st.session_state.error)
    st.session_state.error = None

if text := st.chat_input("Napisz, co mam zrobić...", max_chars=1000):
    add_message("user", text)
    st.chat_message("user").markdown(text)
    with st.spinner("Myślę..."):
        send_message(text)
    st.rerun()