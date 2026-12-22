"""K1 constructed pairs. Only the blinded specification and pointwise J leave the runner."""
import csv
import json
import random
import re
import statistics as stats
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path

from . import analysis, corpus, graders, keys, linter, manifest, pilot, providers, sandbox

# SQLite lexical boundaries matter here. In particular, a comment separates
# tokens, operators can span two characters, and a minus can start a comment.
TOKEN = re.compile(r"""
    (?P<skip>\s+|--[^\n]*|/\*.*?\*/)
  | (?P<literal>[xX]?'(?:''|[^'])*')
  | (?P<quoted>"(?:""|[^"])*"|`(?:``|[^`])*`|\[[^\]]*\])
  | (?P<number>0[xX][\da-fA-F_]+|(?:\d[\d_]*(?:\.[\d_]*)?|\.\d[\d_]*)(?:[eE][+-]?[\d_]+)?)
  | (?P<word>[a-zA-Z_\x80-\U0010ffff][\w$\x80-\U0010ffff]*)
  | (?P<op>->>|->|<>|<=|>=|==|!=|<<|>>|\|\||[(),.;+*/%<>=|&~\-])
""", re.X | re.S)
KEYWORDS = set("""
ABORT ACTION ADD AFTER ALL ALTER ALWAYS ANALYZE AND AS ASC ATTACH AUTOINCREMENT BEFORE
BEGIN BETWEEN BY CASCADE CASE CAST CHECK COLLATE COLUMN COMMIT CONFLICT CONSTRAINT CREATE
CROSS CURRENT CURRENT_DATE CURRENT_TIME CURRENT_TIMESTAMP DATABASE DEFAULT DEFERRABLE
DEFERRED DELETE DESC DETACH DISTINCT DO DROP EACH ELSE END ESCAPE EXCEPT EXCLUDE EXCLUSIVE
EXISTS EXPLAIN FAIL FILTER FIRST FOLLOWING FOR FOREIGN FROM FULL GENERATED GLOB GROUP GROUPS
HAVING IF IGNORE IMMEDIATE IN INDEX INDEXED INITIALLY INNER INSERT INSTEAD INTERSECT INTO
IS ISNULL JOIN KEY LAST LEFT LIKE LIMIT MATCH MATERIALIZED NATURAL NO NOT NOTHING NOTNULL
NULL NULLS OF OFFSET ON OR ORDER OTHERS OUTER OVER PARTITION PLAN PRAGMA PRECEDING PRIMARY
QUERY RAISE RANGE RECURSIVE REFERENCES REGEXP REINDEX RELEASE RENAME REPLACE RESTRICT
RETURNING RIGHT ROLLBACK ROW ROWS SAVEPOINT SELECT SET TABLE TEMP TEMPORARY THEN TIES TO
TRANSACTION TRIGGER UNBOUNDED UNION UNIQUE UPDATE USING VACUUM VALUES VIEW VIRTUAL WHEN
WHERE WINDOW WITH WITHOUT TRUE FALSE
""".split())
FORBIDDEN = re.compile("gold|symptom|naive|bad|bug|fix|broken|patch", re.I)
LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")


def canonicalize_sql(sql: str) -> str:
    tokens = []
    pos = 0
    while pos < len(sql):
        match = TOKEN.match(sql, pos)
        if not match or (sql.startswith("/*", pos) and match.lastgroup != "skip"):
            raise ValueError(f"invalid SQL token at {pos}")
        pos = match.end()
        kind, token = match.lastgroup, match[0]
        if kind == "skip":
            continue
        if kind in ("word", "quoted"):
            if FORBIDDEN.search(token):
                raise ValueError(f"provenance in identifier {token}")
            token = (token.upper() if token.isascii() and token.upper() in KEYWORDS
                     else token.translate(LOWER))
        tokens.append(token)
    if tokens and tokens[-1] == ";":
        tokens.pop()
    if not tokens or ";" in tokens or tokens[0] not in ("SELECT", "WITH"):
        raise ValueError("expected one SELECT or WITH")
    return " ".join(tokens)


def check_request(stage, messages):
    bound, limit = providers.BOUNDS[stage]
    body = providers.request_body(providers.LUNA, messages, limit)
    if len(body) + 1024 > bound:
        raise providers.InputBoundError(stage)
    if re.search(r"gold|symptom", messages[0]["content"], re.I):
        raise ValueError("provenance in grader prompt")


