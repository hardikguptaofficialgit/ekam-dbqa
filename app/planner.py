"""Turn a customer message into one read-only SQL statement.

Flow: schema -> prompt -> model -> parse -> validate -> execute -> repair once.
If the model returns nothing usable, a keyword planner keeps the service
answering instead of failing, which matters when a quota runs out mid-eval.
"""
import json
import re

from . import config, providers, schema_introspect, sqlsafe

SYSTEM_PROMPT = """You are a senior analytics engineer writing SQL for a customer-support bot.
You are given a database schema you have never seen. Answer the customer's question with ONE
read-only SQL query.

Rules:
- Use only tables and columns that appear in the schema. Never invent names.
- Use the foreign keys shown to join tables.
- The SQL dialect is given; write for that dialect only.
- For "cheapest", "most expensive", "how many", "total" and similar, use ORDER BY, COUNT or SUM.
- Prefer a small, precise result set. Add LIMIT only when the question asks for a list.
- When the customer names a place, work out which column really holds it: a store can be called
  "Grihasta Saket" while its city column says "New Delhi". Match the place against the most
  specific text column, and prefer a name column when the value looks like a branch name.
- Select the columns a person needs to read the answer (name, size, colour, price), not only a number.
- Always select the name of the thing being asked about (product, store or customer name), even when
  the question already names it, so the answer can name it back instead of answering about a size.
- When a price, quantity or count differs per variant, store or row, always select the columns that
  identify each row (product name, size, colour, store name) so the answer can name them.
- Questions about delivery, returns, warranty, EMI, cancellation or assembly are answered from a
  policy table when the schema has one; do not answer them with a store or a product row.
- Write clock times as 10:30, never 10:30:00.
- If the customer names a product that does not exist under that name, answer about the closest real
  product and include its category, so the reply can say what it actually is.
- Never write data. SELECT or WITH only.

Reply with JSON and nothing else:
{"sql": "<one statement>", "reasoning": "<one sentence on the tables and joins you used>"}"""


class PlanError(RuntimeError):
    pass


def build_prompt(schema, question, history=None, error_feedback=None):
    parts = ["SCHEMA", "------", schema.render(), "", "CUSTOMER QUESTION", "-----------------", question.strip()]
    if history:
        turns = []
        for turn in history[-4:]:
            role = turn.get("role", "user")
            text = str(turn.get("content", ""))[:400]
            turns.append("%s: %s" % (role, text))
        if turns:
            parts += ["", "CONVERSATION SO FAR", "-------------------"] + turns
    if error_feedback:
        parts += ["", "YOUR PREVIOUS ATTEMPT FAILED", "----------------------------", error_feedback,
                  "Fix the statement and reply with JSON only."]
    return "\n".join(parts)


def parse_reply(text):
    """Pull {sql, reasoning} out of whatever the model returned."""
    if not text:
        raise PlanError("empty model reply")
    cleaned = re.sub(r"^```[a-zA-Z]*\s*", "", text.strip())
    cleaned = re.sub(r"\s*```$", "", cleaned).strip()
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if not match:
            raise PlanError("no JSON object in model reply")
        try:
            data = json.loads(match.group(0))
        except json.JSONDecodeError as exc:
            raise PlanError("unparseable model reply: %s" % exc)
    sql = data.get("sql") or data.get("query") or ""
    if isinstance(sql, list):
        sql = " ".join(str(part) for part in sql)
    if not sql.strip():
        raise PlanError("model returned no sql")
    return {"sql": sql.strip(), "reasoning": str(data.get("reasoning", ""))[:400]}


def plan(question, schema, provider=None, history=None, first_feedback=None):
    """One model call plus one repair attempt. Returns {sql, reasoning, attempts}."""
    provider = provider or providers.build_chain()
    feedback = first_feedback
    last_error = None
    for attempt in range(2):
        prompt = build_prompt(schema, question, history, feedback)
        reply = provider.complete(SYSTEM_PROMPT, prompt)
        try:
            parsed = parse_reply(reply)
            parsed["sql"] = sqlsafe.assert_read_only(parsed["sql"])
            parsed["attempts"] = attempt + 1
            parsed["provider"] = provider.name
            parsed["provider_object"] = provider
            return parsed
        except (PlanError, sqlsafe.UnsafeSQL) as exc:
            last_error = str(exc)
            feedback = last_error
    raise PlanError(last_error or "could not produce a safe statement")


