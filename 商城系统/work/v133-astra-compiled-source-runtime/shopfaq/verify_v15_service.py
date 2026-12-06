"""Run the public subquestion and paid-amount checks through loopback HTTP."""

import unittest
from urllib.parse import urlencode

import verify_v10_dialogue as dialogue
from verify_backend import BASE


CLIP_MASS = "拾光素描夹拉链款的本体净重多少？"
CHECKOUT = "CO-1007 这笔单在咱们店最后结账是多大一笔钱呀？"
PAYMENT_KEYS = {"paid", "paid_cents", "paid_unit_cents", "line_paid_cents"}


class ServiceAcceptance(dialogue.DialogueAcceptance):
    def assert_public_parts(self, response, topics):
        parts = response.get("parts", [response])
        self.assertEqual([part["topic"] for part in parts], topics, response)
        for part in parts:
            self.assertEqual(part["action"], "answer", part)
            self.assertEqual(len(part["citations"]), 1, part)
            ref = part["citations"][0]
            readback = self.request("/api/evidence?" + urlencode(
                {key: ref[key] for key in ("id", "version", "as_of") if key in ref}))
            self.assertEqual((readback["id"], readback["version"]), (ref["id"], ref["version"]), part)
            self.assertTrue(readback.get("body"), readback)
        self.assertNotIn("order", response, response)

    def test_independent_shipping_and_specification_questions_both_have_sources(self):
        for endpoint in (dialogue.CHAT, dialogue.KNOWLEDGE):
            for text, topics in (
                (f"我自己要问网站一般付款后多久发货？顺便问下{CLIP_MASS}", ["shipping", "specification"]),
                (f"{CLIP_MASS}另外你们通常几天出库？", ["specification", "shipping"]),
            ):
                with self.subTest(endpoint=endpoint, text=text):
                    response = self.play(endpoint, [text])
                    self.assert_public_parts(response, topics)
                    self.assertEqual(response["facts"]["dispatch_hours"], 24, response)
                    self.assertEqual(response["facts"]["answer_value"], 320, response)
                    self.assertEqual(response["context"]["knowledge_variant"], "拉链款", response)

    def test_past_policy_uses_selected_day_when_a_specification_was_first(self):
        answer = self.request(dialogue.CHAT, {
            "messages": [{"role": "user", "content": f"{CLIP_MASS}另外正常多久发货？"}],
            "context": {"as_of": "2026-09-30"},
        })
        self.assert_public_parts(answer, ["specification", "shipping"])
        self.assertEqual(answer["facts"]["dispatch_hours"], 48, answer)
        self.assertEqual(answer["parts"][1]["citations"][0]["version"], "v1", answer)
        self.assertEqual(answer["context"]["as_of"], "2026-09-30", answer)

    def test_quoted_past_request_does_not_become_a_current_subquestion(self):
        for endpoint in (dialogue.CHAT, dialogue.KNOWLEDGE):
            for quote in (
                "那句话是群里转来的：《一般要等几天发货？》只供你看看。",
                "同事转发了「发票怎么申请？」当背景。",
                '我问过“保修有几年？”只是给你参考。',
                "群里转来的《CO-1007 这笔单最后结账是多少？》只是举例。",
            ):
                with self.subTest(endpoint=endpoint, quote=quote):
                    response = self.play(endpoint, [f"{quote}我自己关心的是{CLIP_MASS}"])
                    self.assert_public_parts(response, ["specification"])
                    self.assertIn("320克", response["text"], response)

    def test_explicitly_adopted_or_directly_quoted_policy_remains_current(self):
        for endpoint in (dialogue.CHAT, dialogue.KNOWLEDGE):
            for policy in (
                "这次我问的是《一般多久发货？》",
                "群里转来的《一般多久发货？》，也正是我现在想问的。",
            ):
                with self.subTest(endpoint=endpoint, policy=policy):
                    reply = self.play(endpoint, [f"{policy} 另外{CLIP_MASS}"])
                    self.assert_public_parts(reply, ["shipping", "specification"])

    def test_known_policy_retains_uncovered_part_without_borrowed_evidence(self):
        for endpoint in (dialogue.CHAT, dialogue.KNOWLEDGE):
            with self.subTest(endpoint=endpoint):
                answer = self.play(endpoint, ["下单后一般多久发货？另问拾光素描夹拉链款能否作为攀爬支架使用？"])
                fields = answer["parts"]
                self.assertEqual(len(fields), 2, answer)
                self.assertEqual((fields[0]["topic"], fields[0]["action"]), ("shipping", "answer"), answer)
                self.assertTrue(fields[0]["citations"], answer)
                self.assertFalse(fields[1]["citations"], answer)

    def test_other_part_is_not_a_discourse_marker_for_whole_product(self):
        for endpoint in (dialogue.CHAT, dialogue.KNOWLEDGE):
            with self.subTest(endpoint=endpoint):
                reply = self.play(endpoint, ["拾光素描夹拉链款，另外一个部件的净重是多少？"])
                self.assert_non_answer(reply)

    def test_checkout_amount_is_paid_with_owner_and_hides_order_existence_from_others(self):
        endpoint = BASE + "/chat"
        for question, extras in (
            (CHECKOUT, {}),
            ("请帮我看这单当时买单一共是多大一笔钱？", {"order_id": "CO-1007"}),
            ("CO-1007 订单那会儿结账一共几块钱？", {}),
        ):
            with self.subTest(question=question):
                body = {"question": question, **extras}
                status, owner = self.fixture.request(self.base, endpoint, body, token=self.fixture.a)
                self.assertEqual(status, 200, owner)
                self.assertEqual(owner["topic"], "payment", owner)
                self.assertEqual(owner["facts"]["amount_scope"], "order", owner)
                self.assertEqual(owner["facts"]["paid_cents"], 9300, owner)
                self.assertEqual(owner["source"]["id"], "CO-1007", owner)
                guest = self.fixture.request(self.base, endpoint, body)
                foreign = self.fixture.request(self.base, endpoint, body, token=self.fixture.b)
                unknown = {"question": question.replace("CO-1007", "CO-9999"),
                           **({"order_id": "CO-9999"} if extras else {})}
                missing = self.fixture.request(self.base, endpoint, unknown, token=self.fixture.b)
                self.assertEqual((guest[0], foreign[0]), (401, 404), (guest, foreign))
                self.assertEqual(foreign, missing)

    def test_checkout_does_not_turn_line_refund_policy_or_conflict_into_a_paid_total(self):
        endpoint = BASE + "/chat"
        for question, required in (
            ("CO-1007，L1 这一行买单一共多大一笔钱？", "line"),
            ("我这单当时结账花掉多大一笔钱？", None),
            ("CO-1007 之前结账，现在退款能退多少？", None),
            ("CO-1007 结账后运费另收多少？", None),
            ("CO-1007 结账后还有多少退款吗？", None),
            ("CO-1007 结账后多久发货？", None),
            ("CO-1007 这笔订单结账后最早哪天能发货，花的时间多长？", None),
            ("CO-1007 如果用了没用过的折扣再结账一共多少钱？", None),
        ):
            with self.subTest(question=question):
                status, response = self.fixture.request(self.base, endpoint, {"question": question}, token=self.fixture.a)
                self.assertEqual(status, 200, response)
                if required:
                    self.assertEqual(response["facts"]["amount_scope"], required, response)
                    self.assertEqual(response["facts"]["line_paid_cents"], 9300, response)
                    self.assertNotIn("paid_cents", response["facts"], response)
                else:
                    self.assertFalse(PAYMENT_KEYS & response.get("facts", {}).keys(), response)
                    if "我这单" in question:
                        self.assertEqual(response["missing"], ["order_id"], response)

    def test_public_endpoint_cannot_answer_colloquial_order_amount(self):
        for endpoint in (dialogue.CHAT, dialogue.KNOWLEDGE):
            with self.subTest(endpoint=endpoint):
                reply = self.play(endpoint, [f"{CHECKOUT}另外{CLIP_MASS}"])
                self.assertNotIn("order", reply, reply)
                self.assertFalse(PAYMENT_KEYS & reply.get("facts", {}).keys(), reply)
                self.assertEqual(len(reply["parts"]), 2, reply)
                self.assertFalse(reply["parts"][0]["citations"], reply)
                self.assertEqual(reply["parts"][1]["facts"]["answer_value"], 320, reply)

    def test_two_public_subquestions_stay_answerable_when_private_payment_is_gated(self):
        question = f"{CLIP_MASS}另外{CHECKOUT}还想问，平常多久发货？"
        for endpoint in (dialogue.CHAT, dialogue.KNOWLEDGE):
            with self.subTest(endpoint=endpoint):
                reply = self.play(endpoint, [question])
                spec, gate, policy = reply["parts"]
                self.assertEqual((spec["topic"], policy["topic"]), ("specification", "shipping"), reply)
                self.assertEqual((spec["facts"]["answer_value"], policy["facts"]["dispatch_hours"]), (320, 24), reply)
                self.assertEqual(gate["action"], "clarify" if endpoint == dialogue.CHAT else "uncovered", reply)
                self.assertFalse(gate["citations"], reply)
                self.assertFalse(PAYMENT_KEYS & reply.get("facts", {}).keys(), reply)
                self.assertEqual((reply["facts"]["answer_value"], reply["facts"]["dispatch_hours"]), (320, 24), reply)


if __name__ == "__main__":
    unittest.main(verbosity=2)
