"""Offline tests. No network, no model key, no postgres needed."""
import json
import os
import time
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import api, answer, config, contract, planner, providers, schema_introspect, sqlsafe  # noqa: E402
from scripts import make_demo_db  # noqa: E402

DB = "/tmp/ekam-test.db"


def setUpModule():
    make_demo_db.build(DB)


class SchemaTests(unittest.TestCase):
    def test_finds_tables_columns_and_foreign_keys(self):
        schema = schema_introspect.introspect(DB)
        names = schema_introspect.table_names(schema)
        for expected in ("customers", "products", "orders", "order_items", "support_tickets"):
            self.assertIn(expected, names)
        orders = schema_introspect.find_table(schema, "orders")
        customer_id = [c for c in orders.columns if c.name == "customer_id"][0]
        self.assertEqual(customer_id.references, "customers.id")
        self.assertIn("TABLE products", schema.render())

    def test_postgres_url_is_normalised(self):
        self.assertEqual(schema_introspect.normalise_url("postgres://u:p@h/db"), "postgresql://u:p@h/db")


class SafetyTests(unittest.TestCase):
    def test_select_allowed(self):
        self.assertEqual(sqlsafe.assert_read_only("SELECT 1"), "SELECT 1")

    def test_writes_blocked(self):
        for bad in ("DELETE FROM orders", "UPDATE products SET price = 1",
                    "DROP TABLE orders", "SELECT 1; DROP TABLE orders",
                    "INSERT INTO orders VALUES (1)"):
            with self.assertRaises(sqlsafe.UnsafeSQL):
                sqlsafe.assert_read_only(bad)

    def test_forbidden_word_inside_string_is_fine(self):
        sql = "SELECT * FROM support_tickets WHERE subject = 'delete my account'"
        self.assertTrue(sqlsafe.assert_read_only(sql).startswith("SELECT"))

    def test_limit_added_once(self):
        self.assertTrue(sqlsafe.ensure_limit("SELECT * FROM orders").endswith("LIMIT 200"))
        self.assertEqual(sqlsafe.ensure_limit("SELECT * FROM orders LIMIT 5"), "SELECT * FROM orders LIMIT 5")

    def test_markdown_fence_stripped(self):
        self.assertEqual(sqlsafe.clean("```sql\nSELECT 1\n```"), "SELECT 1")


class PlannerTests(unittest.TestCase):
    def test_parses_fenced_json(self):
        parsed = planner.parse_reply('```json\n{"sql": "SELECT COUNT(*) FROM orders", "reasoning": "count"}\n```')
        self.assertIn("COUNT(*)", parsed["sql"])

    def test_rejects_unsafe_model_output(self):
        provider = providers.MockProvider(reply=json.dumps({"sql": "DROP TABLE orders"}))
        schema = schema_introspect.introspect(DB)
        with self.assertRaises(planner.PlanError):
            planner.plan("delete everything", schema, provider)

    def test_heuristic_counts(self):
        schema = schema_introspect.introspect(DB)
        plan = planner.heuristic_plan("How many products do you sell?", schema)
        self.assertIn("COUNT(*)", plan["sql"])
        self.assertIn("products", plan["sql"])

    def test_heuristic_cheapest(self):
        schema = schema_introspect.introspect(DB)
        plan = planner.heuristic_plan("What is the cheapest product?", schema)
        self.assertIn("ORDER BY", plan["sql"])
        self.assertIn("ASC", plan["sql"])


