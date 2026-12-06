"""Exercise direct catalogue measurements, exact comparisons, and missing evidence."""
import json
import sys
import time
from urllib.request import Request, urlopen

RAINCOAT = "SIM-PLUS-001"
RACK = "SIM-PLUS-003"
TROUGH = "SIM-PLUS-004"
RING = "SIM-PLUS-042"

READING = "SIM-PLUS-009"
BINDER = "SIM-PLUS-026"
BOAT = "SIM-PLUS-038"
CASES = [
    (RING, "开口款平放，戒圈内侧横过中间有多宽？", "18 毫米", "当前内圈直径"),
    (READING, "有没有能把书页摁住的夹子？", "未说明是否带有夹子", None),
    (BINDER, "一盒能数出几个夹子？", "4 枚", "固定夹数量"),
    (BINDER, "固定画页的夹片，原装一套能数出几枚？", "4 枚", "固定夹数量"),
    (BOAT, "开小船的灯要装哪种电池，几节？", "两节七号电池", "电池规格"),
    (RAINCOAT, "小孩这件从后颈到下摆多长？", "62 厘米", "衣身后中长"),
    (RAINCOAT, "帽兜可以拆下来吗？", "未说明帽兜能否拆卸", None),
    (RACK, "折起来靠墙之后的厚度超过8厘米吗？", "未超过 8 厘米", "折叠外厚"),
    (RACK, "合拢厚度小于78毫米吗？", "达到或超过 78 毫米", "折叠外厚"),
    (RACK, "晾一条宽0.53米的巾，单翼杆能平摊搭下吗？", "余量为 1 厘米", "单翼杆有效长"),
    (RACK, "单侧杆够平铺宽半米的手巾吗？", "余量为 4 厘米", "单翼杆有效长"),
    (TROUGH, "后面那对孔，中心和中心之间隔多少？", "46 厘米", "背孔左右间隔"),
    (TROUGH, "拆开快递能看到随货附的挂钩吗？", "未说明是否随商品附带挂钩", None),
    (TROUGH, "箱里有没有附膨胀螺钉？", "未说明是否随商品附带膨胀螺钉", None),
]
CONTROLS = [
    (RING, "能掰大到多少毫米？"),
    (RING, "开口档最外一圈多大？"),
    (RACK, "叠起来靠墙，厚度过8到9厘米了没？"),
    (RACK, "平铺一条半米宽的湿毛巾，只挂单侧杆会不会断？"),
    (TROUGH, "背面两个孔的直径多少？"),
    (RAINCOAT, "后领到下摆量法我知道，我想问帽顶到下摆有多长？"),
]


def ask(origin, sku, question):
    body = json.dumps(dict(sku=sku, question=question, quantity=1, history=[], catalogue_context=None))
    request = Request(origin + "/api/store/consult", body.encode(), {"Content-Type":"application/json"})
    deadline = time.monotonic() + 120
    while True:
        with urlopen(request, timeout=60) as response:
            answer = json.load(response)
        if not answer.get("model_preparing"):
            return answer
        if time.monotonic() >= deadline:
            raise TimeoutError("field model did not finish loading")
        time.sleep(1)


def main(origin):
    for sku, question, expected, field in CASES:
        answer = ask(origin, sku, question)
        choice = answer.get("recommendation")
        if field:
            assert expected in answer.get("qualification", "") and choice["fields"] == [field], (question,answer)
        else:
            assert expected in answer.get("message", "") and not choice and not answer.get("after_sales"), (question,answer)
    for sku, question in CONTROLS:
        answer = ask(origin, sku, question)
        assert not answer.get("qualification") and not answer.get("after_sales"), (question,answer)
    battery=ask(origin, BOAT, "标配的电池规格用几节几号？")
    assert battery.get("recommendation",{}).get("fields")==["电池规格"],battery
    print(f"{len(CASES)} scoped answers and {len(CONTROLS)} scope controls passed")


if __name__ == "__main__":
    main(sys.argv[1].rstrip("/"))