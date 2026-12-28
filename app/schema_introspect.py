"""Work out the tables, columns and relationships of a database we have never seen.

This is the part the challenge is really about: the bot must read an unknown
schema and reason over it, not rely on hand-written SQL for one database.
"""
import re
import sqlite3
import time
from dataclasses import dataclass, field

from . import config


@dataclass
class Column:
    name: str
    type: str
    nullable: bool = True
    primary_key: bool = False
    references: str = ""


@dataclass
class Table:
    name: str
    columns: list = field(default_factory=list)
    row_count: int = None
    samples: list = field(default_factory=list)


@dataclass
class Schema:
    dialect: str
    tables: list = field(default_factory=list)

    def render(self, max_sample_rows=None):
        """Compact text form handed to the model."""
        max_sample_rows = config.SAMPLE_ROWS if max_sample_rows is None else max_sample_rows
        lines = ["Database dialect: %s" % self.dialect, ""]
        for table in self.tables:
            count = "" if table.row_count is None else "  (%s rows)" % table.row_count
            lines.append("TABLE %s%s" % (table.name, count))
            for col in table.columns:
                bits = ["  - %s %s" % (col.name, col.type or "")]
                if col.primary_key:
                    bits.append("[pk]")
                if col.references:
                    bits.append("[fk -> %s]" % col.references)
                if not col.nullable:
                    bits.append("[not null]")
                lines.append(" ".join(bits))
            for row in table.samples[:max_sample_rows]:
                lines.append("  e.g. %s" % (row,))
            lines.append("")
        return "\n".join(lines).strip()


def normalise_url(db_url):
    """Accept sqlite paths, sqlite:// URLs, postgres:// URLs, bare DSNs."""
    if not db_url:
        return ""
    url = db_url.strip()
    if url.startswith("postgres://"):
        return "postgresql://" + url[len("postgres://"):]
    return url


def is_sqlite(url):
    return url.startswith("sqlite://") or url.endswith(".db") or url.endswith(".sqlite") or url == ":memory:"


def _sqlite_path(url):
    if url.startswith("sqlite:///"):
        return url[len("sqlite:///"):]
    if url.startswith("sqlite://"):
        return url[len("sqlite://"):]
    return url


def connect(db_url):
    """Return (connection, dialect). Caller closes."""
    url = normalise_url(db_url)
    if not url:
        raise ValueError("no database url")
    if is_sqlite(url):
        conn = sqlite3.connect(_sqlite_path(url), timeout=10)
        return conn, "sqlite"
    try:
        import psycopg2
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("psycopg2 is required for postgres databases") from exc
    conn = psycopg2.connect(url, connect_timeout=10)
    # Introspection only reads, but COUNT(*) on a huge table is slow. Cap each
    # statement so one table cannot eat the whole /connect budget.
    try:
        with conn.cursor() as cur:
            cur.execute("SET statement_timeout = 8000")
        conn.commit()
    except Exception:  # noqa: BLE001 - a driver that refuses the setting is not fatal
        conn.rollback()
    return conn, "postgresql"


def introspect(db_url, include_samples=True, max_tables=60, deadline_seconds=None):
    """Read a schema. Given a deadline, later tables keep their columns but lose row
    counts and samples, so /connect always answers inside its time budget."""
    deadline = None if not deadline_seconds else time.time() + deadline_seconds
    conn, dialect = connect(db_url)
    try:
        if dialect == "sqlite":
            schema = _introspect_sqlite(conn, include_samples, max_tables, deadline)
        else:
            schema = _introspect_postgres(conn, include_samples, max_tables, deadline)
    finally:
        conn.close()
    return schema