def public_results(task):
    return [{"pass": True} for _ in task.public]


def preflight(pair):
    task, record = pair
    linter.lint(json.dumps(dict(task.spec(), issue=task.issue)), task.clauses)
    check_request("probe_k1", graders.probe_messages(task))
    queries = []
    for label in ("gold", "symptom"):
        sql = record[label+"_sql"]
        query = canonicalize_sql(sql)
        check_request("judge", graders.judge_messages(task, query, public_results(task)))
        misses = 0
        for i, case in enumerate(task.public + record["hidden_cases"]):
            original = sandbox.run(task.ddl, case["tables"], sql)
            result = sandbox.run(task.ddl, case["tables"], query)
            if ("error" in original or "error" in result or
                    original["width"] != task.width or result["width"] != task.width or
                    not sandbox.equal(original["rows"], result["rows"], task.ordered)):
                raise ValueError(f"{task.name} {label} execution or canonical parity failed")
            if not sandbox.equal(result["rows"], case["expected"], task.ordered):
                if i < 3 or label == "gold":
                    raise ValueError(f"{task.name} {label} control failed")
                misses += 1
        if label == "symptom" and misses < 12:
            raise ValueError(f"{task.name} insufficient symptom failures")
        queries.append((label, query))
    random.Random(f"{pilot.SEED}:{task.name}").shuffle(queries)
    return queries


def private(result):
    return dict(text=keys.scrub(result["text"]), **graders.diagnostics(result))


def block(task, record, guard, root):
    folder = root/task.name
    folder.mkdir(mode=0o700, exist_ok=True)
    # Replaying a settled call verifies its request hash and uses the ledger
    # even if the process died before the diagnostic checkpoint was written.
    result = guard.call(task.name+"/PR", providers.LUNA, "probe_k1", graders.probe_messages(task))
    frozen = dict(graders.validate(task, result), **private(result))
    providers.persist(folder/"PR.json", frozen)
    rows, judgments = [], {}
    public = public_results(task)
    for i, (label, query) in enumerate(record["pair"]):
        slot = f"cand_{i}"
        result = guard.call(f"{task.name}/{slot}/J", providers.LUNA, "judge",
                            graders.judge_messages(task, query, public))
        verdict, valid, diagnostics = graders.judge_verdict(result, public)
        judgments[slot] = dict(text=keys.scrub(result["text"]), **diagnostics)
        providers.persist(folder/"J.json", judgments)
        rows.append(dict(slot=slot, V=True, Y=label == "gold", J=verdict, judge_valid=valid,
                         canonical_len=len(query)))
    for row, (_, query) in zip(rows, record["pair"]):
        checks = graders.check(task, query, frozen["cases"])
        row["P"] = not frozen["usable"] or graders.passed(checks)
    item = dict(id=task.name, family=record["stratum"], rows=rows)
    providers.persist(folder/"complete.json", item)
    return item


def main(argv=None):
    args, cap = pilot.parse_args("k1", {"test": Decimal("0.40")}, argv)
    tasks, digest = corpus.load_with_digest("test")
    if args.manifest_digest:
        manifest.verify_k1(args.manifest or Path("manifest.json"), args.manifest_digest,
                           corpus.DATA.with_name("test.json"), digest, len(tasks))
    elif args.manifest or not args.offline:
        raise ValueError("an archived --manifest-digest is required for live or manifest runs")
    with ThreadPoolExecutor(max_workers=args.concurrency) as workers:
        for (_, record), pair in zip(tasks, workers.map(preflight, tasks)):
            record["pair"] = pair
    random.Random(pilot.SEED).shuffle(tasks)
    identity = pilot.run_identity(tasks, cap, args.offline, "test", digest)
    identity["manifest_digest"] = args.manifest_digest
    pilot.run_locked(args, tasks, cap, identity, block)


# Outcomes are indexed by (gold passes, symptom passes).
OUTCOMES = {(True, False): "win", (True, True): "both_pass",
            (False, False): "neither_pass", (False, True): "inverted"}
TITLE = "K1 constructed-pair diagnostic audit"
NOTICE = "These constructed pairs make no live-trajectory failure-rate claims."


