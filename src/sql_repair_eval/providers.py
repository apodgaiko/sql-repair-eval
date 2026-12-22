"""One durable reservation per logical call. Units are tenths of a microdollar."""
import fcntl
import hashlib
import json
import os
import tempfile
import time
import urllib.request
from datetime import date
from pathlib import Path

from .keys import scrub

LUNA, TERRA = "gpt-6-luna", "gpt-6.1-terra"
RATES = {LUNA: [1, 5], TERRA: [10, 50]}
BOUNDS = {"turn1": (8192, 2048), "turn2": (10240, 2048), "turn3": (12288, 2048),
          "probe": (8192, 4096), "probe_k1": (8192, 6144), "judge": (8192, 2048)}
CAP = 56_000_000


class Stop(RuntimeError):
    pass


class InputBoundError(Stop):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise Stop("redirect refused")


def sse(lines, model):
    parts, finish, usage = [], None, None
    total = 0
    tier = None
    for line in lines:
        total += len(line)
        if total > 2**20:
            raise Stop("oversized stream")
        line = line.strip()
        if not line or line.startswith(b":"):
            continue
        if not line.startswith(b"data:"):
            raise Stop("bad stream")
        data = line[5:].strip()
        if data == b"[DONE]":
            return dict(text="".join(parts), finish_reason=finish, usage=usage, model=model,
                        service_tier=tier)
        chunk = json.loads(data)
        if (chunk["model"] != model or chunk.get("service_tier") not in (None, "default")
                or chunk.get("error")):
            raise Stop("unexpected model, error or tier")
        tier = chunk.get("service_tier") or tier
        if chunk.get("rates", RATES[model]) != RATES[model]:
            raise Stop("unexpected rates")
        if chunk.get("usage") is not None:
            if usage is not None:
                raise Stop("duplicate usage")
            usage = chunk["usage"]
        for choice in chunk["choices"]:
            if choice["index"] != 0 or finish:
                raise Stop("unexpected choice")
            parts.append(choice["delta"].get("content") or "")
            finish = choice.get("finish_reason")
    raise Stop("incomplete stream")


def openai(key):
    def send(body):
        try:
            req = urllib.request.Request("https://api.openai.com/v1/chat/completions", body,
                {"Authorization": "Bearer " + key, "Content-Type": "application/json"})
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
            with opener.open(req, timeout=90) as response:
                result = sse(response, json.loads(body)["model"])
            result["text"] = scrub(result["text"], key)
            return result
        except Exception as exc:
            reason = scrub(f"{type(exc).__name__}: {exc}", key)[:200]
        raise Stop(f"stream failed ({reason}), reconcile reservation")
    return send


def persist(path, obj):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(json.dumps(obj, allow_nan=False, sort_keys=True).encode())
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)
    fd = os.open(path.parent, os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def tokens(result, model, bound, limit):
    usage = result["usage"]
    inp, out = usage["prompt_tokens"], usage["completion_tokens"]
    cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0)
    reasoning = (usage.get("completion_tokens_details") or {}).get("reasoning_tokens", 0)
    if (result["model"] != model or result.get("service_tier") not in (None, "default")
            or result.get("error")
            or result.get("rates", RATES[model]) != RATES[model]
            or not isinstance(result["text"], str) or not result["finish_reason"]
            or any(type(n) is not int for n in (inp, out, cached, reasoning))
            or not (0 <= cached <= inp <= bound and inp > 0 and 0 <= reasoning <= out <= limit)
            or usage.get("total_tokens", inp+out) != inp+out):
        raise Stop("usage, rate or model mismatch")
    result.update(cached_tokens=cached, reasoning_tokens=reasoning)
    a, b = RATES[model]
    return a*inp + b*out


def request_body(model, messages, limit):
    return json.dumps(dict(model=model, messages=messages, service_tier="default",
            max_completion_tokens=limit, stream=True, stream_options={"include_usage": True}),
            ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()


class BudgetGuard:
    def __init__(self, path, send, cap=CAP):
        self.path, self.send = Path(path), send
        if type(cap) is not int or not 0 <= cap <= CAP:
            raise ValueError("invalid cap")
        self.cap = cap

    def call(self, identifier, model, stage, messages, *, max_completion_tokens=None):
        if not isinstance(identifier, str) or not identifier:
            raise ValueError("stable string call ID required")
        bound, ceiling = BOUNDS[stage]
        # A shorter smoke request still reserves the full study-stage ceiling.
        limit = ceiling if max_completion_tokens is None else max_completion_tokens
        if type(limit) is not int or not 0 < limit <= ceiling:
            raise ValueError("invalid output bound")
        if stage in ("probe", "probe_k1", "judge") and model != LUNA:
            raise Stop("blind grades require Luna")
        a, b = RATES[model]
        body = request_body(model, messages, limit)
        if len(body) + 1024 > bound:
            raise InputBoundError(stage)  # preflight, before any durable change
        digest = hashlib.sha256(stage.encode() + body).hexdigest()
        with self.path.with_name(self.path.name + ".lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            state = json.loads(self.path.read_bytes()) if self.path.exists() else {
                "rates": RATES, "calls": {}, "cap": self.cap}
            calls = state["calls"]
            if state["rates"] != RATES or state["cap"] != self.cap:
                raise Stop("ledger terms changed")
            if any("result" not in c for c in calls.values()):
                raise Stop("unresolved reservation")
            if identifier in calls:
                if calls[identifier]["hash"] != digest:
                    raise Stop("call identity conflict")
                return calls[identifier]["result"]
            cost = bound*a + ceiling*b
            if cost + sum(c["cost"] for c in calls.values()) > self.cap:
                raise Stop("budget exhausted")
            calls[identifier] = record = {"hash": digest, "cost": cost, "stage": stage, "model": model}
            persist(self.path, state)
            started = time.monotonic()
            try:
                result = self.send(body)
                result["latency_s"] = time.monotonic() - started
                actual = tokens(result, model, bound, limit)
                result["text"] = scrub(result["text"])
            except Stop as exc:
                reason = str(exc)
            except Exception:
                reason = "dispatch or accounting failed"
            else:
                record.update(result=result, cost=actual)
                persist(self.path, state)
                return result
            raise Stop(f"{reason}, reservation held")


def claude_cli(model, *, today=None):
    """Policy-only command builder. No secondary transport in the offline harness."""
    if model != "claude-haiku-5-5" or max(today or date.today(), date.today()) >= date(2027, 1, 6):
        raise Stop("secondary disabled")
    return ["claude", "--model", model, "--print"]
