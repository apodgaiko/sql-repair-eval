"""M1 authoring records and the narrower view used by the repair model."""
import hashlib
import json
from collections import Counter, defaultdict
from functools import partial
from itertools import pairwise
from pathlib import Path

from . import heldout_rules, providers, references, sandbox
from .graders import Task, probe_messages, judge_messages
from .loop import initial_prompt

DATA = Path(__file__).with_name("data") / "dev.json"
DIGEST = "a7a23e1f3713a33d3468ac75d1662897496fb627658ee946513d89496c2be4cd"
DEV_R_DIGEST = "3745bac8e2c24fb4ffb51f309e9f1ec95c0505437642c41b9851cd6584038afb"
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
POSITIVE = range(1, 10000)
NULLABLE_POSITIVE = frozenset((*POSITIVE, None))
ID99 = range(1, 100)
TIME = range(201)
STAMP = range(2000000001)
AMOUNT = range(100001)
INTERVAL = ((ID, TIME, TIME), ())
REVISION = ((ID, ID, TIME, TIME, ID), (0, 2, 4))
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
    "dev_r01": (32, {
        "jobs": ((POSITIVE, POSITIVE), (0,)),
        "saves": ((POSITIVE,)*6 + (BIT, range(10000), NULLABLE_POSITIVE), (0, 2, 3, 4)),
        "notes": ((POSITIVE, POSITIVE), (1,))}),
    "dev_r02": (32, {
        "accounts": ((POSITIVE,), (0,)),
        "events": ((POSITIVE,)*4 + (BIT, range(10000)), (0, 1, 2))}),
    "dev_r03": (12, {
        "tickets": ((ID, ID, TIME, (*TIME, None)), (0,)), "history": REVISION}),
    "dev_r04": (12, {
        "services": ((ID,), (0,)), "outages": INTERVAL,
        "maintenance": INTERVAL, "sla_windows": INTERVAL}),
    "dev_r05": (24, {
        "invoices": ((ID99, AMOUNT), (0,)),
        "centers": ((ID99, ID99, VALUE, AMOUNT, BIT), (0, 1)),
        "reversals": ((ID99, AMOUNT), ())}),
    "dev_r06": (20, {
        "jobs": ((ID99,)*3, (0,)), "voters": ((ID99, ID99), (0,)),
        "delegations": ((ID99, ID99), (0,)), "conflicts": ((ID99, ID99), (0, 1)),
        "votes": ((ID99, ID99, ID99, STAMP, ID99, (0, 1, None)), (0, 1, 2, 3, 4))}),
    "dev_r07": (32, {
        "services": ((POSITIVE,)*5 + (BIT,), (0,)),
        "ledger": ((POSITIVE,)*4 + (NULLABLE_POSITIVE,), (2,))}),
    "dev_r08": (32, {
        "endpoints": ((POSITIVE,), (0,)), "sends": ((POSITIVE,)*4, (0, 1, 2)),
        "acks": ((POSITIVE,)*4, ()), "sla": ((POSITIVE, POSITIVE, range(10000)), (0, 1))}),
    "dev_r09": (12, {
        "centers": ((ID, BIT), (0,)), "charges": ((ID, ID, TIME, TIME), (0,)),
        "nodes": REVISION, "pools": REVISION, "maintenance": INTERVAL}),
    "dev_r10": (12, {
        "services": ((ID,), (0,)), "outages": INTERVAL, "maintenance": INTERVAL,
        "links": ((ID, ID), (0, 1))}),
    "dev_r11": (40, {
        "merchants": ((ID, range(10001), AMOUNT), (0,)),
        "events": ((ID, STAMP, ID, (0, 1, 2), AMOUNT), (0, 1, 2))}),
    "dev_r12": (30, {
        "staff": ((ID99, ID99, BIT), (0,)), "patches": ((ID99, ID99, ID99, BIT), (0,)),
        "reviews": ((ID99, ID99, ID99, STAMP, ID99, (-1, 0, 1)), (0, 1, 2, 3, 4))}),
}


def disjoint_winners(rows):
    latest = {}
    for source, _, start, stop, rev in rows:
        if start > stop:
            return False
        key = source, start
        if key not in latest or rev > latest[key][0]:
            latest[key] = rev, stop

    spans = defaultdict(list)
    for (source, start), (_, stop) in latest.items():
        # An empty revision supersedes older rows but occupies no time.
        if start < stop:
            spans[source].append((start, stop))
    return all(left[1] <= right[0] for group in spans.values()
               for left, right in pairwise(sorted(group)))


RULES.update(heldout_rules.RULES)
TEST_CONSTRAINTS = heldout_rules.TEST_CONSTRAINTS


