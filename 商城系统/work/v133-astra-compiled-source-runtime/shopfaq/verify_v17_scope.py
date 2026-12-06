"""Verify each answer against the actual operation, product, and selected amount."""

from pathlib import Path
import tempfile
import unittest

import verify_v10_dialogue as dialogue


ROUTES = (dialogue.CHAT, dialogue.KNOWLEDGE)
SCREEN = ("p645c26d9e9ad7538", "通透版", "load_limit", "d2eeddf7bc3923d13")
OVEN_TIMER = ("pb04bf699ec5fc0f7", "按键款", "time_limit", "dec83eb8a4fdbf8df")
DESK_SLOT = ("p7c6b904939db7443", "斜放款", "fit_limit", "d40ea40f31f05084a")
BUCKET = ("p3205a7c15a89a3b4", "翻盖款", "fill_limit", "db9322b2ccad280cb")
CASE = ("p7e8200df80a9ed28", "立放款", "fit_limit", "dc5c63d6dc09a2ef6")


class ScopeAcceptance(dialogue.DialogueAcceptance):
    semantic = False

    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parent
        scratch = tempfile.TemporaryDirectory(prefix="shopfaq-v17-scope-", dir=root)
        cls.addClassCleanup(scratch.cleanup)
        cls.fixture = dialogue.Fixture(scratch.name)
        model = root / "v5_models" / "field-router.json" if cls.semantic else None
        server = cls.fixture.running(operator=False, semantic_model=model)
        cls.base = server.__enter__()
        cls.addClassCleanup(server.__exit__, None, None, None)

    def comparison(self, route, turns, spec, result, quantity):
        product, variant, field, doc = spec
        self.assert_fact(self.play(route, turns), product, variant, field, result, "", doc, comparison=quantity)

    def test_nominal_lookup_does_not_authorize_interrupted_operation(self):
        for route in ROUTES:
            with self.subTest(route=route, request="operation"):
                self.assert_non_answer(self.play(route, [
                    "栗湾烘焙钟按键款，原来设了45分钟，中途我把电池抽出来再装回去，能从剩下的时间继续倒数吗？",
                ]))
            with self.subTest(route=route, request="mixed"):
                reply = self.play(route, [
                    "栗湾烘焙钟按键款的单次计时上限是多少？电池拔掉再装回去，原有倒计时能接着走吗？",
                ])
                facts = [(part["facts"].get("field"), part["facts"].get("answer_value"))
                         for part in reply.get("parts", [reply]) if part["action"] == "answer"]
                self.assertEqual(facts, [("time_limit", 55)], reply)
                unsupported = [part for part in reply["parts"] if part["action"] != "answer"]
                self.assertEqual(len(unsupported), 1, reply)
                self.assert_non_answer(unsupported[0])

    def test_edge_carries_load_only_when_the_payload_is_supported_there(self):
        for route in ROUTES:
            with self.subTest(route=route, placement="local"):
                self.assert_non_answer(self.play(route, [
                    "方屿屏幕架通透版，17公斤的展示箱靠扣子卡在台面边沿上，箱底离开了台面。承重会超吗？",
                ]))
            with self.subTest(route=route, placement="whole"):
                self.comparison(route, [
                    "方屿屏幕架通透版，17公斤的展示箱水平放满整个台面。线缆扣在架边，箱底承担全部重量。承重会超吗？",
                ], SCREEN, True, "17公斤")
            with self.subTest(route=route, placement="dependent"):
                self.assert_non_answer(self.play(route, [
                    "方屿屏幕架通透版，展箱靠扣子卡在台面边沿上，箱底离开了台面。这个摆法我就这么定。",
                    "按刚才这种用法，17公斤会不会超承重？",
                ]))

    def test_split_requests_preserve_nominal_and_operational_scope(self):
        for route in ROUTES:
            with self.subTest(route=route, request="explicit nominal"):
                reply = self.play(route, [
                    "方屿屏幕架通透版，17公斤展示箱靠扣子卡在台面边沿，箱底离开台面。"
                    "请问整件标称承重是多少？这种摆法能过吗？",
                ])
                answers = [part for part in reply["parts"] if part["action"] == "answer"]
                self.assertEqual(len(answers), 1, reply)
                self.assert_fact(answers[0], SCREEN[0], SCREEN[1], SCREEN[2], 18, "千克", SCREEN[3])
                other = [part for part in reply["parts"] if part["action"] != "answer"]
                self.assertEqual(len(other), 1, reply)
                self.assert_non_answer(other[0])
            with self.subTest(route=route, request="dependent local rating"):
                self.assert_non_answer(self.play(route, [
                    "方屿屏幕架通透版，17公斤展示箱靠扣子卡在台面边沿，箱底离开台面，按标称能过吗？"
                    "再告诉我这一用法承重上限是多少。",
                ]))

    def test_external_dimension_as_background_does_not_replace_payload_width(self):
        for route in ROUTES:
            with self.subTest(route=route, direction="in"):
                self.comparison(route, [
                    "峦溪桌面槽斜放款，柜子格口净宽24厘米。把一份宽25厘米的文件拿出来插进这款桌面槽内，文件放得下吗？",
                ], DESK_SLOT, True, "25厘米")
            with self.subTest(route=route, direction="out"):
                self.assert_non_answer(self.play(route, [
                    "峦溪桌面槽斜放款，柜子格口净宽24厘米。准备拿出其中的文件，把整件桌面槽嵌进那个格口，槽本身放得下吗？",
                ]))

    def test_same_receiver_has_total_and_different_receiver_excludes_amount(self):
        for route in ROUTES:
            for placement, expected, operand in (
                ("两份我会一块倒进同一个桶", False, "6升 + 2800毫升"),
                ("那一份倒进另外的瓶子，这个桶不装那份", True, "6升"),
            ):
                with self.subTest(route=route, placement=placement):
                    self.comparison(route, [
                        f"稻湾密封桶翻盖款，我实际要倒的冷水有6升，还剩2800毫升，{placement}。按容量能装完吗？",
                    ], BUCKET, expected, operand)

    def test_named_measurement_and_variant_selection(self):
        for route in ROUTES:
            for label, expected, width in (("黑签", True, "24厘米"), ("蓝签", False, "29厘米")):
                with self.subTest(route=route, label=label):
                    self.comparison(route, [
                        "岸禾文件槽立放款，黑签文件宽24厘米，蓝签文件宽29厘米。"
                        f"我要把带{label}的那份塞进槽口，按适配宽度放得下吗？",
                    ], CASE, expected, width)
            for variants, ordinal, edition, expected, doc in (
                ("磁吸版和支脚版", "前面说的第一种", "磁吸版", False, "dc0cbfc8bb6f2456a"),
                ("磁吸版和支脚版", "后面说的第二种", "支脚版", True, "dea569c071a434e8d"),
                ("支脚版和磁吸版", "前面说的第一种", "支脚版", True, "dea569c071a434e8d"),
                ("支脚版和磁吸版", "后面说的第二种", "磁吸版", False, "dc0cbfc8bb6f2456a"),
            ):
                with self.subTest(route=route, variants=variants, ordinal=ordinal):
                    self.comparison(route, [
                        f"我在看席间发言钟{variants}，都是同一个牌子。",
                        f"我现在选{ordinal}，要定105分钟的倒数，能一口气走完吗？",
                    ], ("p42a7d826d3312acc", edition, "time_limit", doc), expected, "105分钟")


class OriginalFieldModelScope(ScopeAcceptance):
    semantic = True


if __name__ == "__main__":
    unittest.main(verbosity=2)
