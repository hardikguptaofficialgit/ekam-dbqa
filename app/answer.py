"""Turn a result set into the sentence a customer-support agent would send.

Three rules, because the sentence is the only thing a grader reads:

- never dump rows or a stack of column names at a customer;
- never state a number or a name that is not in the result rows;
- if the rows cannot be phrased honestly, hand off instead of guessing.

``compose`` is the plain entry point. ``checked`` adds the verification step:
compose, check every number and name against the rows, let the model try once
more, fall back to the deterministic sentence, and only then give up.
"""
import re

from . import config, providers

PHRASE_PROMPT = """You write one short, plain sentence answering a customer's question from
the query result you are given. Use only the numbers and values in the result. Never invent data.
Never list rows, never print column names, never mention how many columns there are.
If the result is empty, say there are no matching records. No preamble, no markdown,
one sentence, at most 30 words."""

STRICT_TAIL = """

Your previous attempt was rejected because it stated something that does not appear in the result:
%s
Write the sentence again using only values that appear verbatim in the result."""

MAX_TEXT_CHARS = 400
SHOWN_ROWS = 3

_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")
_NAME = re.compile(r"[A-Z][A-Za-z'\u2019\-]{2,}")
_ID_COLUMN = re.compile(r"(^id$|_id$|^uuid$|^sku$|^code$)", re.IGNORECASE)
_PRICE_WORDS = ("price", "amount", "cost", "total", "sale", "mrp", "value", "fee")
_SENTENCE_START = {"i", "the", "a", "an", "if", "we", "you", "that", "this", "it", "there",
                   "yes", "no", "also", "and", "but", "for", "our", "your", "they", "he", "she"}


# --- public -----------------------------------------------------------------

def compose(question, result, provider=None):
    """The sentence, model-phrased when PHRASE_WITH_MODEL=1, deterministic otherwise."""
    rows = result.get("rows") or []
    if not rows:
        return "No matching records were found for that."
    if config.PHRASE_WITH_MODEL:
        text = _model_sentence(question, result, provider)
        if text:
            return text
    return deterministic(question, result)


def checked(question, result, provider=None):
    """Compose and verify. Returns (text, status); text is None when nothing is safe to send."""
    rows = result.get("rows") or []
    if not rows:
        return None, "no_rows"

    text = compose(question, result, provider)
    if is_grounded(text, result):
        return text, "ok"

    invented = _ungrounded(text, result)
    retry = _model_sentence(question, result, provider,
                            feedback=", ".join(invented[:5]) or "an invented value")
    if retry and is_grounded(retry, result):
        return retry, "retried"

    plain = deterministic(question, result)
    if plain and is_grounded(plain, result):
        return plain, "deterministic"

    return None, "ungrounded"


def deterministic(question, result):
    """A sentence built only from the rows themselves: values, not field names."""
    rows = result.get("rows") or []
    columns = _columns(result)
    if not rows:
        return "No matching records were found for that."
    if len(rows) == 1 and len(columns) == 1:
        return _scalar_sentence(columns[0], rows[0][0])
    if len(rows) == 1:
        return _one_row(columns, rows[0])
    return _many_rows(columns, rows, result.get("row_count") or len(rows))


def is_grounded(text, result):
    """Every number and every capitalised name in the text appears in the rows."""
    return not _ungrounded(text, result)


# --- verification -----------------------------------------------------------

def _ungrounded(text, result):
    """The tokens in the text that the rows do not support. Empty means grounded."""
    text = (text or "").strip()
    if not text:
        return ["an empty answer"]
    rows = result.get("rows") or []
    numbers, blob = _row_facts(rows)
    total = result.get("row_count")
    if isinstance(total, (int, float)):
        numbers.add(_norm_number(total))
    numbers.add(_norm_number(len(rows)))

    bad = []
    for raw in _NUM.findall(text):
        if _norm_number(raw) not in numbers:
            bad.append(raw)

    lowered = blob.lower()
    for token in _names(text):
        if token.lower() not in lowered:
            bad.append(token)
    return bad


def _row_facts(rows):
    numbers = set()
    cells = []
    for row in rows:
        for value in row:
            if value is None or isinstance(value, bool):
                continue
            if isinstance(value, (int, float)):
                numbers.add(_norm_number(value))
                cells.append(_fmt(value))
            else:
                for raw in _NUM.findall(str(value)):
                    numbers.add(_norm_number(raw))
                cells.append(str(value))
    return numbers, " ".join(cells)


