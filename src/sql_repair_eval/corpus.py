"""M1 authoring records and the narrower view used by the repair model."""
import hashlib
import json
from functools import partial
from pathlib import Path

from . import providers, references, sandbox
from .graders import Task, probe_messages, judge_messages
from .loop import initial_prompt

DATA = Path(__file__).with_name("data") / "dev.json"
DIGEST = "a7a23e1f3713a33d3468ac75d1662897496fb627658ee946513d89496c2be4cd"
FAMILIES = ("latest_valid_checkpoint", "out_of_order_retries", "as_of_assignment_joins",
            "overlapping_maintenance", "integer_allocation_reversals", "reviewer_quorum_revisions")

# Each table declares domains in DDL order and the positions of its unique key.
SMALL = range(100)
VALUE = range(101)
OPTIONAL = (*VALUE, None)
ID = range(1, 101)
LARGE_ID = range(1, 1001)
BIT = (0, 1)
CENTS = range(1, 100001)
RULES = {
    "dev_01": (32, {
        "jobs": ((SMALL, SMALL), (0,)),
        "saves": ((SMALL, SMALL, SMALL, SMALL, BIT, SMALL), (0, 1, 2, 3)),
        "notes": ((SMALL, SMALL), (1,))}),
    "dev_02": (32, {"receipts": ((SMALL, SMALL, SMALL, SMALL, (0, 1, 2), SMALL), (0, 3))}),
    "dev_03": (20, {
        "tickets": ((VALUE, OPTIONAL, VALUE, VALUE), (0,)),
        "history": ((VALUE, VALUE, VALUE, OPTIONAL, VALUE), (0, 2, 4))}),
    "dev_04": (20, {
        "services": ((VALUE, VALUE, VALUE), (0,)),
        "maintenance": ((VALUE, VALUE, VALUE), ())}),
    "dev_05": (40, {
        "bills": ((ID, CENTS), (0,)), "shares": ((ID, ID, VALUE), (0, 1)),
        "credits": ((ID, CENTS), ())}),
    "dev_06": (50, {
        "jobs": ((ID, range(1, 11)), (0,)),
        "votes": ((ID, ID, range(2000000001), ID, (0, 1, None)), (0, 1, 2, 3))}),
    "dev_07": (32, {"registry": ((SMALL, SMALL, BIT, (*SMALL, None)), (0, 1))}),
    "dev_08": (32, {
        "sends": ((SMALL,)*4, (0, 1, 2)), "acks": ((SMALL,)*4, (0, 1, 2, 3))}),
    "dev_09": (20, {
        "charges": ((VALUE,)*4, (0,)),
        "routes": ((VALUE, VALUE, VALUE, OPTIONAL, VALUE), (0, 4)),
        "budgets": ((VALUE, VALUE, VALUE, OPTIONAL, VALUE), (0, 4))}),
    "dev_10": (20, {
        "alerts": ((VALUE,)*3, (0,)), "links": ((VALUE, VALUE), (0, 1)),
        "work": ((VALUE,)*3, ())}),
    "dev_11": (40, {
        "partners": ((LARGE_ID, range(10001), range(100001)), (0,)),
        "sales": ((LARGE_ID, LARGE_ID, CENTS), (0,)),
        "refunds": ((LARGE_ID, CENTS), ())}),
    "dev_12": (50, {
        "patches": ((ID, ID, BIT), (0,)), "staff": ((ID,), (0,)),
        "reviews": ((ID, ID, ID, (-1, 1)), (0, 1, 2))}),
}


