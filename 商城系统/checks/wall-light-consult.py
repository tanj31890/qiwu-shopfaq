"""Exercise independent conversational queries against the selected wall-light SKU."""

import json
import sys
from urllib.request import Request, urlopen


ORIGIN = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8768"
CASES = (
    ("52169701359896", "我床头没预留接线盒，买这款接旁边的插座行不行？", "当前是插电壁挂版"),
    ("52169701392664", "这款可以插插座就用吗？", "当前是硬接线版"),
    ("52100055892248", "电源线多长，插座离灯大约两米？", "244 厘米"),
    ("52384673988888", "选的这个盒子里面有插头那套吗？", "当前选择未加插电壁挂套件"),
    ("52684877332760", "我选黑色壁挂配件，是插电用的那套吗？", "当前规格含黑色插电壁挂套件"),
    ("52297805201688", "12号的灯罩实际横着有多宽？", "32 厘米"),
    ("52297805168920", "灯罩实际多大？", "38 厘米"),
    ("52297805201688", "22 号这款灯罩最宽要多少公分？", "请先切换到要核对的尺寸"),
    ("52297805136152", "没有预留线，能直接插电吗？", "当前目录规格为硬接线"),
    ("52099838345496", "我家墙上的普通开关能调暗吗？", "需要兼容的调光器"),
    ("52384656392472", "墙上每天会被花洒冲到，放这款行吗？", "不能据此判断可装在直接冲淋的位置"),
    ("52384656392472", "这三档是亮度还是换冷暖色？", "2700 K、3000 K、3500 K"),
    ("52100055892248", "这盏灯标多少色温？", "3000 K"),
    ("52169701392664", "这一款的厂商货号是多少？", "PIXO WALL HW WHT"),
    ("52384673988888", "这件的原厂料号能给我吗？", "未核实独立的厂商货号"),
)


for sku, question, expected in CASES:
    payload = dict(sku="RETAIL-pablo-" + sku, quantity=1, question=question, catalogue_context=None)
    request = Request(ORIGIN + "/api/store/consult", json.dumps(payload).encode(), {"Content-Type": "application/json"})
    with urlopen(request, timeout=20) as response:
        result = json.load(response)
    message = result.get("qualification") or result.get("message", "")
    assert expected in message and result.get("brand_reference"), (sku, question, result)
    if "22 号" in question:
        assert "厘米" not in message, result
print(f"{len(CASES)} wall-light questions verified with selected-SKU evidence")
