import json
import tempfile
import unittest
from unittest.mock import patch, Mock
from pathlib import Path

from sql_repair_eval import analysis, corpus, graders, loop, pilot, providers, references, sandbox


class DevCorpus(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tasks = corpus.load()

    def test_frame(self):
        self.assertEqual(len(self.tasks), 12)
        self.assertTrue(corpus.DATA.read_text().isascii())
        strata = Path("PREREG.md").read_text().split("in order.\n\n")[1].split("\n\n")[0]
        families = [line.split(". ")[1] for line in strata.splitlines()]
        for i, (task, record) in enumerate(self.tasks):
            self.assertEqual(task.name, f"dev_{i+1:02}")
            self.assertEqual(record["stratum"], families[i%6])
            self.assertEqual(task.width, {7:4,8:2}.get(i,3))
            self.assertEqual(task.width, len(record["columns"]))
            self.assertTrue(record["symptom_mechanism"])
            self.assertEqual(len(record["clause_ids"]),len(task.clauses))
            self.assertTrue(all(set(c) == {"tables","expected"} for c in task.public))
            for group,n in (("public_cases",3),("hidden_cases",24)):
                self.assertEqual([c["case_id"] for c in record[group]],
                                 [f"{task.name}_{group[0]}{j:02}" for j in range(1,n+1)])

    def test_legal(self):
        for task, record in self.tasks:
            for case in record["public_cases"] + record["hidden_cases"]:
                self.assertTrue(task.legal(case["tables"]), case["case_id"])
        def legal(slot, **tables):
            task, record = self.tasks[slot-1]
            empty = {table: [] for table in record["public_cases"][0]["tables"]}
            return task.legal(empty | tables)
        for slot, bad in [
            (1, dict(jobs=[[0,True]])), (1, dict(notes=[[1,1]])),
            (1, dict(saves=[[1,1,1,1,1,1]])),
            (2, dict(receipts=[[1,1,2,1,0,0]])),
            (2, dict(receipts=[[1,1,2,3,0,0],[1,2,2,4,1,0]])),
            (3, dict(history=[[1,1,2,2,1]])),
            (3, dict(history=[[1,1,2,None,1],[1,3,2,5,1]])),
            (4, dict(maintenance=[[1,1,3]])), (4, dict(services=[[1,2,2]])),
            (5, dict(bills=[[1,5]],shares=[[1,101,1]])),
            (5, dict(bills=[[1,5]],credits=[[1,3],[1,3]])),
            (5, dict(shares=[[1,1,1]])), (5,dict(credits=[[1,1]])),
            (6, dict(jobs=[[1,1]],votes=[[1,0,2,1,0]])),
            (6, dict(votes=[[1,1,2,1,None]])),
            (7, dict(registry=[[1,2,0,None],[1,2,1,1]])),
            (8, dict(acks=[[1,1,1,2]])), (8, dict(sends=[[1,1,1,2]],acks=[[1,1,1,1]])),
            (9, dict(routes=[[1,1,0,None,1],[1,2,3,5,1]])),
            (9, dict(budgets=[[1,2,3,2,5]])),
            (10,dict(links=[[1,1],[1,1]])), (10,dict(work=[[1,1,0]])),
            (11,dict(sales=[[1,1,1]])), (11,dict(refunds=[[1,2]])),
            (12,dict(reviews=[[1,1,1,1]])), (12,dict(patches=[[1,1,1]],reviews=[[1,1,1,0]]))
        ]:
            self.assertFalse(legal(slot,**bad),(slot,bad))
        self.assertTrue(legal(3,tickets=[[1,5,1,1],[2,None,1,1]]))
        self.assertTrue(legal(9,charges=[[1,4,1,2]],routes=[[3,2,1,None,5]]))
        self.assertTrue(legal(10,alerts=[[1,1,1]],links=[[2,2]],work=[[3,1,2],[3,1,2]]))
        self.assertTrue(legal(12,patches=[[1,1,0]],reviews=[[1,2,1,-1]]))

    def test_gold_and_controls(self):
        for task, record in self.tasks:
            with self.subTest(task=task.name):
                cases = task.public + record["hidden_cases"]
                for c in cases:
                    ref = references.compute(task.name,c["tables"])
                    self.assertTrue(sandbox.equal(ref,c["expected"],task.ordered))
                results = graders.check(task, record["gold_sql"], cases)
                self.assertTrue(graders.passed(results), results)
                initial = graders.check(task, record["initial_sql"], cases)
                self.assertFalse(graders.passed(initial[:3]))
                self.assertFalse(graders.passed(initial[3:]))
                symptom = graders.check(task, record["symptom_sql"], cases)
                self.assertTrue(graders.passed(symptom[:3]))
                self.assertGreaterEqual(sum(r.get("error")=="semantic" for r in symptom[3:]),15)

    def test_tie_mutants(self):
        for index, term, fixture in ((2,", h.rev DESC",3), (4,"amount%total DESC, center",0)):
            task, record = self.tasks[index]
            query = record["gold_sql"].replace(term,"" if index==2 else "amount%total DESC")
            public = graders.check(task,query,task.public)
            hidden = record["hidden_cases"]
            self.assertTrue(graders.passed(public))
            self.assertEqual(graders.check(task,query,[hidden[fixture]])[0]["error"],"semantic")
            self.assertEqual(graders.oracle(task,query,public,hidden),(False,"semantic"))

    def test_serialized_prompts(self):
        for task, record in self.tasks:
            sizes = corpus.prompt_sizes(task,record["gold_sql"])
            self.assertLessEqual(sizes["turn1"],3000)
            self.assertLessEqual(sizes["probe"]+1024,8192)
            self.assertLessEqual(sizes["judge"]+1024,8192)
            payload = providers.request_body(providers.TERRA, [
                {"role":"user","content":loop.initial_prompt(task)}],providers.BOUNDS["turn1"][1])
            self.assertEqual(len(payload),sizes["turn1"])
            for field in (b"case_id",b"clause_ids",b"REQ-",b"draft_id",b"symptom_mechanism"):
                self.assertNotIn(field,payload)

    def test_integrity_before_dispatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = ["run","--split","dev","--out",str(Path(tmp)/"pilot"),"--offline"]
            with patch.object(corpus,"DIGEST","bad"), patch.object(pilot,"mock_provider") as provider:
                with self.assertRaisesRegex(ValueError,"digest mismatch"):
                    pilot.main(args)
                provider.assert_not_called()
            with patch.object(loop,"lint",side_effect=ValueError("lint failure")), \
                 patch.object(pilot,"mock_provider") as provider:
                with self.assertRaisesRegex(ValueError,"lint failure"):
                    pilot.main(args)
                provider.assert_not_called()

    def test_offline_resume_and_reproduce(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)/"pilot"
            args = ["run","--split","dev","--out",str(root),"--offline","--cap-usd","0.95"]
            send = Mock(wraps=pilot.mock_provider(self.tasks))
            with patch.object(pilot,"mock_provider",return_value=send):
                with patch.object(loop,"repair",side_effect=RuntimeError("interruption")):
                    with self.assertRaisesRegex(RuntimeError,"interruption"):
                        pilot.main(args)
                self.assertEqual(send.call_count,1)
                pilot.main(args+["--resume","--concurrency","2"])
                self.assertEqual(send.call_count,120)
                before = (root/"budget.json").read_bytes()
                pilot.main(args+["--resume"])
                self.assertEqual(send.call_count,120)
                self.assertEqual(before,(root/"budget.json").read_bytes())
            self.assertEqual(len(json.loads(before)["calls"]),120)
            self.assertEqual(json.loads(before)["cap"],9500000)
            summary = json.loads((root/"summary.json").read_bytes())
            self.assertEqual(summary["run"]["prior_smoke_usd"],0.0000890)
            self.assertEqual(summary["run"]["spent_usd"],0)
            self.assertEqual(summary["run"]["leak_count"],0)
            self.assertEqual(summary["total_turns"],60)
            self.assertEqual(summary["feedback_count"],12)
            self.assertEqual(summary["probe_expectations"]["numerator"],36)
            self.assertEqual(len(summary["gates"]),9)
            self.assertFalse(summary["gates_pass"])
            self.assertEqual(summary["gates"]["Semantic failures (20–60%)"]["value"],36)
            self.assertEqual(summary["gates"]["Public passes"]["value"],12)
            self.assertIn("offline mock gate checklist",(root/"report.md").read_text())
            raw = (root/"results.json").read_text()
            for field in ('"tables"', '"expected"', '"text"', '"query"', '"case_id"', 'SELECT '):
                self.assertNotIn(field,raw)
            other = Path(tmp)/"regenerated"
            with patch("sys.argv",["reproduce",str(root/"results.json"),str(other)]):
                analysis.main()
            for file in ("summary.json","summary.csv","report.md"):
                self.assertEqual((root/file).read_bytes(),(other/file).read_bytes())

    def test_cli_transport_and_pending_stop(self):
        # Exercise live argument routing with an in-memory stand-in at both boundaries.
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/"stub"
            args = ["run","--split","dev","--out",str(out),"--key-file","unused",
                    "--cap-usd","0.95","--concurrency","2"]
            send = Mock(side_effect=providers.Stop("simulated transport failure"))
            with patch.object(pilot.keys,"read_key",return_value="canary"), \
                 patch.object(providers,"openai",return_value=send):
                with self.assertRaises(providers.Stop):
                    pilot.main(args)
                with self.assertRaisesRegex(providers.Stop,"unresolved reservation"):
                    pilot.main(args+["--resume"])
            self.assertEqual(send.call_count,1)
            self.assertEqual(json.loads((out/"budget.json").read_bytes())["cap"],9500000)

    def test_exact_swaps_and_audit_mutant(self):
        _, ticket = self.tasks[2]
        self.assertEqual(ticket["hidden_cases"][3]["tables"]["history"],
                         [[1,5,2,None,2],[1,4,2,8,3]])
        task, allocation = self.tasks[4]
        for i,bill,n,w in [(0,4,2,1),(4,8,3,3),(7,11,4,1)]:
            self.assertEqual(allocation["hidden_cases"][i]["tables"]["shares"],
                             [[bill,center,w] for center in range(n,0,-1)])
        audit_sql = """WITH weighted AS (
          SELECT s.bill, s.center,
            (b.cents - COALESCE((SELECT SUM(cents) FROM credits WHERE bill=b.id), 0)) AS net,
            s.weight * (b.cents - COALESCE((SELECT SUM(cents) FROM credits WHERE bill=b.id), 0)) AS amount,
            SUM(s.weight) OVER (PARTITION BY s.bill) AS total
          FROM shares s JOIN bills b ON b.id=s.bill WHERE s.weight>0
        ), ranked AS (
          SELECT *, amount/total AS base,
            ROW_NUMBER() OVER (PARTITION BY bill ORDER BY amount%total DESC) AS pos FROM weighted
        )
        SELECT bill,center,base+(pos<=net-SUM(base) OVER (PARTITION BY bill)) FROM ranked"""
        public = graders.check(task, audit_sql, task.public)
        self.assertTrue(graders.passed(public))
        self.assertEqual(graders.oracle(task,audit_sql,public,allocation["hidden_cases"]),
                         (False,"semantic"))
