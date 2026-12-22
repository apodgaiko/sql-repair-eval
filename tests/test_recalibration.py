import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sql_repair_eval import analysis, corpus, graders, loop, pilot, providers
from tests.test_providers import response
from tests.test_study import case, task, GOOD, HIDDEN


class Recalibration(unittest.TestCase):
    def test_wave_one_unchanged(self):
        digest = hashlib.sha256(corpus.DATA.read_bytes()).hexdigest()
        self.assertEqual(digest, "a7a23e1f3713a33d3468ac75d1662897496fb627658ee946513d89496c2be4cd")

    def test_worst_case(self):
        self.assertEqual(providers.BOUNDS, {
            "turn1": (8192, 2048), "turn2": (10240, 2048), "turn3": (12288, 2048),
            "probe": (8192, 4096), "probe_k1": (8192, 6144), "judge": (8192, 2048)})

        def cost(model, stage):
            a, b = providers.RATES[model]
            inp, out = providers.BOUNDS[stage]
            return a*inp + b*out

        turns = ("turn1", "turn2", "turn3")
        luna = sum(cost(providers.LUNA, stage) for stage in turns)
        terra = sum(cost(providers.TERRA, stage) for stage in turns)
        probe = cost(providers.LUNA, "probe")
        judges = 4*cost(providers.LUNA, "judge")
        self.assertEqual((luna, terra, probe, judges), (61440, 614400, 28672, 73728))
        per_task = 3*luna + terra + probe + judges
        self.assertEqual(per_task, 901120)
        self.assertEqual(12*per_task, 10813440)
        self.assertEqual(48*per_task, 43253760)
        total = (12+48)*per_task + 890 + 503660
        self.assertEqual(total, 54571750)
        self.assertEqual(providers.CAP - total, 1428250)

    def test_partial_validation(self):
        wrong = dict(case(2), expected=[[90]])
        cases = [case(1), case(31), wrong]
        frozen = graders.validate(task(), response(json.dumps(cases)))
        self.assertTrue(frozen["usable"])
        self.assertEqual(frozen["cases"], [case(1), wrong])
        self.assertEqual(frozen["rejected_cases"], [{"index": 2, "reason": "illegal input"}])
        self.assertEqual(graders.audit(task(), frozen, lambda t: t["events"]), [True, False])
        self.assertFalse(graders.passed(graders.check(task(), GOOD, frozen["cases"])))
        self.assertEqual(frozen["cases"], [case(1), wrong])

    def test_rejected_siblings(self):
        cases = [case(True), dict(case(2), expected=[[1, 2]]), case(3)]
        with patch.object(graders.sandbox, "run", return_value={"error": "resource"}):
            frozen = graders.validate(task(), response(json.dumps(cases)))
        self.assertFalse(frozen["usable"])
        self.assertEqual(frozen["cases"], [])
        self.assertEqual(frozen["rejected_cases"], [
            {"index": 1, "reason": "bool cell"},
            {"index": 2, "reason": "bad expected shape"},
            {"index": 3, "reason": "sandbox error (resource)"}])
        self.assertFalse(graders.validate(task(), response("[", finish="length"))["usable"])

    def test_private_checkpoints(self):
        proposal = json.dumps([case(1), case(31), dict(case(2), expected=[[90]])])

        def send(body):
            request = json.loads(body)
            prompt = request["messages"][0]["content"]
            if prompt.startswith("Return a JSON"):
                self.assertIn("2–6 rows per table", prompt)
                self.assertEqual(request["max_completion_tokens"], 4096)
                return response(proposal)
            if prompt.startswith("Does"):
                self.assertEqual(request["max_completion_tokens"], 2048)
                return response("", finish="length")
            return response(GOOD if request["model"] == providers.TERRA else "SELECT 0",
                            request["model"])

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            guard = providers.BudgetGuard(root/"ledger.json", send)
            rows = loop.pool(task(), pilot.MODELS, guard, root, HIDDEN)
            self.assertTrue(rows[-1]["Y"])
            self.assertFalse(rows[-1]["P"])
            self.assertFalse(rows[-1]["judge_valid"])
            self.assertTrue(rows[-1]["J"])
            frozen = pilot.read(root/"dev_01/PR.json")
            self.assertEqual(frozen["text"], proposal)
            self.assertEqual(frozen["finish_reason"], "stop")
            self.assertEqual(frozen["reasoning_tokens"], 6)
            self.assertEqual(frozen["completion_tokens"], 10)
            self.assertTrue(frozen["usable"])
            for index in range(4):
                slot = pilot.read(root/f"dev_01/{index}.json")
                self.assertEqual(slot[-1]["judge"], {
                    "finish_reason": "length", "reasoning_tokens": 6, "completion_tokens": 10})
            self.assertEqual(pilot.scan(root, ""), 0)

    def test_truncated_probe_redaction_and_fallback(self):
        canary = "sk-" + "example"*4
        def send(body):
            request = json.loads(body)
            prompt = request["messages"][0]["content"]
            if prompt.startswith("Return a JSON"):
                return response("[" + canary, finish="length")
            if prompt.startswith("Does"):
                return response("PASS")
            return response("SELECT 1", request["model"])

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            guard = providers.BudgetGuard(root/"budget.json", send)
            rows = loop.pool(task(), pilot.MODELS, guard, root, HIDDEN)
            frozen = pilot.read(root/"dev_01/PR.json")
            self.assertEqual(frozen["text"], "[[redacted]")
            self.assertEqual(frozen["finish_reason"], "length")
            self.assertFalse(frozen["usable"])
            self.assertTrue(all(row["V"] and row["P"] and not row["usable"] for row in rows))
            self.assertEqual(pilot.scan(root, canary), 0)


