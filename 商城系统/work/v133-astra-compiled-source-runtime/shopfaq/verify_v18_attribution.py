"""Exercise source, operand and operational evidence attribution by real HTTP."""

from pathlib import Path
import tempfile
import unittest

import verify_v10_dialogue as dialogue


ROUTES = (dialogue.CHAT, dialogue.KNOWLEDGE)
JUG = ("p32fbc7fdb546ac03", "木柄版", "fill_limit", "dcb6af4acaca69087")
BUCKET = ("p3205a7c15a89a3b4", "翻盖款", "fill_limit", "db9322b2ccad280cb")
CLIP = ("pebc14ad4a3b8d417", "拉链款", "fit_limit", "d1dce1496bd7fcfa6")
SCREEN = ("p645c26d9e9ad7538", "通透版", "load_limit", "d2eeddf7bc3923d13")
TIMER = ("pb04bf699ec5fc0f7", "按键款", "time_limit", "dec83eb8a4fdbf8df")


class AttributionAcceptance(dialogue.DialogueAcceptance):
    semantic = False

    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parent
        scratch = tempfile.TemporaryDirectory(prefix="shopfaq-v18-attribution-", dir=root)
        cls.addClassCleanup(scratch.cleanup)
        cls.fixture = dialogue.Fixture(scratch.name)
        model = root / "v5_models" / "field-router.json" if cls.semantic else None
        server = cls.fixture.running(operator=False, semantic_model=model)
        cls.base = server.__enter__()
        cls.addClassCleanup(server.__exit__, None, None, None)

    def comparison(self, route, turns, spec, fits, label):
        product, variant, field, doc = spec
        self.assert_fact(self.play(route, turns), product, variant, field, fits, "", doc, comparison=label)

    def test_quoted_measure_and_actual_measure_have_different_sources(self):
        for route in ROUTES:
            for advertised, mine, amount in (
                ("直播间主播在演示时说一杯是460毫升", "我现场拿量筒读出来我这杯是550毫升", "550毫升"),
                ("讲解视频里当作例子，例子里灌到460毫升", "我用家里的量杯看刻度，这次这杯是550毫升", "550毫升"),
            ):
                with self.subTest(route=route, source=advertised, measured=True):
                    self.comparison(route, [
                        f"映泉分享壶木柄版，{advertised}。{mine}，这回倒进去会超容量吗？",
                    ], JUG, False, amount)
                with self.subTest(route=route, source=advertised, measured=False):
                    self.assert_non_answer(self.play(route, [
                        f"映泉分享壶木柄版，{advertised}。我手上这杯还没量，这回倒进去会超容量吗？",
                    ]))

    def test_two_actual_amounts_need_one_receiver_or_explicit_selection(self):
        for route in ROUTES:
            with self.subTest(route=route, plan="joint"):
                self.comparison(route, [
                    "稻湾密封桶翻盖款，我实测两份水分别5升和3800毫升，都打算同时灌进这个桶。能装完吗？",
                ], BUCKET, False, "5升 + 3800毫升")
            with self.subTest(route=route, plan="separate, echoed"):
                self.comparison(route, [
                    "稻湾密封桶翻盖款，手头先留5升，余下3800毫升，那一份倒到别的瓶里，"
                    "这只桶不收那份。按容量能装完这5升吗？",
                ], BUCKET, True, "5升")
            with self.subTest(route=route, plan="not specified"):
                self.assert_non_answer(self.play(route, [
                    "稻湾密封桶翻盖款，我实测一份水5升另一份3800毫升。按容量比较我这次能装完吗？",
                ]))

    def test_product_receives_paper_and_the_background_opening_is_excluded(self):
        for route in ROUTES:
            self.comparison(route, [
                "拾光素描夹拉链款，门边窄柜的内净宽29厘米。我从柜里抽出的画稿实量横宽31厘米，"
                "把画稿塞进这款夹里面，放得下吗？",
            ], CLIP, True, "31厘米")
            self.assert_non_answer(self.play(route, [
                "拾光素描夹拉链款，我抽走夹里的画稿，将整个夹滑入门边窄柜里，柜的内净宽29厘米，放得下吗？",
            ]))

    def test_anchoring_is_checked_against_where_the_load_rests(self):
        for route in ROUTES:
            self.comparison(route, [
                "请核方屿屏幕架通透版。13公斤样箱整个底面均匀落在台面上，卡扣只管不侧滑。会超过承重吗？",
            ], SCREEN, True, "13公斤")
            self.assert_non_answer(self.play(route, [
                "请核方屿屏幕架通透版。13公斤样箱悬离台面，全由台面前沿的扣具托着。会超过承重吗？",
            ]))

    def test_continuous_clock_and_relative_variants_perform_the_comparison(self):
        for route in ROUTES:
            self.comparison(route, [
                "栗湾烘焙钟按键款，连续供电不拔电池，我开一次54分钟的倒数，能从头走完吗？",
            ], TIMER, True, "54分钟")
            self.assert_non_answer(self.play(route, [
                "栗湾烘焙钟按键款，先开一次54分钟的倒数，半程把电池取下再装回，能从剩下时间接着走完吗？",
            ]))
            for choice, variant, value, doc in (
                ("前者", "支脚版", True, "dea569c071a434e8d"),
                ("后者", "磁吸版", False, "dc0cbfc8bb6f2456a"),
            ):
                with self.subTest(route=route, choice=choice):
                    self.comparison(route, [
                        "我比较的是席间发言钟的支脚版和磁吸版，同个商品的两个款。",
                        f"我就选{choice}，要倒数105分钟，能一次走完吗？",
                    ], ("p42a7d826d3312acc", variant, "time_limit", doc), value, "105分钟")

    def test_nominal_lookup_can_be_followed_by_an_explicit_current_use(self):
        for route in ROUTES:
            prior = "栗湾烘焙钟按键款单次计时上限是多少？"
            self.comparison(route, [
                prior, "好，知道了。", "我就按54分钟设，这样能不能走完？",
            ], TIMER, True, "54分钟")
            self.assert_non_answer(self.play(route, [
                prior, "我要在中途拿掉电池换一节，再按原来的54分钟接着走，能继续吗？",
            ]))

    def test_tool_capacity_and_old_missing_record_are_not_current_amounts(self):
        for route in ROUTES:
            self.assert_non_answer(self.play(route, [
                "映泉分享壶木柄版，我打算往壶里倒一杯汤，旁边另有450毫升的量杯，能不能装得下？",
            ]))
            self.comparison(route, [
                "映泉分享壶木柄版，我用600毫升的量杯读出本次汤量550毫升，之前的旧杯没量过，"
                "这回的汤全倒进去会不会超容量？",
            ], JUG, False, "550毫升")

    def test_explicit_record_prefix_respects_the_selected_scope(self):
        product, variant = SCREEN[:2]
        for route in ROUTES:
            with self.subTest(route=route):
                request = "请报一下规格卡上登记的单件净重。"
                if route == dialogue.KNOWLEDGE:
                    answer = self.request(route, {"question": request, "product_id": product, "variant": variant})
                    uncovered = self.request(route, {
                        "question": "请报一下规格卡上登记的边沿卡扣净重。", "product_id": product, "variant": variant,
                    })
                else:
                    context = {"knowledge_product_id": product, "knowledge_variant": variant}
                    answer = self.request(route, {"messages": [{"role": "user", "content": request}], "context": context})
                    uncovered = self.request(route, {"messages": [
                        {"role": "user", "content": "请报一下规格卡上登记的边沿卡扣净重。"},
                    ], "context": context})
                self.assertEqual(answer["action"], "answer", answer)
                self.assertEqual((answer["facts"]["knowledge_product_id"], answer["facts"]["field"]),
                                 (product, "net_weight"), answer)
                self.assertEqual(len(answer["citations"]), 1, answer)
                self.assertIn("单件净重", answer["citations"][0]["body"])
                self.assert_non_answer(uncovered)


class OriginalModelAttribution(AttributionAcceptance):
    semantic = True


if __name__ == "__main__":
    unittest.main(verbosity=2)
