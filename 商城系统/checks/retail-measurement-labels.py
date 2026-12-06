"""A qualitative catalogue label cannot supply a missing physical measurement."""
import json
from pathlib import Path
import sys
from urllib.request import Request, urlopen

RING = "RETAIL-gorjana-67988772520067"
SOCK = "RETAIL-darntough-45954557378746"


def request(origin, name, sku, **payload):
    call = Request(origin + "/api/store/" + name, json.dumps(dict(sku=sku, quantity=1, **payload)).encode(),
                   {"Content-Type": "application/json"})
    with urlopen(call, timeout=90) as response:
        return json.load(response)


def verify(origin):
    unsupported = (
        (RING, "我不是查戒号，要内孔从这边到那边的毫米数。", "未给出戒圈内径"),
        (RING, "戒圈内径多少毫米？", "未给出戒圈内径"),
        (SOCK, "从袜底到脚趾这面压着量，实物织层有几个毫米厚？", "未给出袜子织物的实测厚度"),
        (SOCK, "布层实测的厚度是多少？", "未给出袜子织物的实测厚度"),
    )
    for sku, question, note in unsupported:
        answer = request(origin, "consult", sku, question=question, history=[], catalogue_context=None)
        assert answer["mode"] == "clarify" and note in answer["message"] and not answer.get("recommendation"), answer
    for sku, field in ((RING, "尺寸"), (SOCK, "织物厚度")):
        claim = request(origin, "proof", sku, field=field)["claim"]
        assert claim["status"] == "answered" and claim["citations"] == [sku], claim

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "work/v169-recovery"))
    from retail_document_scope import unavailable_topic

    ring = dict(category="戒指", store={"source_url": "https://example.test/ring"}, fields={
        "内圈周长": {"value": "5.0 厘米", "unit": "code"},
        "戒圈内径": {"value": 16.2, "unit": "mm"},
    })
    first = "这个戒圈的内径是多少毫米？"
    assert "未给出戒圈内径" in unavailable_topic([ring], first, ["内圈周长"])
    assert unavailable_topic([ring], first, ring["fields"]) is None
    assert unavailable_topic([ring], "具体想查戒圈内侧是什么材质。", []) is None
    assert unavailable_topic([ring], "不用量内径，我只想核对金属。", []) is None

    sock = dict(category="日常袜", store={"source_url": "https://example.test/sock"}, fields={
        "织物厚度": {"value": "2.1 毫米", "unit": "code"},
    })
    assert unavailable_topic([sock], "织物的实测厚度是多少？", sock["fields"]) is None
    assert unavailable_topic([sock], "这个织物厚度具体是哪一档？", []) is None
    print("12 physical-measurement and qualitative-label checks passed", flush=True)


if __name__ == "__main__":
    verify(sys.argv[1].rstrip("/"))
