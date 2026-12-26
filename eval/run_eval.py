"""Run a question set against the service and score it.

    python3 eval/run_eval.py --db /tmp/demo.db --cases eval/cases.sample.jsonl
    python3 eval/run_eval.py --db postgresql://... --cases my_cases.jsonl --api-url http://host:8000

Scoring, in order of preference:
  execution_match - run the expected SQL and the bot's SQL, compare result sets
  answer_match    - normalised text comparison when no expected SQL is given
The harness never needs a model key to score; it does need one to get good answers.
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import api, schema_introspect, sqlsafe  # noqa: E402


def load_cases(path):
    cases = []
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                cases.append(json.loads(line))
    return cases


def rows_of(db_url, sql):
    try:
        return sqlsafe.run(db_url, sql)["rows"]
    except Exception as exc:  # noqa: BLE001
        return {"error": str(exc)}


def normalise(rows):
    if not isinstance(rows, list):
        return rows
    return sorted([tuple(round(v, 2) if isinstance(v, float) else v for v in row) for row in rows])


def _norm(value):
    return round(value, 2) if isinstance(value, float) else value


def answers_match(got, want):
    """True when got answers want, even if the bot returned extra columns.

    The challenge scores answers, not column lists: (id, name) answers "which products are
    out of stock" exactly as well as (name,). So compare by column values, in any order.
    """
    if got == want:
        return True
    if len(got) != len(want):
        return False
    if not got:
        return True
    got_columns = [tuple(row[i] for row in got) for i in range(len(got[0]))]
    want_columns = [tuple(row[i] for row in want) for i in range(len(want[0]))]
    used = set()
    for wanted in want_columns:
        target = sorted(_norm(v) for v in wanted)
        for index, candidate in enumerate(got_columns):
            if index in used:
                continue
            if sorted(_norm(v) for v in candidate) == target:
                used.add(index)
                break
        else:
            return False
    return True


def score(case, response, db_url):
    got = normalise(response.get("rows") or [])
    if case.get("expected_sql"):
        want = normalise(rows_of(db_url, case["expected_sql"]))
        if isinstance(want, dict):
            return False, "expected sql failed: %s" % want.get("error")
        if got == want:
            return True, "execution match"
        if answers_match(got, want):
            return True, "answer match (extra columns allowed)"
        if len(want) == 1 and len(want[0]) == 1 and got and len(got[0]) >= 1 and got[0][0] == want[0][0]:
            return True, "scalar match"
        return False, "got %s, expected %s" % (got[:3], want[:3])
    if case.get("expected_answer"):
        return (case["expected_answer"].strip().lower() in (response.get("answer") or "").lower(),
                "answer text")
    return bool(response.get("answer")), "answered"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", default="eval/cases.sample.jsonl")
    parser.add_argument("--db", required=True, help="database the questions are about")
    parser.add_argument("--api-url", help="score a running service instead of calling it in-process")
    parser.add_argument("--out", default="/tmp/eval-results.json")
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    cases = load_cases(args.cases)
    if args.limit:
        cases = cases[:args.limit]

    results, passed, latencies = [], 0, []
    for case in cases:
        started = time.time()
        if args.api_url:
            response = _call_api(args.api_url, case["question"], args.db)
        else:
            response = api.handle({"question": case["question"], "db_url": args.db})
        elapsed = int((time.time() - started) * 1000)
        latencies.append(elapsed)
        ok, note = score(case, response, args.db)
        passed += 1 if ok else 0
        results.append({"id": case["id"], "question": case["question"], "ok": ok, "note": note,
                        "sql": response.get("sql"), "answer": response.get("answer"),
                        "latency_ms": elapsed, "provider": response.get("provider"),
                        "degraded": response.get("degraded")})
        print("%s %-18s %5dms  %s" % ("PASS" if ok else "FAIL", case["id"], elapsed, (note or "")[:90]))
        print("      Q: %s" % case["question"])
        print("      SQL: %s" % (response.get("sql") or "-"))
        print("      A: %s" % (response.get("answer") or "-"))

    total = len(results)
    accuracy = (passed / total * 100) if total else 0.0
    summary = {
        "cases": total,
        "passed": passed,
        "accuracy_pct": round(accuracy, 1),
        "mean_latency_ms": int(sum(latencies) / len(latencies)) if latencies else 0,
        "provider": results[0]["provider"] if results else None,
        "results": results,
    }
    with open(args.out, "w", encoding="utf-8") as handle:
        json.dump(summary, handle, indent=2, default=str)
    print("\n%d/%d passed (%.1f%%), mean %dms. Details: %s"
          % (passed, total, accuracy, summary["mean_latency_ms"], args.out))
    return 0 if passed == total else 1


def _call_api(api_url, question, db_url):
    import urllib.request
    body = json.dumps({"question": question, "db_url": db_url}).encode("utf-8")
    request = urllib.request.Request(api_url.rstrip("/") + "/ask", data=body,
                                     headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(request, timeout=120) as response:
        return json.loads(response.read().decode("utf-8"))


if __name__ == "__main__":
    sys.exit(main())
