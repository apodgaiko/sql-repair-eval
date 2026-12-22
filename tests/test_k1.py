import json
import random
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sql_repair_eval import __main__, analysis, corpus, k1, manifest, pilot, providers, references


def synthetic(n=36):
    records = []
    for i in range(1, n+1):
        name = f"test_{i:02}"
        def cases(prefix, start, stop):
            return [dict(case_id=f"{name}_{prefix}{j:02}", tables={"events": [[v]]},
                         expected=[[v]]) for j, v in enumerate(range(start, stop), 1)]
        records.append(dict(task_id=name, stratum=corpus.FAMILIES[(i-1)%6],
                            issue="Report event values.", clauses=["Return each value once per row."],
                            ddl=f"CREATE TABLE events(v INTEGER CHECK(v BETWEEN 0 AND {100+i}));",
                            bounds=f"At most 3 rows. Integers from 0 to {100+i}.", width=1,
                            ordered=False, initial_sql="SELECT 0 FROM events",
                            gold_sql="select V from Events /* comment */",
                            symptom_sql="SELECT v % 3 FROM events",
                            public_cases=cases("p",0,3), hidden_cases=cases("h",3,27)))
    return records


class K1Math(unittest.TestCase):
    def test_format(self):
        value = "SELECT a , 'A -- /* */ ''ok''' FROM t WHERE n >= 1e-2"
        for variant in ("select/* tag */A,'A -- /* */ ''ok''' from t -- trailing\nWHERE N>=1e-2;",
                        value, value+" -- tag"):
            self.assertEqual(k1.canonicalize_sql(variant), value)
        self.assertEqual(k1.canonicalize_sql("with Q as (select 'gold' as A) select [A] from Q"),
                         "WITH q AS ( SELECT 'gold' AS a ) SELECT [a] FROM q")
        for word in "gold symptom naive bad bug fix broken patch".split():
            for token in (word, "a"+word.upper()+"z", '"'+word+'"', "["+word+"]", "`"+word+"`"):
                with self.assertRaises(ValueError) as caught:
                    k1.canonicalize_sql("select "+token+" from events")
                self.assertIn(token, str(caught.exception))
        for invalid in ("SELECT 'oops", "SELECT 1 /*", "SELECT 1; SELECT 2"):
            with self.assertRaises(ValueError):
                k1.canonicalize_sql(invalid)

    def test_budget(self):
        self.assertEqual(providers.BOUNDS["probe"], (8192,4096))
        self.assertEqual(providers.BOUNDS["probe_k1"], (8192,6144))
        def cost(stage):
            return sum(a*b for a,b in zip(providers.RATES[providers.LUNA], providers.BOUNDS[stage]))
        pr, js = cost("probe_k1"), 2*cost("judge")
        self.assertEqual((pr,js,pr+js,48*(pr+js)), (38912,36864,75776,3637248))
        self.assertEqual(890+503660+949087+48*(pr+js),5090885)
        with self.assertRaises(providers.Stop):
            providers.BudgetGuard("unused", None).call("p", providers.TERRA, "probe_k1", [])

    def test_math(self):
        tasks = []
        for i,(p,q) in enumerate(k1.OUTCOMES):
            rows = [dict(slot=f"cand_{s}", V=True, Y=s==0, P=ok, J=True,
                         canonical_len=10+i+s, judge_valid=True) for s,ok in enumerate((p,q))]
            tasks.append(dict(id=str(i), family=str(i//2), rows=rows,
                              probe_audit=[] if i==1 else [i!=2]))
        result, scores = k1.analyze(tasks)
        self.assertEqual(result["P"]["counts"],dict.fromkeys(k1.OUTCOMES.values(),1))
        self.assertEqual([s["P"] for s in scores],[1,.5,0,0])
        self.assertEqual([s["P_fb"] for s in scores],[1,.5,.5,0])
        for key, counts in dict(bug_catch=(2,4), gold_false_reject=(2,4), precision=(2,4),
                                coverage=(4,8),wrong_ship=(2,8),abstention=(4,8),
                                task_coverage=(3,4),task_wrong_ship=(3,8),task_abstention=(1,4)).items():
            self.assertEqual(result["P"][key],analysis.fraction(*counts))
        self.assertEqual(result["probe_audit"],dict(retained=analysis.fraction(3,12),
                         agreement=analysis.fraction(2,3), explained=analysis.fraction(1,2), unusable=1))
        contrasts = result["contrasts"]
        for key in ("P-V","P-J"):
            self.assertEqual(contrasts["strict"][key]["mean"],-.125)
            self.assertEqual(contrasts["strict"][key]["ci"],[-.25,0])
            self.assertEqual(contrasts["fallback"][key]["mean"],0)
            self.assertEqual(contrasts["strict"][key]["leave_one_out"],{"0":-.5, "1":.25})
            self.assertFalse(contrasts["strict"][key]["loo_positive"])
        self.assertEqual(contrasts["strict"]["J-V"]["ci"],[0,0])
        self.assertEqual(result["canonical_gold"]["iqr"],1.5)
        self.assertIsNone(result["order_check"]["cand_1"]["gold"]["rate"])
        self.assertEqual(result,k1.analyze(tasks[::-1])[0])


class K1Run(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.data = self.root/"test.json"
        self.out = self.root/"out"
        self.argv = ["k1","--split","test","--out",str(self.out),"--concurrency","2"]
        self.records = synthetic()
        names = corpus.slot_ids("test",36)
        self.enterContext(patch.object(corpus,"DATA",self.root/"dev.json"))
        self.enterContext(patch.dict(corpus.RULES,{name:(3,{"events":((range(102+i),),())})
                                                   for i,name in enumerate(names)}))
        self.enterContext(patch.dict(corpus.TEST_CONSTRAINTS,dict.fromkeys(names,lambda t:True)))
        self.enterContext(patch.dict(references._REFERENCES,dict.fromkeys(names,lambda t:t["events"])))

    def test_missing_unfrozen_or_unbalanced(self):
        args = self.argv+["--key-file",str(self.root/"unused")]
        with patch.object(pilot.keys,"read_key") as read:
            with self.assertRaisesRegex(FileNotFoundError, "test.json"):
                __main__.main(args)
            self.data.write_text(json.dumps(self.records))
            with self.assertRaisesRegex(ValueError,"manifest-digest"):
                __main__.main(args)
            self.data.write_text(json.dumps(self.records[:-1]))
            with self.assertRaisesRegex(ValueError,"36, 42 or 48"):
                __main__.main(args)
            self.records[1]["stratum"]=corpus.FAMILIES[0]
            self.data.write_text(json.dumps(self.records))
            with self.assertRaisesRegex(ValueError,"slot"):
                __main__.main(args)
            read.assert_not_called()
        self.assertFalse(self.out.exists())

    def test_preflight_checks_rows_and_controls(self):
        self.data.write_text(json.dumps(self.records))
        task, record = corpus.load("test")[0]
        # Both symptom variants miss every hidden case but return different values.
        with patch.object(k1,"canonicalize_sql",side_effect=[record["gold_sql"],"SELECT v%4 FROM events"]):
            with self.assertRaisesRegex(ValueError,"parity"):
                k1.preflight((task,record))
        for query,reason in (("SELECT v FROM events","insufficient"),("SELECT 0 FROM events","control")):
            with self.assertRaisesRegex(ValueError,reason):
                k1.preflight((task,dict(record,symptom_sql=query)))

    def test_resume_and_reproduce(self):
        self.data.write_text(json.dumps(self.records))
        ledger = self.root/"prior.json"
        ledger.write_text("[]")
        lock = self.root/"manifest.json"
        digest = manifest.freeze(lock,manifest.k1_groups(self.data,[ledger]),36)
        args = self.argv+["--offline","--manifest",str(lock),"--manifest-digest",digest]
        captured = []
        mock = pilot.mock_provider
        def spy(tasks):
            send = mock(tasks)
            def call(body):
                captured.append(json.loads(body))
                return send(body)
            return call
        with patch.object(pilot,"mock_provider",spy):
            __main__.main(args)
        self.assertEqual(len(captured),108)
        self.assertEqual(sum(q["max_completion_tokens"]==6144 for q in captured),36)
        for request in captured:
            self.assertEqual(request["model"],providers.LUNA)
            text=request["messages"][0]["content"]
            self.assertNotRegex(text.lower(),"symptom|gold|cand_|case_id|test_[0-9]")
            payload=json.loads(text.split("\n",1)[1])
            if "query" in payload:
                self.assertEqual(request["max_completion_tokens"],2048)
                self.assertEqual(payload["public"],[{"pass":True}]*3)
            else:
                self.assertEqual(set(payload),{"contract","ddl","bounds"})
        evidence=pilot.read(self.out/"k1_results.json")
        ids=corpus.slot_ids("test",36)
        random.Random(20261222).shuffle(ids)
        self.assertEqual(evidence["run"]["order"],ids)
        self.assertEqual(evidence["run"]["leak_count"],0)
        self.assertEqual(evidence["run"]["spent_usd"],0)
        for t in evidence["tasks"]:
            order=[True,False]
            random.Random("20261222:"+t["id"]).shuffle(order)
            self.assertEqual([r["Y"] for r in t["rows"]],order)
            self.assertEqual(t["probe_audit"],[True]*3)
            folder=self.out/t["id"]
            for diag in [pilot.read(folder/"PR.json"), *pilot.read(folder/"J.json").values()]:
                self.assertTrue({"text","finish_reason","completion_tokens","reasoning_tokens"}<=diag.keys())
        files=["k1_summary.json","k1_summary.csv","k1_report.md"]
        before={name:(self.out/name).read_bytes() for name in [*files,"budget.json","k1_results.json"]}
        (self.out/ids[0]/"J.json").unlink()
        with patch.object(pilot,"mock_provider") as send:
            __main__.main(args+["--resume"])
            send.return_value.assert_not_called()
        self.assertTrue((self.out/ids[0]/"J.json").is_file())
        self.assertTrue(all((self.out/name).read_bytes()==value for name,value in before.items()))
        replay=self.root/"replay"
        analysis.reproduce(self.out,replay)
        self.assertTrue(all((replay/name).read_bytes()==before[name] for name in files))
        ledger.write_text("{}")
        with self.assertRaisesRegex(ValueError,"manifest content"):
            __main__.main(args+["--resume"])
