"""Procedural references for legal dev fixtures. No database or answer inputs."""
from collections import Counter, defaultdict


def _checkpoints(t):
    for job, cutoff in sorted(t["jobs"]):
        accepted = {}
        for j, shard, ts, seq, valid, units in sorted(t["saves"]):
            if j == job and valid == 1 and ts <= cutoff:
                accepted[shard] = units
        yield [job, len(accepted), sum(accepted.values())]


def _receipts(t):
    events = defaultdict(list)
    for event, account, occurred, received, state, units in t["receipts"]:
        if received <= 40 and 10 <= occurred < 20:
            events[event].append((received, account, state, units))
    billed = defaultdict(list)
    for retries in events.values():
        if any(state == 2 for _, _, state, _ in retries):
            continue
        _, account, state, units = max(retries)
        if state == 1:
            billed[account].append(units)
    for account, amounts in sorted(billed.items()):
        yield [account, len(amounts), sum(amounts)]


def _tickets(t):
    waits = defaultdict(list)
    for _, agent, opened, wait in t["tickets"]:
        matches = [(start, rev, team) for a, team, start, stop, rev in t["history"]
                   if agent is not None and a == agent and start <= opened
                   and (stop is None or opened < stop)]
        team = max(matches)[2] if matches else None
        waits[team].append(wait)
    for team, times in waits.items():
        yield [team, len(times), sum(w > 15 for w in times)]


def _availability(t):
    for service, begin, finish in t["services"]:
        down = set()
        for s, start, stop in t["maintenance"]:
            if s == service:
                down.update(range(max(begin, start), min(finish, stop)))
        yield [service, len(down), finish - begin - len(down)]


def _allocations(t):
    for bill, cents in t["bills"]:
        net = cents - sum(value for b, value in t["credits"] if b == bill)
        weights = {c: w for b, c, w in t["shares"] if b == bill and w > 0}
        if not weights:
            continue
        total = sum(weights.values())
        parts = {c: divmod(net * w, total) for c, w in weights.items()}
        left = net - sum(q for q, _ in parts.values())
        ranked = sorted(parts, key=lambda c: (-parts[c][1], c))
        for rank, center in enumerate(ranked):
            yield [bill, center, parts[center][0] + int(rank < left)]


def _consensus(t):
    latest = defaultdict(dict)
    for job, reviewer, stamp, seq, verdict in sorted(t["votes"]):
        latest[job][reviewer] = verdict
    for job, quorum in t["jobs"]:
        counts = Counter(v for v in latest[job].values() if v is not None)
        active = sum(counts.values())
        consensus = None
        if active >= quorum:
            for verdict, count in counts.items():
                if 3 * count > 2 * active:
                    consensus = verdict
        yield [job, active, consensus]


def _promotions(t):
    live = {}
    for model, ts, kind, build in sorted(t["registry"]):
        if 10 <= ts < 30:
            if kind == 1:
                live.pop(model, None)
            elif build is not None:
                live[model] = [model, build, ts]
    for model in sorted(live):
        yield live[model]


def _webhooks(t):
    latest = {}
    for batch, msg, attempt, sent in sorted(t["sends"]):
        latest[batch, msg] = (attempt, sent)
    counts = defaultdict(Counter)
    for (batch, msg), (attempt, sent) in latest.items():
        first = min((ts for b, m, a, ts in t["acks"]
                     if (b, m, a) == (batch, msg, attempt)), default=None)
        if first is None:
            status = "pending"
        else:
            status = "timely" if first - sent <= 5 else "late"
        counts[batch][status] += 1
    for batch, c in sorted(counts.items()):
        yield [batch, c["timely"], c["late"], c["pending"]]


def _charges(t):
    def lookup(rows, key, at):
        matches = [(rev, dest) for src, dest, start, stop, rev in rows
                   if src == key and start <= at and (stop is None or at < stop)]
        return max(matches)[1] if matches else None

    totals = defaultdict(int)
    for _, node, at, cents in t["charges"]:
        pool = lookup(t["routes"], node, at)
        owner = lookup(t["budgets"], pool, at) if pool is not None else None
        totals[owner] += cents
    for owner, total in totals.items():
        yield [owner, total]


def _alerts(t):
    links = set(map(tuple, t["links"]))
    visible = defaultdict(list)
    for _, service, at in t["alerts"]:
        times = visible[service]
        if not any((service, asset) in links and start <= at < stop
                   for asset, start, stop in t["work"]):
            times.append(at)
    for service, times in visible.items():
        yield [service, len(times), min(times, default=None)]


def _payouts(t):
    refunds = Counter()
    for sale, cents in t["refunds"]:
        refunds[sale] += cents
    for partner, bps, cap in t["partners"]:
        fees = net = 0
        for sale, p, gross in t["sales"]:
            if p == partner:
                balance = gross - refunds[sale]
                net += balance
                fees += min(cap, max(balance, 0) * bps // 10000)
        yield [partner, fees, net - fees]


def _patches(t):
    staff = {person for person, in t["staff"]}
    latest = defaultdict(dict)
    for patch, user, rev, decision in sorted(t["reviews"]):
        if user in staff:
            latest[patch][user] = decision
    for patch, author, risk in t["patches"]:
        votes = [d for u, d in latest[patch].items() if u != author]
        approvals = votes.count(1)
        yield [patch, approvals, int(-1 not in votes and approvals >= 1 + risk)]


_REFERENCES = {
    "dev_01": _checkpoints, "dev_02": _receipts, "dev_03": _tickets,
    "dev_04": _availability, "dev_05": _allocations, "dev_06": _consensus,
    "dev_07": _promotions, "dev_08": _webhooks, "dev_09": _charges,
    "dev_10": _alerts, "dev_11": _payouts, "dev_12": _patches,
}


def compute(task_id: str, tables: dict) -> list[list]:
    return list(_REFERENCES[task_id.replace("dev_r", "dev_")](tables))
