"""Postgres path tests. Skipped unless a database URL is supplied.

    EKAM_TEST_PG='postgresql://user@host/db' python3 -m unittest tests.test_postgres -v

The database is seeded from scripts/make_demo_db.py first, so point this at a
scratch database, not anything you care about.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import api, schema_introspect, sqlsafe  # noqa: E402

DSN = os.environ.get("EKAM_TEST_PG", "")


@unittest.skipUnless(DSN, "set EKAM_TEST_PG to a scratch postgres url to run these")
class PostgresTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from scripts import make_demo_db
        make_demo_db.build_postgres(DSN)

    def test_dialect_and_tables(self):
        schema = schema_introspect.introspect(DSN)
        self.assertEqual(schema.dialect, "postgresql")
        self.assertIn("order_items", schema_introspect.table_names(schema))

    def test_foreign_keys_found(self):
        schema = schema_introspect.introspect(DSN)
        items = schema_introspect.find_table(schema, "order_items")
        refs = {c.name: c.references for c in items.columns if c.references}
        self.assertEqual(refs.get("order_id"), "orders.id")
        self.assertEqual(refs.get("product_id"), "products.id")

    def test_writes_blocked(self):
        with self.assertRaises(sqlsafe.UnsafeSQL):
            sqlsafe.run(DSN, "DELETE FROM orders")

    def test_select_runs_with_limit(self):
        result = sqlsafe.run(DSN, "SELECT * FROM orders")
        self.assertLessEqual(result["row_count"], 200)
        self.assertIn("LIMIT", result["sql"].upper())

    def test_handler_answers(self):
        response = api.handle({"question": "How many orders are there?", "db_url": DSN})
        self.assertIsNone(response["error"])
        self.assertIn("COUNT", response["sql"].upper())


if __name__ == "__main__":
    unittest.main(verbosity=2)
