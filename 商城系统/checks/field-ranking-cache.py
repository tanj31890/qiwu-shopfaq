"""Verify model generation, input isolation and response parity at the field-ranker boundary."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
from threading import Barrier, Lock
import time
from urllib.request import Request, urlopen

WORK = Path(__file__).resolve().parents[1] / "work"
sys.path[:0] = [str(WORK / "v169-model"), str(WORK / "v169-recovery")]
import field_suggestions as real_model
from field_ranking_cache import FieldRankingCache


class Probe:
    """Use the pinned model's input renderer and count calls to an isolated test scorer."""
    ROLES = real_model.ROLES
    model_inputs = staticmethod(real_model.model_inputs)
    BASE_ENV = real_model.BASE_ENV
    MANIFEST_ENV = real_model.MANIFEST_ENV
    PIN_ENV = real_model.PIN_ENV

    def __init__(self):
        self._ranker = object()
        self._preparing = False
        self.enabled = True
        self.mode = "model"
        self.calls = 0
        self.counter = Lock()
        self.delay = 0

    def status(self):
        return {"enabled": self.enabled, "model": "isolated-v169"}

    def suggest(self, rows, body, **_):
        with self.counter:
            self.calls += 1
        time.sleep(self.delay)
        fields = list(rows[0]["fields"])
        if self.mode == "error":
            raise ValueError("test scorer failed")
        if self.mode == "incomplete":
            return dict(mode="model", fields=fields[:1])
        if self._preparing:
            return dict(mode="directory", fields=fields, model_preparing=True)
        if not self.enabled or self.mode == "directory":
            return dict(mode="directory", fields=fields)
        if self._ranker is None:
            self._ranker = object()
        if self.mode == "unresolved":
            return dict(mode="directory", fields=fields, field_scope_unresolved=True)
        return dict(mode="model", fields=fields)


def isolate():
    probe = Probe()
    cache = FieldRankingCache(probe, capacity=2)
    body = dict(product="款式", condition="当前规格", question="哪个牌子出的？")
    row = dict(id="SKU-A", status="active", product="款式", condition="当前规格", source="商品页",
               fields={"品牌": {"value": "品牌甲"}, "品牌货号": {"value": "001"}}, roles={})
    def run(item=row, request=body, **kwargs):
        return cache.suggest([item], request, **kwargs)

    original = run()
    original["fields"].clear()
    assert run()["fields"] == ["品牌", "品牌货号"] and probe.calls == 1
    run({**row, "fields": {"品牌": {"value": "品牌乙"}, "品牌货号": {"value": "002"}}, "stock": 0, "price_cents": 999})
    assert probe.calls == 1  # Neither values nor changing offers are stored.
    for input_change in (
        lambda: run({**row, "id": "SKU-B"}),
        lambda: run({**row, "roles": {"品牌": ("新角色", "问制造者", "公开资料")}}),
        lambda: run({**row, "fields": {**row["fields"], "容量": {}}}),
        lambda: run(request={**body, "question": "想核对制造商。"}),
        lambda: run(history=("之前问的是哪个货号？",)),
        lambda: run(acceptance=(-5.0, 1.5)),
        lambda: run(verify_relevance=True),
        lambda: run(scoped_field="品牌"),
    ):
        before = probe.calls
        input_change()
        input_change()
        assert probe.calls == before + 1
    assert len(cache.entries) == 2 and all(len(key) == 32 for key in cache.entries)
    before = probe.calls
    run()
    assert probe.calls == before + 1  # The original LRU entry was evicted.
    for mode in ("directory", "incomplete", "error"):
        probe.mode = mode
        probe._ranker = object()
        before = probe.calls
        for _ in range(2):
            try:
                run()
            except ValueError:
                assert mode == "error"
        assert probe.calls == before + 2 and not cache.entries and not cache.pending
    probe.mode = "model"
    probe._ranker = None
    before = probe.calls
    run()
    run()
    assert probe.calls == before + 1  # A successful lazy initialization is reusable.
    for flag in ("_preparing", "enabled"):
        setattr(probe, flag, flag == "_preparing")
        assert run()["mode"] == "directory" and not cache.entries
        setattr(probe, flag, flag == "enabled")
        assert run()["mode"] == "model"
    probe._ranker = object()
    probe.delay = 0.04
    barrier = Barrier(6)
    before = probe.calls
    def simultaneous(_):
        barrier.wait()
        return run()
    with ThreadPoolExecutor(max_workers=6) as workers:
        results = list(workers.map(simultaneous, range(6)))
    assert all(r == results[0] for r in results) and probe.calls == before + 1 and not cache.pending
    probe.mode = "unresolved"
    probe._ranker = object()
    before = probe.calls
    with ThreadPoolExecutor(max_workers=6) as workers:
        missing = list(workers.map(simultaneous, range(6)))
    assert probe.calls == before + 1 and all(r.get("field_scope_unresolved") is True for r in missing)
    missing[0]["fields"].clear()
    assert run()["fields"] == ["品牌", "品牌货号"]
    # Recheck when the document scope changes or the model receives new dialogue context.
    run({**row, "fields": {**row["fields"], "容量": {}}})
    run(history=("我改问当前的品牌。",))
    assert probe.calls == before + 3
    print("Isolated checks passed for live values, inputs, history, roles, SKU, acceptance, LRU, failures, model lifecycle and concurrent misses")


def measure(origin, question, *, sku="RETAIL-pentel-45346444083247", unresolved=False):
    data = dict(sku=sku, quantity=1, question=question, history=[], catalogue_context=None)
    req = Request(origin.rstrip("/") + "/api/store/consult", json.dumps(data).encode(), {"Content-Type": "application/json"})
    def once():
        start = time.perf_counter()
        with urlopen(req, timeout=90) as response:
            answer = json.load(response)
        return answer, round(1000 * (time.perf_counter() - start), 1)
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        first, first_ms = once()
        if (first.get("field_scope_unresolved") is True if unresolved
                else first.get("recommendation", {}).get("basis") == "model"):
            break
        time.sleep(1)
    else:
        raise AssertionError("Configured model did not produce the expected field")
    if unresolved:
        assert first["mode"] == "directory" and not first.get("recommendation")
    else:
        assert "0.5 mm" in first["qualification"] and first["recommendation"]["fields"] == ["铅芯直径"]
    times = [first_ms]
    for _ in range(4):
        result, elapsed = once()
        assert result == first
        times.append(elapsed)
    print("Trained model", "unresolved" if unresolved else "ranked", "identical responses, milliseconds:", times)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin", nargs="?")
    parser.add_argument("--question", default="请问这包红色铅芯是多粗的？")
    options = parser.parse_args()
    isolate()
    if options.origin:
        measure(options.origin, options.question)
        measure(options.origin, "掰开以后夹心是软的还是脆的？", sku="SIM-PLUS-031", unresolved=True)
