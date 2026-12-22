"""Trusted fixtures have a DDL script and a mapping of table names to rows."""
import json
import sqlite3
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

LIMIT = 65536
EXEC = "/usr/bin/sandbox-exec"


class IsolationError(RuntimeError):
    pass


def _launch(source, payload, timeout=2):
    base = Path(sys.base_prefix).resolve()
    python = base / "Resources/Python.app/Contents/MacOS/Python"
    stdlib = Path(sqlite3.__file__).resolve().parents[1]
    lib = Path("/opt/homebrew/opt/sqlite/lib")
    quote = lambda path: json.dumps(str(path))
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory).resolve()
        profile = root / "eval.sb"
        profile.write_text(f"""(version 1)
(deny default)
(deny network*)
(deny process-fork)
(allow process-exec (literal {quote(python)}))
(allow file-read-data (literal "/"))
(allow file-read* (literal {quote(python)}) (literal {quote(base / "Python")})
 (subpath {quote(stdlib)}) (literal {quote(lib.parent)})
 (literal {quote(lib.resolve() / "libsqlite3.dylib")})
 (literal {quote((lib / "libsqlite3.dylib").resolve())}))
(deny file-read* (subpath {quote(stdlib / "site-packages")}))
(allow file-read* file-write* (subpath {quote(root)}))
""")
        p = subprocess.run([EXEC, "-f", str(profile), str(python), "-ISB", "-X", "utf8",
                            "-c", source], input=payload, capture_output=True, cwd=root,
                           close_fds=True, env={"PATH": "/usr/bin", "TMPDIR": str(root)},
                           timeout=timeout)
        if p.returncode or p.stderr:
            raise IsolationError(f"Seatbelt child {p.returncode}: {p.stderr.decode(errors='replace')}")
        return p.stdout


def encode(value):
    if isinstance(value, bytes):
        return {"hex": value.hex()}
    raise TypeError


def run(ddl, tables, query, timeout=2):
    payload = json.dumps([ddl, tables, query], default=encode).encode()
    try:
        data = _launch(Path(__file__).with_name("_child.py").read_text(), payload, timeout)
    except subprocess.TimeoutExpired:
        return {"error": "resource", "detail": "wall timeout"}
    if not data or len(data) > LIMIT:
        raise IsolationError("invalid evaluator response length")
    result = json.loads(data, object_hook=lambda x: bytes.fromhex(x["hex"]) if set(x)=={"hex"} else x)
    if "rows" in result:
        result["rows"] = list(map(tuple, result["rows"]))
    return result


def equal(actual, expected, ordered=False):
    def typed(rows):
        return [tuple((type(x), x) for x in row) for row in rows]
    a, b = typed(actual), typed(expected)
    return a == b if ordered else Counter(a) == Counter(b)
