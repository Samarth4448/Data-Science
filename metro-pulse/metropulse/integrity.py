"""Canonical logical row digests. These detect accidental data changes, not an attacker
with unrestricted write access to both rows and digests."""
import hashlib
import json

def digest_rows(rows):
    h=hashlib.sha256()
    count=0
    for row in rows:
        h.update(json.dumps(tuple(row),separators=(',',':'),ensure_ascii=False,allow_nan=False).encode('utf8'))
        h.update(b'\n')
        count+=1
    return count,h.hexdigest()

def partition_digests(db, month, staged=False):
    fact, reject=('stage_accept','stage_reject') if staged else ('fact_trip','rejected_trip')
    return (digest_rows(db.execute(f'SELECT * FROM {fact} WHERE month=? ORDER BY row_id',(month,))),
            digest_rows(db.execute(f'SELECT * FROM {reject} WHERE month=? ORDER BY row_id',(month,))))
