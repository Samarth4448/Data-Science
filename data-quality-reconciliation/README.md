# Retail data quality & source-to-target reconciliation

**Portfolio case study | Python · SQLite · SQL · data quality**

## Business question
Can a downstream retail KPI pipeline safely publish a transferred order batch? Counting rows is not enough: a repeat key, an altered quantity or a missing transaction can distort revenue and customer metrics even when the totals look similar.

## Data and method
Reuses the 10,000 synthetic order records and customer/product dimensions from the [retail analysis](../retail-sales-sql-dashboard/). The source snapshot is unchanged. The script creates a deterministic staging batch with simulated transfer defects: 16 altered records (including two valid-looking quantity changes), four duplicate keys, three missing source keys, and two extra keys. SQL checks source-to-target key coverage, null-safe field equality, domain constraints and referential integrity.

All rows for problematic keys are quarantined; the process does **not** guess which duplicated or modified row is correct. A missing source key cannot be repaired from the target alone. This is a release gate, not an automatic correction pipeline.

## Results (reproducible synthetic experiment)

| Measure | Value |
| --- | ---: |
| Source orders | 10,000 |
| Incoming target rows | 10,003 |
| Distinct target keys | 9,999 |
| Affected business keys, including missing source keys | 25 |
| Missing source keys | 3 |
| Target rows quarantined | 26 |
| Target rows passing all checks | 9,977 |
| Release | **FAIL** |

A clean source-to-source baseline passes. The staged batch fails, despite its total row count being close to the original. The exception log contains overlapping rule hits; sum of rule counts is not an affected-key count. Retained rows are a diagnostic subset only, not approved to publish as a complete report.

![Reconciliation result](outputs/reconciliation.svg)

## Reproduce
From the repository root, use Python 3.10+ (standard library only):

```bash
python data-quality-reconciliation/audit.py
```

The script validates a clean baseline and expected defective-batch counts using assertions, then writes:
- [summary.csv](outputs/summary.csv): release decision and key counts
- [exceptions.csv](outputs/exceptions.csv): order-key and rule pairs
- [rule_counts.csv](outputs/rule_counts.csv): distinct keys per rule

## Limitations and production considerations
The synthetic source is treated as the reference. Real feeds require a consistent source snapshot, agreed keys, field normalization, decimal precision and tolerance policies, schema contracts, access control and incident ownership. The example uses exact string comparisons and deliberately simple input validation. A source may itself have errors; source-to-target equality alone is not evidence that business values are correct. No employer data, production systems or actual business impact are represented.

## Interview walkthrough
1. **Why did a near-matching row count fail?** Missing, duplicate and unexpected keys can offset each other. Verify key coverage and uniqueness, then compare field values.
2. **Why do rule counts overlap?** An invalid quantity may also differ from the source. Count unique affected keys separately from rule hits.
3. **Why quarantine both duplicate rows?** Without an authoritative tie-break or replay from source, selecting either can silently change KPIs. Investigate before releasing.

## Extension: SQL join cardinality audit

[Join audit runner](join_cardinality.py) demonstrates why a distinct-order count cannot detect revenue duplication in a one-to-many order-to-line-item join. All fixtures are synthetic and deliberately small. Amounts are integer cents.

Two orders have header revenue of 1,200 and 1,800 cents. Order 1 has two lines worth 400 and 800; order 2 has one line worth 1,800. The raw left join repeats header revenue for order 1, though correctly summing line amounts.

| Stage | Rows | Distinct orders | Header revenue (cents) | Line revenue (cents) |
| --- | ---: | ---: | ---: | ---: |
| Source orders | 2 | 2 | 3,000 | n/a |
| Raw join | 3 | 2 | 4,200 | 3,000 |
| Aggregate lines by order then join | 2 | 2 | 3,000 | 3,000 |

The raw order metric is 40% too high while `COUNT(DISTINCT order_id)` remains unchanged. The raw join is valid **at line grain** for additive line-item amounts, but it must not be summed as though each row were an order. Preaggregating the lines by order restores order grain. That is necessary but not sufficient: key uniqueness, non-null values, coverage in both directions and per-order revenue equality are also checked. An offsetting +100/-100 cents defect fails even though the grand totals match. No attempt is made to repair conflicting records automatically.

Run from repository root with Python 3.10+; no external packages:

```bash
python data-quality-reconciliation/join_cardinality.py
python data-quality-reconciliation/join_cardinality.py --test
```

The runner reports source, raw and preaggregated rows, distinct order counts, both revenue metrics, grain violations and exception details. The valid one-to-many fixture passes only **after** the order-grain checks; missing child records, orphan children, nulls, duplicate source orders, duplicate line keys and offsetting revenue errors fail the release gate. Seven automated test cases cover these scenarios, including a clean one-to-one baseline.

Real datasets require explicit metric semantics (tax, shipping, discount, currency, refunds), composite keys where appropriate, agreed rounding/tolerance rules and an authoritative reconciliation source. The join audit checks data structure and arithmetic, not the underlying commercial truth.