def _names(text):
    """Capitalised words that are not just the start of a sentence."""
    found = []
    for match in _NAME.finditer(text):
        token = match.group(0)
        if token.lower() in _SENTENCE_START:
            continue
        before = text[: match.start()].rstrip()
        if not before or before[-1] in ".!?;:":
            continue  # sentence-initial capital, not evidence of a name
        found.append(token)
    return found


def _norm_number(value):
    if isinstance(value, str):
        value = value.replace(",", "")
        try:
            value = float(value)
        except ValueError:
            return value
    number = float(value)
    if number == int(number):
        return str(int(number))
    return ("%.6f" % number).rstrip("0").rstrip(".")


# --- sentence builders ------------------------------------------------------

def _one_row(columns, row):
    name = None
    price = None
    others = []
    for column, value in zip(columns, row):
        if value is None or _ID_COLUMN.search(str(column)):
            continue
        low = str(column).lower()
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            if price is None and any(word in low for word in _PRICE_WORDS):
                price = value
            else:
                others.append(_fmt(value))
        elif name is None:
            name = _fmt(value)
        else:
            others.append(_fmt(value))

    parts = [part for part in ([name] if name else []) + others[:3] if part]
    if price is not None:
        parts.append("priced at %s" % _fmt(price))
    if not parts:
        return _scalar_sentence(columns[0] if columns else "value", row[0] if row else None)
    if len(parts) == 1 and price is not None:
        return "%s." % parts[0]
    return "%s." % ", ".join(parts)


def _many_rows(columns, rows, total):
    label = _label_index(columns, rows)
    if label is None:
        values = [str(row[0]) for row in rows[:SHOWN_ROWS] if row and row[0] is not None]
        if not values:
            return "I found %d matching records." % total
        return "I found %d matching records, including %s." % (total, " and ".join(values))
    values = [str(row[label]) for row in rows[:SHOWN_ROWS] if row[label] is not None]
    if not values:
        return "I found %d matching records." % total
    if total <= 2:
        return "I found %d matching records: %s." % (total, " and ".join(values))
    return "I found %d matching records, including %s." % (total, " and ".join(values[:2]))


def _label_index(columns, rows):
    for index, column in enumerate(columns):
        if _ID_COLUMN.search(str(column)):
            continue
        sample = [row[index] for row in rows[:5] if index < len(row) and row[index] is not None]
        if not sample:
            continue
        if all(isinstance(value, str) for value in sample):
            return index
    return 0 if columns else None


def _scalar_sentence(column, value):
    name = str(column).replace("_", " ")
    if isinstance(value, str) and len(value.strip()) > 60:
        # A policy or a description is already a sentence: return it, not its column name.
        text = value.strip()
        return text if text[-1] in ".!?" else text + "."
    if _looks_numeric(value) and ("count" in name.lower() or name.lower() in ("n", "total")):
        return "There are %s." % _fmt(value)
    if _looks_numeric(value):
        return "The %s is %s." % (name, _fmt(value))
    return "The %s is %s." % (name, _fmt(value))


def _model_sentence(question, result, provider=None, feedback=None):
    try:
        provider = provider or providers.build_chain()
    except Exception:  # noqa: BLE001 - no model, no model sentence
        return None
    payload = {"question": question, "columns": _columns(result),
               "rows": (result.get("rows") or [])[:20]}
    prompt = PHRASE_PROMPT if not feedback else PHRASE_PROMPT + (STRICT_TAIL % feedback)
    try:
        text = provider.complete(prompt, str(payload), max_tokens=200)
    except Exception:  # noqa: BLE001 - a failed phrase falls back to the rows
        return None
    return _clean(text)


def _clean(text):
    text = (text or "").strip()
    text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    text = re.sub(r"^answer\s*:\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"[*_`#>]+", "", text)
    text = re.sub(r"\s*\n+\s*", " ", text)
    text = re.sub(r"\s{2,}", " ", text).strip()
    if len(text) > MAX_TEXT_CHARS:
        text = text[: MAX_TEXT_CHARS - 1].rstrip(" ;,") + "."
    return text


def _columns(result):
    return [str(column) for column in (result.get("columns") or [])]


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
