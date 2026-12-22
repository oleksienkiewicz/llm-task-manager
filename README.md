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