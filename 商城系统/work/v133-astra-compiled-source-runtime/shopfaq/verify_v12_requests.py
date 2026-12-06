"""Real HTTP checks for active subrequests, order ownership and load targets."""

import unittest

import verify_v10_dialogue as dialogue
from verify_backend import BASE


ENDPOINTS = dialogue.CHAT, dialogue.KNOWLEDGE
COFFEE = "p8ae0cef0d57d5fee"
RACK = "pfd40b7ecea7b73c3"
COFFEE_MASS = (COFFEE, "圈柄版", "net_weight", 272, "克", "d63e1d61ed9962053")
RACK_MASS = (RACK, "整板款", "net_weight", 8160, "克", "dd920636259ac4c0c")
RACK_RATING = (RACK, "网层款", "load_limit", 90, "千克", "d9ed2ea23d55df6fe")
COFFEE_START = "栖崖滤咖壶圈柄版的本体材质是什么？"
RETURN_POLICY = "签收三天后还能怎么退货？"
COFFEE_RESUME = "既然退货规则已经清楚，我想回忆刚确定的圈柄版，还有整只净重多少？"
RACK_PUBLIC = "禾巷库房架整板款本体净重是多少"
REAL_PAYMENT = "查订单 CO-1004 的实付金额"
TOP_LOAD = "禾巷库房架网层款，底下几层都空着，只把84公斤放在顶上那层，规格上顶得住吗？"


