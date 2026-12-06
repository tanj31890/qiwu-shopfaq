"""Check current request provenance and operation limits through both HTTP routes."""

from urllib.parse import urlencode
import unittest

import verify_v10_dialogue as dialogue
import verify_v18_attribution as attribution


ROUTES, TIMER = attribution.ROUTES, attribution.TIMER


class CurrentRequests(unittest.TestCase):
    semantic = False
    setUpClass = classmethod(attribution.AttributionAcceptance.setUpClass.__func__)
    request = dialogue.DialogueAcceptance.request
    play = dialogue.DialogueAcceptance.play
    assert_fact = dialogue.DialogueAcceptance.assert_fact
    assert_non_answer = dialogue.DialogueAcceptance.assert_non_answer

    def assert_leaves(self, reply, expected):
        leaves = reply.get("parts", [reply])
        self.assertCountEqual([part["topic"] for part in leaves], expected, reply)
        for ref in reply["citations"]:
            found = self.request("/api/evidence?" + urlencode({"id": ref["id"], "version": ref["version"]}))
            self.assertEqual(ref, {key: found.get(key) for key in ref}, reply)
            self.assertTrue(found["body"], reply)
        return leaves

    def test_recorded_question_is_answered_only_when_current(self):
        specification = "澄野随行壶按扣款的容量上限是多少？"
        for endpoint in ROUTES:
            for intro, quote, decline, accept in (
                ("旧工单沟通记录里留的是：", "『付款后多久发货？』", "这只是前情。", "这个问题现在我也想问。"),
                ("顾客资料附有旧话", "「付款后最晚多久发货？」", "这一段只供了解来龙去脉。", "我现在也想知道这句的答案。"),
                ("", "“付款后多久发货？”", "这句是转贴的问法示例，不用答这句。", "这个问题我也想请你回答。"),
                ("聊天摘录：", "付款后多久发货？", "这个不用答。", "请帮我回答这句话。"),
            ):
                for before in (True, False):
                    for mark in (decline, accept):
                        passage = intro + quote + mark
                        question = passage + specification if before else specification + passage
                        with self.subTest(endpoint=endpoint, question=question):
                            reply = self.play(endpoint, [question])
                            expected = ["specification"] + (["shipping"] if mark == accept else [])
                            parts = self.assert_leaves(reply, expected)
                            spec = next(part for part in parts if part["topic"] == "specification")
                            self.assertEqual(spec["facts"]["answer_value"], 480, reply)
                            self.assertEqual(len(reply["citations"]), len(expected), reply)

    def test_later_stance_revises_the_same_quote(self):
        source = "旧工单摘录：如果还没付款，付款后多久发货？"
        specification = "澄野随行壶按扣款有多少容量？"
        for endpoint in ROUTES:
            for suffix, expected in (
                ("这个例子不用答。", ["specification"]),
                ("这段只供了解来龙去脉，不过我现在也要问这句。", ["shipping", "specification"]),
                ("这句我也想请你回答，但这句暂时不用答了。", ["specification"]),
            ):
                with self.subTest(endpoint=endpoint, suffix=suffix):
                    reply = self.play(endpoint, [source + suffix + specification])
                    self.assert_leaves(reply, expected)

    def test_background_measurement_and_current_policy_are_kept_distinct(self):
        for endpoint in ROUTES:
            reply = self.play(endpoint, ["澄野随行壶按扣款的容量上限是多少？我刚付款，最迟多久发货？"])
            self.assert_leaves(reply, ["specification", "shipping"])
            self.assertEqual(len(reply["citations"]), 2, reply)
            reply = self.play(endpoint, ["映泉分享壶木柄版，别人说「另一只壶盛了460毫升」。"
                                         "我量筒实读550毫升，这只壶装得下吗？"])
            self.assertEqual(reply["facts"]["answer_value"], False, reply)
            self.assertIn("550毫升", reply["text"], reply)
            self.assertEqual(len(reply["citations"]), 1, reply)

    def test_continuous_rating_does_not_authorize_power_resume(self):
        prior = "栗湾烘焙钟按键款的单次计时上限是多少？"
        for endpoint in ROUTES:
            for request in (
                "倒数设52分钟，走一半把电池抠出来，再装回还能把剩下的走完吗？",
                "设成52分钟，到一半电池掉出来又塞回去，能从刚才停的地方接着数吗？",
                "计时设52分钟，期间插头松开又接上，还能延续之前的进度吗？",
                "定时52分钟，计到中途把电池换了，重新供电能记住进度吗？",
                "设52分钟，先拔开供电线再插回。倒数能在原处往下走吗？",
                "中间换一节电池，装完以后能从断开时的剩余53分钟接着走吗？",
            ):
                for turns in ([f"栗湾烘焙钟按键款，{request}"], [prior, request]):
                    with self.subTest(endpoint=endpoint, turns=turns):
                        reply = self.play(endpoint, turns)
                        self.assert_non_answer(reply)
                        self.assertIn("单次计时上限", reply["text"], reply)
                        self.assertIn("断电后", reply["text"], reply)
            for request in (
                "栗湾烘焙钟按键款，52分钟的倒数全程不换电池，可以一口气走完吗？",
                "栗湾烘焙钟按键款，电池先换好了再设52分钟倒数，能从头走完吗？",
                "栗湾烘焙钟按键款，上次电池拔出后继续倒数说的是另一台。"
                "这台全程有电，设52分钟能一次走完吗？",
            ):
                self.assert_fact(self.play(endpoint, [request]), *TIMER[:3], True, "", TIMER[3], comparison="52分钟")

    def test_independent_nominal_limit_survives_a_power_resume_question(self):
        for endpoint in ROUTES:
            for questions in (
                "栗湾烘焙钟按键款官方标称的单次计时上限是多少？走到半截拆下电池装回，能接着数吗？",
                "栗湾烘焙钟按键款，倒数到半截把电池抠出来装回还能照旧接着走吗？"
                "另外规格卡标称的单次计时上限是多少？",
            ):
                with self.subTest(endpoint=endpoint, question=questions):
                    reply = self.play(endpoint, [questions])
                    leaves = self.assert_leaves(reply, ["specification", "specification"])
                    self.assertCountEqual([leaf["decision"] for leaf in leaves], ["fact", "unknown_field"], reply)
                    fact = next(leaf for leaf in leaves if leaf["decision"] == "fact")
                    other = next(leaf for leaf in leaves if leaf["decision"] == "unknown_field")
                    self.assertEqual(fact["facts"]["answer_value"], 55, reply)
                    self.assertIn("断电后", other["text"], reply)
                    self.assertEqual(len(reply["citations"]), 1, reply)


class ModelCurrentRequests(CurrentRequests):
    semantic = True


if __name__ == "__main__":
    unittest.main(verbosity=2)
