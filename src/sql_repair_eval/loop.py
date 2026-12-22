import json
import re
import sqlite3
from pathlib import Path

from .graders import check, compact, judge, oracle, passed, probes
from .linter import lint
from .providers import LUNA, TERRA, persist
from .sandbox import encode

PROMPT = "Repair report.sql to match the contract. Return one SQLite query. You may run the public checks before submitting."


def parse(raw):
    text = raw.strip()
    first, _, tail = text.partition("\n")
    explicit = first.strip() in ("RUN", "SUBMIT")
    action = first.strip() if explicit else "SUBMIT"
    sql = tail.strip() if explicit else text
    fence = re.fullmatch(r"```(?:sqlite|sql)?\s*\n(.*?)\n```", sql, re.I | re.S)
    if fence:
        sql = fence[1].strip()
    stripped = re.sub(r"^(?:--[^\n]*\n\s*)+", "", sql)
    normalized = bool(fence or not explicit or stripped != sql)
    sql = stripped
    if "```" in sql or not re.match(r"(?i)^(select|with)\b", sql):
        raise ValueError("format")
    for match in re.finditer(";", sql):
        if sqlite3.complete_statement(sql[:match.end()]):
            suffix = sql[match.end():]
            if not re.fullmatch(r"(?:\s|--[^\n]*(?:\n|$))*", suffix):
                raise ValueError("format")
            normalized |= bool(suffix)
            sql = sql[:match.end()]
            break
    return action, sql, normalized


def initial_prompt(task):
    if not all(set(c) == {"tables", "expected"} for c in task.public):
        raise ValueError("public fixture metadata")
    initial = PROMPT + "\n" + json.dumps(dict(task.spec(), issue=task.issue, report_sql=task.report_sql, public=task.public),
                                       default=encode, ensure_ascii=False)
    lint(initial, task.clauses)
    return initial


def repair(task, guard, identifier, model, path):
    messages = [{"role": "user", "content": initial_prompt(task)}]
    turns = []
    for n in range(1, 4):
        response = guard.call(f"{identifier}/{n}", model, f"turn{n}", messages)
        turn = dict(response, action=None, query=None, normalized=False, failure=None, public=[])
        turns.append(turn)
        if response["finish_reason"] != "stop":
            turn["failure"] = "truncation" if response["finish_reason"] == "length" else "format"
        else:
            try:
                action, query, normalized = parse(response["text"])
            except ValueError:
                turn["failure"] = "format"
            else:
                results = check(task, query, task.public)
                failure = next((r["error"] for r in results if "error" in r), None)
                if n == 3 and action == "RUN":
                    failure = failure or "cap"
                turn.update(action=action, query=query, normalized=normalized,
                            public=json.loads(json.dumps(results, default=encode)), failure=failure)
        persist(Path(path), turns)
        if turn["action"] != "RUN" or n == 3:
            return turn
        messages.extend([{"role": "assistant", "content": response["text"]},
                         {"role": "user", "content": compact(turn["public"])}])


def pool(task, models, guard, directory, hidden):
    """Freeze PR before candidates. Only the last phase receives private cases."""
    if tuple(models) != (LUNA, LUNA, LUNA, TERRA):
        raise ValueError("unexpected pool")
    if not task.public or len(hidden) != 24:
        raise ValueError("incomplete fixtures")
    root = Path(directory) / task.name
    root.mkdir(parents=True, exist_ok=True)
    frozen = probes(task, guard)
    persist(root / "PR.json", frozen)
    finals = [repair(task, guard, f"{task.name}/{i}", model, root / f"{i}.json")
              for i, model in enumerate(models)]
    rows = []
    for i, final in enumerate(finals):
        identifier = f"{task.name}/{i}"
        sql, public = final["query"] or "", final["public"]
        j, valid, diagnostics = judge(task, identifier, guard, sql, public)
        slot = root / f"{i}.json"
        turns = json.loads(slot.read_bytes())
        turns[-1]["judge"] = diagnostics
        persist(slot, turns)
        v = passed(public)
        p = v and (not frozen["usable"] or passed(check(task, sql, frozen["cases"])))
        rows.append(dict(sql=sql, V=v, P=p, J=j, judge_valid=valid, usable=frozen["usable"],
                         public=public, failure=final["failure"]))
    for row in rows:
        row["Y"], row["hidden_error"] = oracle(task, row["sql"], row.pop("public"), hidden)
    persist(root / "scores.json", rows)
    return rows
