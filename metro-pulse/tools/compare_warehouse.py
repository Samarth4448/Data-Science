"""Compare complete ordered fact and reject contents, not just aggregate totals."""
import argparse
import hashlib
import json
import sqlite3
from pathlib import Path

QUERIES = {
    "fact_trip": "SELECT * FROM fact_trip ORDER BY month,row_id",
    "rejected_trip": "SELECT * FROM rejected_trip ORDER BY month,row_id",
    "partition_manifest": "SELECT month,sha256,source_url,source_bytes,raw_rows,accepted_rows,reject_rows,contract_version FROM source_partition ORDER BY month",
    "zone_dimension": "SELECT * FROM dim_zone ORDER BY zone_id",
}

def digest(path):
    result = {}
    with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) as db:
        for name, query in QUERIES.items():
            h = hashlib.sha256()
            count = 0
            for row in db.execute(query):
                h.update(json.dumps(row, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8"))
                h.update(b"\n")
                count += 1
            result[name] = {"rows": count, "sha256": h.hexdigest()}
    return result

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline", type=Path)
    p.add_argument("candidate", type=Path)
    args = p.parse_args()
    baseline, candidate = digest(args.baseline), digest(args.candidate)
    result = {"same": baseline == candidate, "baseline": baseline, "candidate": candidate}
    print(json.dumps(result, indent=2))
    if not result["same"]:
        raise SystemExit(1)

if __name__ == "__main__":
    main()