def legal(name, tables):
    # Recalibration reuses the validators for the corresponding schema slots.
    name = name.replace("dev_r", "dev_")
    limit, rules = RULES[name]
    if type(tables) is not dict or tables.keys() != rules.keys():
        return False
    for table, (columns, key) in rules.items():
        rows = tables[table]
        if type(rows) is not list or len(rows) > limit:
            return False
        seen = set()
        for row in rows:
            if type(row) is not list or len(row) != len(columns):
                return False
            for cell, domain in zip(row, columns):
                if (cell is not None and type(cell) is not int) or cell not in domain:
                    return False
            if key:
                identity = tuple(row[i] for i in key)
                if identity in seen:
                    return False
                seen.add(identity)

    def ids(table):
        return {row[0] for row in tables[table]}

    match name:
        case "dev_01":
            return (ids("saves") | ids("notes")) <= ids("jobs")
        case "dev_02":
            fixed = {}
            for event, account, occurred, received, _, _ in tables["receipts"]:
                if received < occurred or fixed.setdefault(event, (account, occurred)) != (account, occurred):
                    return False
            return True
        case "dev_03":
            return all(r[3] is None or r[2] < r[3] for r in tables["history"])
        case "dev_04":
            return ids("maintenance") <= ids("services") and all(
                start < stop for _, start, stop in tables["services"] + tables["maintenance"])
        case "dev_05":
            remaining = dict(tables["bills"])
            for bill, credit in tables["credits"]:
                if bill not in remaining or remaining[bill] < credit:
                    return False
                remaining[bill] -= credit
            return ids("shares") <= ids("bills")
        case "dev_06":
            return ids("votes") <= ids("jobs")
        case "dev_07":
            return True
        case "dev_08":
            sent = {tuple(row[:3]): row[3] for row in tables["sends"]}
            return all(tuple(r[:3]) in sent and sent[tuple(r[:3])] <= r[3] for r in tables["acks"])
        case "dev_09":
            return all(r[3] is None or r[2] < r[3] for r in tables["routes"] + tables["budgets"])
        case "dev_10":
            return all(start < stop for _, start, stop in tables["work"])
        case "dev_11":
            return {r[1] for r in tables["sales"]} <= ids("partners") and ids("refunds") <= ids("sales")
        case "dev_12":
            return ids("reviews") <= ids("patches")


def prompt_sizes(task, gold):
    initial = initial_prompt(task)
    if any(key in initial for key in ('"clause_ids"', '"case_id"')):
        raise ValueError("public metadata in prompt")
    first = [{"role": "user", "content": initial}]
    judge = judge_messages(task, gold, [{"pass": True} for _ in task.public])
    sizes = {}
    for stage, model, messages in (("turn1", providers.TERRA, first),
                                   ("probe", providers.LUNA, probe_messages(task)),
                                   ("judge", providers.LUNA, judge)):
        bound, limit = providers.BOUNDS[stage]
        size = len(providers.request_body(model, messages, limit))
        if size + 1024 > bound or (stage == "turn1" and size > 3000):
            raise ValueError(f"{task.name} {stage} too large")
        sizes[stage] = size
    return sizes


def slot_ids(split):
    if split not in ("dev", "dev_r"):
        raise ValueError("unknown split")
    prefix = "dev_" if split == "dev" else "dev_r"
    return [f"{prefix}{i:02}" for i in range(1, 13)]


def load(split="dev"):
    return load_with_digest(split)[0]


def load_with_digest(split):
    names = slot_ids(split)
    path = DATA if split == "dev" else DATA.with_name("dev_r.json")
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if split == "dev" and digest != DIGEST:
        raise ValueError("dev corpus digest mismatch")
    records = json.loads(data)
    if len(records) != 12:
        raise ValueError("incomplete dev corpus")
    corpus = []
    for i, record in enumerate(records):
        name = record["task_id"]
        if name != names[i] or record["stratum"] != FAMILIES[i % 6]:
            raise ValueError("wrong dev slot")
        public = [{"tables": c["tables"], "expected": c["expected"]} for c in record["public_cases"]]
        task = Task(name, record["issue"], tuple(record["clauses"]), record["ddl"],
                    record["bounds"], public, partial(legal, name), record["width"],
                    record["ordered"], record["initial_sql"])
        assert all(set(c) == {"tables", "expected"} for c in task.public)
        prompt_sizes(task, record["gold_sql"])
        for group, count in (("public_cases", 3), ("hidden_cases", 24)):
            cases = record[group]
            if len(cases) != count:
                raise ValueError("bad fixture count")
            for j, case in enumerate(cases, 1):
                if case["case_id"] != f"{name}_{group[0]}{j:02}" or not task.legal(case["tables"]):
                    raise ValueError("invalid fixture")
                expected = references.compute(name, case["tables"])
                if not sandbox.equal(expected, case["expected"], task.ordered):
                    raise ValueError("reference disagrees with fixture")
        corpus.append((task, record))
    return corpus, digest