class AnswerTests(unittest.TestCase):
    def test_scalar_sentence(self):
        text = answer.compose("how many", {"columns": ["count"], "rows": [[9]]})
        self.assertEqual(text, "There are 9.")

    def test_empty(self):
        self.assertIn("No matching records", answer.compose("x", {"columns": [], "rows": []}))

    def test_multi_row_answer_is_one_sentence_not_a_row_dump(self):
        result = {"columns": ["name", "city"], "row_count": 3,
                  "rows": [["Grihasta Koramangala", "Bengaluru"],
                           ["Grihasta Saket", "New Delhi"],
                           ["Grihasta Bandra", "Mumbai"]]}
        text = answer.compose("which stores do you have", result)
        self.assertNotIn("results:", text)
        self.assertNotIn("\n", text)
        self.assertIn("Grihasta Koramangala", text)
        self.assertTrue(answer.is_grounded(text, result))

    def test_single_row_does_not_list_column_names(self):
        result = {"columns": ["product_name", "size", "colour", "sale_price"],
                  "rows": [["Halden Sofa", "2 seater", "Ash grey", 28719]]}
        text = answer.compose("cheapest sofa", result)
        self.assertNotIn("sale_price", text)
        self.assertIn("28,719", text)
        self.assertTrue(answer.is_grounded(text, result))

    def test_invented_number_is_caught(self):
        result = {"columns": ["price"], "rows": [[71459]], "row_count": 1}
        self.assertFalse(answer.is_grounded("The price is 71,500.", result))
        self.assertTrue(answer.is_grounded("The price is 71,459.", result))

    def test_invented_name_is_caught(self):
        result = {"columns": ["name", "city"],
                  "rows": [["Grihasta Koramangala", "Bengaluru"]], "row_count": 1}
        self.assertFalse(answer.is_grounded(
            "Grihasta Koramangala is in Bengaluru and Hyderabad.", result))

    def test_checked_retries_then_falls_back_to_the_rows(self):
        result = {"columns": ["price"], "rows": [[71459]], "row_count": 1}
        config.PHRASE_WITH_MODEL = True
        try:
            text, status = answer.checked("what is the price", result, _LyingProvider())
        finally:
            config.PHRASE_WITH_MODEL = False
        self.assertEqual(status, "deterministic")
        self.assertIn("71,459", text)

    def test_a_claim_that_nothing_was_found_is_caught(self):
        result = {"columns": ["sale_price"], "rows": [[71459]], "row_count": 1}
        self.assertFalse(answer.is_grounded("There are no matching records.", result))

    def test_multi_row_answer_groups_by_name(self):
        result = {"columns": ["product_name", "size", "colour", "sale_price"],
                  "row_count": 2,
                  "rows": [["Aurelia Sofa", "3 seater", "Emerald", 71459],
                           ["Aurelia Sofa", "3 seater", "Navy", 79399]]}
        text = answer.compose("price of the aurelia 3 seater", result)
        self.assertIn("71,459", text)
        self.assertIn("79,399", text)
        self.assertNotIn("results:", text)
        self.assertTrue(answer.is_grounded(text, result))

    def test_budget_can_skip_the_model(self):
        result = {"columns": ["sale_price"], "rows": [[71459]], "row_count": 1}
        text, status = answer.checked("price", result, _LyingProvider(), allow_model=False)
        self.assertEqual(status, "deterministic")
        self.assertIn("71,459", text)

    def test_checked_accepts_a_grounded_model_sentence(self):
        result = {"columns": ["price"], "rows": [[71459]], "row_count": 1}
        config.PHRASE_WITH_MODEL = True
        try:
            text, status = answer.checked("what is the price", result, _HonestProvider())
        finally:
            config.PHRASE_WITH_MODEL = False
        self.assertEqual(status, "ok")
        self.assertIn("71,459", text)


class HandoffTests(unittest.TestCase):
    def test_a_damaged_delivery_needs_a_person(self):
        for message in ("My sofa arrived damaged", "the chair came broken",
                        "I received a faulty mattress", "my table is scratched"):
            self.assertTrue(contract._needs_person(message), message)

    def test_a_policy_question_about_damage_is_still_answerable(self):
        for message in ("What is your return policy?", "What is the return window?",
                        "Do you have a store in Hyderabad?", "What is the price of the Bento sofa?"):
            self.assertFalse(contract._needs_person(message), message)

    def test_cancelling_my_own_order_needs_a_person(self):
        self.assertTrue(contract._needs_person("I want to cancel my order"))


