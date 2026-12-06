"""Loopback checks for reported questions and signed colloquial order enquiries."""

import unittest
from urllib.parse import urlencode

import verify_v10_dialogue as dialogue
from verify_backend import BASE, SALES


PAID_FACTS = {"paid_cents", "paid_unit_cents", "line_paid_cents"}
SPEC = "苇线画纸夹翻页款本体净重是多少？"


class ServiceContext(dialogue.DialogueAcceptance):
    def test_reported_questions_do_not_route_to_policy_or_orders(self):
        for route in (dialogue.CHAT, dialogue.KNOWLEDGE):
            for background in (
                "同事从外部群给我贴了一句：《下单完成后你们多久从库里发货？》我把群聊原句转给你了解前因。",
                "群里刚转来一句《正常付款后多久才发货？》仅作参考。",
                "《要怎样查 CO-1007 花了多少钱？》是同事转给我的例子。",
                "朋友上一条消息写的是「签收几天内可以申请退货？」。这里只是背景。",
                "群里刚转来一句：下单后你们一般几天发货？",
                "群里刚转来一句《正常付款后多久才发货？》这个不是我想问的。",
            ):
                with self.subTest(route=route, background=background):
                    reply = self.play(route, [f"{background}仅回答我自己的问题：{SPEC}"])
                    self.assertEqual([part["topic"] for part in reply.get("parts", [reply])],
                                     ["specification"], reply)
                    self.assertEqual(reply["facts"]["answer_value"], 345, reply)
                    ref, = reply["citations"]
                    source = self.request("/api/evidence?" + urlencode(
                        {key: ref[key] for key in ("id", "version")}))
                    self.assertIn("345", source["body"], source)

    def test_current_question_can_adopt_the_reported_quote(self):
        for route in (dialogue.CHAT, dialogue.KNOWLEDGE):
            for question, expected in (
                (f"同事给我贴了一句：《你们下单付款后多久发货？》这就是我现在想问的。另问{SPEC}", 345),
                ("群里刚转来一句《正常付款后多久才发货？》这个也是我现在想问的。米丘厨房钟按键款自身重量是多少？", 72),
            ):
                with self.subTest(route=route, question=question):
                    reply = self.play(route, [question])
                    self.assertEqual([(part["topic"], part["action"]) for part in reply["parts"]],
                                     [("shipping", "answer"), ("specification", "answer")], reply)
                    self.assertEqual(reply["facts"]["dispatch_hours"], 24, reply)
                    self.assertEqual(reply["facts"]["answer_value"], expected, reply)

    def test_signed_checkout_rephrasing_preserves_order_ownership(self):
        for question, kwargs in (
            ("CO-1001 处在门店最终买完单那次，我究竟给出去几多钱？", {}),
            ("这笔在店里结完账那会儿，我当时付出去几多钱？", {"order_id": "CO-1001"}),
            ("CO-1001 我最后买完单总共掏了多少人民币？", {}),
        ):
            with self.subTest(question=question):
                endpoint = BASE + "/chat"
                payload = {"question": question, **kwargs}
                status, reply = self.fixture.request(self.base, endpoint, payload, token=self.fixture.a)
                self.assertEqual(status, 200, reply)
                self.assertEqual(reply["topic"], "payment", reply)
                self.assertEqual(reply["facts"].get("amount_scope"), "order", reply)
                self.assertEqual(reply["facts"].get("paid_cents"), 11900, reply)
                self.assertEqual(reply["source"]["id"], "CO-1001", reply)
                guest = self.fixture.request(self.base, endpoint, payload)
                stranger = self.fixture.request(self.base, endpoint, payload, token=self.fixture.b)
                nonexistent = {"question": question.replace("CO-1001", "CO-9999"),
                               **({"order_id": "CO-9999"} if kwargs else {})}
                self.assertEqual(guest[0], 401, guest)
                self.assertEqual(stranger[0], 404, stranger)
                self.assertEqual(stranger, self.fixture.request(self.base, endpoint, nonexistent, token=self.fixture.b))

    def test_signed_refund_query_returns_real_claim_not_original_shipment(self):
        status, created = self.fixture.request(self.base, SALES, {
            "order_id": "CO-1007", "line_id": "L1", "quantity": 1, "kind": "return", "opened": False,
            "reason": "退款查询验证", "request_id": "v16-refund-read",
        }, token=self.fixture.a)
        self.assertEqual(status, 201, created)
        claim_id = created["claim"]["id"]
        cases = (
            ("CO-1007 原来退掉的那笔钱有回到我账上吗？帮我看返还那笔的进度。", {}),
            ("上次这笔退回来的钱，到我卡上了没有？", {"order_id": "CO-1007"}),
            ("CO-1007 退的钱原路返回了吗，帮我核实一下进度。", {}),
        )
        for question, kwargs in cases:
            with self.subTest(question=question):
                endpoint = BASE + "/chat"
                payload = {"question": question, **kwargs}
                status, reply = self.fixture.request(self.base, endpoint, payload, token=self.fixture.a)
                self.assertEqual(status, 200, reply)
                self.assertEqual(reply["topic"], "after_sales", reply)
                self.assertEqual([(claim["id"], claim["status"]) for claim in reply["facts"]["claims"]],
                                 [(claim_id, "submitted")], reply)
                self.assertNotIn("已签收", reply["text"], reply)
                self.assertNotIn("已到账", reply["text"], reply)
                self.assertFalse(PAID_FACTS & reply["facts"].keys(), reply)
                self.assertEqual(self.fixture.request(self.base, endpoint, payload)[0], 401)
                self.assertEqual(self.fixture.request(self.base, endpoint, payload, token=self.fixture.b)[0], 404)
        status, reply = self.fixture.request(self.base, BASE + "/chat", {
            "question": "CO-1007 原购物流签收了吗？另外，退的钱到我账上没有？"
        }, token=self.fixture.a)
        self.assertEqual(status, 200, reply)
        self.assertEqual([part["topic"] for part in reply["parts"]], ["shipping", "after_sales"], reply)

    def test_hypothetical_or_other_monetary_questions_are_not_paid_totals(self):
        for question in (
            "CO-1001 如果现在参加满减，整单重新买完单要给出去几多钱？",
            "CO-1001 买完单以后补寄运费还得给出去几多钱？",
            "CO-1001 退的钱什么时候回到我卡上？",
        ):
            with self.subTest(question=question):
                status, reply = self.fixture.request(self.base, BASE + "/chat", {"question": question}, token=self.fixture.a)
                self.assertEqual(status, 200, reply)
                self.assertFalse(PAID_FACTS & reply.get("facts", {}).keys(), reply)

    def test_refund_gate_remains_distinct_from_public_return_policy(self):
        for route in (dialogue.CHAT, dialogue.KNOWLEDGE):
            with self.subTest(route=route):
                answer = self.play(route, ["CO-1007 退回来的钱进我卡上没有？"])
                self.assertIn("授权" if route == dialogue.KNOWLEDGE else "顾客会话", answer["text"], answer)
                self.assertFalse(answer["citations"], answer)
                self.assertFalse({"claims", "status", *PAID_FACTS} & answer.get("facts", {}).keys(), answer)
        status, reply = self.fixture.request(self.base, BASE + "/chat",
                                             {"question": "退回来的钱进我卡上没有？"}, token=self.fixture.a)
        self.assertEqual(status, 200, reply)
        self.assertEqual(reply["missing"], ["order_id"], reply)


if __name__ == "__main__":
    unittest.main(verbosity=2)
