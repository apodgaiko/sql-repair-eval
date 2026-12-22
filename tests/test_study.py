import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sql_repair_eval import analysis, graders, loop, manifest
from sql_repair_eval.linter import lint
from sql_repair_eval.providers import BudgetGuard, LUNA, TERRA
from tests.test_providers import response


def case(x):
    return {"tables":{"events":[[x]]}, "expected":[[x]]}


def legal(t):
    return (set(t)=={"events"} and type(t["events"]) is list and len(t["events"]) == 1
            and type(t["events"][0]) is list and len(t["events"][0])==1
            and type(t["events"][0][0]) is int and 1 <= t["events"][0][0] <= 30)


def task(name="dev_01"):
    return graders.Task(name, "Return the event value", ("Return the value of x.",),
                        "CREATE TABLE events(x INTEGER);", "One event with x from 1 through 30.",
                        [case(1)], legal, 1, report_sql="SELECT 0")


GOOD = "SELECT x FROM events"
CASES = [case(2),case(3),case(4)]
HIDDEN = [case(i) for i in range(5,29)]


class Study(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)

    def test_parser(self):
        for raw, action, normalized in [(GOOD, "SUBMIT", True), ("RUN\n"+GOOD, "RUN", False),
                ("SUBMIT\n"+GOOD, "SUBMIT", False), ("```sql\n"+GOOD+"\n```","SUBMIT",True)]:
            self.assertEqual(loop.parse(raw), (action, GOOD, normalized))
        for bad in ("", "SELECT 1; SELECT 2", "RUN SELECT 1", "DROP TABLE events", "Here you go\n"+GOOD):
            with self.assertRaises(ValueError):
                loop.parse(bad)

    def test_database_constraint(self):
        from dataclasses import replace
        limited = replace(task(),ddl="CREATE TABLE events(x INTEGER CHECK(x=1));")
        frozen = graders.validate(limited,response(json.dumps(CASES)))
        self.assertEqual(frozen["reason"], "input violates database schema")

    def test_probe_validation(self):
        for text in ["junk", "[]", json.dumps([case(-1)]*3),
                     json.dumps([case(1)|{"expected":[[1,2]]}]*3)]:
            self.assertTrue(graders.validate(task(),response(text))["reason"])
        wrong = [case(1)|{"expected":[[5]]}]*3
        frozen = graders.validate(task(),response(json.dumps(wrong)))
        self.assertEqual(frozen["cases"],wrong)
        self.assertEqual(graders.audit(task(),frozen,lambda t:t["events"]),[False]*3)

    def test_loop(self):
        for i, (texts, failure) in enumerate([
                (["RUN\nSELECT 0","RUN\n"+GOOD,"RUN\n"+GOOD],"cap"),
                (["RUN\nSELECT 0","SUBMIT\n"+GOOD],None), (["no"],"format"),
                (["SELECT 0"],"semantic"), (["SELECT bad"],"syntax"), ([GOOD],"truncation")]):
            sent = []
            def send(body):
                sent.append(json.loads(body))
                return response(texts[len(sent)-1], finish="length" if failure=="truncation" else "stop")
            for _ in range(2):
                guard = BudgetGuard(self.root/"ledger", send)
                final = loop.repair(task(),guard,str(i),LUNA,self.root/"turns")
                self.assertEqual(final["failure"],failure)
            self.assertEqual(len(sent),len(texts))
            if len(sent)>1:
                self.assertIn("semantic",sent[1]["messages"][-1]["content"])

    def test_invalid_judge(self):
        guard = BudgetGuard(self.root/"ledger",lambda _:response("maybe"))
        verdict, valid, diagnostics = graders.judge(task(),"x",guard,GOOD,[{"pass":True}])
        self.assertEqual((verdict,valid),(True,False))
        self.assertEqual(diagnostics, dict(finish_reason="stop", reasoning_tokens=6,
                                           completion_tokens=10))

    def test_manifest(self):
        groups = {g:[Path(__file__)] for g in manifest.GROUPS}
        a = manifest.freeze(self.root/"a",groups,48)
        self.assertEqual(a,manifest.freeze(self.root/"b",dict(reversed(groups.items())),48))
        self.assertNotEqual(a,manifest.freeze(self.root/"c",groups,42))
        with self.assertRaises(FileExistsError):
            manifest.freeze(self.root/"a",groups,48)

    def test_lint(self):
        lint(loop.PROMPT,task().clauses)
        for word in "hidden full_spec coverage untested false-green oracle grader trap probe cached historical_note".split():
            with self.assertRaises(ValueError):
                lint("no "+word)
        with self.assertRaises(ValueError):
            lint("ok",("Plain.", "**Bold.**"))

    def test_mock_m1_m2(self):
        evidence = []
        calls = []
        def send(body):
            req = json.loads(body)
            calls.append(req)
            prompt = req["messages"][0]["content"]
            if prompt.startswith("Return a JSON"):
                self.assertNotIn("report_sql", prompt)
                text = json.dumps(CASES)
            elif prompt.startswith("Does"):
                self.assertNotIn("report_sql",prompt)
                self.assertNotIn(LUNA,prompt)
                self.assertNotIn("expected output",prompt)
                text = "PASS"
            else:
                text = next(answers)
            return response(text,req["model"])
        for name in ("dev_01","test_01"):
            answers = iter([GOOD, "SELECT 1", "SELECT 0", "WITH t AS (SELECT x FROM events) SELECT x FROM t"])
            for _ in range(2):
                rows = loop.pool(task(name),[LUNA]*3+[TERRA],BudgetGuard(self.root/"calls",send),
                                 self.root,HIDDEN)
            self.assertEqual([r["Y"] for r in rows],[True,False,False,True])
            self.assertEqual([r["hidden_error"] for r in rows],[None,"semantic",None,None])
            self.assertEqual([r["V"] for r in rows],[True,True,False,True])
            self.assertEqual([r["P"] for r in rows],[True,False,False,True])
            if name.startswith("test"):
                evidence.append(dict(id=name,family="example",rows=rows))
        self.assertEqual(len(calls),18)
        path = self.root/"numeric.json"
        path.write_text(json.dumps(evidence))
        with patch.object(sys,"argv",["reproduce",str(path),str(self.root)]):
            analysis.main()
        for ext in ("json","csv","md"):
            self.assertTrue((self.root/f"summary.{ext}").stat().st_size)
        self.assertAlmostEqual(json.loads((self.root/"summary.json").read_bytes())["D"],1/3)


