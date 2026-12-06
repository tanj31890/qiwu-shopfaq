"""Public HTTP checks of comparison admission across four physical contracts."""
from pathlib import Path
import unittest

import verify_v38_group_measurements as groups
from verify_v38_group_measurements import POT, BENCH
from verify_v16_physical import CLIP, TIMER
import verify_v10_dialogue as http


PAPER = ("苇线画纸夹翻页款，", *CLIP)
CLOCK = ("米丘厨房钟旋钮款，", *TIMER)
POUR = "正准备把这两份一起倒进壶里。"
PLACE = "我把它们均匀平放在整个凳面上。"
CASES = [
    (POT, "红杯225毫升，白杯0.32升，" + POUR + "一回搞得定吗？", False, "225毫升 + 0.32升"),
    (POT, "红杯225毫升，白杯0.31升，" + POUR + "需不需要分两次？", True, "225毫升 + 0.31升"),
    (POT, "红杯225毫升，白杯实称310克，" + POUR + "这样合不合适？", None, ""),
    (POT, "红杯225毫升，白杯的标称容量为0.31升，" + POUR + "这样合不合适？", None, ""),
    (POT, "两杯每杯280毫升。我打算一起倒进这只壶，一次搞定有余量吗？", False, "两杯 × 280毫升"),
    (POT, "我打算将530毫升茶倒入壶内。这个量够不够用？", True, "530毫升"),
    (POT, "我打算把茶倒进壶里。我实测为541毫升，这个安排可行吗？", False, "541毫升"),
    (POT, "我先去倒茶。视频里演示倒进壶里的是400毫升，实际还没量。这样合适吗？", None, ""),
    (POT, "我把0.5升水倒进另一个桶，那个桶有余量吗？", None, ""),
    (BENCH, "两箱分别是54公斤和43公斤。" + PLACE + "这个安排吃得消吗？", False, "54公斤 + 43公斤"),
    (BENCH, "一箱54公斤，另一箱41公斤。" + PLACE + "这样有没有余量？", True, "54公斤 + 41公斤"),
    (BENCH, "我今天拿到一箱货，重量是97公斤。均匀平放在整个凳面上，这个方案行得通吗？", False, "97公斤"),
    (BENCH, "我的箱子净重92公斤，均匀平放在整个凳面上，这么做合适吗？", True, "92公斤"),
    (BENCH, "我把箱子均匀平放在整个凳面上，体积量得5升。这个安排可行吗？", None, ""),
    (BENCH, "一箱97公斤，全靠侧面卡扣悬吊，不接触凳面，这么做可行吗？", None, ""),
    (PAPER, "这一张纸横向宽度是30厘米，我打算把它插进夹口。这个安排可行吗？", True, "30厘米"),
    (PAPER, "这张画稿横向宽32厘米，我想插入夹口，一次搞得定吗？", False, "32厘米"),
    (PAPER, "柜格净宽32厘米，我想把整只夹子放进柜格。这样合适吗？", None, ""),
    (CLOCK, "我打算设置一次倒计时，刚算了总共55分钟。这样合适吗？", True, "55分钟"),
    (CLOCK, "需要倒数95分钟，准备一次设定。要不要拆成两轮？", False, "95分钟"),
    (POT, "倒进壶里的茶有520毫升，保修期是多长？", None, ""),
    (POT, "桌面上摆着两杯各260毫升，这款的标称容量是多少？", 540, ""),
    (POT, "先把530毫升水倒进壶里。我的旅行包合适吗？", None, ""),
]


class OperationRequests(unittest.TestCase):
    request = groups.GroupMeasurements.request
    play = groups.GroupMeasurements.play
    assert_fact = groups.GroupMeasurements.assert_fact
    assert_non_answer = groups.GroupMeasurements.assert_non_answer
    setUpClass = classmethod(groups.GroupMeasurements.setUpClass.__func__)
    model = None

    def check(self, route, sku, question, expected, expression):
        prefix, product, variant, field, doc = sku
        result = self.play(route, [prefix + question])
        if expected is None:
            self.assert_non_answer(result)
        elif type(expected) is bool:
            self.assert_fact(result, product, variant, field, expected, "", doc, comparison=expression)
        else:
            self.assert_fact(result, product, variant, field, expected, "毫升", doc)
        return result

    def test_physical_contracts(self):
        for route in (http.CHAT, http.KNOWLEDGE):
            for i, row in enumerate(CASES):
                with self.subTest(route=route, i=i):
                    self.check(route, *row)

    def test_two_decisions_and_a_separate_nominal_lookup(self):
        for route in (http.CHAT, http.KNOWLEDGE):
            scenario = ("我把545毫升茶倒进壶里，这个安排可行吗？"
                        "另外，我还想知道这款的标称容量是多少？")
            answer = self.play(route, [POT[0] + scenario])
            parts = answer.get("parts", [answer])
            self.assertEqual([part["decision"] for part in parts], ["check_limit", "fact"], answer)
            self.assert_fact(parts[0], *POT[1:4], False, "", POT[4], comparison="545毫升")
            self.assert_fact(parts[1], *POT[1:4], 540, "毫升", POT[4])

    def test_verified_identity_can_be_used_in_later_actual_operation(self):
        for route in (http.CHAT, http.KNOWLEDGE):
            answer = self.play(route, [POT[0] + "标称容量是多少？",
                                       "这款我拿来用，我把535毫升水倒进壶里。这样安排可行吗？"])
            self.assert_fact(answer, *POT[1:4], True, "", POT[4], comparison="535毫升")


class ModelOperationRequests(OperationRequests):
    model = Path(__file__).parent / "v5_models/field-router.json"


if __name__ == "__main__":
    unittest.main()