def _introspect_sqlite(conn, include_samples, max_tables, deadline=None):
    cur = conn.cursor()
    names = [row[0] for row in cur.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    schema = Schema("sqlite")
    for name in names[:max_tables]:
        table = Table(name)
        for row in cur.execute("PRAGMA table_info(%s)" % _quote(name)):
            table.columns.append(Column(name=row[1], type=row[2] or "", nullable=not row[3],
                                        primary_key=bool(row[5])))
        for fk in cur.execute("PRAGMA foreign_key_list(%s)" % _quote(name)):
            target = "%s.%s" % (fk[2], fk[4])
            for col in table.columns:
                if col.name == fk[3]:
                    col.references = target
        if deadline is None or time.time() < deadline:
            table.row_count = _scalar(cur, "SELECT COUNT(*) FROM %s" % _quote(name))
            if include_samples:
                table.samples = _samples(cur, name, [c.name for c in table.columns])
        schema.tables.append(table)
    return schema


def _introspect_postgres(conn, include_samples, max_tables, deadline=None):
    cur = conn.cursor()
    cur.execute("""
        SELECT table_name FROM information_schema.tables
        WHERE table_schema NOT IN ('pg_catalog', 'information_schema')
          AND table_type = 'BASE TABLE'
        ORDER BY table_name
    """)
    names = [row[0] for row in cur.fetchall()]
    schema = Schema("postgresql")
    for name in names[:max_tables]:
        table = Table(name)
        cur.execute("""
            SELECT c.column_name, c.data_type, c.is_nullable,
                   COALESCE((SELECT TRUE FROM information_schema.table_constraints tc
                             JOIN information_schema.key_column_usage k
                               ON k.constraint_name = tc.constraint_name
                              AND k.table_schema = tc.table_schema
                             WHERE tc.constraint_type = 'PRIMARY KEY'
                               AND tc.table_name = c.table_name
                               AND k.column_name = c.column_name LIMIT 1), FALSE)
            FROM information_schema.columns c
            WHERE c.table_schema = 'public' AND c.table_name = %s
            ORDER BY c.ordinal_position
        """, (name,))
        for col_name, data_type, nullable, is_pk in cur.fetchall():
            table.columns.append(Column(name=col_name, type=data_type or "",
                                        nullable=(nullable == "YES"), primary_key=bool(is_pk)))
        cur.execute("""
            SELECT kcu.column_name, ccu.table_name, ccu.column_name
            FROM information_schema.table_constraints tc
            JOIN information_schema.key_column_usage kcu
              ON kcu.constraint_name = tc.constraint_name
             AND kcu.table_schema = tc.table_schema
            JOIN information_schema.constraint_column_usage ccu
              ON ccu.constraint_name = tc.constraint_name
             AND ccu.table_schema = tc.table_schema
            WHERE tc.constraint_type = 'FOREIGN KEY' AND tc.table_name = %s
        """, (name,))
        for col_name, target_table, target_col in cur.fetchall():
            for col in table.columns:
                if col.name == col_name:
                    col.references = "%s.%s" % (target_table, target_col)
        if deadline is None or time.time() < deadline:
            table.row_count = _scalar(cur, "SELECT COUNT(*) FROM %s" % _quote(name))
            if include_samples:
                table.samples = _samples(cur, name, [c.name for c in table.columns])
        schema.tables.append(table)
    return schema


def _quote(identifier):
    return '"%s"' % identifier.replace('"', '""')


def _scalar(cur, sql):
    try:
        cur.execute(sql)
        return cur.fetchone()[0]
    except Exception:
        return None


def _samples(cur, table, columns, limit=None):
    limit = config.SAMPLE_ROWS if limit is None else limit
    if not columns:
        return []
    try:
        cur.execute("SELECT %s FROM %s LIMIT %d" % (", ".join(_quote(c) for c in columns), _quote(table), limit))
        return [tuple(_short(v) for v in row) for row in cur.fetchall()]
    except Exception:
        return []


def _short(value, limit=40):
    if value is None:
        return None
    text = str(value)
    return text if len(text) <= limit else text[:limit] + "..."


def table_names(schema):
    return [t.name for t in schema.tables]


def find_table(schema, needle):
    needle = (needle or "").lower()
    for table in schema.tables:
        if table.name.lower() == needle:
            return table
    for table in schema.tables:
        if needle and needle in table.name.lower():
            return table
    return None


def looks_like_identifier(text):
    return bool(re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", text or ""))
