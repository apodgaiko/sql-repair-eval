"""Wave B procedural references. Inputs are in declared table column order."""
from collections import Counter, defaultdict, deque
from fractions import Fraction
from operator import itemgetter


def winners(rows, group, *rank, earliest=False):
    chosen = {}
    for row in sorted(rows, key=itemgetter(*rank), reverse=earliest):
        chosen[row[group]] = row
    return chosen


def compute(task_id: str, tables: dict) -> list[list]:
    n = int(task_id.split('_')[1])
    out = []

    def scoped(name, parent):
        return [row for row in tables[name] if row[0] == parent]

    if n == 25:
        for db, cutoff in tables['fleet']:
            valid = [x for x in scoped('runs', db) if x[2] <= cutoff]
            steps = winners(valid, 1, 2, 3)
            end = 0
            while end+1 in steps and steps[end+1][4] == 'ok':
                end += 1
            out.append([db, end])

    elif n == 26:
        for recipient, in tables['people']:
            kept = {}
            for row in sorted(scoped('mail', recipient), key=itemgetter(3)):
                kept[row[1], row[2]] = row
            delivered = set()
            for _, msg, _, _, sent, _, state in kept.values():
                if state == 'delivered' and not any(
                    x[6] == 'hard_bounce' and x[4] < sent and x[5] <= sent
                    for x in kept.values()
                ):
                    delivered.add(msg)
            out.append([recipient, len(delivered)])

    elif n == 27:
        for hub, parcel, start, end, cutoff in tables['parcels']:
            charge = 0
            for _, a, b, _, rate in winners(scoped('rates', hub), 1, 3).values():
                charge += max(0, min(end, cutoff, b) - max(start, a)) * rate
            out.append([hub, parcel, charge])

    elif n in (28, 34, 40, 46):
        for parent, *params in tables['parents']:
            # Integer endpoints make each second an exact unit of coverage.
            counts = defaultdict(Counter)
            for _, kind, a, b in scoped('spans', parent):
                counts[kind].update(range(a, b))
            first, second, third, fourth = (set(counts[k]) for k in range(1, 5))
            raw = first - second
            if n == 28:
                loads = [counts[3][s] for s in raw]
                metrics = [len(raw & third), max(loads, default=0)]
            elif n == 34:
                if params[0] == 'active_active':
                    raw &= third - fourth
                metrics = [len(raw)]
            elif n == 40:
                month = set(range(200))
                metrics = [max(0, len(first & month)-params[0]) + len((second-first) & month)]
            else:
                incidents = filled = 0
                previous = None
                for s in sorted(raw):
                    if previous is None:
                        incidents += 1
                    elif s > previous+1:
                        gap = s-previous-1
                        if gap < params[0]:
                            filled += gap
                        else:
                            incidents += 1
                    previous = s
                metrics = [incidents, len(raw), len(raw)+filled]
            out.append([parent, *metrics])

    elif n == 29:
        for cart, budget in tables['carts']:
            items = scoped('items', cart)
            active = {i: total for _, i, total, floor, ok in items if ok and total > floor}
            room = {i: total-floor for _, i, total, floor, _ in items}
            discount = Counter()
            while active:
                weight = sum(active.values())
                shares = {i: Fraction(budget*v, weight) for i, v in active.items()}
                capped = [i for i in active if shares[i] >= room[i]]
                if capped:
                    for i in capped:
                        discount[i] = room[i]
                        budget -= room[i]
                        del active[i]
                else:
                    for i in active:
                        discount[i] = int(shares[i])
                        budget -= discount[i]
                    order = sorted(active, key=lambda i: (discount[i]-shares[i], i))
                    for i in order[:budget]:
                        discount[i] += 1
                    break
            out.extend([cart, i, total-discount[i]] for _, i, total, _, _ in items)

    elif n in (30, 36, 42, 48):
        for r, *rules in tables['reviews']:
            votes = scoped('votes', r)
            if n == 48:
                votes = [v for v in votes if v[2] < rules[0]]
            latest = winners(votes, 1, 2, 3).values()
            if n == 30:
                external = [v for v in latest if v[4] != rules[0]]
                orgs = [v[4] for v in external if v[6] == 1]
                blocks = sum(v[5] == 1 and v[6] == -1 for v in external)
                metrics = [len(orgs), len(set(orgs)), blocks]
                passed = len(orgs) >= 3 and len(set(orgs)) >= 2 and not blocks
            elif n == 36:
                weights = Counter()
                for v in latest:
                    weights[v[5]] += v[4]
                yes = weights['yes']
                decisive = yes + weights['no']
                turnout = decisive + weights['abstain']
                metrics = [turnout, decisive, yes]
                passed = turnout >= rules[0] and decisive > 0 and 2*yes > decisive
            elif n == 42:
                cap, quorum = rules
                weights = Counter()
                for v in latest:
                    weights[v[4], v[6]] += v[5]
                yes, no = [sum(min(cap, w) for (_, x), w in weights.items() if x == sign)
                           for sign in (1, -1)]
                metrics = [yes, no]
                passed = yes >= quorum and yes > no
            else:
                frozen, quorum = rules
                changed = max((t for _, t in scoped('scope_change', r) if t <= frozen), default=-1)
                yes = sum(v[4] == 1 and v[2] >= changed for v in latest)
                blocks = sum(v[4] == -1 for v in latest)
                metrics = [yes, blocks]
                passed = yes >= quorum and not blocks
            out.append([r, *metrics, int(passed)])

    elif n == 31:
        for model, cutoff, required in tables['models']:
            steps = defaultdict(dict)
            for _, step, shard, ts, _, corrupt, size in sorted(scoped('saves', model), key=itemgetter(3, 4)):
                if ts <= cutoff and not corrupt and 1 <= shard <= required:
                    steps[step][shard] = size
            best = max((s for s in steps if len(steps[s]) == required), default=0)
            out.append([model, best, sum(steps[best].values())])

    elif n == 32:
        for sku, stock in tables['items']:
            accepted = 0
            moves = winners(scoped('moves', sku), 1, 2)
            for _, _, _, _, cancelled, restock, units in sorted(moves.values(), key=itemgetter(3, 1)):
                if cancelled:
                    continue
                if restock:
                    stock += units
                elif units <= stock:
                    stock -= units
                    accepted += 1
            out.append([sku, accepted, stock])

    elif n == 33:
        for acct, ident, ts in tables['api_call']:
            plans = winners(scoped('plans', acct), 1, 5)
            history = [plans[t] for t in sorted(plans) if t <= ts]
            if history:
                discount = history[-1][3]
                for old, new in zip(history, history[1:]):
                    if old[2] > new[2] and ts < new[1]+new[4]:
                        discount = old[3]
                out.append([acct, ident, discount])

    elif n == 35:
        for creator, advance, share in tables['terms']:
            balance = -advance
            for _, ts, seq, kind, cents in sorted(scoped('entries', creator)):
                royalty = cents*share // 10000
                balance += -royalty if kind else royalty
                payout = max(0, balance)
                balance -= payout
                out.append([creator, ts, seq, payout])

    elif n == 37:
        for service, now in tables['sites']:
            roots = {ca for _, ca, start, end, revoked in scoped('roots', service)
                     if start <= now < end and not revoked}
            leaves = [(start, leaf) for _, leaf, ca, start, end, revoked in scoped('leaves', service)
                      if ca in roots and start <= now < end and not revoked]
            out.append([service, max(leaves)[1] if leaves else None])

    elif n == 38:
        for tenant, limit in tables['plans']:
            kept = winners(scoped('hits', tenant), 1, 2, 3, earliest=True)
            times = [v[2] for v in kept.values() if not v[4]]
            breaches = sum(sum(t-60 <= x <= t for x in times) > limit for t in times)
            out.append([tenant, breaches])

    elif n == 39:
        scores = defaultdict(list)
        for emp, _, ts, score in tables['review']:
            link = max((x for x in scoped('reporting', emp) if x[1] <= ts),
                       key=itemgetter(1, 3), default=None)
            if link and link[2] != emp:
                post = max((x for x in scoped('post', link[2]) if x[1] <= ts),
                           key=itemgetter(1, 4), default=None)
                if post and ts < post[3]:
                    scores[post[2]].append(score)
        out.extend([dept, sum(values), len(values)] for dept, values in scores.items())

    elif n == 41:
        for acct, in tables['accounts']:
            lots = deque()
            pnl = 0
            for _, _, _, side, qty, price in sorted(scoped('trades', acct)):
                if side == 0:
                    lots.append([qty, price])
                else:
                    while qty:
                        used = min(qty, lots[0][0])
                        pnl += used * (price-lots[0][1])
                        qty -= used
                        lots[0][0] -= used
                        if not lots[0][0]:
                            lots.popleft()
            out.append([acct, pnl, sum(q for q, _ in lots)])

    elif n == 43:
        for feature, cutoff in tables['features']:
            eligible = [x for x in scoped('batches', feature) if x[3] <= cutoff and not x[5]]
            channels = winners(eligible, 2, 3, 1)
            best = max(channels.values(), key=lambda x: (x[4], x[2] == 'backfill'), default=None)
            out.append([feature, best[6] if best else None])

    elif n == 44:
        for job, in tables['jobs']:
            ok = defaultdict(list)
            total = conflicts = 0
            for row in scoped('loads', job):
                if row[4] == 'ok':
                    ok[row[1]].append(row)
            for attempts in ok.values():
                if len({x[5] for x in attempts}) > 1:
                    conflicts += 1
                else:
                    total += min(attempts, key=itemgetter(2, 3))[6]
            out.append([job, total, conflicts])

    elif n == 45:
        retained = defaultdict(list)
        for patient, _, ts, val, washout in tables['readings']:
            transfers = winners(scoped('transfers', patient), 2, 3)
            arm = changed = None
            for t in sorted(transfers):
                if t > ts:
                    break
                new_arm = transfers[t][1]
                if arm is not None and arm != new_arm:
                    changed = t
                arm = new_arm
            if arm is not None and (changed is None or ts >= changed+washout):
                retained[arm].append(val)
        out.extend([arm, len(values), sum(values)] for arm, values in retained.items())

    elif n == 47:
        for customer, fee, cap in tables['plans']:
            waived = {ident: amount for _, ident, amount in scoped('waivers', customer)}
            gross = sum(max(0, fee*bps//10000-waived.get(ident, 0))
                        for _, ident, minutes, bps in scoped('outages', customer) if minutes >= 30)
            out.append([customer, gross, min(gross, cap)])
    else:
        raise ValueError(task_id)
    return sorted(out)
