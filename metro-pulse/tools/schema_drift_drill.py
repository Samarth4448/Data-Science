"""Reproducible schema-only compatibility matrix with synthetic Arrow cases."""
import json
from pathlib import Path
import pyarrow as pa
import pyarrow.parquet as pq
from metropulse.schema_contract import schema_evidence, compare_schemas

def main():
    base=pa.schema([('lpep_pickup_datetime',pa.timestamp('us')),('lpep_dropoff_datetime',pa.timestamp('us')),
      ('PULocationID',pa.int32()),('DOLocationID',pa.int32()),('trip_distance',pa.float64()),('total_amount',pa.float64())])
    variants = {
      'identical': base,
      'optional_column_added': base.append(pa.field('vendor_note',pa.string())),
      'columns_reordered': pa.schema(list(reversed(list(base)))),
      'numeric_width_changed': base.set(2,pa.field('PULocationID',pa.int64())),
      'required_column_removed': base.remove(5),
      'numeric_to_text': base.set(4,pa.field('trip_distance',pa.string())),
      'timezone_added': base.set(0,pa.field('lpep_pickup_datetime',pa.timestamp('us',tz='UTC'))),
      'duplicate_column': base.append(pa.field('total_amount',pa.float64())),
    }
    baseline=schema_evidence(base)
    result={name:compare_schemas(baseline,schema_evidence(candidate)) for name,candidate in variants.items()}
    expected=['UNCHANGED','COMPATIBLE_DRIFT','COMPATIBLE_DRIFT','REVIEW','BLOCK','BLOCK','BLOCK','BLOCK']
    assert [r['status'] for r in result.values()]==expected
    print(json.dumps(result,indent=2))

if __name__=='__main__':main()
