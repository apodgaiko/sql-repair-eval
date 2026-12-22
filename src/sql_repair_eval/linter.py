import re

FORBIDDEN = re.compile(
    r"\b(?:hidden|full[\s_-]*spec|coverage|untested|false[\s_-]*green|oracle|grader|trap|probe|"
    r"cached|historical[\s_-]*note|hold[ -]?out|secret test|private test|edge case|"
    r"not (?:covered|tested)|blind spot)\b", re.I)

TERMS = set("NULL UTC ISO SQL ASC DESC NOT AND OR MIN MAX SUM AVG CSV USD SLA ID CTE DDL JSON".split())


def lint(text, clauses=()):
    if match := FORBIDDEN.search(text):
        raise ValueError(f"prompt hint: {match[0]}")
    for clause in clauses:
        if (clause != clause.strip() or not clause
                or any(word not in TERMS for word in re.findall(r"\b[A-Z]{3,}\b", clause))
                or re.search(
                r"[\r\n*#`_]{2}|[\r\n*#`]|^[-+>!]|^\d+[.)]", clause)):
            raise ValueError("use plain, equally formatted clauses")
