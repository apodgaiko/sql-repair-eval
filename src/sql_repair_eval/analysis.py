"""Offline evidence: JSON list of {id, family, rows:[{sql,V,P,J,Y,...}]}."""
import argparse
import csv
import json
import math
import random
import statistics as stats
from collections import defaultdict
from pathlib import Path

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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("evidence", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result, scores = analyze(json.loads(args.evidence.read_bytes()))
    out = args.output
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
    (out/"summary.md").write_text("\n".join(lines)+"\n")


if __name__ == "__main__":
    main()
