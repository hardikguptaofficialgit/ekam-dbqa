"""Turn a result set into the sentence a customer-support agent would send."""
from . import config, providers

PHRASE_PROMPT = """You write one short, plain sentence answering a customer's question from
the query result you are given. Use only the numbers and values in the result. Never invent data.
If the result is empty, say there are no matching records. No preamble, no markdown, one or two sentences."""


def compose(question, result, provider=None):
    """Deterministic by default; a model phrases it only when PHRASE_WITH_MODEL=1."""
    rows = result.get("rows") or []
    columns = result.get("columns") or []

    if not rows:
        return "No matching records were found for that."

    if config.PHRASE_WITH_MODEL:
        try:
            provider = provider or providers.build_chain()
            payload = {"question": question, "columns": columns, "rows": rows[:20]}
            text = provider.complete(PHRASE_PROMPT, str(payload), max_tokens=200)
            text = (text or "").strip()
            if text:
                return text
        except Exception:
            pass  # fall through to the deterministic answer

    if len(rows) == 1 and len(columns) == 1:
        return _scalar_sentence(columns[0], rows[0][0])

    if len(rows) == 1:
        pairs = ["%s: %s" % (col, _fmt(val)) for col, val in zip(columns, rows[0])]
        return "That is " + "; ".join(pairs) + "."

    if len(columns) == 1:
        listed = ", ".join(_fmt(row[0]) for row in rows[:10])
        more = "" if len(rows) <= 10 else " and %d more" % (len(rows) - 10)
        return "Found %d: %s%s." % (len(rows), listed, more)

    lines = [", ".join(_fmt(row[i]) for i in range(len(columns))) for row in rows[:10]]
    more = "" if len(rows) <= 10 else "\n... and %d more" % (len(rows) - 10)
    return "%d results:\n%s%s" % (len(rows), "\n".join(lines), more)


def _scalar_sentence(column, value):
    name = str(column).replace("_", " ")
    if _looks_numeric(value) and ("count" in name.lower() or name.lower() in ("n", "total")):
        return "There are %s." % _fmt(value)
    if _looks_numeric(value):
        return "The %s is %s." % (name, _fmt(value))
    return "The %s is %s." % (name, _fmt(value))


def _looks_numeric(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _fmt(value):
    if value is None:
        return "none"
    if isinstance(value, float):
        return ("%.2f" % value).rstrip("0").rstrip(".")
    if isinstance(value, (int,)):
        return "{:,}".format(value)
    return str(value)
