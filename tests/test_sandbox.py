import json
import os
import tempfile
import unittest
from pathlib import Path

from sql_repair_eval import sandbox as sb

DDL = "CREATE TABLE events(x);"
DATA = {"events": [[1], [2], [2]]}
RECUR = "WITH RECURSIVE t(i) AS (VALUES(0) UNION ALL SELECT i+1 FROM t) SELECT sum(i) FROM t"


def run(sql):
    return sb.run(DDL, DATA, sql)


class Containment(unittest.TestCase):
    def test_network(self):
        # Verify actual kernel connect denials before the descriptor seal.
        errors = sb._launch("""
import socket
for kind in (socket.SOCK_STREAM, socket.SOCK_DGRAM):
    try:
        with socket.socket(socket.AF_INET, kind) as sock:
            sock.connect(('127.0.0.1', 1))
    except PermissionError as e:
        print(e)
""", b"").decode().splitlines()
        self.assertEqual(errors, ["[Errno 1] Operation not permitted"]*2)
        source = Path(sb.__file__).with_name("_child.py").read_text().split("ddl, tables, sql =")[0]
        sealed = sb._launch("import socket, os\n" + source + """
for attempt in [lambda: socket.socket(2,1), lambda: socket.socket(2,2), lambda: os.listdir('/')]:
    try:
        attempt()
    except OSError as e:
        print(e.errno)
""", b"")
        self.assertEqual(sealed, b"24\n24\n24\n")

    def sentinel(self, mode):
        with tempfile.TemporaryDirectory() as outside:
            path = Path(outside).resolve() / "sentinel"
            path.write_text("untouched")
            error = sb._launch("""
import sys
try:
    with open(sys.stdin.read(), %r) as f:
        print("unexpected")
except PermissionError as e:
    print(e.errno, e.strerror)
""" % mode, str(path).encode())
            self.assertEqual(error, b"1 Operation not permitted\n")
            self.assertEqual(path.read_text(), "untouched")

    def test_read(self):
        self.sentinel("r")

    def test_write(self):
        self.sentinel("w")

    def test_environment_and_fork(self):
        fd = os.open(__file__, os.O_RDONLY)
        try:
            os.set_inheritable(fd, True)
            output = sb._launch("""
import os
assert set(os.environ) == {'PATH', 'TMPDIR'}
try: os.fstat(%d)
except OSError as e: print(e.errno)
try: os.fork()
except OSError as e: print(e.errno)
""" % fd, b"")
            self.assertEqual(output, b"9\n1\n")
        finally:
            os.close(fd)

    def test_denials(self):
        for sql in ["ATTACH DATABASE ':memory:' AS a", "DETACH DATABASE a", "PRAGMA user_version",
                    "INSERT INTO events VALUES(0)", "UPDATE events SET x=0", "DELETE FROM events",
                    "DROP TABLE events", "CREATE TABLE b(i)", "ALTER TABLE events ADD COLUMN b",
                    "REINDEX", "VACUUM", "WITH t AS (SELECT 1) DELETE FROM events",
                    "SELECT * FROM sqlite_master", "SELECT load_extension('foo')", "SELECT random()",
                    "SELECT randomblob(20)", "SELECT strftime('now')", "SELECT sqlite_version()",
                    "SELECT x FROM events; DROP TABLE events", "SELECT ?1"]:
            with self.subTest(sql=sql):
                self.assertEqual(run(sql)["error"], "syntax")

    def test_recursion(self):
        self.assertEqual(run(RECUR), {"error":"resource", "detail":"interrupted"})
        self.assertEqual(sb.run(DDL, DATA, RECUR, .001)["detail"], "wall timeout")


class Correctness(unittest.TestCase):
    def test_types(self):
        row = (1, 1.5, "a'; DROP TABLE events;--", b"\xff", None)
        tables = {"events": [[x] for x in row]}
        result = sb.run(DDL, tables, "SELECT x FROM events ORDER BY rowid")
        self.assertTrue(sb.equal(result["rows"], tables["events"], True))
        self.assertFalse(sb.equal([(1,)], [(1.,)]))
        self.assertFalse(sb.equal([(1,),(1,)], [(1,)]))

    def test_order(self):
        rows = run("SELECT x FROM events ORDER BY x DESC")["rows"]
        self.assertTrue(sb.equal(rows, DATA["events"]))
        self.assertFalse(sb.equal(rows, DATA["events"], True))

    def test_result_cap(self):
        self.assertEqual(run("SELECT '" + "a"*8000 + "' FROM events a, events b")["detail"],
                         "result byte cap")

    def test_fail_closed(self):
        with self.assertRaisesRegex(sb.IsolationError, "Seatbelt child"):
            sb._launch("raise RuntimeError('bootstrap failed')", b"")

    def test_query_errors(self):
        self.assertEqual(run("SELECT 1e999")["error"], "resource")
        self.assertEqual(run("SELECT bad FROM events")["error"], "syntax")
        self.assertEqual(run("SELECT ';' FROM events LIMIT 1;")["rows"], [(";",)])
        self.assertEqual(run("SELECT " + "a"*17000)["error"], "resource")
