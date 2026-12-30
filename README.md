# LLM Task Manager

A task manager you talk to in plain language. Write "move shopping to Saturday"
and a language model picks the right operation, while the backend validates it
and runs it on the database.

**How it works:** message → model → tool call → validation → PostgreSQL → reply

- The model only requests actions. Python code checks and executes them.
- The model cannot delete tasks. It can only ask the user to confirm.
- Invalid requests go back to the model as errors, so it can correct them or ask.

**Stack:** Python, OpenAI Responses API, Pydantic, PostgreSQL, psycopg, Docker, pytest

**Status:** work in progress. The conversation loop works from the Python console.
FastAPI backend and Streamlit UI are next.

## Installation

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Configuration

Copy the template and set your own values in `.env`:

```powershell
Copy-Item .env.example .env
```

| Variable | Description |
|---|---|
| `POSTGRES_USER` | database user |
| `POSTGRES_PASSWORD` | database password, letters and digits only |
| `POSTGRES_DB` | database name |
| `DATABASE_URL` | built from the values above, no need to edit |
| `OPENAI_API_KEY` | OpenAI API key, needed to chat with the assistant |
| `OPENAI_MODEL` | OpenAI model name |

## Database

Start PostgreSQL and check that the `tasks` table exists:

```powershell
docker compose up -d
docker compose exec db psql -U tasks_user -d tasks -c "\d tasks"
```

`db/schema.sql` runs only on the first start. After changing it, recreate the database (this deletes all tasks):

```powershell
docker compose down -v
docker compose up -d
```

## Running the app

Start the API and the interface in two terminals:

```powershell
uvicorn app.main:app --reload --port 8001
```

```powershell
streamlit run ui/streamlit_app.py
```

## Tests

With the database running:

```powershell
pytest
```

Tests use a separate `tasks_test` database, so your tasks are not affected.