class RecalibrationSplit(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.path = corpus.DATA.with_name("dev_r.json")
        self.out = self.root/"run"
        self.argv = ["run", "--split", "dev_r", "--offline", "--out", str(self.out),
                     "--concurrency", "2"]

    def test_missing_or_invalid(self):
        records = pilot.read(self.path)
        temporary = self.root/"dev_r.json"
        with patch.object(corpus, "DATA", self.root/"dev.json"):
            with self.assertRaisesRegex(FileNotFoundError, "dev_r.json"):
                pilot.main(self.argv)
            records[0]["stratum"] = "wrong"
            temporary.write_text(json.dumps(records))
            with self.assertRaisesRegex(ValueError, "digest mismatch"):
                pilot.main(self.argv)
            with patch.object(corpus, "DEV_R_DIGEST", hashlib.sha256(temporary.read_bytes()).hexdigest()):
                with self.assertRaisesRegex(ValueError, "slot"):
                    pilot.main(self.argv)
            records[0]["stratum"] = corpus.FAMILIES[0]
            records[0]["issue"] = "hidden"
            temporary.write_text(json.dumps(records))
            with patch.object(corpus, "DEV_R_DIGEST", hashlib.sha256(temporary.read_bytes()).hexdigest()):
                with self.assertRaisesRegex(ValueError, "hint"):
                    pilot.main(self.argv)
        self.assertFalse(self.out.exists())

    def test_replay(self):
        tasks = corpus.load("dev_r")
        for i, (view, record) in enumerate(tasks, 1):
            self.assertEqual(view.name, f"dev_r{i:02}")
            self.assertEqual(record["stratum"], corpus.FAMILIES[(i-1)%6])
            self.assertTrue(all(set(c) == {"tables", "expected"} for c in view.public))
        pilot.main(self.argv)
        ledger = (self.out/"budget.json").read_bytes()
        self.assertEqual(json.loads(ledger)["cap"], 11000000)
        self.assertEqual(len(json.loads(ledger)["calls"]), 120)
        with patch.object(pilot, "mock_provider") as provider:
            pilot.main(self.argv+["--resume"])
            provider.return_value.assert_not_called()
        self.assertEqual(ledger, (self.out/"budget.json").read_bytes())
        summary = pilot.read(self.out/"summary.json")
        self.assertEqual(summary["run"]["split"], "dev_r")
        self.assertEqual(summary["run"]["corpus"], hashlib.sha256(self.path.read_bytes()).hexdigest())
        self.assertEqual(summary["run"]["prior_dev_usd"], .0503660)
        self.assertEqual(summary["run"]["leak_count"], 0)
        self.assertEqual(len(summary["gates"]), 9)
        self.assertIn("dev_r", (self.out/"report.md").read_text())
        replay = self.root/"replay"
        analysis.reproduce(self.out/"results.json", replay)
        for file in ("summary.json", "summary.csv", "report.md"):
            self.assertEqual((self.out/file).read_bytes(), (replay/file).read_bytes())
        for file in ("results.json", "summary.json", "summary.csv", "report.md"):
            for field in ("finish_reason", "reasoning_tokens", "completion_tokens", '"text"'):
                self.assertNotIn(field, (self.out/file).read_text())
        identity = pilot.read(self.out/"run.json")
        identity["corpus"] = "changed"
        (self.out/"run.json").write_text(json.dumps(identity))
        with self.assertRaisesRegex(ValueError, "identity"):
            pilot.main(self.argv+["--resume"])
