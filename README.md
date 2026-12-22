# sql-repair-eval

SQLite repair study harness. Requires Python 3.11+ with SQLite setlimit. The isolated
runner requires the local macOS Homebrew Python.app framework and
/opt/homebrew/opt/sqlite/lib. The tested versions are Python
3.14.8 and SQLite 3.54.0. Offline runs need no packages or credentials.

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

## M1 dev pilot

Use a fresh directory for the first invocation. Resume in the same directory.

```sh
python3 -m sql_repair_eval run --split dev --offline --out runs/demo1 --concurrency 2
python3 -m sql_repair_eval run --split dev --offline --out runs/demo1 --resume
./reproduce runs/demo1/results.json runs/replay
```

The offline control submits three initial queries and one repair from the
gold fixture per task. It intentionally misses several gates. Only an authorized
paid run should replace `--offline` with `--key-file PATH` in a fresh directory.
The original `dev` cap defaults to USD 0.95. The recalibration uses
`--split dev_r` with a USD 1.10 cap. Use `--cap-usd` to lower either cap.
The recalibration corpus in `data/dev_r.json` has its own pinned digest,
schema validators and independent references for `dev_r01` through `dev_r12`.
A missing file stops the run before key access. Two concurrent
blocks can overlap evaluation and transport. The ledger serializes dispatches.
The runner checks the corpus digest, all 324 fixtures against legal domains
and references, and all prompts before dispatch. The seed is 20261222.

Keep the directory private. Each PR.json retains the scrubbed probe text,
token diagnostics and one-based rejected case indices with reasons. Each
numbered slot checkpoint stores judge diagnostics on its final turn under
`judge`. Both are excluded from the public evidence and reports.
For analysis use results.json, which contains scores, normalized query digests,
usage totals and probe audit flags. Reproduction writes summary.json, summary.csv
and report.md including the M1 checklist. A completed mock run validates the
pipeline even when the checklist fails. A crash after reservation and before
settlement blocks later calls until reconciliation. Resume requires identical
code, corpus, mode and cap. Never use a new directory to retry a partial run.

## K1 constructed-pair audit

K1 requires a separately authored `data/test.json` in the same record format
as dev, with 36, 42 or 48 cyclic test IDs. Register each ID in
`corpus.RULES`, `corpus.TEST_CONSTRAINTS` (a function of the tables) and
`references._REFERENCES` (an independent rows function). Do not substitute
dev records. Neither the held-out data nor a live manifest ships with this harness.

```sh
python3 -m sql_repair_eval k1 --split test --offline --out runs/k1-mock --concurrency 2
./reproduce runs/k1-mock runs/k1-replay
```

The mock returns public examples for PR and PASS for both judgments. K1 checks
both SQL forms on every fixture before dispatch. A resume repeats those checks
and reuses settled responses by request hash. Keep the original run directory,
append `--resume`, and use the same corpus, code, mode, cap and manifest digest.

After validation, freeze from the repository root with
`manifest.freeze(path, manifest.k1_groups(test_path, ledger_paths), K)`.
Use repo-local, sanitized prior-spend records. Archive the returned digest
separately. Live mode requires `--manifest PATH --manifest-digest SHA256`
and separate approval. Only `k1_results.json` is needed to regenerate
`k1_summary.json`, `k1_summary.csv` and `k1_report.md`. Keep the ledger,
PR and J text private.

## Boundaries

Only trusted task authors provide DDL, table lists, legal-data validators
and Python references. Include every permitted table even when empty.
Validators must check exact names, row shapes, types, sizes and cross-row
constraints. Each PR input also undergoes SQLite insertion. Freeze
all files via manifest.freeze before held-out work. Use one coordinator,
one private directory and one ledger per run. Reconcile separate runs
against the overall study cap. Never edit
or delete an unresolved reservation to retry. A response lost before durable
settlement requires reconciliation. Amounts reserve uncached rates, not
invoice amounts. Prices and exact returned model IDs require verification
before live use. The optional Claude helper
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

Each evaluation loads an in-memory database and runs ANALYZE on the
trusted fixture before enabling query_only,
an allowlist authorizer, VM and SQLite limits. Clock, random, extension,
version and unlisted functions are rejected. Only SELECT or WITH may
begin the query. Candidate SQL never enters a shell, profile or source
string. Correctness requires typed values and output width. Column names
are ignored. After all agent turns and blind verdicts, the oracle returns a
boolean and a coarse failure class to scoring code. No private rows or
case identifiers enter scores.