class HandlerTests(unittest.TestCase):
    def test_answers_without_a_model(self):
        result = api.handle({"question": "How many orders are there?", "db_url": DB})
        self.assertIsNone(result["error"])
        self.assertTrue(result["answer"])
        self.assertIn("COUNT", result["sql"].upper())

    def test_accepts_alternative_field_names(self):
        result = api.handle({"message": "How many customers are there?", "database": DB})
        self.assertIsNone(result["error"])

    def test_missing_question_is_a_clean_error(self):
        result = api.handle({"db_url": DB})
        self.assertEqual(result["status"], "bad_request")

    def test_bad_database_is_a_clean_error(self):
        result = api.handle({"question": "how many?", "db_url": "/tmp/does-not-exist.db"})
        self.assertIsNotNone(result["error"])
        self.assertIn("could not answer", result["answer"].lower())


if __name__ == "__main__":
    unittest.main(verbosity=2)


class _FailingProvider(providers.Provider):
    name = "failing"

    def complete(self, system, user, temperature=0.0, max_tokens=None):
        raise providers.QuotaError("quota exceeded at groq")


class _GoodProvider(providers.Provider):
    name = "good"

    def complete(self, system, user, temperature=0.0, max_tokens=None):
        return '{"sql": "SELECT COUNT(*) FROM orders", "reasoning": "counted"}'


class ChainTests(unittest.TestCase):
    def test_falls_through_to_the_next_provider(self):
        chain = providers.ChainProvider([("groq", _FailingProvider()), ("meta", _GoodProvider())])
        reply = chain.complete("sys", "user")
        self.assertIn("SELECT", reply)
        self.assertEqual(chain.name, "meta")
        self.assertEqual(chain.attempts[0]["provider"], "groq")
        self.assertEqual(chain.last_reason, "switch:quota")

    def test_reports_every_failure_when_all_fail(self):
        chain = providers.ChainProvider([("groq", _FailingProvider()), ("meta", _FailingProvider())])
        with self.assertRaises(providers.ProviderError) as caught:
            chain.complete("sys", "user")
        self.assertIn("every provider failed", str(caught.exception))

    def test_planner_uses_the_fallback_and_names_it(self):
        chain = providers.ChainProvider([("groq", _FailingProvider()), ("meta", _GoodProvider())])
        schema = schema_introspect.introspect(DB)
        plan = planner.plan("How many orders are there?", schema, chain)
        self.assertIn("COUNT", plan["sql"].upper())
        self.assertEqual(plan["provider"], "meta")

    def test_spec_reads_per_provider_credentials(self):
        os.environ["LLM_META_API_KEY"] = "test-key"
        os.environ["LLM_META_MODEL"] = "muse-spark-1.3"
        try:
            key, model, _ = providers._spec("meta")
            self.assertEqual(key, "test-key")
            self.assertEqual(model, "muse-spark-1.3")
        finally:
            del os.environ["LLM_META_API_KEY"]
            del os.environ["LLM_META_MODEL"]


class _LyingProvider(providers.Provider):
    """Confidently states a number the rows do not contain."""
    name = "groq"

    def complete(self, system, user, temperature=0.0, max_tokens=None):
        return "The price is 71,500."


class _HonestProvider(providers.Provider):
    name = "groq"

    def complete(self, system, user, temperature=0.0, max_tokens=None):
        return "The price is 71,459."


class _DailyQuotaProvider(providers.Provider):
    name = "groq"

    def complete(self, system, user, temperature=0.0, max_tokens=None):
        raise providers.DailyQuotaError("daily quota exhausted at https://api.groq.com")


class _RateLimitedProvider(providers.Provider):
    name = "groq"

    def __init__(self, wait=None):
        self.wait = config.LLM_RATE_LIMIT_WAIT if wait is None else wait

    def complete(self, system, user, temperature=0.0, max_tokens=None):
        time.sleep(self.wait)          # the provider's own short wait before it gives up
        raise providers.RateLimitError("rate limited at https://api.groq.com")


