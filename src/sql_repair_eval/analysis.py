"""Offline evidence accepts a task list or a pilot envelope with run and tasks."""
import argparse
import csv
import json
import math
import random
import statistics as stats
from collections import Counter, defaultdict
from pathlib import Path

from .corpus import FAMILIES, slot_ids

GATES = "VPJ"


def fraction(n, d):
    return {"numerator": n, "denominator": d, "rate": n/d if d else None}


def diagnostics(rows, gate):
    bad = [r for r in rows if not r["Y"]]
    green = [r for r in rows if r[gate]]
    symptom = [r for r in bad if r["V"]]
    good = [r for r in rows if r["Y"]]
    return {label: fraction(sum(bool(r[key]) == value for r in group), len(group))
            for label, group, key, value in [
                ("G|!Y", bad, gate, True), ("!Y|G", green, "Y", False),
                ("G|V,!Y", symptom, gate, True), ("!G|Y", good, gate, False)]}


def task_scores(task):
    rows = task["rows"]
    if not rows:
        raise ValueError("missing pool")
    if any("usable" in r for r in rows):
        if any("usable" not in r or r["usable"] != rows[0].get("usable") for r in rows):
            raise ValueError("inconsistent task probe usability")
    for r in rows:
        if (any(type(r[k]) not in (bool, int) or r[k] not in (0, 1) for k in "VPJY")
                or (not r["V"] and any(r[k] for k in "PJY"))):
            raise ValueError("inconsistent gates")
    out = dict(id=task["id"], family=task["family"], random_all=stats.mean(r["Y"] for r in rows),
               any_Y=int(any(r["Y"] for r in rows)))
    for g in GATES:
        selected = [r for r in rows if r[g]]
        out[g] = sum(r["Y"] for r in selected) / (len(selected) or 1)
        out[g+"_coverage"] = int(bool(selected))
        out[g+"_wrong_ship"] = int(bool(selected)) - out[g]
        out[g+"_abstain"] = int(not selected)
        out[g+"_fallback"] = out[g] if selected else out["V"]
    out.update(D=out["P"]-out["V"], mix=int(0 < out["random_all"] < 1),
               choice=int(0 < out["V"] < 1), change=int(any(r["P"] != r["V"] for r in rows)))
    return out


def bootstrap(groups, draws=20000, seed=20261222):
    rng = random.Random(seed)
    k = sum(map(len, groups))
    samples = sorted(math.fsum(x for group in groups for x in rng.choices(group, k=len(group)))/k
                     for _ in range(draws))
    def percentile(p):
        index = (draws-1)*p
        a = math.floor(index)
        return samples[a] + (samples[math.ceil(index)]-samples[a])*(index-a)
    return [percentile(.025), percentile(.975)]


def analyze(tasks):
    if not tasks or len({t["id"] for t in tasks}) != len(tasks):
        raise ValueError("missing or duplicate tasks")
    tasks = sorted(tasks, key=lambda t: t["id"])
    scores = list(map(task_scores, tasks))
    rows = [r for t in tasks for r in t["rows"]]
    groups = defaultdict(list)
    for s in scores:
        groups[s["family"]].append(s["D"])
    ds = [s["D"] for s in scores]
    k = len(ds)
    result = {key: stats.mean(s[key] for s in scores) for key in scores[0]
              if key not in ("id", "family", "mix", "choice", "change")}
    for key in ("mix", "choice", "change"):
        result["K_"+key] = sum(s[key] for s in scores)
    unique = []
    for t in tasks:
        by_sql = {}
        for row in t["rows"]:
            by_sql.setdefault(row["sql"], row)
        unique.append(task_scores(dict(t, rows=list(by_sql.values()))))
    loo = {g: stats.mean(s["D"] for s in scores if s["family"] != g)
           for g in groups if len(groups) > 1}
    for name in ("usable", "judge_valid"):
        if all(name in r for r in rows):
            units = [t["rows"][0] for t in tasks] if name == "usable" else rows
            result[name] = fraction(sum(r[name] for r in units), len(units))
    result.update(K=k, ci=bootstrap([groups[g] for g in sorted(groups)]), leave_one_out=loo,
                  loo_positive=bool(loo) and min(loo.values()) > 0,
                  MDE=2.8*stats.stdev(ds)/math.sqrt(k) if k>1 else None,
                  wins=sum(x>0 for x in ds), losses=sum(x<0 for x in ds), ties=ds.count(0),
                  deduplicated={key: stats.mean(s[key] for s in unique) for key in "VPJD"},
                  diagnostics={g: diagnostics(rows, g) for g in GATES})
    return result, scores


