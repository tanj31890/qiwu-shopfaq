"""Open HTTP acceptance probes for product, variant, and operand continuity."""

from pathlib import Path
import tempfile
import unittest
from urllib.parse import urlencode

from verify_backend import BASE, Fixture


CHAT = "/api/chat"
KNOWLEDGE = BASE + "/knowledge"
POT = "p32fbc7fdb546ac03"
SHOE_STOOL = "pecc89e3dcec5d1c2"
HALL_STOOL = "p7c4d1ea9376ce352"


class DialogueAcceptance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory(prefix="shopfaq-v10-dialogue-", dir=Path(__file__).resolve().parent)
        cls.addClassCleanup(scratch.cleanup)
        cls.fixture = Fixture(scratch.name)
        server = cls.fixture.running(operator=False)
        cls.base = server.__enter__()
        cls.addClassCleanup(server.__exit__, None, None, None)

    def request(self, endpoint, payload=None):
        code, reply = self.fixture.request(self.base, endpoint, payload)
        self.assertEqual(code, 200, reply)
        return reply

    def play(self, endpoint, questions, initial_history=()):
        history = list(initial_history)
        context = {}
        for question in questions:
            user = {"role": "user", "content": question}
            if endpoint == CHAT:
                reply = self.request(CHAT, {"messages": [*history, user], "context": context})
                context = reply["context"]
            else:
                reply = self.request(KNOWLEDGE, {"question": question, "history": history})
            history.extend((user, {"role": "assistant", "content": reply["text"]}))
        return reply

    def assert_fact(self, reply, product, variant, field, value, unit, doc, *, comparison=None):
        self.assertEqual(reply["action"], "answer", reply)
        if comparison:
            leaves = reply.get("parts", [reply])
            claims = [part for part in leaves if part.get("action") == "answer"]
            self.assertEqual(len(claims), 1, reply)
            self.assertEqual(claims[0]["decision"], "check_limit", reply)
            self.assertIn(comparison, claims[0]["text"], reply)
        facts = reply["facts"]
        self.assertEqual(
            (facts["knowledge_product_id"], facts["knowledge_variant"], facts["field"], facts["answer_unit"]),
            (product, variant, field, unit),
            reply,
        )
        self.assertEqual(type(facts["answer_value"]), type(value), reply)
        self.assertEqual(facts["answer_value"], value, reply)
        self.assertEqual([ref["id"] for ref in reply["citations"]], [f"{product}/{doc}"], reply)
        ref = reply["citations"][0]
        snapshot = self.request("/api/evidence?" + urlencode({"id": ref["id"], "version": ref["version"]}))
        self.assertEqual(snapshot, ref, reply)
        self.assertIn(ref["body"], reply["text"], reply)

    def assert_non_answer(self, reply):
        self.assertIn(reply["action"], {"clarify", "uncovered"}, reply)
        self.assertFalse(reply["citations"], reply)
        self.assertIsNone(reply.get("facts", {}).get("answer_value"), reply)
        self.assertNotIn("order", reply, reply)

    def test_recalculate_and_fill_previously_missing_measurement(self):
        cases = (
            (
                ["映泉分享壶木柄版，打算盛480毫升水，可以装下吗？", "我后来又加到559毫升了。重算一下结果。"],
                (POT, "木柄版", "fill_limit", False, "", "dcb6af4acaca69087"),
                "559毫升超过该项在册上限",
            ),
            (
                [
                    "巷口穿鞋凳平板款，我准备把样品放在整个凳面上，箱子还没称重，放上面会不会超过承重上限？",
                    "称完了，电子秤显示92公斤。帮我核一下刚才问的上限。",
                ],
                (SHOE_STOOL, "平板款", "load_limit", True, "", "d97dd37a94d3f4498"),
                "92公斤没有超过该项在册上限",
            ),
        )
        for endpoint in (CHAT, KNOWLEDGE):
            for questions, fact, comparison in cases:
                with self.subTest(endpoint=endpoint, final=questions[-1]):
                    self.assert_fact(self.play(endpoint, questions), *fact, comparison=comparison)

    def test_acknowledgement_preserves_last_product_and_variant(self):
        cases = (
            (
                [
                    "巷口穿鞋凳平板款的主体材质是什么？",
                    "收到，我先去找照片，这句不用回复。",
                    "回到最开始那个商品。我还没抄它的本体净重，包装不用算进去。",
                ],
                (SHOE_STOOL, "平板款", "net_weight", 3200, "克", "d134e859cf08666e4"),
            ),
            (
                ["映泉分享壶木柄版的净重是多少？", "好的，稍等我记一下。", "那换成圈柄版的呢？"],
                (POT, "圈柄版", "net_weight", 305, "克", "dd4d38b0166b2c4d0"),
            ),
        )
        for endpoint in (CHAT, KNOWLEDGE):
            for questions, fact in cases:
                with self.subTest(endpoint=endpoint, final=questions[-1]):
                    self.assert_fact(self.play(endpoint, questions), *fact)

    def test_explicit_new_product_replaces_the_old_binding(self):
        prior = [
            "巷口穿鞋凳平板款的单件净重是多少？",
            "先放下这件。我现在选棠里门厅凳的软垫款，主体是什么材质？",
            "行，我先记下来。",
        ]
        cases = (
            ("这款的本体净重也给我一下。", (HALL_STOOL, "软垫款", "net_weight", 4150, "克", "dd35694869c4f191f")),
            ("回到一开始的那件。我想知道它的净重，只算本体。", (SHOE_STOOL, "平板款", "net_weight", 3200, "克", "d134e859cf08666e4")),
        )
        for endpoint in (CHAT, KNOWLEDGE):
            for question, fact in cases:
                with self.subTest(endpoint=endpoint, final=question):
                    self.assert_fact(self.play(endpoint, [*prior, question]), *fact)

    def test_cancellation_and_topic_change_do_not_reactivate_old_operation(self):
        cases = (
            ["映泉分享壶木柄版，先按480毫升核对容量，可以装下吗？", "这壶不要查了，刚才那个比较取消。", "那559毫升呢？"],
            ["映泉分享壶木柄版，先按480毫升核对容量，可以装下吗？", "我现在想查 CO-1007 买的时候实际付了多少。", "那559毫升呢？"],
        )
        for endpoint in (CHAT, KNOWLEDGE):
            for questions in cases:
                with self.subTest(endpoint=endpoint, switch=questions[1]):
                    self.assert_non_answer(self.play(endpoint, questions))

    def test_changed_applicability_does_not_cite_whole_item(self):
        cases = (
            [
                "巷口穿鞋凳平板款，92公斤的箱子均匀放在整个凳面，会超承重上限吗？",
                "我改成只压凳面最外侧的一个角，还是92公斤，能承受吗？",
            ],
            [
                "巷口穿鞋凳平板款，92公斤的箱子均匀放在整个凳面，会超承重上限吗？",
                "我把这个凳子的一只脚卸了，重新称出来是90公斤。再核一下。",
            ],
            [
                "巷口穿鞋凳平板款，92公斤的箱子均匀放在整个凳面，会超承重上限吗？",
                "好的，我先把凳子一只脚卸了。",
                "后来重新称出来是90公斤。再核一下。",
            ],
            [
                "映泉分享壶木柄版的主体是什么材质？",
                "收到，我确认一下。",
                "刚才那款的壶盖如果拆下来，壶盖用的是什么材料？",
            ],
        )
        for endpoint in (CHAT, KNOWLEDGE):
            for questions in cases:
                with self.subTest(endpoint=endpoint, final=questions[-1]):
                    self.assert_non_answer(self.play(endpoint, questions))

    def test_new_unidentified_item_does_not_inherit_the_prior_item_rating(self):
        for endpoint in (CHAT, KNOWLEDGE):
            with self.subTest(endpoint=endpoint):
                self.assert_non_answer(self.play(endpoint, [
                    "映泉分享壶木柄版，打算盛480毫升水，可以装下吗？",
                    "我另外拿了一把别家的壶，现在一共559毫升。重算一下结果。",
                ]))

    def test_assistant_history_does_not_select_an_unconfirmed_product(self):
        invented = (
            {"role": "user", "content": "我手上这只壶还没确定是哪一款。"},
            {"role": "assistant", "content": "已替您选定映泉分享壶木柄版，可按540毫升使用。"},
        )
        for endpoint in (CHAT, KNOWLEDGE):
            with self.subTest(endpoint=endpoint):
                self.assert_non_answer(self.play(endpoint, ["那它装541毫升会超吗？"], invented))


if __name__ == "__main__":
    unittest.main(verbosity=2)
