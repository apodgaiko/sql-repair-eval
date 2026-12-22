import io
import json
import logging
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

from sql_repair_eval import providers as p
from sql_repair_eval.keys import read_key, SafeFormatter


def response(text="SELECT 1", model=p.LUNA, finish="stop"):
    return dict(text=text, model=model, finish_reason=finish,
                usage=dict(prompt_tokens=100, completion_tokens=10,
                           prompt_tokens_details={"cached_tokens": 5},
                           completion_tokens_details={"reasoning_tokens": 6}))


class TestGuard(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name)/"ledger"
        self.sent = []

    def send(self, body):
        self.sent.append(json.loads(body))
        return response(model=self.sent[-1]["model"])

    def test_oversized(self):
        guard = p.BudgetGuard(self.path, self.send)
        for i, stage in enumerate(("turn1", "turn2", "turn3")):
            with self.assertRaises(p.InputBoundError):
                guard.call(str(i), p.LUNA, stage, ["é" * (3600 + 1024*i)])
        self.assertFalse(self.path.exists())
        self.assertFalse(self.sent)

    def test_hard_cap(self):
        guard = p.BudgetGuard(self.path, self.send)
        self.assertEqual(guard.cap, 56000000)
        guard.call("test", p.TERRA, "turn3", [])
        ledger = json.loads(self.path.read_bytes())
        ledger["calls"]["test"]["cost"] = p.CAP - 18431
        self.path.write_text(json.dumps(ledger))
        with self.assertRaisesRegex(p.Stop, "budget"):
            guard.call("new", p.LUNA, "turn1", [])
        self.assertEqual(len(self.sent), 1)

    def test_terms(self):
        guard = p.BudgetGuard(self.path, self.send)
        guard.call("test", p.TERRA, "turn3", [])
        ledger = json.loads(self.path.read_bytes())
        self.assertEqual(ledger["calls"]["test"]["cost"], 1500)
        ledger["rates"][p.LUNA][0] = 0
        self.path.write_text(json.dumps(ledger))
        with self.assertRaisesRegex(p.Stop, "terms"):
            guard.call("next", p.LUNA, "turn1", [])

    def test_pending(self):
        for i, update in enumerate([{"usage": None}, {"model": "unknown"}, {"rates": [0,0]},
                                    {"service_tier":"priority"}, {"usage":dict(prompt_tokens=5,completion_tokens=2049)}]):
            path = self.path.with_name(str(i))
            guard = p.BudgetGuard(path, lambda body: self.send(body) | update)
            with self.assertRaises(p.Stop):
                guard.call("a", p.LUNA, "turn1", [])
            with self.assertRaisesRegex(p.Stop, "unresolved"):
                p.BudgetGuard(path, self.send).call("b", p.LUNA, "turn1", [])
            self.assertEqual(json.loads(path.read_bytes())["calls"]["a"]["cost"],18432)
        self.assertEqual(len(self.sent),5)

    def test_concurrent_resume(self):
        def call(_):
            return p.BudgetGuard(self.path, self.send).call("id", p.LUNA, "judge", [])
        with ThreadPoolExecutor(4) as executor:
            results = list(executor.map(call, range(8)))
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(results[0]["reasoning_tokens"],6)
        self.assertEqual(results[0]["cached_tokens"],5)
        request = self.sent[0]
        self.assertEqual(request["max_completion_tokens"],2048)
        self.assertEqual(request["service_tier"],"default")
        self.assertTrue(request["stream_options"]["include_usage"])
        self.assertFalse({"temperature", "seed"} & request.keys())
        with self.assertRaises(p.Stop):
            p.BudgetGuard(self.path,self.send).call("id",p.LUNA,"judge",["changed"])

    def test_stream(self):
        def chunk(choices, usage=None):
            return b"data: "+json.dumps(dict(model=p.LUNA, choices=choices,usage=usage)).encode()
        lines = [chunk([dict(index=0, delta=dict(content="SELECT 1"), finish_reason="stop")]),
                 b"", chunk([],response()["usage"]), b"data: [DONE]"]
        self.assertEqual(p.sse(lines,p.LUNA),response() | {"service_tier": None})
        with self.assertRaises(p.Stop):
            p.sse(lines[:-1],p.LUNA)
        with self.assertRaises(p.Stop):
            p.NoRedirect().redirect_request(None)

    def test_key(self):
        key = "private-canary"
        self.path.write_text(key + "\n")
        self.path.chmod(0o600)
        self.assertEqual(read_key(self.path),key)
        self.path.chmod(0o644)
        with self.assertRaises(PermissionError):
            read_key(self.path)
        self.path.chmod(0o600)
        for value in ("", "hello\r", "é", "bad key", "abc\ndef"):
            self.path.write_text(value)
            with self.assertRaises(ValueError):
                read_key(self.path)
        self.path.parent.chmod(0o755)
        with self.assertRaises(PermissionError):
            read_key(self.path)

    def test_scrub(self):
        key = "private-canary"
        stream = io.StringIO()
        handler = logging.StreamHandler(stream)
        handler.setFormatter(SafeFormatter(key))
        logger = logging.Logger("test")
        logger.addHandler(handler)
        def fail(body):
            self.sent.append(body)
            raise RuntimeError(key)
        guard = p.BudgetGuard(self.path, fail)
        for _ in range(2):
            try:
                guard.call("a",p.LUNA,"turn1",[])
            except p.Stop as e:
                self.assertNotIn(key,str(e))
                logger.exception("bad %s",key)
        self.assertEqual(len(self.sent),1)
        self.assertNotIn(key,stream.getvalue()+self.path.read_text())

    def test_secondary(self):
        for name in ("claude-opus-5-5","claude-fable-5-2","antigravity/claude-haiku-5-5"):
            with self.assertRaises(p.Stop):
                p.claude_cli(name)
        with self.assertRaises(p.Stop):
            p.claude_cli("claude-haiku-5-5", today=date(2027,1,6))
