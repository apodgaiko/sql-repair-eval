"""Executed as isolated source, with no imports from the checkout."""
import json
import math
import re
import resource
import sqlite3 as db
import sys

functions = set("""abs avg floor ceil ceiling mod string_agg concat concat_ws coalesce count dense_rank first_value glob group_concat
ifnull iif instr lag last_value lead length like lower ltrim max min nth_value
nullif rank replace round row_number rtrim sign substr substring sum total
trim typeof upper""".split())


def authorize(action, a, b, schema, origin):
    if action in (db.SQLITE_SELECT, db.SQLITE_RECURSIVE):
        return db.SQLITE_OK
    if action == db.SQLITE_READ and a in tables and schema in ("main", None):
        return db.SQLITE_OK
    if action == db.SQLITE_FUNCTION and b.lower() in functions:
        return db.SQLITE_OK
    return db.SQLITE_DENY


def execute():
    if not re.match(r"(?i)^\s*(select|with)\b", sql):
        return {"error": "syntax", "detail": "expected SELECT or WITH"}
    for name, value in dict(LENGTH=65536, SQL_LENGTH=16384, COMPOUND_SELECT=24,
                            EXPR_DEPTH=64, VARIABLE_NUMBER=0, COLUMN=128,
                            LIKE_PATTERN_LENGTH=512, VDBE_OP=25000).items():
        con.setlimit(getattr(db, "SQLITE_LIMIT_" + name), value)
    con.set_authorizer(authorize)
    ticks = iter(range(1000))
    con.set_progress_handler(lambda: next(ticks, None) is None, 1000)
    try:
        cursor = con.execute(sql)
        if not cursor.description:
            return {"error": "syntax", "detail": "expected result set"}
        rows = []
        size = 32
        for row in cursor:
            if any(type(x) is float and not math.isfinite(x) for x in row):
                return {"error": "resource", "detail": "nonfinite result"}
            size += len(json.dumps(row, default=encode, separators=(",", ":"))) + 1
            if size > 65536:
                return {"error": "resource", "detail": "result byte cap"}
            rows.append(row)
        return {"rows": rows, "width": len(cursor.description)}
    except (db.Error, MemoryError, UnicodeError) as exc:
        resource = isinstance(exc, (MemoryError, db.DataError)) or any(
            x in str(exc) for x in ("interrupted", "too large", "too many", "too long", "too deep", "memory"))
        return {"error": "resource" if resource else "syntax", "detail": str(exc)[:256]}


def encode(x):
    return {"hex": x.hex()}


# After trusted imports, leave only stdin, stdout and stderr. Darwin allows
# unconnected sockets under deny network*. Seal before reading any SQL.
resource.setrlimit(resource.RLIMIT_NOFILE, (0, 0))
ddl, tables, sql = json.load(sys.stdin, object_hook=lambda x: bytes.fromhex(x["hex"])
                             if set(x)=={"hex"} and isinstance(x["hex"], str) else x)
con = db.connect(":memory:", cached_statements=0)
con.executescript("PRAGMA temp_store=MEMORY; PRAGMA foreign_keys=ON;" + ddl)
try:
    for table, rows in tables.items():
        if rows:
            name = table.replace('"', '""')
            con.executemany(f'INSERT INTO "{name}" VALUES ({",".join("?" * len(rows[0]))})', rows)
    con.commit()
except (db.IntegrityError, db.OperationalError, db.ProgrammingError, OverflowError, UnicodeError) as exc:
    print(json.dumps({"error": "fixture", "detail": str(exc)[:256]}))
    con.close()
    sys.exit(0)
# Give SQLite the actual tiny table sizes. Default estimates can favor an
# index whose incidental order masks missing tie-breaks on crafted fixtures.
con.execute("ANALYZE")
con.executescript("PRAGMA query_only=ON; PRAGMA hard_heap_limit=33554432;")
print(json.dumps(execute(), default=encode, separators=(",", ":")))
con.close()
