"""Synthetic source-to-target data quality gate for a retail reporting pipeline."""
from pathlib import Path
import csv
import sqlite3
from collections import Counter

ROOT = Path(__file__).resolve().parent
INPUT = ROOT.parent / "retail-sales-sql-dashboard" / "data"
OUTPUT = ROOT / "outputs"
FIELDS = ("order_id", "order_date", "customer_id", "product_id", "quantity", "discount_pct", "returned")


def read_csv(name):
    with (INPUT / name).open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def build_stage(source):
    """Create deterministic, disjoint defects; source remains unchanged."""
    rows = [r.copy() for r in source]
    changes = [
        ("quantity", "-1"), ("customer_id", "UNKNOWN"), ("discount_pct", "120"),
        ("order_date", "not-a-date"), ("returned", "2"), ("quantity", "9"),
        ("product_id", "UNKNOWN"), ("customer_id", "")
    ]
    for j, (field, value) in enumerate(changes):
        for i in (2*j, 2*j+1):
            # Ensure valid-but-altered quantity is different from source.
            rows[i][field] = str(int(rows[i][field])+1) if j == 5 else value
    rows += [rows[i].copy() for i in range(16, 20)]
    del rows[20:23]
    for i in range(2):
        extra = source[30+i].copy()
        extra["order_id"] = f"UNEXPECTED-{i+1}"
        rows.append(extra)
    return rows


def audit(source, stage, customers, products):
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    for table, data in (("source", source), ("stage", stage)):
        con.execute(f"CREATE TABLE {table} (" + ",".join(f"{f} TEXT" for f in FIELDS) + ")")
        con.executemany(f"INSERT INTO {table} VALUES (?,?,?,?,?,?,?)",
                        [tuple(r[f] for f in FIELDS) for r in data])
        con.execute(f"CREATE INDEX {table}_order_key ON {table}(order_id)")
    for table, key, data in (("customers","customer_id",customers),("products","product_id",products)):
        con.execute(f"CREATE TABLE {table} ({key} TEXT PRIMARY KEY)")
        con.executemany(f"INSERT INTO {table} VALUES (?)", [(r[key],) for r in data])
    # Treat order_id as the business key. Field-level comparison uses SQL IS NOT
    # (null-safe), and duplicated keys are quarantined in their entirety.
    comparisons = " OR ".join(f"t.{f} IS NOT s.{f}" for f in FIELDS[1:])
    sql = f"""
    SELECT order_id,'duplicate_key' AS rule FROM stage GROUP BY order_id HAVING COUNT(*)>1
    UNION ALL SELECT DISTINCT order_id,'missing_from_target' FROM source s
       WHERE NOT EXISTS (SELECT 1 FROM stage t WHERE t.order_id=s.order_id)
    UNION ALL SELECT DISTINCT order_id,'unexpected_target_key' FROM stage t
       WHERE NOT EXISTS (SELECT 1 FROM source s WHERE s.order_id=t.order_id)
    UNION ALL SELECT DISTINCT t.order_id,'source_value_mismatch' FROM stage t
       JOIN source s USING(order_id) WHERE {comparisons}
    UNION ALL SELECT DISTINCT order_id,'invalid_quantity' FROM stage
       WHERE quantity IS NULL OR quantity='' OR CAST(quantity AS INTEGER)<=0
          OR CAST(CAST(quantity AS INTEGER) AS TEXT)<>quantity
    UNION ALL SELECT DISTINCT order_id,'invalid_discount' FROM stage
       WHERE discount_pct IS NULL OR discount_pct='' OR CAST(discount_pct AS REAL)<0
          OR CAST(discount_pct AS REAL)>100
          OR discount_pct GLOB '*[^0-9.]*'
    UNION ALL SELECT DISTINCT order_id,'invalid_date' FROM stage
       WHERE date(order_date) IS NULL OR date(order_date,'+0 days')<>order_date
    UNION ALL SELECT DISTINCT order_id,'invalid_return_flag' FROM stage
       WHERE returned IS NULL OR returned NOT IN ('0','1')
    UNION ALL SELECT DISTINCT t.order_id,'unknown_or_missing_customer' FROM stage t
       WHERE NOT EXISTS (SELECT 1 FROM customers c WHERE c.customer_id=t.customer_id)
    UNION ALL SELECT DISTINCT t.order_id,'unknown_or_missing_product' FROM stage t
       WHERE NOT EXISTS (SELECT 1 FROM products p WHERE p.product_id=t.product_id)
    ORDER BY order_id,rule
    """
    issues = [dict(r) for r in con.execute(sql)]
    affected = {r["order_id"] for r in issues}
    accepted = [r for r in stage if r["order_id"] not in affected]
    quarantined = [r for r in stage if r["order_id"] in affected]
    missing = {r["order_id"] for r in source} - {r["order_id"] for r in stage}
    summary = {
        "source_rows": len(source), "target_rows": len(stage),
        "target_distinct_keys": len({r["order_id"] for r in stage}),
        "affected_keys_including_missing": len(affected),
        "missing_source_keys": len(missing),
        "quarantined_target_rows": len(quarantined),
        "accepted_target_rows": len(accepted),
        "release_decision": "FAIL" if issues or len(source) != len(stage) else "PASS",
    }
    con.close()
    return summary, issues, accepted


def export(name, headers, rows):
    OUTPUT.mkdir(exist_ok=True)
    with (OUTPUT / name).open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=headers)
        writer.writeheader()
        writer.writerows(rows)


def main():
    source, customers, products = map(read_csv, ("orders.csv", "customers.csv", "products.csv"))
    baseline, baseline_issues, _ = audit(source, source, customers, products)
    assert baseline["release_decision"] == "PASS", baseline_issues
    stage = build_stage(source)
    summary, issues, accepted = audit(source, stage, customers, products)
    assert summary == {
        "source_rows": 10000, "target_rows": 10003, "target_distinct_keys": 9999,
        "affected_keys_including_missing": 25, "missing_source_keys": 3,
        "quarantined_target_rows": 26, "accepted_target_rows": 9977,
        "release_decision": "FAIL",
    }
    assert len(accepted) + summary["quarantined_target_rows"] == len(stage)
    counts = Counter(r["rule"] for r in issues)
    export("summary.csv", ["metric","value"], [{"metric":k,"value":v} for k,v in summary.items()])
    export("exceptions.csv", ["order_id","rule"], issues)
    export("rule_counts.csv", ["rule","affected_keys"], [{"rule":k,"affected_keys":v} for k,v in sorted(counts.items())])
    print("Clean baseline:", baseline["release_decision"])
    print("Defective batch:", summary)
    print("Rule counts:", dict(counts))


if __name__ == "__main__":
    main()
