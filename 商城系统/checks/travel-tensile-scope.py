"""A travel bag's dimensions and carrying capacity cannot prove tensile strength."""

import json
from pathlib import Path
import sys
import time
from urllib.request import Request, urlopen


def consult(origin, sku, question):
    body = json.dumps(dict(sku=sku, quantity=1, question=question, history=[], catalogue_context=None))
    request = Request(origin + "/api/store/consult", body.encode(), {"Content-Type": "application/json"})
    for _ in range(75):
        with urlopen(request, timeout=90) as response:
            reply = json.load(response)
        if not reply.get("model_preparing"):
            return reply
        time.sleep(1)
    raise TimeoutError("Local field ranker still preparing")


def verify():
    origin = sys.argv[1].rstrip("/")
    sku = "RETAIL-kikkerland-45582170652729"
    questions = (
        "外头尺寸我知道了，想核对袋子承受拉力到多少公斤会破。",
        "长宽都记下了。硬拽这个袋子到多少牛顿会断？",
        "标示抗拉强度是多少？",
    )
    for question in questions:
        reply = consult(origin, sku, question)
        assert reply["mode"] == "clarify" and "未列出抗拉强度" in reply["message"], reply
        assert not reply.get("recommendation") and not reply.get("qualification"), reply
        assert "外部尺寸" in reply["fields"], reply
    controls = (
        ("外部尺寸是多少？", "外部尺寸"),
        ("抗拉强度我先不问，外部尺寸是多少？", "外部尺寸"),
        ("装完衣服后是怎么把空气弄掉的？", "收纳方式"),
    )
    for question, expected in controls:
        reply = consult(origin, sku, question)
        assert reply.get("recommendation", {}).get("fields", [])[:1] == [expected], (question, reply)

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "work/v169-recovery"))
    from travel_consult import boundary

    row = {
        "travel_evidence": ("外部尺寸",),
        "fields": {"外部尺寸": {}, "承重": {}, "破断载荷": {}},
    }
    reply = boundary([row], "已知承重，我要核对破断载荷。")
    assert reply["recommendation"]["fields"] == ["破断载荷"], reply
    print(f"{len(questions) + len(controls) + 1} tensile, dimensions, and usage controls passed")


if __name__ == "__main__":
    verify()
