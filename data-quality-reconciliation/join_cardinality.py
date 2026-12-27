"""Audit join cardinality using synthetic order and line-item fixtures.

Run: python data-quality-reconciliation/join_cardinality.py
Test: python data-quality-reconciliation/join_cardinality.py --test
Amounts use integer cents to avoid floating-point rounding.
"""
import argparse
import sqlite3
import unittest

ORDERS = [(1, 1200), (2, 1800)]
LINES = [(101, 1, 400), (102, 1, 800), (201, 2, 1800)]


def audit(orders=ORDERS, lines=LINES):
    """Check source keys, child integrity, join grain, and per-order totals."""
    with sqlite3.connect(":memory:") as db:
        db.executescript("""
        CREATE TABLE orders(order_id INTEGER, revenue_cents INTEGER);
        CREATE TABLE lines(line_id INTEGER, order_id INTEGER, amount_cents INTEGER);
        """)
        db.executemany("INSERT INTO orders VALUES (?, ?)", orders)
        db.executemany("INSERT INTO lines VALUES (?, ?, ?)", lines)

        def scalar(sql):
            return db.execute(sql).fetchone()[0]

        def records(sql):
            return db.execute(sql).fetchall()

        baseline = scalar("SELECT COALESCE(SUM(revenue_cents),0) FROM orders")
        # A raw left join is valid at line grain. It is not an order-grain dataset.
        raw = records("""
            SELECT COUNT(*), COUNT(DISTINCT o.order_id),
                   COALESCE(SUM(o.revenue_cents),0),
                   COALESCE(SUM(l.amount_cents),0)
            FROM orders o LEFT JOIN lines l ON o.order_id=l.order_id
        """)[0]
        duplicates = records("""
            SELECT order_id, COUNT(*) FROM orders GROUP BY order_id
            HAVING COUNT(*)<>1
        """)
        repeated_lines = records("""
            SELECT line_id, COUNT(*) FROM lines GROUP BY line_id
            HAVING COUNT(*)<>1
        """)
        invalid_orders = records("""
            SELECT order_id FROM orders
            WHERE order_id IS NULL OR revenue_cents IS NULL OR revenue_cents<0
        """)
        invalid_lines = records("""
            SELECT line_id FROM lines
            WHERE line_id IS NULL OR order_id IS NULL
               OR amount_cents IS NULL OR amount_cents<0
        """)
        orphan_lines = records("""
            SELECT l.line_id FROM lines l WHERE l.order_id IS NOT NULL
            AND NOT EXISTS(SELECT 1 FROM orders o WHERE o.order_id=l.order_id)
        """)
        missing_lines = records("""
            SELECT o.order_id FROM orders o WHERE NOT EXISTS(
                SELECT 1 FROM lines l WHERE l.order_id=o.order_id)
        """)
        raw_grain = records("""
            SELECT o.order_id, COUNT(*) FROM orders o
            LEFT JOIN lines l ON o.order_id=l.order_id
            GROUP BY o.order_id HAVING COUNT(*)<>1
        """)
        db.executescript("""
            CREATE VIEW line_totals AS
            SELECT order_id, SUM(amount_cents) AS line_cents
            FROM lines WHERE order_id IS NOT NULL GROUP BY order_id;
            CREATE VIEW reconciled_orders AS
            SELECT o.order_id,o.revenue_cents,t.line_cents
            FROM orders o LEFT JOIN line_totals t ON o.order_id=t.order_id;
        """)
        safe = records("""
            SELECT COUNT(*), COUNT(DISTINCT order_id),
                   COALESCE(SUM(revenue_cents),0),
                   COALESCE(SUM(line_cents),0)
            FROM reconciled_orders
        """)[0]
        safe_grain = records("""
            SELECT order_id, COUNT(*) FROM reconciled_orders
            GROUP BY order_id HAVING COUNT(*)<>1
        """)
        mismatches = records("""
            SELECT order_id, revenue_cents, line_cents FROM reconciled_orders
            WHERE revenue_cents IS NULL OR line_cents IS NULL
               OR revenue_cents<>line_cents ORDER BY order_id
        """)
        defects = {
            "duplicate_order_keys": duplicates, "duplicate_line_keys": repeated_lines,
            "invalid_orders": invalid_orders, "invalid_lines": invalid_lines,
            "orphan_lines": orphan_lines, "missing_line_orders": missing_lines,
            "safe_grain_violations": safe_grain, "order_revenue_mismatches": mismatches,
        }
        passed = (not any(defects.values()) and safe[0] == len(orders)
                  and safe[1] == len(orders) and safe[2] == safe[3] == baseline)
        return {"source_rows": len(orders), "source_distinct_orders": scalar(
                    "SELECT COUNT(DISTINCT order_id) FROM orders"),
                "source_revenue_cents": baseline, "raw": raw, "safe": safe,
                "raw_grain_violations": raw_grain, "defects": defects,
                "release": "PASS" if passed else "FAIL"}


