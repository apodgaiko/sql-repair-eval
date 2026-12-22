"""Held-out column domains in DDL order, unique keys and cross-row constraints."""
from collections import defaultdict
from itertools import pairwise

U9999 = range(10000)
U99999 = range(100000)
U100000 = range(100001)
POS = range(1, 10000)
BPS = range(10001)
BIT = (0, 1)
VOTE = (-1, 0, 1)
NULLABLE_VOTE = (-1, 1, None)
ID = range(100)
PARENT = range(1, 100)
HORIZON = range(201)
TIME = range(241)
REPLICA = range(1, 9)
RESPONDER = range(1, 100000)
INTERVAL = ((ID, TIME, TIME), ())
REPLICA_INTERVAL = ((ID, REPLICA, TIME, TIME), ())
PAIR = ((U9999, U9999), (0,))
POLL_VOTES = ((U9999,)*4 + (NULLABLE_VOTE,), (0, 1, 2, 3))
TWO_KINDS = (16, {"parents": ((PARENT, HORIZON), (0,)),
                  "spans": ((PARENT, (1, 2), TIME, TIME), ())})

RULES = {
    "test_01": (32, {"pipelines": PAIR,
        "builds": ((U9999,)*5 + (BIT, BIT, U9999), (0, 1, 2))}),
    "test_02": (32, {"merchants": ((U9999,), (0,)),
        "events": ((U9999,)*4 + (("capture", "void"), U9999), (0, 1, 3))}),
    "test_03": (20, {"sale": ((U99999,)*5, (0, 1)),
        "rates": ((U99999, U99999, U99999, BIT, U99999), (0, 2, 1)),
        "tax": ((U99999,)*4, (0, 1, 2))}),
    "test_04": (12, {"clusters": ((ID, REPLICA, REPLICA, HORIZON), (0,)),
        "outages": REPLICA_INTERVAL, "maintenance": REPLICA_INTERVAL}),
    "test_05": (24, {"deals": ((U100000,)*3, (0,)),
        "tranches": ((U100000, U100000, (1, 2), U100000), (0, 1))}),
    "test_06": (24, {"pulls": ((U9999,)*3, (0,)), "touch": ((U9999,)*2, (0, 1)),
        "owners": ((U9999,)*2, (0, 1)), "votes": ((U9999,)*6 + (VOTE,), (0, 1, 2, 3, 4, 5))}),
    "test_07": (32, {"services": PAIR,
        "checks": ((U9999, U9999, ("canary", "staging"), U9999, U9999, ("pass", "fail")), (0, 1, 2, 3))}),
    "test_08": (32, {"queues": PAIR, "jobs": ((U9999,)*3, (0, 1)),
        "attempts": ((U9999,)*4 + (("ok", "fail", "expired", "abort"),), ())}),
    "test_09": (20, {"incident": ((U99999,)*3, (0, 1)),
        "schedule": ((U99999,)*3 + (RESPONDER,), (0, 1, 2)),
        "override": ((U99999,)*5 + (RESPONDER,), (0, 1))}),
    "test_10": (12, {"services": ((ID,), (0,)), "outages": INTERVAL,
        "maintenance": INTERVAL, "peak_windows": INTERVAL}),
    "test_11": (24, {"reps": ((U100000, U100000, BPS, BPS), (0,)),
        "events": ((U100000, U100000, U100000, BIT, U100000), (0, 1, 2))}),
    "test_12": (24, {"polls": ((U9999,)*5, (0,)),
        "roster": ((U9999, U9999, BIT), (0, 1)), "votes": POLL_VOTES}),
    "test_13": (32, {"clusters": PAIR,
        "points": ((U9999, U9999, U9999, ("full", "delta"), U9999, BIT, U9999), (0, 1, 2)),
        "tombs": ((U9999,)*3, (0, 1, 2))}),
    "test_14": (32, {"sensors": ((U9999,)*3, (0,)), "readings": ((U9999,)*5, (0, 1, 2))}),
    "test_15": (20, {"event": ((U99999,)*4, (0, 1)),
        "membership": ((U99999,)*5, (0, 3, 1)), "rollout": ((U99999,)*4, (0, 1, 2)),
        "user_overrides": ((U99999,)*4, (0, 1, 2))}),
    "test_16": (12, {"services": ((ID,)*3, (0,)), "outages": INTERVAL, "maintenance": INTERVAL}),
    "test_17": (24, {"grants": ((U100000,)*2, (0,)),
        "teams": ((U100000, U100000, BIT, U100000, U100000), (0, 1))}),
    "test_18": (24, {"motions": ((U9999,)*3, (0,)),
        "recusals": ((U9999,)*2, (0, 1)), "votes": POLL_VOTES}),
    "test_19": (32, {"fleet": PAIR, "boots": ((U9999, U9999, U9999, BIT, U9999), (0, 1)),
        "firmware": ((U9999,)*5 + (BIT, U9999), (0, 1, 2))}),
    "test_20": (32, {"ledgers": ((U9999,), (0,)), "deals": ((U9999,)*3, (0, 1)),
        "events": ((U9999,)*4 + (("prepare", "commit", "abort"), BIT), ())}),
    "test_21": (20, {"usage": ((U99999,)*5, (0, 1)), "tiers": ((U99999,)*4, (0, 2, 1))}),
    "test_22": (12, {"services": ((ID, range(1, 241)), (0,)),
        "outages": INTERVAL, "maintenance": INTERVAL}),
    "test_23": (24, {"accounts": ((U100000, BPS), (0,)),
        "entries": ((U100000, U100000, U100000, (0, 1, 2), U100000), (0, 1, 2))}),
    "test_24": (24, {"requests": ((U9999,)*4, (0,)), "staff": ((U9999, (1, 2), BIT), (0,)),
        "votes": ((U9999,)*5 + ((-2, -1, 0, 1),), (0, 1, 2, 3, 4))}),
    "test_25": (32, {"fleet": PAIR,
        "runs": ((U9999, POS, U9999, U9999, ("ok", "fail")), (0, 1, 3))}),
    "test_26": (24, {"people": ((U9999,), (0,)),
        "mail": ((U9999,)*6 + (("delivered", "hard_bounce"),), (0, 1, 2, 3))}),
    "test_27": (16, {"parcels": ((U99999,)*5, (0, 1)), "rates": ((U99999,)*5, (0, 1, 3))}),
    "test_28": (16, {"parents": ((PARENT,), (0,)), "spans": ((PARENT, (1, 2, 3), TIME, TIME), ())}),
    "test_29": (12, {"carts": PAIR, "items": ((U9999,)*4 + (BIT,), (0, 1))}),
    "test_30": (32, {"reviews": ((POS, POS), (0,)),
        "votes": ((POS, POS, U9999, U9999, POS, BIT, NULLABLE_VOTE), (0, 1, 2, 3))}),
    "test_31": (32, {"models": ((U9999, U9999, range(1, 33)), (0,)),
        "saves": ((U9999, POS, U9999, U9999, U9999, BIT, U9999), (0, 4))}),
    "test_32": (24, {"items": PAIR, "moves": ((U9999,)*4 + (BIT, BIT, U9999), (0, 1, 2))}),
    "test_33": (16, {"plans": ((U99999, U99999, U99999, BPS, U99999, U99999), (0, 1, 5)),
        "api_call": ((U99999,)*3, (0, 1))}),
    "test_34": (16, {"parents": ((PARENT, ("active_active", "active_passive")), (0,)),
        "spans": ((PARENT, (1, 2, 3, 4), TIME, TIME), ())}),
    "test_35": (12, {"terms": ((U9999, U9999, BPS), (0,)),
        "entries": ((U9999, U9999, U9999, BIT, U9999), (0, 1, 2))}),
    "test_36": (32, {"reviews": ((POS, U9999), (0,)),
        "votes": ((POS, POS, U9999, U9999, POS, ("yes", "no", "abstain", "withdraw")), (0, 1, 2, 3))}),
    "test_37": (32, {"sites": PAIR, "roots": ((U9999,)*4 + (BIT,), (0, 1)),
        "leaves": ((U9999,)*5 + (BIT,), (0, 1))}),
    "test_38": (24, {"plans": PAIR, "hits": ((U9999,)*4 + (BIT,), (0, 1, 3))}),
    "test_39": (16, {"review": ((U99999,)*4, (0, 1)), "reporting": ((U99999,)*4, (0, 1, 3)),
        "post": ((U99999,)*5, (0, 1, 4))}),
    "test_40": TWO_KINDS,
    "test_41": (12, {"accounts": ((U9999,), (0,)),
        "trades": ((U9999, U9999, U9999, BIT, POS, U9999), (0, 1, 2))}),
    "test_42": (32, {"reviews": ((POS, U9999, U9999), (0,)),
        "votes": ((POS, POS, U9999, U9999, POS, POS, VOTE), (0, 1, 2, 3))}),
    "test_43": (32, {"features": PAIR,
        "batches": ((U9999, U9999, ("stream", "backfill"), U9999, U9999, BIT, U9999), (0, 1))}),
    "test_44": (24, {"jobs": ((U9999,), (0,)),
        "loads": ((U9999,)*4 + (("ok", "fail"), U9999, U9999), (0, 1, 3))}),
    "test_45": (16, {"transfers": ((U99999,)*4, (0, 2, 3)), "readings": ((U99999,)*5, (0, 1))}),
    "test_46": TWO_KINDS,
    "test_47": (12, {"plans": ((U9999,)*3, (0,)), "outages": ((U9999, U9999, U9999, BPS), (0, 1)),
        "waivers": ((U9999,)*3, (0, 1))}),
    "test_48": (32, {"reviews": ((POS, U9999, U9999), (0,)),
        "votes": ((POS, POS, U9999, U9999, VOTE), (0, 1, 2, 3)),
        "scope_change": ((POS, U9999), (0, 1))}),
}