class ActiveRequests(dialogue.DialogueAcceptance):
    def assert_mixed(self, reply, fact, endpoint, *, topic="payment"):
        parts = reply.get("parts", [])
        supported = [part for part in parts if part.get("citations")]
        self.assertEqual(len(supported), 1, reply)
        self.assert_fact(supported[0], *fact)
        gated = [part for part in parts if part is not supported[0]]
        self.assertEqual(len(gated), 1, reply)
        self.assertEqual(gated[0]["action"], "clarify" if endpoint == dialogue.CHAT else "uncovered", reply)
        self.assertFalse(gated[0].get("citations"), reply)
        self.assertNotIn("order", reply, reply)
        if endpoint == dialogue.CHAT:
            self.assertEqual(gated[0]["topic"], topic, reply)
            self.assertEqual(gated[0]["missing"], ["order_id"], reply)

    def test_closed_business_topic_is_not_an_active_request(self):
        cases = (
            COFFEE_RESUME,
            "退货的事不用再说，接回刚才那款，整只净重多少？",
            "退款先放一放。继续问前面那个商品，整只净重是多少？",
            "退货怎么走我已经明白了，回到刚才那款，整只净重多少？",
            "订单 CO-1004 的实付金额我已经明白了，回到前面那款，整只净重多少？",
            f"先别再查 CO-1004 的实付了。{RACK_PUBLIC}？",
            "退货规则我已经了解了不过还想再听刚才圈柄版的净重",
            "刚才的发货先不查了，我只想确认它本体净重是多少？",
        )
        for endpoint in ENDPOINTS:
            for turn in cases:
                with self.subTest(endpoint=endpoint, turn=turn):
                    fact = RACK_MASS if RACK_PUBLIC in turn else COFFEE_MASS
                    self.assert_fact(self.play(endpoint, [COFFEE_START, RETURN_POLICY, turn]), *fact)

    def test_real_current_business_request_still_gets_its_policy(self):
        for turn in (RETURN_POLICY, "发票的事我明白了，签收后退货的期限是多久？"):
            with self.subTest(turn=turn):
                result = self.play(dialogue.CHAT, [COFFEE_START, turn])
                parts = result["parts"]
                self.assertTrue(parts, result)
                self.assertTrue(any(part["topic"] == "return" for part in parts), result)
                self.assertTrue(all(part["topic"] != "invoice" for part in parts), result)

    def test_named_private_order_question_does_not_swallow_public_mass(self):
        cases = (
            f"{RACK_PUBLIC}？另外{REAL_PAYMENT}。",
            f"请{REAL_PAYMENT}。另外，{RACK_PUBLIC}？",
            f"{RACK_PUBLIC}？也请查一下 CO-9999 的实付金额。",
            f"{RACK_PUBLIC}，顺便帮我查订单 CO-1004 的实付金额。",
            f"{RACK_PUBLIC}？除了这些，也帮我看一下 CO-1004 订单的物流到哪了。",
            f"发票规则我已了解，但请帮我查我这张发票是否已经开好，再问{RACK_PUBLIC}？",
            f"{RACK_PUBLIC}？我还有个单号 CO-1004，确认一下发没发货。",
        )
        for endpoint in ENDPOINTS:
            for turn in cases:
                with self.subTest(endpoint=endpoint, turn=turn):
                    topic = "payment" if "实付" in turn else "order"
                    self.assert_mixed(self.play(endpoint, [turn]), RACK_MASS, endpoint, topic=topic)

    def test_reopening_real_private_request_after_closing_old_topic(self):
        turn = "退款规则我理解了，接回刚才那款，整只净重是多少？另外查 CO-1004 的实付金额。"
        for endpoint in ENDPOINTS:
            with self.subTest(endpoint=endpoint):
                reply = self.play(endpoint, [COFFEE_START, RETURN_POLICY, turn])
                self.assert_mixed(reply, COFFEE_MASS, endpoint)

    def test_public_scope_survives_private_gate_in_previous_mixed_turn(self):
        initial = f"{RACK_PUBLIC}？然后{REAL_PAYMENT}。"
        for endpoint in ENDPOINTS:
            with self.subTest(endpoint=endpoint):
                self.assert_fact(self.play(endpoint, [
                    initial, "接回前面那个商品，它的本体净重是多少？",
                ]), *RACK_MASS)

    def test_authenticated_paid_lookup_ownership_unchanged(self):
        endpoint = BASE + "/chat"
        question = {"question": "请查 CO-1007 当时的整单实付金额。"}
        status, own = self.fixture.request(self.base, endpoint, question, token=self.fixture.a)
        self.assertEqual(status, 200, own)
        self.assertIn("93.00", own["text"], own)
        other = self.fixture.request(self.base, endpoint, question, token=self.fixture.b)
        unknown = self.fixture.request(self.base, endpoint, {"question": "请查 CO-9999 当时的整单实付金额。"},
                                       token=self.fixture.b)
        self.assertEqual(other, unknown)
        self.assertEqual(other[0], 404)

    def test_whole_rack_cannot_authorize_loading_only_a_layer(self):
        cases = (
            [TOP_LOAD],
            ["禾巷库房架网层款，把82公斤全搁在最上面的网板上，底层空着，会超规格吗？"],
            ["禾巷库房架网层款，把60公斤均匀分在第二层上，有没有超过该层承重上限？"],
            ["禾巷库房架网层款，只问第三层单独的承重上限是多少？"],
            ["禾巷库房架网层款，放在腰间高的那块搁板，货物82公斤，规格上顶得住吗？"],
            ["禾巷库房架网层款标称承重是多少？", "最顶那一层单放84公斤能顶住吗？"],
            ["禾巷库房架网层款，84公斤的货均摊到各层，按整架算会不会超过承重？",
             "好，我先把货全挪到最上面那层。", "再加2公斤，按刚才的上限重新核一下。"],
        )
        for endpoint in ENDPOINTS:
            for turns in cases:
                with self.subTest(endpoint=endpoint, turn=turns[-1]):
                    self.assert_non_answer(self.play(endpoint, turns))

    def test_distributed_whole_rack_load_retains_its_scope(self):
        for endpoint in ENDPOINTS:
            with self.subTest(endpoint=endpoint, kind="document"):
                self.assert_fact(self.play(endpoint, ["禾巷库房架网层款整架承重是多少？"]), *RACK_RATING)
                self.assert_fact(self.play(endpoint, [
                    "禾巷库房架网层款，顶层空着不放，我只查整架承重上限是多少？",
                ]), *RACK_RATING)
            with self.subTest(endpoint=endpoint, kind="comparison"):
                self.assert_fact(self.play(endpoint, [
                    "禾巷库房架网层款，84公斤的货均摊到各层，按整架算会不会超过承重？",
                ]), RACK, "网层款", "load_limit", True, "", RACK_RATING[-1],
                    comparison="84公斤没有超过")


if __name__ == "__main__":
    unittest.main(verbosity=2)
