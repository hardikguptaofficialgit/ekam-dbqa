"""Read-only SQL execution with hard limits.

The bot answers questions; it never writes. Every generated statement is
checked here before it touches the database.
"""
import re
import time

from . import config, schema_introspect

FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|alter|create|truncate|grant|revoke|copy|vacuum|reindex|"
    r"comment|call|do|merge|lock|set|reset|attach|detach|pragma|load)\b",
    re.IGNORECASE,
)
ALLOWED_START = re.compile(r"^\s*(select|with)\b", re.IGNORECASE)


class UnsafeSQL(ValueError):
    pass


def clean(sql):
    if not sql:
        raise UnsafeSQL("empty sql")
    text = sql.strip()
    text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
    text = re.sub(r"\s*```$", "", text).strip()
    text = re.sub(r"^(sql|SQL)\s*:\s*", "", text).strip()
    if text.endswith(";"):
        text = text[:-1].strip()
    return text


def assert_read_only(sql):
    text = clean(sql)
    if not ALLOWED_START.match(text):
        raise UnsafeSQL("only SELECT / WITH statements are allowed")
    if ";" in text:
        raise UnsafeSQL("multiple statements are not allowed")
    stripped = _strip_literals(text)
    match = FORBIDDEN.search(stripped)
    if match:
        raise UnsafeSQL("statement contains a forbidden keyword: %s" % match.group(0))
    return text


def _strip_literals(sql):
    sql = re.sub(r"'(?:[^']|'')*'", "''", sql)
    return re.sub(r'"(?:[^"]|"")*"', '""', sql)


def ensure_limit(sql, max_rows=None):
    max_rows = max_rows or config.MAX_ROWS
    text = clean(sql)
    if re.search(r"\blimit\s+\d+(\s+offset\s+\d+)?\s*$", text, re.IGNORECASE):
        return text
    return text + " LIMIT %d" % max_rows


def run(db_url, sql, timeout_ms=None):
    """Execute a read-only statement. Returns dict with columns, rows, elapsed."""
    timeout_ms = timeout_ms or config.SQL_TIMEOUT_MS
    safe_sql = ensure_limit(assert_read_only(sql))
    started = time.time()
    conn, dialect = schema_introspect.connect(db_url)
    try:
        if dialect == "postgresql":
            cur = conn.cursor()
            cur.execute("SET LOCAL statement_timeout = %s", (timeout_ms,))
            cur.execute(safe_sql)
            columns = [d[0] for d in cur.description] if cur.description else []
            rows = cur.fetchall()
        else:
            conn.execute("PRAGMA query_only = ON")
            cur = conn.cursor()
            cur.execute(safe_sql)
            columns = [d[0] for d in cur.description] if cur.description else []
            rows = cur.fetchall()
    finally:
        conn.close()
    elapsed = int((time.time() - started) * 1000)
    return {
        "sql": safe_sql,
        "columns": columns,
        "rows": [list(r) for r in rows],
        "row_count": len(rows),
        "elapsed_ms": elapsed,
    }
