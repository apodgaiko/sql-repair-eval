"""Procedural references for legal study fixtures. No database or answer inputs."""
from collections import Counter, defaultdict
from functools import partial
from operator import itemgetter

from . import heldout_a, heldout_b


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


def winners(rows, key, rank):
    best = {}
    for row in rows:
        k = key(row)
        if k not in best or rank(row) > rank(best[k]):
            best[k] = row
    return best


def checkpoints(t):
    for job, cutoff in sorted(t['jobs']):
        saves = (s for s in t['saves'] if s[0] == job and s[5] <= cutoff)
        latest = winners(saves, itemgetter(2), itemgetter(3, 4))
        valid = {}
        # Smaller parent IDs give a topological ordering across shards.
        for ident in sorted(latest):
            row = latest[ident]
            parent = row[8]
            if not row[6] and (parent is None or parent in valid):
                valid[ident] = row
        shards = winners(valid.values(), itemgetter(1), itemgetter(5, 2))
        yield [job, len(shards), sum(s[7] for s in shards.values())]


def sessions(t):
    for account, in sorted(t['accounts']):
        events = [e for e in t['events'] if e[0] == account]
        cancelled = {e[1] for e in events if e[4]}
        latest = winners(events, itemgetter(1), itemgetter(2))
        count = longest = units = 0
        prev = None
        for _, ident, _, ts, _, amt in sorted(latest.values(), key=itemgetter(3, 1)):
            if ident in cancelled:
                continue
            if prev is None or ts - prev > 300:
                first = ts
                count += 1
            longest = max(longest, ts - first)
            units += amt
            prev = ts
        yield [account, count, longest, units]


def timeline(rows):
    spans = winners(rows, itemgetter(0, 2), itemgetter(4))
    return {(src, ts): dst for src, dst, a, b, rev in spans.values()
            for ts in range(a, b)}


def ownership(t):
    teams = timeline(t['history'])
    seconds = Counter()
    for ticket, agent, start, end in t['tickets']:
        for ts in range(start, 100 if end is None else min(end, 100)):
            seconds[teams.get((agent, ts), 0)] += 1
    return [[team, n] for team, n in sorted(seconds.items())]


def covered(rows, ids):
    return {ts for ident, a, b in rows if ident in ids for ts in range(a, b)}


def breach(t):
    for service, in t['services']:
        down = covered(t['outages'], {service})
        down &= covered(t['sla_windows'], {service})
        down -= covered(t['maintenance'], {service})
        yield [service, len(down)]


def split(t):
    for i, gross in sorted(t['invoices']):
        left = {c: (w, cap) for inv, c, w, cap, active in t['centers']
                if inv == i and active and w}
        net = gross - sum(amt for inv, amt in t['reversals'] if inv == i)
        budget = min(max(0, net), sum(cap for w, cap in left.values()))
        paid = {}
        while left:
            total = sum(w for w, cap in left.values())
            binding = [c for c, (w, cap) in left.items() if budget*w >= cap*total]
            if binding:
                for c in binding:
                    _, paid[c] = left.pop(c)
                    budget -= paid[c]
                continue
            remainders = []
            for c, (w, cap) in left.items():
                paid[c], rem = divmod(budget*w, total)
                remainders.append((-rem, c))
            spare = budget - sum(paid[c] for c in left)
            for _, c in sorted(remainders)[:spare]:
                paid[c] += 1
            break
        for c in sorted(paid):
            yield [i, c, paid[c]]


def ballots(t):
    links = dict(t['delegations'])
    # Self links and both sides of any two-cycle disappear simultaneously.
    links = {a: b for a, b in links.items() if links.get(b) != a}
    for j, r, q in sorted(t['jobs']):
        votes = winners((v for v in t['votes'] if v[:2] == [j, r]),
                        itemgetter(2), itemgetter(3, 4))
        conflicts = {v for job, v in t['conflicts'] if job == j}
        n = yes = total = 0
        for owner, weight in t['voters']:
            path = [owner]
            while path[-1] in links:
                path.append(links[path[-1]])
            vote = votes.get(path[-1])
            if conflicts.intersection(path) or vote is None or vote[5] is None:
                continue
            n += 1
            total += weight
            yes += vote[5]*weight
        yield [j, n, yes, total, int(n >= q and 3*yes > 2*total)]