def dev_summary(tasks, info, result, scores):
    names = slot_ids(info.get("split", "dev"))
    expected = {name: FAMILIES[i % 6] for i, name in enumerate(names)}
    if ({t["id"]: t["family"] for t in tasks} != expected
            or any(len(t["rows"]) != 4 for t in tasks)):
        raise ValueError("M1 requires all twelve four-slot pools in their assigned strata")
    rows = [r for t in tasks for r in t["rows"]]
    errors = Counter(r["hidden_error"] if r["V"] else r["failure"] for r in rows)
    gates = {}

    def gate(label, value, denominator, low, high):
        gates[label] = dict(value=value, denominator=denominator, minimum=low,
                            maximum=high, passed=low <= value <= high)

    gate("Leaks", info["leak_count"], None, 0, 0)
    gate("Unresolved infrastructure faults", info["unresolved_infra"], None, 0, 0)
    gate("Format failures", errors["format"], 48, 0, 2)
    gate("Public passes", sum(r["V"] for r in rows), 48, 24, 48)
    gate("Semantic failures (20–60%)", errors["semantic"], 48, math.ceil(.2*48), math.floor(.6*48))
    gate("Mixed pools", result["K_mix"], 12, 6, 12)
    gate("Valid and false green", result["K_choice"], 12, 4, 12)
    gate("Usable probe sets", result["usable"]["numerator"], 12, 11, 12)
    gate("Valid judgments", result["judge_valid"]["numerator"], 48, 47, 48)

    audit = [ok for task in tasks for ok in task["probe_audit"]]
    feedback = [size for r in rows for size in r["feedback_bytes"]]
    result.update(run=info, gates=gates, gates_pass=all(g["passed"] for g in gates.values()),
                  pilot_sd=stats.stdev(s["D"] for s in scores),
                  probe_expectations=fraction(sum(audit),len(audit)),
                  failures={k:v for k,v in errors.items() if k is not None},
                  turns={str(n): sum(r["turns"] == n for r in rows) for n in (1,2,3)},
                  total_turns=sum(r["turns"] for r in rows), runs=sum(r["runs"] for r in rows),
                  feedback_count=len(feedback), feedback_bytes=sum(feedback),
                  max_feedback_bytes=max(feedback,default=0))
    for score in scores:
        task = next(t for t in tasks if t["id"] == score["id"])
        score.update(turns=sum(r["turns"] for r in task["rows"]),
                     probe_matches=sum(task["probe_audit"]), probes=len(task["probe_audit"]))


def checklist(result):
    info = result["run"]
    mode = "offline mock" if info["mode"] == "offline" else "live dev"
    if info.get("split") == "dev_r":
        mode = "offline mock dev_r" if info["mode"] == "offline" else "live dev_r"
    title = "PASS" if result["gates_pass"] else "FAIL"
    lines = [f"# M1 {mode} gate checklist · {title}", "",
             "|Gate|Observed|Allowed count|Result|", "|---|---:|---:|---|"]
    for name, g in result["gates"].items():
        observed = str(g["value"])
        if g["denominator"]:
            observed += f"/{g['denominator']}"
        verdict = "PASS" if g["passed"] else "FAIL"
        lines.append(f"|{name}|{observed}|{g['minimum']}–{g['maximum']}|{verdict}|")
    pr = result["probe_expectations"]
    turns = result["turns"]
    lines.extend(["", f"Pilot SD(D_i) {result['pilot_sd']:.6f}. K_mix {result['K_mix']}, "
                  f"K_choice {result['K_choice']}, K_change {result['K_change']}.",
                  f"Probe expectations matched the reference on {pr['numerator']}/{pr['denominator']} cases.",
                  f"{result['total_turns']} turns. One/two/three-turn slots "
                  f"{turns['1']}/{turns['2']}/{turns['3']}. {result['runs']} RUN actions. "
                  f"{result['feedback_count']} feedback messages, {result['feedback_bytes']} bytes total, "
                  f"{result['max_feedback_bytes']} bytes maximum.",
                  f"{info['calls']} calls. Pilot spend USD {info['spent_usd']:.7f} "
                  f"against USD {info['cap_usd']:.7f}. Prior smoke USD {info['prior_smoke_usd']:.7f} "
                  "is separate from this ledger.", ""])
    if info.get("split") == "dev_r":
        lines.extend([f"Prior Wave 1 spend USD {info['prior_dev_usd']:.7f} is also separate.", ""])
    return lines


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("evidence", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    reproduce(args.evidence, args.output)


def reproduce(evidence, out):
    if evidence.is_dir():
        files = [evidence / name for name in ("results.json", "k1_results.json")
                 if (evidence / name).is_file()]
        if len(files) != 1:
            raise ValueError("expected exactly one results file")
        evidence = files[0]
    data = json.loads(evidence.read_bytes())
    if isinstance(data, dict) and data.get("study") == "k1":
        from . import k1
        return k1.reproduce(data, out)
    pilot = isinstance(data, dict)
    tasks = data["tasks"] if pilot else data
    result, scores = analyze(tasks)
    if pilot:
        dev_summary(tasks, data["run"], result, scores)
    out.mkdir(exist_ok=True, parents=True)
    (out/"summary.json").write_text(json.dumps(result, sort_keys=True, indent=2) + "\n")
    with (out/"summary.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=scores[0])
        writer.writeheader()
        writer.writerows(scores)
    lines = [f"# Selection utility across {result['K']} tasks", "",
             f"ΔU {result['D']:+.2%}, 95% CI [{result['ci'][0]:+.2%}, {result['ci'][1]:+.2%}]",
             "", "|Gate|Utility|Coverage|Wrong ship|Abstain|", "|---|---:|---:|---:|---:|"]
    for g in GATES:
        lines.append("|"+g+"|"+"|".join(f"{result[g+x]:.2%}" for x in
                     ("", "_coverage", "_wrong_ship", "_abstain"))+"|")
    if pilot:
        lines[0] = "#" + lines[0]
        lines = checklist(result) + lines
    (out/("report.md" if pilot else "summary.md")).write_text("\n".join(lines)+"\n")


if __name__ == "__main__":
    main()