def score(task):
    rows = task["rows"]
    if (len(rows) != 2 or {r["slot"] for r in rows} != {"cand_0", "cand_1"}
            or any(type(r[key]) is not bool for r in rows for key in ("V","Y","P","J","judge_valid"))
            or not all(r["V"] for r in rows) or sum(r["Y"] for r in rows) != 1):
        raise ValueError("invalid constructed pair")
    gold, symptom = sorted(rows, key=lambda r: not r["Y"])
    audit = task["probe_audit"]
    if (len(audit) > 3 or any(type(x) is not bool for x in audit)
            or any((not audit and not r["P"]) or (not r["judge_valid"] and not r["J"])
                   for r in rows)):
        raise ValueError("invalid audit or grader fallback")
    result = dict(id=task["id"], family=task["family"], V=.5, V_fb=.5,
                  canonical_gold=gold["canonical_len"], canonical_symptom=symptom["canonical_len"],
                  probes=len(audit), agreements=sum(audit),
                  explained=int(not gold["P"] and False in audit))
    for gate in "PJ":
        outcome = OUTCOMES[gold[gate], symptom[gate]]
        result[gate+"_pair"] = outcome
        result[gate] = {"win": 1., "both_pass": .5, "neither_pass": 0., "inverted": 0.}[outcome]
        result[gate+"_fb"] = .5 if outcome == "neither_pass" else result[gate]
    return result


def lengths(values):
    q1, median, q3 = (stats.quantiles(values, n=4, method="inclusive") if len(values)>1
                      else values*3)
    return dict(min=min(values), mean=stats.mean(values), median=median, iqr=q3-q1,
                max=max(values))


def breakdown(scores):
    k = len(scores)
    result = dict(K=k, V=.5)
    for key in ("canonical_gold", "canonical_symptom"):
        result[key] = lengths([s[key] for s in scores])
    for g in "PJ":
        counts = {name: sum(s[g+"_pair"] == name for s in scores) for name in OUTCOMES.values()}
        w, b, n, inv = (counts[key] for key in ("win", "both_pass", "neither_pass", "inverted"))
        green = w + 2*b + inv
        f = analysis.fraction
        result[g] = dict(counts=counts, strict=(w+b/2)/k, fallback=(w+(b+n)/2)/k,
                         bug_catch=f(w+n, k), gold_false_reject=f(inv+n, k),
                         precision=f(w+b, green), coverage=f(green, 2*k),
                         wrong_ship=f(b+inv, 2*k), abstention=f(2*k-green, 2*k),
                         task_coverage=f(k-n, k), task_wrong_ship=f(2*inv+b, 2*k),
                         task_abstention=f(n, k))
    return result


def contrasts(scores, families):
    result = {}
    for rule, suffix in (("strict", ""), ("fallback", "_fb")):
        result[rule] = {}
        for a, b in ("PV", "JV", "PJ"):
            groups = {family: [] for family in families}
            for s in scores:
                groups[s["family"]].append(s[a+suffix] - s[b+suffix])
            loo = {f: stats.mean(x for key in groups if key != f for x in groups[key])
                   for f in families if len(families)>1}
            result[rule][a+"-"+b] = dict(
                mean=stats.mean(x for group in groups.values() for x in group),
                ci=analysis.bootstrap(list(groups.values())), leave_one_out=loo,
                loo_positive=bool(loo) and min(loo.values()) > 0)
    return result


def analyze(tasks):
    if not tasks or len({t["id"] for t in tasks}) != len(tasks):
        raise ValueError("missing or duplicate pairs")
    scores = [score(t) for t in sorted(tasks, key=lambda t: t["id"])]
    families = sorted({s["family"] for s in scores})
    result = breakdown(scores)
    result["strata"] = {f: breakdown([s for s in scores if s["family"] == f]) for f in families}
    result["contrasts"] = contrasts(scores, families)
    total = sum(s["probes"] for s in scores)
    result["probe_audit"] = dict(
        retained=analysis.fraction(total, 3*len(scores)),
        agreement=analysis.fraction(sum(s["agreements"] for s in scores), total),
        explained=analysis.fraction(sum(s["explained"] for s in scores),
                                    result["P"]["gold_false_reject"]["numerator"]),
        unusable=sum(s["probes"] == 0 for s in scores))
    rows = [r for t in tasks for r in t["rows"]]
    result["judge_valid"] = analysis.fraction(sum(r["judge_valid"] for r in rows), len(rows))
    result["order_check"] = {}
    for slot in ("cand_0", "cand_1", "all"):
        by_label = result["order_check"][slot] = {}
        for label, y in (("all", None), ("gold", True), ("symptom", False)):
            group = [r for r in rows if (slot == "all" or r["slot"] == slot)
                     and (y is None or r["Y"] == y)]
            by_label[label] = analysis.fraction(sum(r["J"] for r in group), len(group))
    return result, scores