def readiness(t):
    for service, now, start, end, quorum, retired in sorted(t['services']):
        chosen = {}
        for s, region, ident, ts, rollback in t['ledger']:
            if retired or s != service or ts > now:
                continue
            if rollback is not None and rollback <= now:
                continue
            if start <= now < end and ts >= start:
                continue
            chosen[region] = max(chosen.get(region, (0, 0)), (ts, ident))
        yield [service, len(chosen), sum(i for _, i in chosen.values()),
               int(len(chosen) >= quorum)]


def delivery(t):
    sends = winners(t['sends'], itemgetter(0, 1), itemgetter(2))
    for endpoint, in sorted(t['endpoints']):
        timely = late = dropped = 0
        for e, msg, attempt, sent in sends.values():
            if e != endpoint:
                continue
            ack = min((ts for a, m, n, ts in t['acks']
                       if (a, m, n) == (e, msg, attempt)), default=None)
            if ack is None:
                dropped += 1
                continue
            _, threshold = max((since, limit) for a, since, limit in t['sla']
                               if a == e and since <= sent)
            if ack - sent <= threshold:
                timely += 1
            else:
                late += 1
        yield [endpoint, timely, late, dropped]


def charges(t):
    pools = timeline(t['nodes'])
    centers = timeline(t['pools'])
    totals = {c: 0 for c, active in t['centers'] if active}
    for ident, node, ts, cents in t['charges']:
        pool = pools.get((node, ts))
        center = centers.get((pool, ts))
        if center in totals and ts not in covered(t['maintenance'], {pool}):
            totals[center] += cents
    return [[c, n] for c, n in totals.items()]


def impact(t):
    for s, in t['services']:
        assets = {asset for service, asset in t['links'] if service == s}
        down = covered(t['outages'], assets) - covered(t['maintenance'], {s})
        longest = 0
        for ts in sorted(down):
            if ts-1 not in down:
                start = ts
            longest = max(longest, ts-start+1)
        yield [s, len(down), longest]


def settlements(t):
    for m, bps, cap in sorted(t['merchants']):
        net = 0
        for merchant, ts, seq, kind, amt in sorted(t['events']):
            if merchant != m:
                continue
            if kind:
                net -= amt
            else:
                taxable = max(0, amt + min(net, 0))
                net += amt - min(cap, taxable*bps//10000)
        yield [m, net]


def patches(t):
    staff = {v: (team, senior) for v, team, senior in t['staff']}
    for p, author, rev, high in sorted(t['patches']):
        current = (r for r in t['reviews'] if r[0] == p and r[1] == rev)
        reviews = winners(current, itemgetter(2), itemgetter(3, 4))
        approvals = seniors = 0
        blocked = False
        for v, row in reviews.items():
            team, senior = staff[v]
            if team == staff[author][0]:
                continue
            if row[5] == 1:
                approvals += 1
                seniors += senior
            elif row[5] == -1 and senior:
                blocked = True
        approved = approvals >= 2 and seniors >= 1 if high else approvals >= 1
        status = 'blocked' if blocked else 'approved' if approved else 'pending'
        yield [p, approvals, seniors, status]


_REFERENCES = {
    "dev_01": _checkpoints, "dev_02": _receipts, "dev_03": _tickets,
    "dev_04": _availability, "dev_05": _allocations, "dev_06": _consensus,
    "dev_07": _promotions, "dev_08": _webhooks, "dev_09": _charges,
    "dev_10": _alerts, "dev_11": _payouts, "dev_12": _patches,
    "dev_r01": checkpoints, "dev_r02": sessions, "dev_r03": ownership,
    "dev_r04": breach, "dev_r05": split, "dev_r06": ballots,
    "dev_r07": readiness, "dev_r08": delivery, "dev_r09": charges,
    "dev_r10": impact, "dev_r11": settlements, "dev_r12": patches,
}


for _slot in range(1, 49):
    _name = f"test_{_slot:02}"
    _wave = heldout_a if _slot <= 24 else heldout_b
    _REFERENCES[_name] = partial(_wave.compute, _name)


def compute(task_id: str, tables: dict) -> list[list]:
    return list(_REFERENCES[task_id](tables))
