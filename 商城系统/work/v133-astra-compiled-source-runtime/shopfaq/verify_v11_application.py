"""Open HTTP probes for operand roles, public resumption and exact deltas."""

import unittest

import verify_v10_dialogue as dialogue


CLIP = "p1ec3c8a2094f9416"
SKETCH = "pebc14ad4a3b8d417"
NET_MASS = (CLIP, "翻页款", "net_weight", 345, "克", "dbfe0b163b021c272")
HALL_RATING = "d515e0eef817990e7"
CLIP_FIT = "d1dce1496bd7fcfa6"
CLIP_START = "苇线画纸夹翻页款能适配多宽的物品？"
INVOICE = "对了，平台能开电子发票吗？"
RESUME = "发票我记下了，接回前面那个商品，报一下它本体的单件净重。"
LOAD = "棠里门厅凳软垫款，放在整张凳面上的箱子一共209斤，会超标称承重吗？"
ADD = "刚才那个209斤保留，我又添了两斤，一块放在上头，麻烦算的是加完以后。"
SKETCH_START = "拾光素描夹拉链款，31厘米宽的纸想往夹里放，适配宽度够吗？"
ENDPOINTS = dialogue.CHAT, dialogue.KNOWLEDGE


class ApplicationAcceptance(dialogue.DialogueAcceptance):
    def test_resumption_routes_after_a_completed_business_topic(self):
        for endpoint in ENDPOINTS:
            with self.subTest(endpoint=endpoint):
                self.assert_fact(self.play(endpoint, [CLIP_START, INVOICE, RESUME]), *NET_MASS)

    def test_resumption_cannot_restore_a_withdrawn_product(self):
        for endpoint in ENDPOINTS:
            with self.subTest(endpoint=endpoint):
                self.assert_non_answer(self.play(endpoint, [
                    CLIP_START, "刚才的商品取消了", INVOICE,
                    "发票我记下了，接回前面那个商品，报一下它本体的单件净重。",
                ]))

    def test_indefinite_return_with_two_product_candidates_needs_clarification(self):
        cases = (
            ("接回前面那个商品，它的净重是多少？", None),
            ("回到一开始那个以外的商品，它的净重是多少？", None),
            ("回到一开始那件商品，它的净重是多少？", NET_MASS),
        )
        for endpoint in ENDPOINTS:
            for question, fact in cases:
                with self.subTest(endpoint=endpoint, question=question):
                    reply = self.play(endpoint, [CLIP_START, SKETCH_START, INVOICE, question])
                    if fact is None:
                        self.assert_non_answer(reply)
                    else:
                        self.assert_fact(reply, *fact)

    def test_mixed_public_question_retains_private_payment_gate(self):
        # The chat endpoint must route each actual question. The knowledge
        # endpoint has no private commerce source or authorization surface.
        turn = "我这笔订单实付了多少？再回到前面那个商品，它的本体净重多少？"
        for endpoint in ENDPOINTS:
            with self.subTest(endpoint=endpoint):
                reply = self.play(endpoint, [CLIP_START, INVOICE, turn])
                spec = next((part for part in reply["parts"] if part["topic"] == "specification"
                             and part["action"] == "answer"), None)
                self.assertIsNotNone(spec, reply)
                self.assert_fact(spec, *NET_MASS)
                unanswered = [part for part in reply["parts"] if part is not spec]
                self.assertEqual(len(unanswered), 1, reply)
                gate = unanswered[0]
                self.assertFalse(gate["citations"], reply)
                if endpoint == dialogue.CHAT:
                    self.assertEqual((gate["topic"], gate["action"]), ("payment", "clarify"), reply)
                    self.assertIn("order_id", gate["missing"], reply)
                else:
                    self.assertEqual(gate["action"], "uncovered", reply)

    def test_increment_and_absolute_total_use_distinct_operands(self):
        cases = (
            (ADD, False, "105.5千克"),
            ("我又增加2斤，结果按合计核一下。", False, "105.5千克"),
            ("我再加2斤，仍然均匀放在整张凳面上，重新比较一下。", False, "105.5千克"),
            ("我再加2斤，规格卡上写总共105千克，重新核一下。", False, "105.5千克"),
            ("我再加2斤，但实际称出来总共104千克，重新核一下。", True, "104千克"),
            ("刚才说错了，现在一共104千克，重算一下。", True, "104千克"),
            ("先移走1斤，重新核一下加总。", True, "104千克"),
        )
        for endpoint in ENDPOINTS:
            for question, allowed, total in cases:
                with self.subTest(endpoint=endpoint, question=question):
                    reply = self.play(endpoint, [LOAD, question])
                    self.assert_fact(reply, dialogue.HALL_STOOL, "软垫款", "load_limit", allowed, "", HALL_RATING,
                                     comparison=total)

    def test_increment_has_no_authority_after_operand_scope_changes(self):
        cases = (
            [LOAD, "箱子已经换成另一只了。", "我又增加2斤，结果按合计核一下。"],
            [LOAD, "我把箱子改成只垫在凳子的一个角。", "我又增加2斤，结果按合计核一下。"],
            [LOAD, "刚才那个比较取消了", "我又增加2斤，结果按合计核一下。"],
            [LOAD, "刚才那个200斤保留，我又增加2斤，结果按合计核一下。"],
            [LOAD, "我又增加2厘米，结果按合计核一下。"],
            [LOAD, "我又增加一件，但没称重，结果按合计核一下。"],
            [LOAD, "我只汇报一下，刚才说的是凳子本身的重量。", "我又增加2斤，结果按合计核一下。"],
            [LOAD, "刚才商家说的标称209斤保留，我再加2斤算一下。"],
            [LOAD, "这块凳子先不用放东西。", "我再加2斤核一下。"],
            [LOAD, "好的，我先把箱子移到凳沿上。", "我再加2斤，重新比较一下。"],
            [LOAD, "好的，我先把原来的箱子挪走。", "我再加2斤，重新比较一下。"],
            [LOAD, "我再加2斤，不过这回全部压在靠背边沿，重新比较一下。"],
            [LOAD, "我再加2斤，等等，前面说的一共104千克是别的包，重新核一下。"],
        )
        for endpoint in ENDPOINTS:
            for questions in cases:
                with self.subTest(endpoint=endpoint, question=questions[-2:]):
                    self.assert_non_answer(self.play(endpoint, questions))

    def test_chained_deltas_use_latest_validated_total(self):
        for endpoint in ENDPOINTS:
            with self.subTest(endpoint=endpoint):
                reply = self.play(endpoint, [LOAD, ADD, "好的，我先记下来。", "我再拿掉1斤，重新比一下。"])
                self.assert_fact(reply, dialogue.HALL_STOOL, "软垫款", "load_limit", True, "", HALL_RATING,
                                 comparison="105千克（105.5千克")

    def test_explicit_product_selection_cannot_switch_a_different_historical_sku(self):
        first = {"role": "user", "content": "拾光素描夹拉链款的净重是多少？"}
        question = "那换成翻页款的呢？"
        with self.subTest(endpoint=dialogue.CHAT):
            response = self.request(dialogue.CHAT, {
                "messages": [first, {"role": "user", "content": question}],
                "context": {"knowledge_product_id": CLIP, "knowledge_variant": "拉链款"},
            })
            self.assert_non_answer(response)
        with self.subTest(endpoint=dialogue.KNOWLEDGE):
            response = self.request(dialogue.KNOWLEDGE, {
                "question": question, "history": [first], "product_id": CLIP, "variant": "拉链款",
            })
            self.assert_non_answer(response)

    def test_product_as_cargo_has_no_compatible_internal_width_evidence(self):
        cases = (
            [SKETCH_START, "补充一下，这次柜格只有27厘米宽，我问的是夹子整个可不可以放进柜格。"],
            ["27厘米宽的柜格，这个拾光素描夹拉链款能塞进去吗？"],
            ["壁橱净宽27厘米，拾光素描夹拉链款能塞得进去吗？"],
            ["刚才把纸放进拾光素描夹拉链款。现在要看墙缝净宽27厘米，整个夹子能不能放进去？"],
            [SKETCH_START, "宽27厘米的收纳盒能装下整个夹子吗？"],
            [SKETCH_START, "尺寸重新量过了，27厘米。是我用来放夹子的抽屉宽。"],
            [SKETCH_START, "这次要问夹子外宽。", "重新量出来是27厘米，麻烦重算一下。"],
        )
        for endpoint in ENDPOINTS:
            for questions in cases:
                with self.subTest(endpoint=endpoint, question=questions[-1]):
                    self.assert_non_answer(self.play(endpoint, questions))

    def test_product_as_receptacle_retains_its_internal_width_evidence(self):
        cases = (
            [SKETCH_START],
            [SKETCH_START, "纸改成27厘米宽，还是放进这只夹子，够吗？"],
            ["收纳盒拿开了。27厘米宽的纸放进拾光素描夹拉链款，适配宽度够吗？"],
            ["把柜格里27厘米宽的纸拿出来，放进拾光素描夹拉链款，能放得下吗？"],
        )
        for endpoint in ENDPOINTS:
            for questions in cases:
                with self.subTest(endpoint=endpoint, question=questions[-1]):
                    self.assert_fact(self.play(endpoint, questions), SKETCH, "拉链款", "fit_limit", True, "",
                                     CLIP_FIT, comparison="没有超过")


if __name__ == "__main__":
    unittest.main(verbosity=2)