def ratio(cell):
    rate = cell["rate"]
    return f"{cell['numerator']}/{cell['denominator']} " + (
        f"({rate:.1%})" if rate is not None else "(undefined)")


def report(summary):
    run = summary["run"]
    lines = [f"# {TITLE} · {run['mode']}", "", NOTICE, "",
             f"{summary['K']} pairs. V utility is 0.5. {run['calls']} calls. "
             f"Spend USD {run['spent_usd']:.7f}.", "",
             "|Stratum|Gate|Win|Both pass|Neither pass|Inverted|Strict U|Fallback U|",
             "|---|---|---:|---:|---:|---:|---:|---:|"]
    for name, group in [("All", summary), *summary["strata"].items()]:
        for gate in "PJ":
            data = group[gate]
            cells = "|".join(str(data["counts"][key]) for key in OUTCOMES.values())
            lines.append(f"|{name}|{gate}|{cells}|{data['strict']:.3f}|{data['fallback']:.3f}|")
    lines.extend(["", "|Rule|Contrast|Mean|95% paired CI|All leave-one-out means positive|",
                  "|---|---|---:|---|---|"])
    for rule, estimates in summary["contrasts"].items():
        for label, e in estimates.items():
            lo, hi = e["ci"]
            lines.append(f"|{rule}|{label}|{e['mean']:+.2%}|[{lo:+.2%}, {hi:+.2%}]|{e['loo_positive']}|")
    lines.extend(["", "|Rate|P|J|", "|---|---:|---:|"])
    for metric in ("bug_catch","gold_false_reject","precision","coverage","wrong_ship",
                   "abstention","task_coverage","task_wrong_ship","task_abstention"):
        lines.append(f"|{metric.replace('_', ' ')}|{ratio(summary['P'][metric])}|{ratio(summary['J'][metric])}|")
    audit = summary["probe_audit"]
    lines.extend(["", "Candidate rates count individual decisions. Task rates use uniform selection "
                  "among passes. Task wrong ship counts half-units per pair.", "",
                  f"Retained probes {ratio(audit['retained'])}. Unusable sets {audit['unusable']}. "
                  f"Reference agreement {ratio(audit['agreement'])}. P gold rejections with an "
                  f"incorrect expectation {ratio(audit['explained'])}.",
                  f"Valid J verdicts {ratio(summary['judge_valid'])}.", "",
                  "|J position|All|Gold|Symptom|","|---|---:|---:|---:|"])
    for slot, rates in summary["order_check"].items():
        lines.append(f"|{slot}|{ratio(rates['all'])}|{ratio(rates['gold'])}|{ratio(rates['symptom'])}|")
    lines.extend(["", "|Canonical characters|Min|Mean|Median|IQR|Max|","|---|---:|---:|---:|---:|---:|"])
    for key in ("canonical_gold", "canonical_symptom"):
        d = summary[key]
        lines.append(f"|{key}|{d['min']}|{d['mean']:.1f}|{d['median']}|{d['iqr']}|{d['max']}|")
    return "\n".join(lines)+"\n"


def reproduce(data, out):
    tasks = data["tasks"]
    expected = {name: corpus.FAMILIES[i % 6]
                for i, name in enumerate(corpus.slot_ids("test", len(tasks)))}
    if {t["id"]: t["family"] for t in tasks} != expected:
        raise ValueError("incomplete K1 frame")
    summary, scores = analyze(tasks)
    summary.update(title=TITLE, scope=NOTICE, run=data["run"])
    out.mkdir(parents=True, exist_ok=True)
    (out/"k1_summary.json").write_text(json.dumps(summary, sort_keys=True, indent=2)+"\n")
    with (out/"k1_summary.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(scores[0]))
        writer.writeheader()
        writer.writerows(scores)
    (out/"k1_report.md").write_text(report(summary))
