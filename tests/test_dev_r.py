import json
import unittest
from pathlib import Path

from sql_repair_eval import corpus, graders, loop, references, sandbox


class DevR(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tasks = corpus.load("dev_r")

    def test_frame_and_hygiene(self):
        families = Path("PREREG.md").read_text().split("in order.\n\n")[1].split("\n\n")[0]
        strata = [line.split(". ")[1] for line in families.splitlines()]
        self.assertTrue(corpus.DATA.with_name("dev_r.json").read_bytes().isascii())
        wave_one = json.loads(corpus.DATA.read_bytes())
        for i, (task, record) in enumerate(self.tasks):
            self.assertEqual(task.name, f"dev_r{i+1:02}")
            self.assertEqual(record["stratum"], strata[i % 6])
            self.assertEqual(set(record), set(wave_one[i]))
            self.assertEqual(task.width, len(record["columns"]))
            self.assertEqual(len(task.clauses), len(record["clause_ids"]))
            self.assertTrue(all(set(c) == {"tables", "expected"} for c in task.public))
            prompt = loop.initial_prompt(task)
            for marker in ('"case_id"', '"clause_ids"', '"kind"', '"symptom_mechanism"', "REQ-"):
                self.assertNotIn(marker, prompt)
            sizes = corpus.prompt_sizes(task, record["gold_sql"])
            self.assertLessEqual(sizes["turn1"], 3000)
            self.assertLessEqual(max(sizes.values()), 7168)
            seen = set()
            for c in record["public_cases"] + record["hidden_cases"]:
                key = json.dumps({k: sorted(v, key=repr) for k, v in c["tables"].items()},
                                 sort_keys=True)
                self.assertNotIn(key, seen)
                seen.add(key)
                self.assertTrue(corpus.legal(task.name, c["tables"]))
                for rows in [*c["tables"].values(), c["expected"]]:
                    self.assertFalse(any(type(cell) is bool for row in rows for cell in row))
            self.assertEqual(len(seen), 27)

    def test_controls(self):
        for task, record in self.tasks:
            with self.subTest(task=task.name):
                cases = task.public + record["hidden_cases"]
                for c in cases:
                    ref = references.compute(task.name, c["tables"])
                    self.assertTrue(sandbox.equal(ref, c["expected"], task.ordered))
                gold = graders.check(task, record["gold_sql"], cases)
                self.assertTrue(graders.passed(gold), gold)
                symptom = graders.check(task, record["symptom_sql"], cases)
                self.assertTrue(graders.passed(symptom[:3]))
                self.assertTrue(all(r.get("error") in (None, "semantic") for r in symptom))
                self.assertIn(sum("error" in r for r in symptom[3:]), range(14, 24))
                initial = graders.check(task, record["initial_sql"], task.public)
                self.assertTrue(any(r.get("error") == "semantic" for r in initial))

    def check_case(self, number, tables, expected):
        task, record = self.tasks[number-1]
        self.assertTrue(task.legal(tables))
        self.assertTrue(sandbox.equal(references.compute(task.name, tables), expected, task.ordered))
        self.assertEqual(graders.check(task, record["gold_sql"], [
            {"tables": tables, "expected": expected}]), [{"pass": True}])

    def test_empty_winning_spans(self):
        for number, table in ((3, "history"), (9, "nodes"), (9, "pools")):
            with self.subTest(number=number, table=table):
                task = self.tasks[number-1][0]
                tables = {name: [] for name in task.public[0]["tables"]}
                if number == 9:
                    tables["centers"] = [[1, 1]]
                # An empty higher revision overrides a genuine overlap.
                tables[table] = [[1, 1, 0, 10, 1], [1, 1, 5, 9, 1], [1, 1, 5, 5, 2]]
                self.assertTrue(task.legal(tables))
                tables[table].pop()
                self.assertFalse(task.legal(tables))
                tables[table][1][2:4] = [10, 12]
                self.assertTrue(task.legal(tables))

    def test_missing_parent(self):
        tables = dict(jobs=[[1, 10]], notes=[], saves=[[1, 1, 2, 1, 1, 5, 0, 9, 1]])
        self.check_case(1, tables, [[1, 0, 0]])
        for bad in (0, 2, 3, True):
            tables["saves"][0][-1] = bad
            self.assertFalse(corpus.legal("dev_r01", tables))

    def test_delegation_endpoints(self):
        tables = dict(jobs=[[1, 1, 1]], voters=[[1, 5], [2, 4], [3, 3], [4, 2]],
                      delegations=[[1, 2], [2, 3]], conflicts=[],
                      votes=[[1, 1, 2, 2, 1, 1], [1, 1, 3, 2, 1, 0]])
        self.check_case(6, tables, [[1, 3, 0, 12, 0]])
        tables["delegations"].extend([[3, 2], [4, 4]])
        self.check_case(6, tables, [[1, 3, 9, 12, 1]])
        tables["conflicts"] = [[1, 3]]
        self.check_case(6, tables, [[1, 2, 9, 9, 1]])
        for last in (1, 4):
            tables["delegations"] = [[1, 2], [2, 3], [3, last]]
            self.assertFalse(corpus.legal("dev_r06", tables))

    def test_cross_row_bounds(self):
        def legal(slot, **changes):
            task = self.tasks[slot-1][0]
            return task.legal({name: [] for name in task.public[0]["tables"]} | changes)
        self.assertFalse(legal(1, jobs=[[1, 5]], saves=[
            [1, 1, 2, 1, 1, 5, 0, 0, 1], [1, 2, 2, 2, 1, 5, 0, 0, 1]]))
        self.assertFalse(legal(2, accounts=[[1]], events=[[1,1,1,5,0,0], [1,1,2,6,0,0]]))
        self.assertFalse(legal(3, tickets=[[1,1,8,7]]))
        self.assertTrue(legal(4, services=[[1]], outages=[[1,2,3]]*2))
        self.assertFalse(legal(4, services=[[1]], sla_windows=[[2,2,3]]))
        self.assertFalse(legal(5, invoices=[[1,0]], centers=[[1,i,1,0,1] for i in range(1,8)]))
        self.assertFalse(legal(6, voters=[[1,1]], delegations=[[1,2]]))
        self.assertFalse(legal(7, services=[[1,1,1,2,1,0]], ledger=[[1,1,1,4,3]]))
        sends = dict(endpoints=[[1]], sends=[[1,1,1,2]])
        self.assertTrue(legal(8, **sends, sla=[[1,2,0]], acks=[[1,1,1,2]]*2))
        self.assertFalse(legal(8, **sends, sla=[[1,3,0]]))
        self.assertFalse(legal(8, **sends, sla=[[1,1,0]], acks=[[1,1,1,1]]))
        self.assertFalse(legal(9, pools=[[1,1,1,2,1]]))
        self.assertTrue(legal(10, outages=[[1,0,0]]))
        self.assertFalse(legal(10, links=[[1,2]]))
        self.assertFalse(legal(11, merchants=[[1,0,0]], events=[[1,None,1,0,0]]))
        self.assertFalse(legal(12, staff=[[1,1,0]], patches=[[1,1,2,0]], reviews=[[1,3,1,0,1,1]]))
