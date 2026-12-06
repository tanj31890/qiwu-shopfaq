"""Public HTTP contrasts for complete, dimensioned group measurements."""

from pathlib import Path
import tempfile
import unittest

from verify_backend import Fixture
import verify_v10_dialogue as http


POT = ("映泉分享壶木柄版，", http.POT, "木柄版", "fill_limit", "dcb6af4acaca69087")
BENCH = ("巷口穿鞋凳平板款，", http.SHOE_STOOL, "平板款", "load_limit", "d97dd37a94d3f4498")
FILL = "，一起倒进同一只壶，一次能装下吗？"
LOAD = "，一起均匀平放在整个凳面上，会超过承重吗？"
CASES = (
    (POT, "两杯每杯180毫升，另有一杯120毫升，这三杯合计" + FILL, True, "两杯 × 180毫升 + 120毫升"),
    (POT, "两杯每杯180毫升，另有一杯120毫升，这四杯合计" + FILL, None, ""),
    (POT, "两杯每杯180毫升，另有一杯190毫升，这三杯合计" + FILL, False, "两杯 × 180毫升 + 190毫升"),
    (POT, "两杯总共180毫升，另有一杯190毫升，这三杯合计" + FILL, True, "180毫升 + 190毫升"),
    (POT, "两杯180毫升，另有一杯190毫升，这三杯合计" + FILL, None, ""),
    (POT, "第一杯为38厘升，第二杯为160毫升，两杯合计" + FILL, True, "38厘升 + 160毫升"),
    (POT, "第一杯为38cl，第二杯为161毫升，两杯合计" + FILL, False, "38cl + 161毫升"),
    (POT, "第一杯为3.8分升，第二杯为161毫升，两杯合计" + FILL, False, "3.8分升 + 161毫升"),
    (POT, "第一杯为38克，第二杯为161毫升，两杯合计" + FILL, None, ""),
    (POT, "两杯每杯180毫升，另有一杯实测12厘升，这三杯合计" + FILL, True, "两杯 × 180毫升 + 12厘升"),
    (POT, "两杯每杯180毫升，另有一杯实测8盎司，这三杯合计" + FILL, None, ""),
    (POT, "两杯每杯180毫升，另有一杯标称容量120毫升，这三杯实际合计" + FILL, None, ""),
    (POT, "第一杯标称容量300毫升，第二杯实测240毫升，两杯实际合计" + FILL, None, ""),
    (POT, "第一杯标称容量300毫升，第一杯实际装了0.32升，第二杯实测240毫升，两杯实际合计" + FILL, False, "0.32升 + 240毫升"),
    (POT, "第一杯标称容量300毫升，第二杯实测240毫升，第三杯实测280毫升，只选第二杯和第三杯" + FILL, True, "240毫升 + 280毫升"),
    (BENCH, "两箱每箱30公斤，另有一箱40公斤，这三箱合计" + LOAD, False, "两箱 × 30公斤 + 40公斤"),
    (BENCH, "两箱每箱30公斤，另有一箱40公斤，这四箱合计" + LOAD, None, ""),
    (BENCH, "两箱总重30公斤，另有一箱40公斤，这三箱合计" + LOAD, True, "30公斤 + 40公斤"),
    (BENCH, "两箱30公斤，另有一箱40公斤，这三箱合计" + LOAD, None, ""),
    (POT, "我手头有两杯，每杯280毫升，这两杯一起倒进同一只壶，一次能装下吗？", False, "两杯 × 280毫升"),
    (POT, "我手头有两杯每杯180毫升，另有一杯190毫升，这三杯合计" + FILL, False, "两杯 × 180毫升 + 190毫升"),
    (POT, "两杯各自实测200毫升，另有一杯150毫升，这三杯合计" + FILL, False, "两杯 × 200毫升 + 150毫升"),
    (POT, "两杯每瓶200毫升，另有一杯150毫升，这三杯合计" + FILL, None, ""),
    (POT, "两杯每杯230毫升，再加8盎司，一起倒进同一只壶，一次能装下吗？", None, ""),
    (POT, "两杯每杯230毫升，再加9厘升，一起倒进同一只壶，一次能装下吗？", False, "两杯 × 230毫升 + 9厘升"),
    (POT, "两杯每杯230毫升，另有一杯190毫升只作对照不倒进去，这两杯合计" + FILL, True, "两杯 × 230毫升"),
    (POT, "两杯每杯230毫升，另有一杯190毫升只作对照不倒进去，这三杯合计" + FILL, None, ""),
    (POT, "两杯300毫升" + FILL, None, ""),
    (POT, "两杯总共300毫升" + FILL, True, "300毫升"),
    (POT, "两杯各自实测300毫升" + FILL, False, "两杯 × 300毫升"),
    (POT, "两杯分别实测0.31升和240毫升，这两杯实际合计" + FILL, False, "0.31升 + 240毫升"),
    (POT, "两杯分别实测0.31升和240克，这两杯实际合计" + FILL, None, ""),
    (POT, "两杯分别实测0.31升和240毫升和20毫升，这两杯实际合计" + FILL, None, ""),
    (POT, "两杯合起来得到0.52升" + FILL, True, "0.52升"),
)


class GroupMeasurements(unittest.TestCase):
    model = None
    request = http.DialogueAcceptance.request
    play = http.DialogueAcceptance.play
    assert_fact = http.DialogueAcceptance.assert_fact
    assert_non_answer = http.DialogueAcceptance.assert_non_answer

    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory(prefix="shopfaq-group-measurements-")
        cls.addClassCleanup(scratch.cleanup)
        cls.fixture = Fixture(scratch.name)
        server = cls.fixture.running(operator=False, semantic_model=cls.model)
        cls.base = server.__enter__()
        cls.addClassCleanup(server.__exit__, None, None, None)

    def test_group_measurements(self):
        for route in (http.CHAT, http.KNOWLEDGE):
            for i, (sku, scenario, expected, expression) in enumerate(CASES):
                prefix, product, variant, field, doc = sku
                with self.subTest(route=route, i=i):
                    answer = self.play(route, [prefix + scenario])
                    if expected is None:
                        self.assert_non_answer(answer)
                    else:
                        comparison = expression + ("没有超过" if expected else "超过") + "该项在册上限"
                        self.assert_fact(answer, product, variant, field, expected, "", doc, comparison=comparison)


class ModelGroupMeasurements(GroupMeasurements):
    model = Path(__file__).parent / "v5_models" / "field-router.json"


if __name__ == "__main__":
    unittest.main()
