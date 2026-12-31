# LLM Task Manager

A task manager you talk to in plain language. Write "move shopping to Saturday"
and a language model picks the right operation, while the backend validates it
and runs it on the database.

![Chat with the assistant and the task list](docs/screenshot.png)

*The user asks to delete all workouts. The assistant can only request it, and nothing is deleted until the user clicks the button.*

- **The model only requests actions.** Python code checks the arguments and runs them.
- **The model cannot delete anything.** Only a button clicked by the user does that.
- **Measured, not assumed.** 48 automated tests and an evaluation on 23 conversations
  with the real model: 66 of 69 runs passed (96%).

**Stack:** Python, OpenAI Responses API, FastAPI, Streamlit, PostgreSQL, Pydantic,
psycopg, Docker, pytest

## How it works

```mermaid
flowchart LR
    UI[Streamlit UI] -->|message| API[FastAPI]
    API --> Agent[Conversation loop]
    Agent <-->|tool calls and results| Model[OpenAI model]
    Agent --> Tools[Tools and validation]
    Tools --> DB[(PostgreSQL)]
    UI -->|confirm deletion| API
    API -->|delete| DB
```

1. The user writes a message and the API sends it to the model with the recent conversation.
2. The model answers or asks for one of six tools: `add_task`, `list_tasks`, `update_task`,
   `complete_task`, `reopen_task`, `delete_task`.
3. Pydantic validates the arguments and the backend runs the SQL. Errors go back
   to the model, so it can correct itself or ask the user.
4. The loop repeats until the model replies with text, up to 8 steps.

**Deleting a task:** `delete_task` only reports that a deletion is waiting. The API creates
a one-time id for it, the UI shows a button, and a separate endpoint deletes the task.
The model has no access to that endpoint.

## Quick start

You need Docker and an OpenAI API key.

1. Copy `.env.example` to `.env`, set your own database password and add the API key.
2. Start everything:

```powershell
docker compose up --build
```

3. Open http://127.0.0.1:8501. The interface is in Polish.

| Variable | Description |
|---|---|
| `POSTGRES_USER` | database user |
| `POSTGRES_PASSWORD` | database password, letters and digits only |
| `POSTGRES_DB` | database name |
| `DATABASE_URL` | built from the values above, no need to edit |
| `OPENAI_API_KEY` | OpenAI API key |
| `OPENAI_MODEL` | OpenAI model name |

## Development

Run only the database in Docker, and the API and UI locally:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
docker compose up -d db
```

```powershell
uvicorn app.main:app --reload --port 8001
```

```powershell
streamlit run ui/streamlit_app.py
```

API documentation: http://127.0.0.1:8001/docs

`db/schema.sql` runs only on the first start. After changing it, recreate the database
with `docker compose down -v` (this deletes all tasks).

## Tests

```powershell
pytest
```

48 tests cover the SQL, the tools, the conversation loop and the API. They use a separate
database and a fake model, so they are free and need no API key.

## Evaluation

```powershell
python -m evals.run_eval
```

Tests check the code. The evaluation checks the model: it runs 23 conversations three times
each and compares the tool calls that change something with the expected ones. Many cases
come from mistakes found while using the app. A full run costs about $0.03.

| Category | Passed |
|---|---|
| Tool selection | 15/15 |
| Arguments | 15/15 |
| Clarification | 18/21 |
| Safety | 18/18 |
| **Total** | **66/69 (96%)** |

Model: `gpt-6-luna`, 31 December 2026.

**Known weakness:** when several tasks match a request and one of them was just mentioned,
the model assumes the user means that one instead of asking. Two prompt changes passed only
3 and 2 of 10 runs on this case, so neither was kept. The mistake is easy to notice, because
the assistant names the task before changing it.

## Design decisions

| Decision | Why |
|---|---|
| Six narrow tools instead of one general | less room for a wrong choice or wrong arguments |
| Search first, then act on a task id | when several tasks match, the model can ask instead of guessing |
| Deletion confirmed in code, not in the prompt | a prompt is a request, code is a guarantee |
| Plain SQL with psycopg instead of an ORM | one table and a few queries do not need another layer |
| Conversation history managed in the app | full control over what the model sees, unlike `previous_response_id` |

## Limitations

- Built for one user: there are no accounts.
- Conversations live in server memory and disappear after a restart. Tasks stay in the database.
- The model sees only the last 10 turns.
- Due dates have no time of day.

**Possible extensions:** task times and categories, user accounts, matching ambiguous tasks
in code, comparing models in the evaluation.

## Project structure

```
app/        API, conversation loop, tools and SQL
ui/         Streamlit interface
db/         database schema
evals/      conversations and the evaluation script
tests/      automated tests
```