"""Versioned metadata contract and deterministic drift evidence for Green Taxi.

The fingerprint describes ordered top-level Arrow field structure, not physical
Parquet encoding, semantics, metadata, or a proof of row-level correctness.
"""
from collections import Counter
from hashlib import sha256
import json
import pyarrow as pa

COLUMNS = ('lpep_pickup_datetime','lpep_dropoff_datetime','PULocationID',
           'DOLocationID','trip_distance','total_amount')


def schema_evidence(schema: pa.Schema) -> dict:
    fields = [{'name': f.name, 'type': str(f.type), 'nullable': f.nullable} for f in schema]
    fingerprint = sha256(json.dumps(fields, separators=(',', ':'), sort_keys=True).encode()).hexdigest()
    counts = Counter(schema.names)
    errors = []
    duplicate = sorted(n for n, count in counts.items() if count > 1)
    if duplicate:
        errors.append('Duplicate column names: ' + ', '.join(duplicate))
    missing = sorted(set(COLUMNS) - set(schema.names))
    if missing:
        errors.append(f'Schema missing required columns: {missing}')
    for name in COLUMNS:
        if counts[name] != 1:
            continue
        typ = schema.field(name).type
        if name in COLUMNS[:2]:
            if not pa.types.is_timestamp(typ) or typ.tz is not None:
                errors.append(f'Expected NYC local naive timestamp: {name}')
        elif not (pa.types.is_integer(typ) or pa.types.is_floating(typ) or pa.types.is_decimal(typ)):
            errors.append(f'Expected numeric field: {name}')
    return {'fingerprint':fingerprint,'fields':fields,'extra_fields':sorted(set(schema.names)-set(COLUMNS)),
            'compatible':not errors,'errors':errors}


def compare_schemas(before: dict, after: dict) -> dict:
    """Compare exact evidence, separately from structural admissibility."""
    a = {f['name']: f for f in before['fields']}
    b = {f['name']: f for f in after['fields']}
    changes = [{'name': n, 'before': a[n], 'after': b[n]} for n in sorted(a.keys() & b.keys()) if a[n] != b[n]]
    added, removed = sorted(b.keys() - a.keys()), sorted(a.keys() - b.keys())
    # Required field types/nullability changing requires review even if admissible.
    required_changed = any(c['name'] in COLUMNS for c in changes)
    status = ('BLOCK' if not before['compatible'] or not after['compatible'] else 'REVIEW' if required_changed else
              'UNCHANGED' if before['fingerprint'] == after['fingerprint'] else 'COMPATIBLE_DRIFT')
    return {'status':status,'added':added,'removed':removed,'changed':changes,
            'errors':after['errors'],'before':before['fingerprint'],'after':after['fingerprint']}
