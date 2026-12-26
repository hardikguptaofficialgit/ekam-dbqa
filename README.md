# Ekam AI Build Sprint - database support bot

A customer-support bot that answers questions from a relational database it has never seen.
Built for the Ekam Apps Chatbot Accuracy Challenge (build weekend 25-28 Dec 2026).

Status: scaffolding complete and tested offline. The organisers' API contract, practice data and
example messages are published at kickoff (25 Dec, 6 PM IST); the contract adapter in
`app/api.py` is the only file that should need changing when they land.

## What it does

1. **Reads the schema it is given** - tables, columns, primary keys, foreign keys, row counts and a
   couple of sample rows, for SQLite or Postgres. No schema is hard-coded.
2. **Plans one SQL statement** - the model is given the rendered schema and the customer message and
   returns `{sql, reasoning}`.
3. **Guards the database** - every statement must be a single `SELECT` or `WITH`, keywords that write
   are rejected, a `LIMIT` is added, and Postgres gets a statement timeout. The bot cannot mutate data.
4. **Repairs once** - if the statement fails validation or execution, the error is fed back for a
   second attempt.
5. **Answers** - a deterministic sentence or table for the result set. A model can phrase it instead
   (`PHRASE_WITH_MODEL=1`) at the cost of one more call per question.
6. **Degrades instead of dying** - with no model key, or when a quota runs out, a keyword planner keeps
   answering so the service never 500s at the grader.

## Run it

```bash
python3 scripts/make_demo_db.py /tmp/demo.db          # local test database
DEFAULT_DB_URL=/tmp/demo.db python3 -m app.server     # http://localhost:8000
curl -s localhost:8000/health
curl -s -X POST localhost:8000/ask -H 'Content-Type: application/json' \
  -d '{"question":"What is the cheapest product?","db_url":"/tmp/demo.db"}'
```

Response:

```json
{"answer":"The name is Aura Buds.","sql":"SELECT name FROM products ORDER BY price ASC LIMIT 1",
 "columns":["name"],"rows":[["Aura Buds"]],"row_count":1,"latency_ms":2,"error":null}
```

## The API contract is unknown, so the adapter is tolerant

Until the organisers publish their spec, the service accepts any of these on the request:

- question: `question`, `message`, `query`, `user_message`, `text`, `q`, `input`
- database: `db_url`, `database_url`, `db`, `database`, `connection_string`, `dsn`, or `DEFAULT_DB_URL`
- session: `session_id`, `conversation_id`, `chat_id` (echoed back)

and on any of these paths: `/`, `/ask`, `/answer`, `/chat`, `/query`, `/message`, `/api/*`,
`/v1/chat/completions`. The response carries `answer`, `response` and `reply` as aliases.

When the real spec arrives, change `parse_request` and `_success` in `app/api.py` and nothing else.

## Model layer

One setting picks the provider chain; the planner never knows which one answered.

```
LLM_PROVIDERS=groq,meta          # tried left to right
LLM_GROQ_MODEL=openai/gpt-oss-120b
LLM_META_MODEL=muse-spark-1.3    # Meta Model API, OpenAI-compatible
```

Each provider reads its own `LLM_<NAME>_API_KEY`, `LLM_<NAME>_MODEL` and optional
`LLM_<NAME>_BASE_URL`; the primary also falls back to the plain `LLM_API_KEY` / `LLM_MODEL`.
A provider with no key or no model is skipped rather than fatal.

**What the fallback does, measured.** `scripts/bench_fallback.py` runs the paths with stand-in
providers, so these are the chain's own numbers with no network in the way:

| Situation | Time to a working answer | What it did |
| --- | --- | --- |
| Primary's daily quota is spent | 0.1 ms median | switched immediately, no wait |
| Per-minute limit, resets in 6s | 0.1 ms median | switched immediately; waiting 6s for a 0.3s model is slower than asking the next one |
| Per-minute limit, resets in 1s | 1.0 s median | waited the reset, then answered |
| Primary slow (3.0s), secondary healthy | 2.5 s median | hedge window elapsed, secondary raced and won |
| Primary answers in 50 ms | 50 ms | secondary never called |
| Primary slow on half of 20 calls | 10 of 10 slow calls hedged, 0 of 10 fast ones did | mixed median 1.27 s |

A daily or monthly quota is told apart from a per-minute limit by the provider's own body and
headers: "per day" / "per month" wording, an `x-ratelimit-remaining-*` of zero, an
`x-ratelimit-reset-*-day` header, or a `Retry-After` over 30 seconds all mean the allowance is gone
and nothing will clear by waiting. Everything else is a per-minute limit, retried once only when its
reset fits inside `LLM_RATE_LIMIT_WAIT` (default 1.5s).

The hedge window is `LLM_HEDGE_WINDOW` (default 2.5s), and it is a real tradeoff worth stating: with
Meta answering in about 4.5s, hedging a slow primary costs the window plus Meta's latency, so it wins
when the primary would have taken longer than roughly 7s and loses slightly when the primary was
merely having a slow second. It is insurance against a hung provider, not a latency trick.

The response records which provider answered (`provider`), why it was not the primary
(`switch_reason`: `switch:daily_quota`, `switch:rate_limit`, `hedged_slow`, or null), and the
per-provider attempt timeline, so nothing claims the primary served a question it did not.

Single providers:

