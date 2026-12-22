"""Resumable M1 dev blocks. Only the live branch opens a credential file."""
import argparse
import fcntl
import hashlib
import json
import random
import re
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path
from threading import Event

from . import analysis, corpus, graders, keys, loop, providers, references

MODELS = (providers.LUNA,)*3 + (providers.TERRA,)
SEED = 20261222
CAPS = {"dev": Decimal("0.95"), "dev_r": Decimal("1.10")}


def mock_provider(tasks):
    """Scripted controls for exercising the pipeline. No estimates of model quality."""
    by_ddl = {task.ddl: (task, record) for task, record in tasks}

    def send(body):
        request = json.loads(body)
        messages = request["messages"]
        instruction, payload = messages[0]["content"].split("\n", 1)
        task, record = by_ddl[json.loads(payload)["ddl"]]
        if instruction.startswith("Return a JSON"):
            text = json.dumps(task.public)
        elif instruction.startswith("Does"):
            text = "PASS"
        elif request["model"] == providers.LUNA:
            text = "SUBMIT\n" + task.report_sql
        elif len(messages) == 1:
            text = "RUN\n" + task.report_sql
        else:
            text = "SUBMIT\n" + record["gold_sql"]
        return dict(model=request["model"], text=text, finish_reason="stop",
                    usage=dict(prompt_tokens=100, completion_tokens=10))
    return send


def read(path):
    return json.loads(path.read_bytes())


def run_identity(tasks, cap, offline, split, digest):
    return dict(mode="offline" if offline else "live", split=split, cap=cap,
                corpus=digest, seed=SEED, order=[t.name for t, _ in tasks],
                code={f.name: hashlib.sha256(f.read_bytes()).hexdigest()
                      for f in Path(__file__).parent.glob("*.py")})


def block(task, record, guard, root):
    directory = root/task.name
    checkpoint = directory/"complete.json"
    if checkpoint.exists():
        return read(checkpoint)
    rows = loop.pool(task, MODELS, guard, root, record["hidden_cases"])
    for i, row in enumerate(rows):
        turns = read(directory/f"{i}.json")
        # Exact SQL equality is sufficient for the deduplication sensitivity.
        row["sql"] = hashlib.sha256(row["sql"].encode()).hexdigest()
        row["turns"] = len(turns)
        row["runs"] = sum(t["action"] == "RUN" for t in turns)
        row["feedback_bytes"] = [len(graders.compact(t["public"])) for t in turns[:-1]]
        row["normalized"] = turns[-1]["normalized"]
    result = dict(id=task.name, family=record["stratum"], rows=rows)
    providers.persist(checkpoint, result)
    return result


def scan(root, key):
    count = 0
    for file in root.rglob("*"):
        if file.is_symlink():
            raise ValueError("unexpected symlink in run directory")
        if file.is_file():
            data = file.read_bytes()
            if key:
                count += data.count(key.encode())
            count += len(re.findall(rb"sk-[A-Za-z0-9_-]{17,}", data))
    return count


