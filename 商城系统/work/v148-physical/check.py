"""Check that the v148 visual guide does not consume other source authorities."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
sys.path[:0] = [str(WORK/"v144-state-http"), str(WORK/"v133-astra-compiled-source-runtime/shopfaq")]
from physical import guide


class Commerce:
    def _public_catalogue_response(self, part):
        return part


CASES = (
    ("visual_presence", "我眼前这台机子的铭牌还在不在？", True),
    ("clear_lettering", "我手上的这只箱子，标签清不清楚？", True),
    ("actual_measurement", "我手边这把椅子实际测下来有多高？", False),
    ("document", "我手边的椅子，原厂手册上说这张贴纸还在吗？", False),
    ("order", "我的订单刚到，我手边这台机子的贴纸还在吗？", False),
    ("mixed", "我手边的椅子贴纸还在吗？另外这把椅子多重？", False),
    ("unmarked_comma_mixed", "我手边的椅子贴纸还在不在，座面宽度是多少？", False),
    ("hypothetical", "如果我眼前这台机子已经拿到了，铭牌还在吗？", False),
    ("no_observable_item", "这个型号出厂时标签还在不在？", False),
)


def main():
    result = []
    ordinary = {"action": "clarify"}
    for route in ("/api/chat", "/api/commerce/knowledge"):
        for name, utterance, expected in CASES:
            payload = ({"messages":[{"role":"user","content":utterance}]}
                       if route == "/api/chat" else {"question":utterance})
            response = guide(Commerce(), route, payload, ordinary)
            triggered = response is not ordinary
            assert triggered == expected, (route, name, triggered)
            if triggered:
                assert not response["parts"][0]["citations"]
            result.append(dict(route=route,case=name,triggered=triggered))
    (HERE/"boundary-check.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf8")
    print(f"{len(result)}/{len(result)}")


if __name__ == "__main__":
    main()