class AuditTests(unittest.TestCase):
    def test_valid_fanout_inflates_order_metric_only(self):
        r = audit()
        self.assertEqual(r["raw"], (3, 2, 4200, 3000))
        self.assertEqual(r["safe"], (2, 2, 3000, 3000))
        self.assertEqual(r["raw_grain_violations"], [(1, 2)])
        self.assertEqual(r["release"], "PASS")

    def test_one_to_one_join(self):
        r = audit(lines=[(101, 1, 1200), (201, 2, 1800)])
        self.assertEqual(r["raw"], r["safe"])
        self.assertEqual(r["release"], "PASS")

    def test_duplicate_lines(self):
        r = audit(lines=LINES + [LINES[0]])
        self.assertTrue(r["defects"]["duplicate_line_keys"])
        self.assertEqual(r["release"], "FAIL")

    def test_duplicate_source_order(self):
        r = audit(orders=ORDERS + [ORDERS[0]])
        self.assertTrue(r["defects"]["duplicate_order_keys"])
        self.assertTrue(r["defects"]["safe_grain_violations"])
        self.assertEqual(r["release"], "FAIL")

    def test_missing_and_orphan(self):
        r = audit(lines=LINES[:2] + [(301, 3, 1800)])
        self.assertEqual(r["defects"]["missing_line_orders"], [(2,)])
        self.assertEqual(r["defects"]["orphan_lines"], [(301,)])
        self.assertEqual(r["release"], "FAIL")

    def test_nulls(self):
        r = audit(orders=ORDERS + [(None, 0)], lines=LINES + [(None, None, None)])
        self.assertTrue(r["defects"]["invalid_orders"])
        self.assertTrue(r["defects"]["invalid_lines"])
        self.assertEqual(r["release"], "FAIL")

    def test_offsetting_mismatches(self):
        r = audit(lines=[(101,1,500),(102,1,800),(201,2,1700)])
        self.assertEqual(r["safe"][2], r["safe"][3])
        self.assertEqual(len(r["defects"]["order_revenue_mismatches"]), 2)
        self.assertEqual(r["release"], "FAIL")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--test", action="store_true")
    args = parser.parse_args()
    if args.test:
        unittest.main(argv=["join_cardinality.py"], verbosity=2)
        return
    print("Counts: rows, distinct orders, header revenue cents, line revenue cents")
    fixtures = [
        ("Valid line fan-out", ORDERS, LINES),
        ("Missing and orphan line keys", ORDERS, LINES[:2] + [(301,3,1800)]),
        ("Null keys", ORDERS + [(None,0)], LINES + [(None,None,None)]),
        ("Contradictory order grain", ORDERS + [ORDERS[0]], LINES),
        ("Offsetting amount errors", ORDERS, [(101,1,500),(102,1,800),(201,2,1700)]),
        ("Duplicate line key", ORDERS, LINES + [LINES[0]]),
    ]
    for label, orders, lines in fixtures:
        r = audit(orders, lines)
        print(f"\n{label}: baseline rows={r['source_rows']}, distinct="
              f"{r['source_distinct_orders']}, revenue={r['source_revenue_cents']}")
        print("Raw join:", r["raw"], "Raw grain violations:", r["raw_grain_violations"])
        print("Preaggregated join:", r["safe"], "Release:", r["release"])
        for name, values in r["defects"].items():
            if values:
                print(" ", name + ":", values)


if __name__ == "__main__":
    main()
