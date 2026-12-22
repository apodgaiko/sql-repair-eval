# sql-repair-eval

Offline M0 harness. Requires Python 3.11+ with SQLite setlimit. The isolated
runner requires the local macOS Homebrew Python.app framework and
/opt/homebrew/opt/sqlite/lib. The tested versions are Python
3.14.8 and SQLite 3.54.0. No pip install, package download or credentials needed.

From the checkout on this machine, use the local Python first. The system
Python is too old for the evaluator.

```sh
export PATH="$HOME/.local/bin:$PATH"
export PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 TMPDIR="$PWD"
python3 -W error -m unittest discover -v
python3 -W error tests/audited.py
./reproduce tests/example.json runs/example
```

The example is synthetic. JSON contains tasks with id, family and rows in
slot order. Each row has binary V, P, J and Y plus sql (exact normalized
string, or a stable per-query digest). Optional usable and judge_valid
flags add probe and verdict coverage. Output summary.csv contains task
scores, summary.json includes denominators and intervals, and summary.md
gives the selection table. The CLI permits tiny fixtures and does not
authorize an inference or certify a locked study.

## Boundaries

Only trusted task authors provide DDL, table lists, legal-data validators
and Python references. Include every permitted table even when empty.
Validators must check exact names, row shapes, types, sizes and cross-row
constraints. Each PR input also undergoes SQLite insertion. Freeze
all files via manifest.freeze before held-out work. Use one coordinator,
one private run directory and one ledger for all paid stages. Never edit
or delete an unresolved reservation to retry. A response lost before durable
settlement requires reconciliation. Amounts reserve uncached rates, not
invoice amounts. Prices and exact returned model IDs require verification
before live use. No live runner ships here. The optional Claude helper
constructs an allowlisted argument vector only and never executes it.

The parent launches /usr/bin/sandbox-exec with a replacement environment,
closed extra descriptors, temporary cwd and explicit Python.app executable.
This avoids the framework spawn shim. The deny-default profile permits
trusted runtime reads and the disposable directory. Darwin aborts this
interpreter with SIGABRT before Python starts without read-data on the
literal root directory. This bootstrap rule allows listing /, never reading
descendant files by prefix. Darwin also allows creation of unconnected
sockets under deny network* but refuses TCP and UDP connects. Before
reading stdin the child hard-sets RLIMIT_NOFILE to zero, preventing new
descriptors including sockets and directory listings. The suite tests both
layers separately. No Python-only path exists. Profile errors and abnormal
exits are infrastructure failures. Wall timeouts are scored as resource
failures. The audit hook observes the parent. Kernel sentinels check the
isolated child separately.

Each evaluation loads an in-memory database before enabling query_only,
an allowlist authorizer, VM and SQLite limits. Clock, random, extension,
version and unlisted functions are rejected. Only SELECT or WITH may
begin the query. Candidate SQL never enters a shell, profile or source
string. Correctness requires typed values and output width. Column names
are ignored. After all agent turns and blind verdicts, the oracle returns a
boolean and a coarse failure class to scoring code. No private rows or
case identifiers enter scores.