# --- fallback: keyword planner -------------------------------------------

AGGREGATES = (
    (("how many", "number of", "count of", "count"), "COUNT(*)"),
    (("total", "sum of", "altogether", "in total"), "SUM"),
    (("average", "avg", "mean"), "AVG"),
    (("cheapest", "lowest", "least expensive"), "MIN"),
    (("most expensive", "highest", "priciest", "costliest"), "MAX"),
)


def heuristic_plan(question, schema):
    """Best-effort SQL without a model. Deliberately simple and honest."""
    lowered = question.lower()
    table = _pick_table(lowered, schema)
    if table is None:
        raise PlanError("no table matched the question and no model is configured")
    columns = [c.name for c in table.columns]
    numeric = [c.name for c in table.columns
               if re.search(r"int|num|dec|real|float|double|money", (c.type or ""), re.IGNORECASE)]
    label = _pick_label(columns, numeric)

    if any(word in lowered for word in ("how many", "number of", "count")):
        return {"sql": "SELECT COUNT(*) AS count FROM %s" % _q(table.name),
                "reasoning": "heuristic: counted rows in %s" % table.name, "provider": "heuristic"}

    for words, aggregate in AGGREGATES:
        if any(word in lowered for word in words) and numeric:
            target = _pick_numeric(numeric, lowered)
            if aggregate in ("COUNT(*)",):
                continue
            if aggregate in ("MIN", "MAX"):
                direction = "ASC" if aggregate == "MIN" else "DESC"
                sql = ("SELECT %s, %s FROM %s ORDER BY %s %s LIMIT 1"
                       % (_q(label) if label else "*", _q(target), _q(table.name), _q(target), direction))
            else:
                sql = "SELECT %s(%s) AS total FROM %s" % (aggregate, _q(target), _q(table.name))
            return {"sql": sql, "reasoning": "heuristic: %s over %s" % (aggregate, table.name),
                    "provider": "heuristic"}

    # No model: answer from a narrow, readable selection instead of SELECT *, so the
    # sentence can name what was found rather than dumping every column at the customer.
    target = _pick_numeric(numeric, lowered) if numeric else None
    chosen = [name for name in (label, target) if name]
    columns_sql = ", ".join(_q(name) for name in chosen) if chosen else "*"
    sql = "SELECT DISTINCT %s FROM %s LIMIT 10" % (columns_sql, _q(table.name))
    return {"sql": sql, "reasoning": "heuristic: listed %s" % table.name, "provider": "heuristic"}


def _q(identifier):
    return '"%s"' % identifier.replace('"', '""')


_ID_COLUMN = re.compile(r"(^id$|_id$|^uuid$|^sku$)", re.IGNORECASE)


def _pick_table(lowered, schema):
    best, best_score = None, 0
    for table in schema.tables:
        score = 0
        stem = _words(table.name).rstrip("s")
        if stem and stem in lowered:
            score += 3
        for column in table.columns:
            if _words(column.name).rstrip("s") in lowered:
                score += 1
        if score > best_score:
            best, best_score = table, score
    return best


def _words(identifier):
    """support_tickets -> 'support tickets' so plain English matches identifiers."""
    return identifier.lower().replace("_", " ")


def _pick_label(columns, numeric):
    for name in columns:
        if name not in numeric and not name.lower().endswith("_id"):
            return name
    return columns[0] if columns else None


def _pick_numeric(numeric, lowered):
    usable = [name for name in numeric if not _ID_COLUMN.search(name)] or list(numeric)
    for name in usable:
        if _words(name) in lowered:
            return name
    for candidate in ("price", "amount", "total", "cost", "quantity", "stock", "qty"):
        for name in usable:
            if candidate in _words(name):
                return name
    return usable[0]
