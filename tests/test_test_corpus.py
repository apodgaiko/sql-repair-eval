import hashlib
import json
import unittest
from collections import Counter
from pathlib import Path

from sql_repair_eval import corpus, graders, k1, loop, manifest, pilot, providers, references, sandbox


class HeldOutCorpus(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tasks, cls.digest = corpus.load_with_digest("test")

    def legal(self, slot, **tables):
        task = self.tasks[slot-1][0]
        empty = {name: [] for name in task.public[0]["tables"]}
        return task.legal(empty | tables)

    def test_manifest_and_sanitized_spend(self):
        path = Path("manifest.json")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        manifest.verify_k1(path, digest, corpus.DATA.with_name("test.json"), self.digest, 48)
        files = pilot.read(path)["files"]
        folder = Path("ledgers")
        self.assertEqual(set(files["dev_ledger"]), {str(p) for p in folder.glob("*.json")})
        self.assertEqual(len(files["dev_ledger"]), 5)
        self.assertEqual(pilot.scan(folder, ""), 0)
        for p in folder.glob("*.json"):
            self.assertNotRegex(p.read_text(), r'(?i)sk-|/(?:tmp|Users)/|"(text|messages|prompt|result|content)"')
        totals = []
        for name in ("smoke_ledger", "dev_budget", "dev_r_budget"):
            ledger = pilot.read(folder/(name+".json"))
            costs = []
            for call in ledger["calls"].values():
                a, b = ledger["rates"][call["model"]]
                cost = a*call["input_tokens"] + b*call["completion_tokens"]
                self.assertEqual(call["cost"], cost)
                costs.append(cost)
            totals.append(sum(costs))
        self.assertEqual(totals, [890, 503660, 949087])
        self.assertEqual(sum(totals)+48*75776, 5090885)

    def test_frame_references_and_blind_payloads(self):
        self.assertTrue(corpus.DATA.with_name("test.json").read_bytes().isascii())
        self.assertEqual(len(self.tasks), 48)
        families = Counter()
        for i, (task, r) in enumerate(self.tasks):
            with self.subTest(task=task.name):
                self.assertEqual(task.name, f"test_{i+1:02}")
                self.assertEqual(r["stratum"], corpus.FAMILIES[i % 6])
                families[r["stratum"]] += 1
                self.assertIs(type(task.ordered), bool)
                self.assertTrue(all(set(c) == {"tables", "expected"} for c in task.public))
                payloads = [loop.initial_prompt(task)]
                self.assertLessEqual(corpus.prompt_sizes(task, r["gold_sql"])["turn1"], 3000)
                probe = graders.probe_messages(task)
                payloads.append(probe[0]["content"])
                self.assertLessEqual(len(providers.request_body(providers.LUNA, probe, 6144)), 2500)
                for field in ("gold_sql", "symptom_sql"):
                    query = k1.canonicalize_sql(r[field])
                    self.assertEqual(query, k1.canonicalize_sql(query))
                    self.assertNotRegex(query, r"--|/\*")
                    self.assertIsNone(k1.FORBIDDEN.search(query))
                    judge = graders.judge_messages(task, query, k1.public_results(task))
                    payloads.append(judge[0]["content"])
                    self.assertLessEqual(len(providers.request_body(providers.LUNA, judge, 2048)), 2800)
                for message in payloads:
                    self.assertNotRegex(message, r'"(?:case_id|clause_ids|symptom_mechanism|task_id)"')
                inputs = set()
                for case in r["public_cases"] + r["hidden_cases"]:
                    tables = case["tables"]
                    self.assertTrue(task.legal(tables), case["case_id"])
                    ref = references.compute(task.name, tables)
                    self.assertTrue(sandbox.equal(ref, case["expected"], task.ordered))
                    for rows in [*tables.values(), case["expected"]]:
                        self.assertFalse(any(type(x) is bool for row in rows for x in row))
                    inputs.add(json.dumps({k: sorted(v, key=repr) for k, v in tables.items()},
                                          sort_keys=True))
                self.assertEqual(len(inputs), 27)
        self.assertEqual(families, dict.fromkeys(corpus.FAMILIES, 8))

    def test_text_enums_and_exact_types(self):
        for state in ("ok", "fail", "OK", "unknown", True, False, 1, None, []):
            self.assertEqual(self.legal(25, fleet=[[1, 2]], runs=[[1, 1, 2, 3, state]]),
                             state in ("ok", "fail"))
        for cell in (True, False, "1", "ok", 1.0, None):
            self.assertFalse(self.legal(25, fleet=[[cell, 2]]))
        self.assertTrue(self.legal(2, merchants=[[1]], events=[[1, 0, 0, 0, "capture", 10]]))
        self.assertFalse(self.legal(2, merchants=[[1]], events=[[1, 0, 0, 0, "voided", 10]]))

    def test_disjoint_intervals(self):
        for slot, table in [(3, "tax"), (9, "schedule"), (15, "rollout"), (15, "user_overrides")]:
            with self.subTest(slot=slot, table=table):
                rows = [[1, 0, 10, 1], [1, 5, 5, 1]]
                self.assertTrue(self.legal(slot, **{table: rows}))
                for end in (4, 6):
                    rows[1][2] = end
                    self.assertFalse(self.legal(slot, **{table: rows}))
                rows[1][1:3] = [10, 12]
                self.assertTrue(self.legal(slot, **{table: rows}))
        for slot, table in [(15, "membership"), (27, "rates")]:
            with self.subTest(slot=slot):
                # Column 3 carries the revision. Column 4 decreases as revision increases.
                rows = [[1, 0, 10, 1, 70], [1, 5, 8, 1, 90], [1, 5, 5, 2, 2]]
                self.assertTrue(self.legal(slot, **{table: rows}))
                rows.pop()
                self.assertFalse(self.legal(slot, **{table: rows}))
                rows.append([1, 5, 5, 2, 2])
                rows[1][2] = 4
                self.assertFalse(self.legal(slot, **{table: rows}))

    def test_split_caps(self):
        configs = {
            4: ("clusters", [1, 1, 0], [1, 1, 0, 2]),
            10: ("services", [], [1, 0, 2]),
            16: ("services", [1, 2], [1, 0, 2]),
            22: ("services", [1], [1, 0, 2]),
            28: ("parents", [], [1, 1, 0, 2]),
            34: ("parents", ["active_active"], [1, 1, 0, 2]),
            40: ("parents", [1], [1, 1, 0, 2]),
            46: ("parents", [1], [1, 1, 0, 2]),
        }
        for slot, (name, extra, span) in configs.items():
            with self.subTest(slot=slot):
                child, cap = ("outages", 12) if slot <= 24 else ("spans", 16)
                tables = {name: [[i]+extra for i in range(1, 5)], child: [span]*cap}
                self.assertTrue(self.legal(slot, **tables))
                self.assertFalse(self.legal(slot, **(tables | {child: [span]*(cap+1)})))
                tables[name].append([5]+extra)
                self.assertFalse(self.legal(slot, **tables))

    def test_wave_a_boundaries(self):
        for slot, table, width in [(3, "sale", 5), (9, "incident", 3), (15, "event", 4), (21, "usage", 5)]:
            rows = [[1, i]+[0]*(width-2) for i in range(21)]
            self.assertTrue(self.legal(slot, **{table: rows[:20]}))
            self.assertFalse(self.legal(slot, **{table: rows}))
        self.assertTrue(self.legal(4, clusters=[[1, 8, 8, 0]], outages=[[1, 8, 0, 240]]))
        self.assertFalse(self.legal(4, clusters=[[1, 1, 2, 0]]))
        self.assertFalse(self.legal(4, clusters=[[1, 1, 1, 0]], maintenance=[[1, 2, 0, 1]]))
        self.assertFalse(self.legal(9, schedule=[[1, 0, 1, 0]]))
        self.assertFalse(self.legal(9, override=[[1, 2, 0, 1, 2, 0]]))
        self.assertTrue(self.legal(9, override=[[1, 2, 0, 1, 2, 99999]]))
        for duration in (0, 1, 240, 241):
            self.assertEqual(self.legal(22, services=[[1, duration]]), 1 <= duration <= 240)
        self.assertTrue(self.legal(16, services=[[1, 2, 3]], outages=[[3, 0, 5]]))

    def test_wave_b_boundaries(self):
        self.assertTrue(self.legal(29, carts=[[1, 2]], items=[[1, 3, 1, 9999, 1]]))
        self.assertTrue(self.legal(31, models=[[1, 0, 2]],
                                   saves=[[1, 1, 0, 0, 1, 0, 0], [1, 1, 9999, 0, 2, 0, 0]]))
        for bps in (10000, 10001):
            self.assertEqual(self.legal(33, plans=[[1, 0, 1, bps, 1, 0]]), bps == 10000)
            self.assertEqual(self.legal(35, terms=[[1, 0, bps]]), bps == 10000)
            self.assertEqual(self.legal(47, plans=[[1, 1, 2]], outages=[[1, 1, 1, bps]]), bps == 10000)
        self.assertTrue(self.legal(39, post=[[1, 0, 1, 10, 1], [1, 5, 1, 8, 1]]))
        self.assertFalse(self.legal(39, post=[[1, 5, 1, 4, 1]]))
        self.assertTrue(self.legal(27, parcels=[[1, 1, 5, 10, 0]]))
        self.assertFalse(self.legal(27, parcels=[[1, 1, 10, 5, 9]]))
        self.assertFalse(self.legal(26, people=[[1]],
                                    mail=[[1, 1, 1, 1, 0, 2, "delivered"], [1, 1, 2, 1, 1, 2, "hard_bounce"]]))
        self.assertFalse(self.legal(41, accounts=[[1]],
                                    trades=[[1, 1, 2, 0, 1, 2], [1, 1, 1, 1, 1, 2]]))
        self.assertFalse(self.legal(47, plans=[[1, 2, 1]], waivers=[[1, 3, 1]]))