| `LLM_PROVIDER` | Endpoint | Notes |
| --- | --- | --- |
| `groq` | api.groq.com/openai/v1 | OpenAI-compatible, fast, free tier |
| `openrouter` | openrouter.ai/api/v1 | OpenAI-compatible, free `:free` models |
| `gemini` | generativelanguage.googleapis.com | native generateContent call |
| `openai` | any `/chat/completions` | set `LLM_BASE_URL` for self-hosted |
| `mock` | none | offline; used by the tests |

`app/providers.py` retries 429/5xx with backoff, honours `Retry-After`, and can pace calls to a
requests-per-minute ceiling (`LLM_RPM`), so a per-minute limit slows the bot instead of breaking it.
`LLM_REASONING_EFFORT` passes through to reasoning models such as `gpt-oss`.

Groq free tier, read off the console's own organization limits page on 25 December 2026:
`openai/gpt-oss-120b`, `openai/gpt-oss-20b` and `qwen/qwen3.8-27b` each allow 10 requests a minute,
100 requests a day, 8,000 tokens a minute and 200,000 tokens a day, so three usable chat models give
about 300 requests a day in total.

## Eval harness

```bash
python3 eval/run_eval.py --db /tmp/demo.db --cases eval/cases.sample.jsonl
python3 eval/run_eval.py --db postgresql://... --cases cases.jsonl --api-url http://host:8000
```

Cases are JSONL: `{"id","question","expected_sql"|"expected_answer","kind"}`. A case passes on
execution match (the bot's SQL result set equals the expected SQL's), on scalar match, or on answer
text when no SQL is given. The harness prints per-case SQL and answer, and writes a JSON summary
with accuracy and mean latency.

Results on the 8 sample cases:

| Configuration | Score | Per-question latency |
| --- | --- | --- |
| No model key (keyword fallback) | 4/8 (50%) | under 5ms |
| Groq `openai/gpt-oss-120b`, free tier | **8/8 (100%)** | 0.23s to 0.43s warm |

Identical 8/8 on SQLite and Postgres. The 4/8 keyword run is the floor the model has to beat.

The 8/8 run above paces calls at 9 requests a minute, because the Groq free tier allows 10, so the
harness reports a mean of about 5.9s per case; that number is my client-side spacing, not model time.
Unpaced, a single question costs one model call of 0.23s to 0.43s plus a few milliseconds of SQL. The
one slow call seen in measurement (6.3s) was a 429 retry, which the client absorbs rather than failing.

Two things learned against a live free tier, both now handled:

- **Reasoning models spend the answer budget on reasoning.** `gpt-oss-120b` returned an empty
  `content` with `finish_reason=length` at `max_tokens=20`; the tokens went to `reasoning`. The default
  budget is 1200 and an empty completion raises a clear error instead of silently answering nothing.
- **10 requests a minute is easy to hit.** The client paces calls (`LLM_RPM`) and honours
  `Retry-After` on a 429, so a burst slows the bot down instead of failing the question. When a call
  still fails, the keyword planner answers so the grader never sees a 500.

Both engine paths are exercised for real, not just written: the SQLite path against a local file and
the Postgres path against a live PostgreSQL 14 server (introspection including foreign keys, row
counts, the write guard, statement execution and the eval harness). The Postgres server used for that
test came from the `pgserver` pip package, which is a test convenience only; the bot itself needs
nothing but `psycopg2` at runtime.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

17 offline tests, plus a Postgres suite that runs when you point it at a scratch database:

```bash
python3 scripts/make_demo_db.py --postgres 'postgresql://user@host/db'   # seeds it
EKAM_TEST_PG='postgresql://user@host/db' python3 -m unittest tests.test_postgres -v
```

Offline tests: schema introspection and foreign-key discovery, read-only enforcement (writes,
stacked statements and `DROP` rejected; a forbidden word inside a string literal allowed), LIMIT
injection, fenced-JSON parsing, rejection of unsafe model output, the keyword fallback, answer
formatting, and handler behaviour for missing fields and a bad database.

## Demo video

`demo/ekam-demo.mp4` (77 seconds, silent, 1440x900) shows the running service answering real questions
against a real Postgres database, then the schema it discovered, a write attempt refused, and the eval
numbers. It is a screen recording of a real browser talking to two real instances of this service: one
with the model configured, one deliberately without a model so the fallback path is visible.

Regenerate it with:

```bash
./demo/record.sh 84 demo/ekam-demo.mp4     # starts Postgres, both instances, Chrome under Xvfb, and captures
```

## Layout

```
app/config.py             every setting, from the environment
app/providers.py          groq / openrouter / gemini / openai / mock behind one interface
app/schema_introspect.py  unknown-schema discovery for sqlite and postgres
app/sqlsafe.py            read-only validation, LIMIT, timeout, execution
app/planner.py            prompt -> model -> parse -> validate -> repair, plus keyword fallback
app/answer.py             result set -> sentence
app/api.py                request/response adapter
app/server.py             dependency-free HTTP server
demo/                    the recorded demo: page, static server, recording script
eval/run_eval.py          scoring harness
scripts/make_demo_db.py   demo database
tests/test_smoke.py       offline tests
```

## Still open

- The organisers' exact request/response contract and the practice dataset (kickoff, 25 Dec 6 PM IST).
- The submission also needs a **live API base URL**. That means a public deployment, which has not
  been approved yet, so nothing is deployed.
- Which model provider to run the eval against is still a decision; the free-tier allowances are
  small enough that this affects how many cases can be scored per day.
