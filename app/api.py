"""The request/response layer.

The organisers publish their API contract at kickoff (25 Dec, 6 PM IST), so this
module deliberately accepts a range of field names and endpoint paths and
returns a superset of the plausible response shapes. When the real spec lands,
the adapter at the bottom is the only place that changes.
"""
import time
import traceback

from . import answer, config, planner, providers, schema_introspect, sqlsafe

QUESTION_KEYS = ("question", "message", "query", "user_message", "userMessage", "text", "q", "input")
DB_KEYS = ("db_url", "dbUrl", "database_url", "databaseUrl", "db", "database", "connection_string",
           "connectionString", "dsn", "postgres_url")
HISTORY_KEYS = ("history", "messages", "conversation", "chat_history")
SESSION_KEYS = ("session_id", "sessionId", "conversation_id", "conversationId", "chat_id")


class RequestError(ValueError):
    pass


def _first(payload, keys):
    for key in keys:
        if key in payload and payload[key] not in (None, ""):
            return payload[key]
    return None


def parse_request(payload):
    if not isinstance(payload, dict):
        raise RequestError("request body must be a JSON object")
    question = _first(payload, QUESTION_KEYS)
    if isinstance(question, dict):
        question = question.get("content") or question.get("text")
    if not isinstance(question, str) or not question.strip():
        raise RequestError("no question found; send one of: %s" % ", ".join(QUESTION_KEYS[:4]))
    db_url = _first(payload, DB_KEYS) or config.DEFAULT_DB_URL
    history = _first(payload, HISTORY_KEYS) or []
    if not isinstance(history, list):
        history = []
    return {
        "question": question.strip(),
        "db_url": str(db_url).strip() if db_url else "",
        "history": history,
        "session_id": _first(payload, SESSION_KEYS),
    }


def handle(payload):
    """Answer one question. Always returns a dict, never raises for bad input."""
    started = time.time()
    try:
        request = parse_request(payload)
    except RequestError as exc:
        return _error(str(exc), started, status="bad_request")

    if not request["db_url"]:
        return _error("no database configured: set DEFAULT_DB_URL or send db_url", started)

    try:
        schema = schema_introspect.introspect(request["db_url"])
    except Exception as exc:
        return _error("could not read the database schema: %s" % exc, started)

    if not schema.tables:
        return _error("the database has no tables", started)

    plan = None
    provider = None
    only = payload.get("provider") if isinstance(payload, dict) else None
    try:
        # {"provider": "meta"} pins one provider, so a fallback can be proved rather than assumed.
        provider = providers.build_chain([str(only)]) if only else providers.build_chain()
        plan = planner.plan(request["question"], schema, provider, request["history"])
    except (providers.ProviderError, planner.PlanError) as exc:
        try:
            plan = planner.heuristic_plan(request["question"], schema)
            plan["degraded"] = "model unavailable: %s" % exc
        except planner.PlanError as inner:
            return _error("could not plan a query: %s" % inner, started)

    try:
        result = sqlsafe.run(request["db_url"], plan["sql"])
    except (sqlsafe.UnsafeSQL, Exception) as exc:
        return _error("query failed: %s" % exc, started, sql=plan.get("sql"))

    text, status = answer.checked(request["question"], result, provider)
    if not text:
        text = ("I could not answer that reliably from the database, so I am passing it to a "
                "person who can check it.")
    return _success(text, result, plan, request, started, status)


def _success(text, result, plan, request, started, status="ok"):
    return {
        "answer": text,
        "response": text,
        "reply": text,
        "sql": result["sql"],
        "columns": result["columns"],
        "rows": result["rows"],
        "row_count": result["row_count"],
        "reasoning": plan.get("reasoning", ""),
        "provider": plan.get("provider", ""),
        "switch_reason": getattr(plan.get("provider_object"), "last_reason", None),
        "provider_attempts": getattr(plan.get("provider_object"), "attempts", None),
        "degraded": plan.get("degraded"),
        "answer_status": status,
        "handoff": status in ("no_rows", "ungrounded"),
        "session_id": request.get("session_id"),
        "latency_ms": int((time.time() - started) * 1000),
        "error": None,
    }


def _error(message, started, status="error", sql=None):
    return {
        "answer": "I could not answer that from the database. %s" % message,
        "response": "I could not answer that from the database. %s" % message,
        "reply": "I could not answer that from the database. %s" % message,
        "sql": sql,
        "columns": [],
        "rows": [],
        "row_count": 0,
        "latency_ms": int((time.time() - started) * 1000),
        "status": status,
        "error": message,
    }


def health():
    info = providers.describe()
    return {"status": "ok", "provider": info["provider"], "model": info["model"],
            "key_present": info["key_present"], "default_db": bool(config.DEFAULT_DB_URL),
            "chain": info["chain"]}
