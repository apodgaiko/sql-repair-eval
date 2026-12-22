import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

from sql_repair_eval import analysis, graders, loop, manifest, providers as p
from sql_repair_eval.linter import lint
from tests.test_providers import response
from tests.test_sandbox import run
from tests.test_study import CASES, GOOD, HIDDEN, task


class ProviderReview(unittest.TestCase):
    def test_nullable_fields(self):
        chunk = dict(model=p.LUNA, choices=[dict(index=0, finish_reason="stop",
                     delta={"content": "SELECT 1"})], usage=response()["usage"],
                     service_tier=None, error=None)

        def stream(*chunks):
            return p.sse([b"data: "+json.dumps(c).encode() for c in chunks] +
                         [b"data: [DONE]"], p.LUNA)

        result = stream(chunk)
        self.assertIsNone(result["service_tier"])
        self.assertEqual(p.tokens(result | {"error": None}, p.LUNA, 8192, 128), 150)
        explicit = stream(dict(chunk, service_tier="default", choices=[], usage=None), chunk)
        self.assertEqual(explicit["service_tier"], "default")
        for bad in ({"service_tier": "priority"}, {"error": {"message": "bad"}}):
            with self.assertRaises(p.Stop):
                stream(chunk | bad)
            with self.assertRaises(p.Stop):
                p.tokens(result | bad, p.LUNA, 8192, 128)

    def test_failure_diagnostics(self):
        key = "test-private-canary"
        with tempfile.TemporaryDirectory() as directory, patch.object(
                p.urllib.request, "build_opener") as opener:
            opener.return_value.open.side_effect = OSError("transport " + key + "!" * 250)
            ledger = Path(directory)/"ledger"
            guard = p.BudgetGuard(ledger, p.openai(key))
            with self.assertRaisesRegex(p.Stop, r"stream failed \(OSError: transport \[redacted\]") as ctx:
                guard.call("one", p.LUNA, "turn1", [])
            self.assertIsNone(ctx.exception.__context__)
            self.assertNotIn(key, str(ctx.exception)+ledger.read_text())
            self.assertLess(len(str(ctx.exception)), 270)
            opener.return_value.open.assert_called_once()

    def test_smoke_reservation(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/"ledger"
            def send(body):
                self.assertEqual(json.loads(body)["max_completion_tokens"], 128)
                self.assertEqual(json.loads(path.read_bytes())["calls"]["a"]["cost"],184320)
                return response(model=p.TERRA)
            guard = p.BudgetGuard(path, send, cap=500000)
            for invalid in (0, True, 2049):
                with self.assertRaises(ValueError):
                    guard.call("a", p.TERRA, "turn1", [], max_completion_tokens=invalid)
            guard.call("a", p.TERRA, "turn1", [], max_completion_tokens=128)
            self.assertEqual(json.loads(path.read_bytes())["calls"]["a"]["cost"],1500)


class StudyReview(unittest.TestCase):
    def test_json_fences(self):
        text = json.dumps(CASES)
        guard = Mock()
        guard.call.return_value = response("```json\n"+text+"\n```")
        frozen = graders.probes(task(), guard)
        self.assertIn("Return raw JSON only, with no markdown fences or prose.",
                      guard.call.call_args.args[-1][0]["content"])
        self.assertTrue(frozen["normalized"])
        self.assertEqual(frozen["cases"], CASES)
        self.assertFalse(graders.validate(task(), response(text))["normalized"])
        self.assertTrue(graders.validate(task(), response("```\n"+text+"\n```"))["normalized"])
        self.assertFalse(graders.validate(task(), response("prose\n```json\n"+text+"\n```"))["cases"])

    def test_invalid_inputs(self):
        with patch.object(graders.sandbox, "run", return_value={"error":"resource"}) as execute:
            result = graders.validate(task(), response(json.dumps(CASES)))
            self.assertFalse(result["cases"])
            self.assertIn("resource",result["reason"])
            execute.reset_mock()
            result = graders.validate(replace(task(),legal=lambda _:True),
                                      response(json.dumps(CASES).replace("[[2]]", "[[true]]", 1)))
            self.assertEqual(result["rejected_cases"][0], {"index":1, "reason":"bool cell"})
            self.assertEqual(execute.call_count, 2)

    def test_judge_structure(self):
        guard = Mock()
        guard.call.return_value = response("FAIL")
        for public in ([], [{"pass":True}], [{"error":"semantic","got":[["a"*200]]}]*50):
            graders.judge(task(), "id", guard, "", public)
            instruction, data = guard.call.call_args.args[-1][0]["content"].split("\n", 1)
            self.assertIn("Return FAIL if the query is empty or missing.",instruction)
            bundle = json.loads(data)["public"]
            self.assertIsInstance(bundle, (list,dict))
            self.assertLessEqual(len(json.dumps(bundle)),1024)
            if len(public)<2:
                self.assertEqual(bundle,public)

    def test_acronyms(self):
        lint("bootstrap extrapolate uncached probes", (
            "NULL UTC ISO SQL ASC DESC NOT AND OR MIN MAX SUM AVG CSV USD SLA ID CTE DDL JSON.",))
        for hint in ("trap", "probe", "cached", "hidden", "historical_note"):
            with self.assertRaises(ValueError):
                lint(f"({hint}).")
        with self.assertRaises(ValueError):
            lint("ok",("IMPORTANT",))

    def test_comments(self):
        self.assertEqual(loop.parse("SUBMIT\n-- note\n  -- next\n"+GOOD+"; -- last;\n-- done"),
                         ("SUBMIT", GOOD+";", True))
        self.assertEqual(loop.parse("-- note\nSELECT '; -- x'; -- y")[1], "SELECT '; -- x';")
        with self.assertRaises(ValueError):
            loop.parse("SELECT 1; -- first\nSELECT 2")

    def test_functions(self):
        result = run("SELECT floor(1.5),ceil(1.1),ceiling(1.1),mod(5,2),"
                     "string_agg(x,',' ORDER BY x),concat('a','b'),concat_ws('-','a','b') FROM events")
        self.assertEqual(result["rows"], [(1.,2.,2.,1.,"1,2,2","ab","a-b")])
        for f in ("date","time","datetime","julianday","unixepoch","strftime","timediff"):
            self.assertEqual(run(f"SELECT {f}('now')")["error"], "syntax")

    def test_private_failure_class(self):
        failures = [{"error":"semantic","got":[["private"]]},
                    {"error":"resource","detail":"private"}]
        with patch.object(graders, "check", return_value=failures) as check:
            self.assertEqual(graders.oracle(task(), GOOD, [], HIDDEN), (False,None))
            check.assert_not_called()
            self.assertEqual(graders.oracle(task(), GOOD, [{"pass":True}], HIDDEN),
                             (False, "resource"))

    def test_manifest_integrity(self):
        with tempfile.TemporaryDirectory(dir=".") as directory:
            entry = Path(directory)/"fixture"
            entry.write_text("a")
            path = Path(directory)/"manifest"
            digest = manifest.freeze(path, {g:[entry] for g in manifest.GROUPS}, 48)
            self.assertTrue(manifest.verify(path, digest))
            entry.write_text("b")
            with self.assertRaisesRegex(ValueError, "content mismatch"):
                manifest.verify(path, digest)
            path.write_text("{}")
            with self.assertRaisesRegex(ValueError, "digest mismatch"):
                manifest.verify(path, digest)

    def test_uniform_usable(self):
        row = dict(sql=GOOD, V=True, Y=True, J=True, P=True)
        for other in (row, row | {"usable":False}):
            with self.assertRaisesRegex(ValueError, "usability"):
                analysis.analyze([dict(id="mock",family="f",rows=[row | {"usable":True},other])])
