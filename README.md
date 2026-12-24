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

## Tests

With the database running:

```powershell
pytest
```

Tests use a separate `tasks_test` database, so your tasks are not affected.