def children_of(parent, *children):
    """Every child row references the parent's first column."""
    def check(tables):
        ids = {row[0] for row in tables[parent]}
        return all(row[0] in ids for table in children for row in tables[table])
    return check


def chain(parent, middle, child):
    valid_parent = children_of(parent, middle)

    def check(tables):
        pairs = {tuple(row[:2]) for row in tables[middle]}
        return valid_parent(tables) and all(tuple(row[:2]) in pairs for row in tables[child])
    return check


def disjoint(rows, *, revised=False):
    """Held-out intervals begin with (entity, start, end[, rev])."""
    spans = defaultdict(list)
    winners = {}
    for row in rows:
        key, start, end = row[:3]
        if start > end:
            return False
        if revised:
            rev = row[3]
            if (key, start) not in winners or rev > winners[key, start][0]:
                winners[key, start] = rev, end
        elif start < end:
            spans[key].append((start, end))
    # Empty revisions still supersede older rows at the same start.
    for (key, start), (_, end) in winners.items():
        if start < end:
            spans[key].append((start, end))
    return all(left[1] <= right[0] for group in spans.values()
               for left, right in pairwise(sorted(group)))


def cluster_limits(t):
    clusters = t["clusters"]
    if len(clusters) > 4 or any(minimum > n for _, n, minimum, _ in clusters):
        return False
    sizes = {cluster: n for cluster, n, _, _ in clusters}
    return all(r <= sizes.get(cluster, 0) and start <= end
               for table in ("outages", "maintenance") for cluster, r, start, end in t[table])


