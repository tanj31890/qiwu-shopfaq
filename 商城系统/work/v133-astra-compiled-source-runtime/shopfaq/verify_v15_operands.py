"""Cross-entrypoint regressions for assigning each measured value to an object."""

import unittest

import verify_v10_dialogue as dialogue


SKETCH = "pebc14ad4a3b8d417"
SKETCH_DOC = "d1dce1496bd7fcfa6"
CLIP = "p1ec3c8a2094f9416"
CLIP_DOC = "d8d1bae645d52842f"
PREFIX = "拾光素描夹拉链款，"
FIT = "最后让短边对齐夹口横向，宽度上限够吗？"
ROUTES = (dialogue.CHAT, dialogue.KNOWLEDGE)


class MeasurementAssignment(dialogue.DialogueAcceptance):
    def check_sketch(self, reply, amount, fits):
        self.assert_fact(reply, SKETCH, "拉链款", "fit_limit", fits, "", SKETCH_DOC, comparison=amount)

    def test_external_destination_has_no_inner_fit_answer(self):
        cases = (
            PREFIX + "取走里面的纸，把空夹子整个插进门背后那个放信的插缝，量到信插缝净宽31.5厘米，放得下吗？",
            PREFIX + "想把本体整个滑进我现有的木盒，开口内宽31.5厘米，放得下不？",
            PREFIX + "纸宽31.5厘米当时能夹。现在要弄清整个空夹能不能推进壁挂信槽，净宽31.5厘米。",
        )
        positive = PREFIX + "从木盒抽出一张宽31.5厘米的纸，把纸插进夹口，适配宽度够吗？"
        for route in ROUTES:
            for question in cases:
                with self.subTest(route=route, question=question):
                    self.assert_non_answer(self.play(route, [question]))
            with self.subTest(route=route, question=positive):
                self.check_sketch(self.play(route, [positive]), "31.5厘米没有超过", True)

    def test_dimension_of_other_object_does_not_make_a_total(self):
        cases = (
            PREFIX + "量完宽31.5厘米的是待夹的那张纸，另有一个文件架的尺寸是40厘米宽，不影响纸张进夹口。我问按需要放入纸的实际宽度放得下吗？",
            PREFIX + "另有一个文件架是40厘米宽，只是顺手记的，待夹纸实际宽31.5厘米，问这张纸放进去够吗？",
        )
        for route in ROUTES:
            for question in cases:
                with self.subTest(route=route, question=question):
                    reply = self.play(route, [question])
                    self.check_sketch(reply, "31.5厘米没有超过", True)
                    self.assertNotIn("40厘米", reply["text"])

    def test_explicit_target_can_select_a_measurement_from_before_it(self):
        for route in ROUTES:
            for sizes, target, expected, fits in (
                ("新纸宽33厘米、长40厘米，旧纸宽29厘米、长35厘米，", "实际用新纸，", "33厘米超过", False),
                ("旧纸宽29厘米、长35厘米，新纸宽33厘米、长40厘米，", "最后改用旧纸，", "29厘米没有超过", True),
                ("旧纸宽29厘米长35厘米而新纸宽33厘米长40厘米，", "实际用新纸，", "33厘米超过", False),
            ):
                with self.subTest(route=route, sizes=sizes, target=target):
                    reply = self.play(route, ["苇线画纸夹翻页款，" + sizes + target + FIT])
                    self.assert_fact(reply, CLIP, "翻页款", "fit_limit", fits, "", CLIP_DOC, comparison=expected)

    def test_reported_measurement_ends_at_customer_observation(self):
        statements = (
            "苇线画纸夹翻页款，实际塞新领的纸，商品页面说店员刚量出来，新纸宽29厘米、长35厘米，",
            "苇线画纸夹翻页款，实际用新纸，店员说“等我读一下。我量的新纸宽29厘米、长35厘米”，",
        )
        for route in ROUTES:
            for statement in statements:
                for correction in ("", "我这边自己重新量，当前纸宽33厘米、长40厘米，"):
                    with self.subTest(route=route, correction=correction, statement=statement):
                        reply = self.play(route, [statement + correction + FIT])
                        if correction:
                            self.assert_fact(reply, CLIP, "翻页款", "fit_limit", False, "", CLIP_DOC, comparison="33厘米超过")
                        else:
                            self.assert_non_answer(reply)

    def test_unmeasured_replacement_keeps_a_clear_path_to_answer(self):
        question = PREFIX + "先拿定稿的活页测了31.5厘米宽。准备夹进去的不是量过这张，而是柜台背后那叠的最上面一张。适配宽度够用吗？"
        for route in ROUTES:
            with self.subTest(route=route, kind="followup_requested"):
                reply = self.play(route, [question])
                self.assert_non_answer(reply)
                self.assertIn("measurement", reply["missing"])
            with self.subTest(route=route, kind="now_measured"):
                reply = self.play(route, [question, "刚测出来是33厘米，按原来的夹口核一下。"])
                self.check_sketch(reply, "33厘米超过", False)

    def test_same_load_explicit_total_is_still_supported(self):
        for route in ROUTES:
            for extra, fits in ((270, True), (271, False)):
                question = f"映泉分享壶木柄版，先盛270毫升再加{extra}毫升，能一起装吗？"
                with self.subTest(route=route, question=question):
                    self.assert_fact(
                        self.play(route, [question]), dialogue.POT, "木柄版", "fill_limit", fits, "", "dcb6af4acaca69087",
                        comparison=f"270毫升 + {extra}毫升",
                    )


if __name__ == "__main__":
    unittest.main(verbosity=2)
