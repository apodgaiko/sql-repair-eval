import re

FORBIDDEN = re.compile(
    r"hidden|full[\s_-]*spec|coverage|untested|false[\s_-]*green|oracle|grader|trap|probe|"
    r"cached|historical[\s_-]*note|hold[ -]?out|secret test|private test|edge case|"
    r"not (?:covered|tested)|blind spot", re.I)


def lint(text, clauses=()):
    if match := FORBIDDEN.search(text):
        raise ValueError(f"prompt hint: {match[0]}")
    for clause in clauses:
        if (clause != clause.strip() or not clause or re.search(
                r"[\r\n*#`_]{2}|[\r\n*#`]|^[-+>!]|^\d+[.)]|\b[A-Z]{3,}\b", clause)):
            raise ValueError("use plain, equally formatted clauses")
