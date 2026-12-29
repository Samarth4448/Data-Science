"""Transactional SQLite schema migrations, refusing unrelated/unknown databases."""
import sqlite3
from pathlib import Path

VERSION = 2
APP_ID = 0x4D455452  # METR
ROOT = Path(__file__).resolve().parents[1]
V1 = """CREATE TABLE partition_schema (
    month TEXT PRIMARY KEY REFERENCES source_partition(month) ON DELETE CASCADE,
    source_sha TEXT NOT NULL, fingerprint TEXT NOT NULL,
    evidence_json TEXT NOT NULL, CHECK(length(source_sha)=64), CHECK(length(fingerprint)=64))"""
V2 = (
    """CREATE TABLE partition_integrity (
    month TEXT PRIMARY KEY REFERENCES source_partition(month) ON DELETE CASCADE,
    source_sha TEXT NOT NULL CHECK(length(source_sha)=64),
    fact_sha TEXT NOT NULL CHECK(length(fact_sha)=64),
    reject_sha TEXT NOT NULL CHECK(length(reject_sha)=64))""",
    """CREATE TABLE dimension_integrity (
    name TEXT PRIMARY KEY REFERENCES dimension_manifest(name) ON DELETE CASCADE,
    source_sha TEXT NOT NULL CHECK(length(source_sha)=64),
    rows_sha TEXT NOT NULL CHECK(length(rows_sha)=64))"""
)


def _base(db):
    # executescript implicitly commits an active transaction. Execute the
    # known SQL file one complete statement at a time instead.
    statement = ''
    for line in (ROOT/'sql/schema.sql').read_text().splitlines(keepends=True):
        statement += line
        if sqlite3.complete_statement(statement):
            db.execute(statement)
            statement = ''
    if statement.strip():
        raise ValueError('Incomplete warehouse schema SQL')


def _objects(db):
    return {(type_,name):sql for type_,name,sql in db.execute(
        "SELECT type,name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' AND sql IS NOT NULL")}


def _normalize(sql):
    return ' '.join(sql.lower().split())


def _expected(version):
    with sqlite3.connect(':memory:') as model:
        _base(model)
        if version >= 1:
            model.execute(V1)
        if version >= 2:
            for statement in V2: model.execute(statement)
        return _objects(model)


def migrate(db: sqlite3.Connection) -> None:
    db.execute('BEGIN IMMEDIATE')
    try:
        version = db.execute('PRAGMA user_version').fetchone()[0]
        app = db.execute('PRAGMA application_id').fetchone()[0]
        if version > VERSION:
            raise ValueError(f'Warehouse version {version} is newer than supported {VERSION}')
        if app not in (0, APP_ID):
            raise ValueError('Database belongs to another application')
        actual = _objects(db)
        if not actual and version == 0:
            _base(db)
        else:
            expected = _expected(version)
            # Additional user tables/triggers are permitted only in a recognized
            # MetroPulse DB. Never create missing base objects in an unknown DB.
            if not all(key in actual and _normalize(actual[key]) == _normalize(sql)
                       for key,sql in expected.items()):
                raise ValueError('Unrecognized or altered warehouse schema')
        if version == 0:
            db.execute(V1)
            version = 1
        if version == 1:
            for statement in V2: db.execute(statement)
            version = 2
        db.execute(f'PRAGMA user_version={VERSION}')
        db.execute(f'PRAGMA application_id={APP_ID}')
        db.execute('COMMIT')
    except BaseException:
        db.execute('ROLLBACK')
        raise