def legal(name, tables):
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
                if cell is None:
                    # Membership of a non-integer in range can scan billions of values.
                    if isinstance(domain, range) or None not in domain:
                        return False
                elif (type(cell) not in (int, str)
                      or (isinstance(domain, range) and type(cell) is not int)
                      or cell not in domain):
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
        case "dev_r01":
            if not (ids("saves") | ids("notes")) <= ids("jobs"):
                return False
            fixed = {}
            for job, shard, cid, _, _, _, _, _, parent in tables["saves"]:
                if parent is not None and not 1 <= parent < cid:
                    return False
                if fixed.setdefault((job, cid), (shard, parent)) != (shard, parent):
                    return False
            return True
        case "dev_r02":
            if not ids("events") <= ids("accounts"):
                return False
            occurred = {}
            return all(occurred.setdefault((account, event), ts) == ts
                       for account, event, _, ts, _, _ in tables["events"])
        case "dev_r03":
            return (all(end is None or start <= end for _, _, start, end in tables["tickets"])
                    and disjoint_winners(tables["history"]))
        case "dev_r04":
            services = ids("services")
            return all(service in services and start <= end
                       for table in ("outages", "maintenance", "sla_windows")
                       for service, start, end in tables[table])
        case "dev_r05":
            counts = Counter(row[0] for row in tables["centers"])
            return ((ids("centers") | ids("reversals")) <= ids("invoices")
                    and max(counts.values(), default=0) <= 6)
        case "dev_r06":
            jobs, voters = ids("jobs"), ids("voters")
            if any(j not in jobs or v not in voters for j, v in tables["conflicts"]):
                return False
            if any(j not in jobs or v not in voters for j, _, v, *_ in tables["votes"]):
                return False
            links = dict(tables["delegations"])
            if not (links.keys() | set(links.values())) <= voters:
                return False
            # Remove both sides simultaneously. Three consecutive remaining
            # edges witness either excessive depth or a disallowed cycle.
            clean = {a: b for a, b in links.items() if links.get(b) != a}
            return all(clean.get(first_hop) not in clean for first_hop in clean.values())
        case "dev_r07":
            return (all(start < end for _, _, start, end, _, _ in tables["services"])
                    and ids("ledger") <= ids("services")
                    and all(rb is None or rb >= ts for _, _, _, ts, rb in tables["ledger"]))
        case "dev_r08":
            if not (ids("sends") | ids("sla")) <= ids("endpoints"):
                return False
            sent = {(e, m, a): ts for e, m, a, ts in tables["sends"]}
            if any((e, m, a) not in sent or ts < sent[e, m, a] for e, m, a, ts in tables["acks"]):
                return False
            return all(any(e == endpoint and since <= ts for e, since, _ in tables["sla"])
                       for endpoint, _, _, ts in tables["sends"])
        case "dev_r09":
            return ({r[1] for r in tables["pools"]} <= ids("centers")
                    and all(a <= b for _, a, b in tables["maintenance"])
                    and disjoint_winners(tables["nodes"]) and disjoint_winners(tables["pools"]))
        case "dev_r10":
            return ((ids("links") | ids("maintenance")) <= ids("services")
                    and all(a <= b for _, a, b in tables["outages"] + tables["maintenance"]))
        case "dev_r11":
            return ids("events") <= ids("merchants")
        case "dev_r12":
            staff = ids("staff")
            versions = {p: rev for p, _, rev, _ in tables["patches"]}
            return (all(author in staff for _, author, _, _ in tables["patches"])
                    and all(v in staff and p in versions and rev <= versions[p]
                            for p, rev, v, *_ in tables["reviews"]))

    return TEST_CONSTRAINTS[name](tables)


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


def slot_ids(split, n=48):
    if split == "test":
        if n not in (36, 42, 48):
            raise ValueError("test requires 36, 42 or 48 tasks")
        return [f"test_{i:02}" for i in range(1, n+1)]
    if split not in ("dev", "dev_r"):
        raise ValueError("unknown split")
    prefix = "dev_" if split == "dev" else "dev_r"
    return [f"{prefix}{i:02}" for i in range(1, 13)]


def load(split="dev"):
    return load_with_digest(split)[0]


def load_with_digest(split):
    if split not in ("dev", "dev_r", "test"):
        raise ValueError("unknown split")
    path = DATA.with_name(split + ".json")
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if split != "test" and digest != (DIGEST if split == "dev" else DEV_R_DIGEST):
        raise ValueError(f"{split} corpus digest mismatch")
    records = json.loads(data)
    names = slot_ids(split, len(records))
    if len(records) != len(names):
        raise ValueError("incomplete dev corpus")
    corpus = []
    for i, record in enumerate(records):
        name = record["task_id"]
        if name != names[i] or record["stratum"] != FAMILIES[i % 6]:
            raise ValueError(f"wrong {split} slot")
        public = [{"tables": c["tables"], "expected": c["expected"]} for c in record["public_cases"]]
        task = Task(name, record["issue"], tuple(record["clauses"]), record["ddl"],
                    record["bounds"], public, partial(legal, name), record["width"],
                    record["ordered"], record["initial_sql"])
        assert all(set(c) == {"tables", "expected"} for c in task.public)
        if split != "test":
            prompt_sizes(task, record["gold_sql"])
        elif name not in RULES or name not in TEST_CONSTRAINTS or name not in references._REFERENCES:
            raise ValueError(f"missing held-out validator or reference for {name}")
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