def execute(args, tasks, cap, identity, worker):
    paired = args.split == "test"
    root = args.out
    budget = root/"budget.json"
    run = root/"run.json"
    if args.resume:
        if read(run) != identity or not budget.is_file():
            raise ValueError("resume requires matching run identity and original ledger")
    else:
        providers.persist(budget, {"rates": providers.RATES, "calls": {}, "cap": cap})
        providers.persist(run, identity)
    ledger = read(budget)
    if ledger["rates"] != providers.RATES or ledger["cap"] != cap:
        raise providers.Stop("ledger terms changed")
    if any("result" not in c for c in ledger["calls"].values()):
        raise providers.Stop("unresolved reservation")
    key = "" if args.offline else keys.read_key(args.key_file)
    if args.resume and scan(root, key):
        raise providers.Stop("credential scan failed")
    send = mock_provider(tasks) if args.offline else providers.openai(key)
    guard = providers.BudgetGuard(budget, send, cap=cap)
    stopped = Event()

    def evaluate(pair):
        if stopped.is_set():
            raise providers.Stop("pilot stopped")
        try:
            return worker(*pair, guard, root)
        except Exception:
            stopped.set()
            raise

    # Concurrent SQLite evaluation can overlap transport. BudgetGuard alone
    # owns the ledger and serializes HTTP requests through settlement.
    with ThreadPoolExecutor(max_workers=args.concurrency) as workers:
        evidence = list(workers.map(evaluate, tasks))

    # Audit only after every task block has frozen its scores.
    expected_ids = set()
    for (task, _), item in zip(tasks, evidence):
        if task.name != item["id"] or len(item["rows"]) != (2 if paired else 4):
            raise ValueError("incomplete task checkpoint")
        frozen = read(root/task.name/"PR.json")
        item["probe_audit"] = graders.audit(task, frozen,
            lambda tables: references.compute(task.name, tables))
        expected_ids.add(task.name+"/PR")
        for i, row in enumerate(item["rows"]):
            if paired:
                expected_ids.add(f"{task.name}/cand_{i}/J")
                continue
            prefix = f"{task.name}/{i}/"
            expected_ids.add(prefix+"J")
            expected_ids.update(prefix+str(j) for j in range(1,row["turns"]+1))
    calls = read(budget)["calls"]
    if set(calls) != expected_ids or any("result" not in c for c in calls.values()):
        raise providers.Stop("ledger does not match final evidence")
    cost = sum(c["cost"] for c in calls.values())
    if cost > cap:
        raise providers.Stop("ledger exceeds cap")
    leaks = scan(root, key)
    info = dict(mode=identity["mode"], split=args.split, order=identity["order"],
                corpus=identity["corpus"],
                cap_usd=cap/1e7, spent_usd=0 if args.offline else cost/1e7,
                ledger_usd=cost/1e7, prior_smoke_usd=0.0000890, calls=len(calls),
                leak_count=leaks, unresolved_infra=0)
    if args.split == "dev_r":
        info["prior_dev_usd"] = 0.0503660
    data = dict(run=info, tasks=evidence)
    if paired:
        data["study"] = "k1"
        info.update(manifest_digest=identity["manifest_digest"], prior_dev_usd=0.0503660,
                    prior_dev_r_usd=0.0949087)
    results = root/("k1_results.json" if paired else "results.json")
    providers.persist(results, data)
    analysis.reproduce(results, root)
    if leaks or scan(root, key):
        raise providers.Stop("credential scan failed")


def parse_args(command, caps, argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=[command])
    parser.add_argument("--split", choices=tuple(caps), required=True)
    if command == "k1":
        parser.add_argument("--manifest", type=Path)
        parser.add_argument("--manifest-digest")
    parser.add_argument("--out", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--offline", action="store_true")
    mode.add_argument("--key-file", type=Path)
    parser.add_argument("--cap-usd", type=Decimal, help="defaults to the split ceiling")
    parser.add_argument("--concurrency", type=int, choices=[1,2], default=1)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args(argv)
    maximum = caps[args.split]
    if args.cap_usd is None:
        args.cap_usd = maximum
    if not args.cap_usd.is_finite() or not 0 < args.cap_usd <= maximum:
        parser.error(f"cap must be positive and at most USD {maximum}")
    units = args.cap_usd * 10_000_000
    if units != int(units):
        parser.error("cap must be in units of USD 0.0000001")
    return args, int(units)


def run_locked(args, tasks, cap, identity, worker):
    if not args.resume:
        args.out.mkdir(mode=0o700, parents=True, exist_ok=False)
    if args.out.is_symlink() or args.out.stat().st_mode & 0o077:
        raise ValueError("private run directory required")
    with (args.out/"run.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        execute(args, tasks, cap, identity, worker)


def main(argv=None):
    args, cap = parse_args("run", CAPS, argv)
    tasks, digest = corpus.load_with_digest(args.split)
    random.Random(SEED).shuffle(tasks)
    identity = run_identity(tasks, cap, args.offline, args.split, digest)
    run_locked(args, tasks, cap, identity, block)
