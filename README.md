# Ekam AI Build Sprint - database support bot

A customer-support chat API that answers questions from a Postgres database it has never
seen. Built for the Ekam Apps Chatbot Accuracy Challenge, build weekend 25-28 Dec 2026.

Live: `https://ekam-dbqa.onrender.com`

## Approach

The database is the only source of truth, so every answer is a query result, never a guess.

**Connect.** `POST /connect` receives a `db_url`, reads `information_schema` and `pg_catalog`
for tables, columns, primary keys, foreign keys, row counts and a couple of sample rows, and
keeps that rendered schema in memory against a `source_id`. Reading it once means a chat turn
never pays for introspection.

**Answer.** `POST /chat` takes the message plus that schema and the last few turns of the same
`session_id`, and asks the model for one read-only SQL statement with a one-line reason. The
statement is parsed, checked to be a single `SELECT`/`WITH`, given a `LIMIT` and a statement
timeout, then executed against the same database. If it fails to validate or run, the error is
fed back for exactly one repair. The result set becomes a short plain sentence: a scalar, one
row's fields, or a compact list.

**Hand off instead of inventing.** A message about the customer's own transaction ("where is my
order", "refund status", "cancel my order") or one asking for a person is handed to a human with
`handoff: true`. So is anything the planner cannot turn into a working query. Policy questions
("can I return a sofa?") are answered from the data, not handed off.

**Degrade, never 500.** With no model key, or when a quota runs out, a keyword planner keeps
answering and the reply is still valid JSON.

## API

```
POST /connect  {"db_url": "postgresql://user:pass@host:5432/db"}
  200 {"source_id": "src_..."}

POST /chat     {"source_id": "...", "session_id": "s01", "message": "Is the OrthoPlus queen in stock at Whitefield?"}
  200 {"answer": "Plain text, no markdown, under 1000 characters.", "handoff": false}
```

`handoff` is a JSON boolean. Both endpoints reply 200 with a JSON body, take
`Content-Type: application/json`, and are safe to call concurrently.

## Run it

```bash
python3 scripts/make_demo_db.py /tmp/demo.db          # local SQLite demo database
DEFAULT_DB_URL=/tmp/demo.db python3 -m app.server     # http://localhost:8000
curl -s localhost:8000/health
```

Postgres works the same way; `psycopg2-binary` is the only dependency. Settings come from the
environment (`.env.example`), including `LLM_PROVIDER`, `LLM_MODEL` and `LLM_API_KEY`.

```bash
python3 -m unittest discover -s tests -v              # 32 tests, no network needed
python3 eval/run_eval.py --db /tmp/demo.db --cases eval/cases.sample.jsonl
```

The older, more forgiving endpoints (`/ask`, `/`, `/query`, ...) still work and accept a
`db_url` in the request, which is what the eval harness and the demo page use.

## Layout

```
app/contract.py           POST /connect and POST /chat, exactly as the brief specifies
app/schema_introspect.py  unknown-schema discovery for Postgres and SQLite
app/planner.py            prompt -> model -> parse -> validate -> repair, plus keyword fallback
app/sqlsafe.py            read-only enforcement, LIMIT, statement timeout
app/answer.py             result set -> plain sentence
app/providers.py          groq / openrouter / gemini / openai behind one interface
app/server.py             dependency-free HTTP server and routing
demo/                     recorded demo page and assets
docs/                     one-pager, deployment notes and the longer engineering notes
```

More detail, including the model-fallback measurements and the deployment notes, is in
`docs/ENGINEERING.md`.