def service_intervals(t):
    ids = {row[0] for row in t["services"]}
    return len(ids) <= 4 and all(key in ids and start <= end for name in t if name != "services"
                                 for key, start, end in t[name])


def linked_services(t):
    # Only maintenance requires a local service. Dependencies may be external.
    ids = {row[0] for row in t["services"]}
    return (len(ids) <= 4 and all(a <= b for _, a, b in t["outages"])
            and all(key in ids and a <= b for key, a, b in t["maintenance"]))


def parent_intervals(t):
    ids = {row[0] for row in t["parents"]}
    return len(ids) <= 4 and all(key in ids and a <= b for key, _, a, b in t["spans"])


def mail_times(t):
    sent = {}
    return all(ts >= start and sent.setdefault((recipient, msg), start) == start
               for recipient, msg, _, _, start, ts, _ in t["mail"])


def no_short_positions(t):
    balances = defaultdict(int)
    for acct, _, _, side, qty, _ in sorted(t["trades"]):
        balances[acct] += qty if side == 0 else -qty
        if balances[acct] < 0:
            return False
    return True


def both(first, second):
    return lambda t: first(t) and second(t)


TEST_CONSTRAINTS = {
    "test_01": children_of("pipelines", "builds"),
    "test_02": children_of("merchants", "events"),
    "test_03": lambda t: disjoint(t["tax"]),
    "test_04": cluster_limits,
    "test_05": children_of("deals", "tranches"),
    "test_06": children_of("pulls", "touch", "votes"),
    "test_07": children_of("services", "checks"),
    "test_08": chain("queues", "jobs", "attempts"),
    "test_09": lambda t: disjoint(t["schedule"]) and all(r[2] <= r[3] for r in t["override"]),
    "test_10": service_intervals,
    "test_11": both(children_of("reps", "events"), lambda t: all(r[2] <= r[3] for r in t["reps"])),
    "test_12": both(children_of("polls", "roster", "votes"),
                    lambda t: all(r[1] <= r[2] for r in t["polls"])),
    "test_13": children_of("clusters", "points", "tombs"),
    "test_14": children_of("sensors", "readings"),
    "test_15": lambda t: (disjoint(t["membership"], revised=True) and disjoint(t["rollout"])
                          and disjoint(t["user_overrides"])),
    "test_16": linked_services,
    "test_17": children_of("grants", "teams"),
    "test_18": children_of("motions", "recusals", "votes"),
    "test_19": children_of("fleet", "boots", "firmware"),
    "test_20": chain("ledgers", "deals", "events"),
    "test_21": lambda t: True,
    "test_22": service_intervals,
    "test_23": children_of("accounts", "entries"),
    "test_24": children_of("requests", "votes"),
    "test_25": children_of("fleet", "runs"),
    "test_26": both(children_of("people", "mail"), mail_times),
    "test_27": lambda t: (all(r[2] <= r[3] for r in t["parcels"])
                          and disjoint(t["rates"], revised=True)),
    "test_28": parent_intervals,
    "test_29": children_of("carts", "items"),
    "test_30": children_of("reviews", "votes"),
    "test_31": children_of("models", "saves"),
    "test_32": children_of("items", "moves"),
    "test_33": lambda t: True,
    "test_34": parent_intervals,
    "test_35": children_of("terms", "entries"),
    "test_36": children_of("reviews", "votes"),
    "test_37": both(children_of("sites", "roots", "leaves"),
                    lambda t: all(r[-3] < r[-2] for r in t["roots"] + t["leaves"])),
    "test_38": children_of("plans", "hits"),
    "test_39": lambda t: all(r[1] <= r[3] for r in t["post"]),
    "test_40": parent_intervals,
    "test_41": both(children_of("accounts", "trades"), no_short_positions),
    "test_42": children_of("reviews", "votes"),
    "test_43": children_of("features", "batches"),
    "test_44": children_of("jobs", "loads"),
    "test_45": lambda t: True,
    "test_46": parent_intervals,
    "test_47": chain("plans", "outages", "waivers"),
    "test_48": children_of("reviews", "votes", "scope_change"),
}