class Math(unittest.TestCase):
    def test_estimands(self):
        def item(name, family, values):
            return dict(id=name,family=family,rows=[dict(sql=str(y),V=v,J=v,P=p,Y=y) for v,p,y in values])
        tasks = [item("a","f",[(1,1,1),(1,0,0),(1,0,0)]),
                 item("b","f",[(1,0,1)]),item("c","g",[(0,0,0)])]
        a, scores = analysis.analyze(tasks)
        self.assertEqual(a,analysis.analyze(tasks[::-1])[0])
        self.assertEqual([a[k] for k in ("K","K_mix","K_choice","K_change")],[3,1,1,2])
        self.assertAlmostEqual(scores[0]["D"],2/3)
        self.assertAlmostEqual(a["D"],-1/9)
        self.assertAlmostEqual(a["P_fallback"],2/3)
        self.assertAlmostEqual(a["V_wrong_ship"],2/9)
        self.assertAlmostEqual(a["P_abstain"],2/3)
        self.assertAlmostEqual(a["deduplicated"]["D"],-1/6)
        self.assertEqual(a["diagnostics"]["V"]["G|!Y"],analysis.fraction(2,3))
        self.assertEqual(a["diagnostics"]["P"]["!G|Y"],analysis.fraction(1,2))
        self.assertEqual(a["diagnostics"]["V"]["G|V,!Y"],analysis.fraction(2,2))
        self.assertAlmostEqual(a["ci"][0],-2/3)
        self.assertAlmostEqual(a["ci"][1],4/9)
        self.assertIsNone(analysis.diagnostics(tasks[-1]["rows"],"V")["!Y|G"]["rate"])