class _SlowProvider(providers.Provider):
    name = "groq"

    def __init__(self, delay):
        self.delay = delay
        self.calls = 0

    def complete(self, system, user, temperature=0.0, max_tokens=None):
        self.calls += 1
        time.sleep(self.delay)
        return '{"sql": "SELECT 1", "reasoning": "slow primary"}'


class _CountingProvider(providers.Provider):
    name = "meta"

    def __init__(self, reply='{"sql": "SELECT 2", "reasoning": "secondary"}', delay=0.0):
        self.reply = reply
        self.delay = delay
        self.calls = 0

    def complete(self, system, user, temperature=0.0, max_tokens=None):
        self.calls += 1
        if self.delay:
            time.sleep(self.delay)
        return self.reply


class FallbackTimingTests(unittest.TestCase):
    def test_daily_quota_switches_without_waiting(self):
        secondary = _CountingProvider()
        chain = providers.ChainProvider([("groq", _DailyQuotaProvider()), ("meta", secondary)])
        started = time.time()
        reply = chain.complete("sys", "user")
        elapsed = time.time() - started
        self.assertIn("SELECT 2", reply)
        self.assertLess(elapsed, 0.2, "a spent daily quota must not be waited on")
        self.assertEqual(chain.last_reason, "switch:daily_quota")
        self.assertEqual(chain.name, "meta")

    def test_per_minute_limit_waits_briefly_then_switches(self):
        secondary = _CountingProvider()
        chain = providers.ChainProvider([("groq", _RateLimitedProvider(wait=0.3)), ("meta", secondary)])
        started = time.time()
        reply = chain.complete("sys", "user")
        elapsed = time.time() - started
        self.assertIn("SELECT 2", reply)
        self.assertLess(elapsed, 2.0)
        self.assertEqual(chain.last_reason, "switch:rate_limit")

    def test_hedge_fires_when_the_primary_is_slow(self):
        primary = _SlowProvider(delay=1.0)
        secondary = _CountingProvider()
        chain = providers.ChainProvider([("groq", primary), ("meta", secondary)], hedge_window=0.2)
        started = time.time()
        reply = chain.complete("sys", "user")
        elapsed = time.time() - started
        self.assertIn("SELECT 2", reply, "the secondary should win the hedge")
        self.assertLess(elapsed, 0.6, "the answer must not wait for the slow primary")
        self.assertEqual(chain.last_reason, "hedged_slow")
        self.assertEqual(chain.name, "meta")

    def test_no_hedge_when_the_primary_is_fast(self):
        primary = _SlowProvider(delay=0.0)
        secondary = _CountingProvider()
        chain = providers.ChainProvider([("groq", primary), ("meta", secondary)], hedge_window=0.5)
        reply = chain.complete("sys", "user")
        self.assertIn("SELECT 1", reply)
        self.assertEqual(secondary.calls, 0, "the secondary must not be called when the primary is fast")
        self.assertIsNone(chain.last_reason)

    def test_429_classification(self):
        rpm = ('{"error":{"message":"Rate limit reached for model `openai/gpt-oss-120b` on requests per '
               'minute (RPM): Limit 10, Used 10, Requested 1. Please try again in 6s."}}')
        rpd = ('{"error":{"message":"Rate limit reached ... on requests per day (RPD): Limit 100, '
               'Used 100."}}')
        self.assertEqual(providers.classify_429({}, rpm), "minute")
        self.assertEqual(providers.classify_429({}, rpd), "daily")
        self.assertEqual(providers.classify_429({"x-ratelimit-remaining-requests": "0"}, ""), "daily")
        self.assertEqual(providers.classify_429({"Retry-After": "60"}, ""), "daily")
        self.assertEqual(providers._retry_after_seconds({}, rpm), 6.0)

    def test_only_short_resets_are_worth_waiting_for(self):
        self.assertTrue(providers.worth_waiting(1.0))
        self.assertFalse(providers.worth_waiting(6.0), "a 6s reset is slower than switching provider")
        self.assertFalse(providers.worth_waiting(0.0))
