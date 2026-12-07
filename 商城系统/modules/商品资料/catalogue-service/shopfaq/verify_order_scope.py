"""Check explicit quote roles and small support parts through both public interfaces."""

import unittest

import verify_v19_requests as baseline


class ScopeAcceptance(unittest.TestCase):
    semantic = False
    setUpClass = classmethod(baseline.CurrentRequests.setUpClass.__func__)
    request = baseline.CurrentRequests.request
    play = baseline.CurrentRequests.play
    assert_non_answer = baseline.CurrentRequests.assert_non_answer
    assert_fact = baseline.CurrentRequests.assert_fact
    assert_leaves = baseline.CurrentRequests.assert_leaves

    def test_training_script_is_background_until_the_buyer_adopts_it(self):
        for endpoint in baseline.ROUTES:
            lead = "客服演练的话术范本里还有「付款后多久才能发货？」"
            current = "岚际运动壶提环款的标称容量上限是多少？"
            for comment, expected in (
                ("这句我只看来路。", ["specification"]),
                ("这句我只看来路，不过我现在也想知道这句的答案。", ["specification", "shipping"]),
            ):
                with self.subTest(endpoint=endpoint, comment=comment):
                    reply = self.play(endpoint, [lead + comment + current])
                    leaves = self.assert_leaves(reply, expected)
                    by_topic = {leaf["topic"]: leaf["facts"] for leaf in leaves}
                    self.assertEqual(by_topic["specification"]["answer_value"], 550, reply)
                    if "shipping" in expected:
                        self.assertEqual(by_topic["shipping"]["dispatch_hours"], 24, reply)

    def test_explicitly_withdrawn_utterance_is_not_a_public_request(self):
        for endpoint in baseline.ROUTES:
            question = ("「岚际运动壶提环款能装多少水？」这句话我先撤回。"
                        "这次我只问付款后最迟几小时可以发货？")
            reply = self.play(endpoint, [question])
            self.assert_leaves(reply, ["shipping"])
            self.assertEqual(reply["facts"]["dispatch_hours"], 24, reply)

    def test_load_coverage_follows_the_support_not_the_word_for_a_clip(self):
        for endpoint in baseline.ROUTES:
            stem = "齐川显示器台抽屉版，16公斤纸箱。"
            reply = self.play(endpoint, [stem + "箱底根本碰不到托板，全靠侧肋那个小鼻耳独自承受重量。"
                                         "会超过承重上限吗？"])
            self.assert_non_answer(reply)
            self.assertIn("接触点", reply["text"], reply)
            self.assert_fact(
                self.play(endpoint, [stem + "箱底均匀贴在整个托板上，那个小鼻耳只负责限位。会超过承重上限吗？"]),
                "pb0466eb976834ea0", "抽屉版", "load_limit", True, "", "d7af7d3b9c0d29499",
                comparison="16公斤",
            )


class ModelScopeAcceptance(ScopeAcceptance):
    semantic = True


if __name__ == "__main__":
    unittest.main(verbosity=2)
