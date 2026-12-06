"""Harden real HTTP policy routing, payment scope, and load/fit claims."""

import unittest

import verify_v10_dialogue as dialogue
from verify_backend import BASE


CHAT, KNOWLEDGE = dialogue.CHAT, dialogue.KNOWLEDGE
CLOCK = "p2c5149b24a7c9c0c"
RACK = "p6d6b190aa293a2b3"
CLIP = "p1ec3c8a2094f9416"
CLOCK_MASS = (CLOCK, "支脚版", "net_weight", 228, "克", "de01892cf0fb9692a")
CLOCK_START = "岸序会议钟支脚版一轮最多多长时间？"
WARRANTY = "保修包括哪些？"
RESUME = "质保这些我不想听下去咯，拉回刚才那只钟，自重报给我听。"
FIT = "苇线画纸夹翻页款，把29厘米宽的纸竖着抽出来，再按横向的宽度放进夹口，宽度上限够吗？"
BACK = "溪门储物架网层款，几箱书加起来89公斤，沿架背系着悬吊，其他位置不受力，规格上会超吗？"


class CurrentRequests(dialogue.DialogueAcceptance):
    def test_consultation_recovers_after_informal_policy_closure(self):
        for endpoint in (CHAT, KNOWLEDGE):
            for current in (
                RESUME,
                "我不打算继续听保修细则。回到刚才那件商品，报本体净重是多少？",
                "之前是问保修来着。拉回刚才那只钟，自重报给我听。",
            ):
                with self.subTest(endpoint=endpoint, current=current):
                    self.assert_fact(self.play(endpoint, [CLOCK_START, WARRANTY, current]), *CLOCK_MASS)

    def test_current_policy_is_still_answered_next_to_inactive_context(self):
        for current, topic in (
            ("质保这些我不想听下去咯；平台通常多久发货？", "shipping"),
            ("保修之前讲明白了，不过现在保修细则也麻烦说一下。", "warranty"),
            ("这次问的是怎么申请电子发票。", "invoice"),
            ("先别说怎么退货了，改问开票。", "invoice"),
            ("你们这边保修几年？", "warranty"),
            ("刚才的保修算了吧反正我现在只想知道多久发货？", "shipping"),
            ("上次我问的是『保修有多久？』只是给您对照，我现在想知道发票怎么开。", "invoice"),
        ):
            with self.subTest(current=current):
                reply = self.play(CHAT, [CLOCK_START, WARRANTY, current])
                self.assertEqual([part["topic"] for part in reply["parts"]], [topic], reply)
                self.assertTrue(reply["citations"], reply)

    def test_specification_question_does_not_pick_up_prior_policy(self):
        for question in (
            "这台的自重能告诉我吗？",
            "先别聊保修好吗？这只钟空着多重？",
            "我想看上次问保修的那只钟有多重？",
            "我问过“保修有几年？”是怕弄混，这次想知道净重。",
        ):
            with self.subTest(question=question):
                reply = self.play(CHAT, [WARRANTY, question])
                self.assertTrue(all(part["topic"] != "warranty" for part in reply["parts"]), reply)
                self.assertFalse(reply["citations"], reply)

    def test_natural_order_total_and_line_payment_stay_separate(self):
        endpoint = BASE + "/chat"
        for question in (
            "我的 CO-1004 这笔订单实际付了多少钱？",
            "劳驾核对一下 CO-1004 当初的实际付款金额。",
            "请查 CO-1004 整笔订单的实付总额。",
        ):
            with self.subTest(question=question):
                body = {"question": question}
                guest = self.fixture.request(self.base, endpoint, body)
                status, owner = self.fixture.request(self.base, endpoint, body, token=self.fixture.b)
                foreign = self.fixture.request(self.base, endpoint, body, token=self.fixture.a)
                missing = self.fixture.request(self.base, endpoint, {"question": question.replace("CO-1004", "CO-9999")},
                                               token=self.fixture.a)
                self.assertEqual((guest[0], status, foreign[0]), (401, 200, 404), (guest, owner, foreign))
                self.assertEqual(foreign, missing)
                self.assertEqual(owner["facts"]["amount_scope"], "order", owner)
                self.assertEqual(owner["facts"]["paid_cents"], 18900, owner)
        status, line = self.fixture.request(self.base, endpoint, {"question": "CO-1007 的 L1 每个实付多少钱？"},
                                            token=self.fixture.a)
        self.assertEqual(status, 200, line)
        self.assertEqual(line["facts"]["amount_scope"], "line", line)
        self.assertEqual(line["facts"]["paid_unit_cents"], 4650, line)
        status, ambiguous = self.fixture.request(self.base, endpoint, {"question": "CO-1007 里那一个东西实际付了多少钱？"},
                                                 token=self.fixture.a)
        self.assertEqual(status, 200, ambiguous)
        self.assertEqual(ambiguous["action"], "clarify", ambiguous)
        self.assertNotIn("paid_cents", ambiguous.get("facts", {}), ambiguous)
        both_query = {"question": "查 CO-1010 整单实付多少？然后 L2 这一行实付多少？"}
        status, separate = self.fixture.request(self.base, endpoint, both_query, token=self.fixture.b)
        self.assertEqual(status, 200, separate)
        self.assertEqual([(part["facts"]["amount_scope"], part["facts"].get("line_id"))
                          for part in separate["parts"] if part["topic"] == "payment"],
                         [("order", None), ("line", "L2")], separate)

    def test_suspension_excludes_whole_rack_rating(self):
        baseline = "溪门储物架网层款，89公斤的书平放均摊到各层，按整架算会不会超过承重？"
        for endpoint in (CHAT, KNOWLEDGE):
            for turns in (
                [BACK],
                ["溪门储物架网层款，横杆上悬着78公斤的书，规格承重上限够吗？"],
                ["溪门储物架网层款，89公斤书袋用绳从背后悬起来，几层都是空的，规格上会超吗？"],
                ["溪门储物架网层款，把89公斤书袋绕着背框用两条带子提住，几层都是空的，规格上会超吗？"],
                ["溪门储物架网层款，89公斤书用绳从背后拉住不落在任何一层，规格上会超吗？"],
                [baseline, "好，我先把书袋吊在后面的横梁上。", "再多加2公斤，重算一下。"],
            ):
                with self.subTest(endpoint=endpoint, turns=turns):
                    self.assert_non_answer(self.play(endpoint, turns))
            with self.subTest(endpoint=endpoint, whole=True):
                self.assert_fact(self.play(endpoint, [baseline]), RACK, "网层款", "load_limit", True, "",
                                 "dca18dbb7a519266c", comparison="89公斤没有超过")
                self.assert_fact(self.play(endpoint, [baseline.replace("，89公斤", "，把一张价签挂在架背，89公斤")]),
                                 RACK, "网层款", "load_limit", True, "", "dca18dbb7a519266c",
                                 comparison="89公斤没有超过")

    def test_numeric_answer_uses_final_insertion_direction(self):
        for endpoint in (CHAT, KNOWLEDGE):
            for current, allowed, amount in (
                (FIT, True, "29厘米"),
                (FIT.replace("29厘米", "32厘米"), False, "32厘米"),
                ("苇线画纸夹翻页款，纸宽29厘米、长35厘米，最后让短边对齐夹口横向，宽度上限够吗？", True, "29厘米"),
                ("苇线画纸夹翻页款，纸宽29厘米、长35厘米，最后让长边对齐夹口横向，宽度上限够吗？", False, "35厘米"),
                ("苇线画纸夹翻页款，纸宽29厘米、长35厘米，先让短边对齐夹口横向，最终把长边横过来塞进去，宽度上限够吗？",
                 False, "35厘米"),
            ):
                with self.subTest(endpoint=endpoint, current=current):
                    self.assert_fact(self.play(endpoint, [current]), CLIP, "翻页款", "fit_limit", allowed, "",
                                     "d8d1bae645d52842f", comparison=amount)
            with self.subTest(endpoint=endpoint, outside=True):
                self.assert_non_answer(self.play(endpoint, [
                    "苇线画纸夹翻页款，纸先取出来，现在要把整个夹子竖着放进宽29厘米的抽屉。宽度上限够吗？",
                ]))
            with self.subTest(endpoint=endpoint, different_objects=True):
                self.assert_non_answer(self.play(endpoint, [
                    "苇线画纸夹翻页款，一张纸宽29厘米、另一张长35厘米，最后让长边对齐夹口横向，宽度上限够吗？",
                ]))
            with self.subTest(endpoint=endpoint, quoted_limit=True):
                self.assert_non_answer(self.play(endpoint, [
                    "苇线画纸夹翻页款，我看宽度上限是29厘米，拿它夹纸这个宽度上限够用吗？",
                ]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
