"""Check utterance ownership, in-context nominal values and carried operation scope."""

import unittest

import verify_v19_requests as fixture


class PublicIntent(unittest.TestCase):
    semantic = False
    setUpClass = classmethod(fixture.CurrentRequests.setUpClass.__func__)
    request = fixture.CurrentRequests.request
    play = fixture.CurrentRequests.play
    assert_fact = fixture.CurrentRequests.assert_fact
    assert_leaves = fixture.CurrentRequests.assert_leaves
    assert_non_answer = fixture.CurrentRequests.assert_non_answer

    def test_internal_training_context_does_not_issue_a_policy_request(self):
        lead = "内训教案口试片段「这边收了款要等几时才发货？」"
        spec = "岚际运动壶提环款的标称容量上限是多少？"
        for endpoint in fixture.ROUTES:
            for suffix, wanted in (
                ("这句留作备课素材而已。", ["specification"]),
                ("这个我起初也要问，不过现在决定先不问这句。", ["specification"]),
                ("这个我起初也要问。", ["specification", "shipping"]),
            ):
                with self.subTest(endpoint=endpoint, suffix=suffix):
                    result = self.play(endpoint, [lead + suffix + spec])
                    parts = self.assert_leaves(result, wanted)
                    self.assertEqual(next(part for part in parts if part["topic"] == "specification")
                                     ["facts"]["answer_value"], 550, result)

    def test_illustration_reading_is_not_the_current_buyer_amount(self):
        lead = "岚际运动壶提环款，教学样图用了别人例子里的570毫升。"
        for endpoint in fixture.ROUTES:
            self.assert_non_answer(self.play(endpoint, [lead + "我这份还没有量过，倒进去一次能装完吗？"]))
            result = self.play(endpoint, [
                lead + "我现场实量出自己这份是480毫升，倒进去一次能装完吗？再给这个款式在册容量。",
            ])
            parts = self.assert_leaves(result, ["specification", "specification"])
            actual = {part["decision"]: part for part in parts}
            self.assertEqual(actual["fact"]["facts"]["answer_value"], 550, result)
            self.assertIs(actual["check_limit"]["facts"]["answer_value"], True, result)
            self.assertIn("480毫升", actual["check_limit"]["text"], result)

    def test_unchanged_support_and_changed_support_go_to_different_evidence(self):
        lead = "溪门储物架整板款，工具箱重52公斤，整个底面是悬空的，重量靠侧边那个夹扣撑住，会超过承重吗？"
        for endpoint in fixture.ROUTES:
            self.assert_non_answer(self.play(endpoint, [lead, "其余都一样，我改用45公斤那个箱子，承重够吗？"]))
            self.assert_fact(self.play(endpoint, [
                lead, "现在改成45公斤工具箱均匀平放在所有层完整层板，搭扣只用于定位，会超承重吗？",
            ]), "p6d6b190aa293a2b3", "整板款", "load_limit", True, "", "dfb194541cd2cd1b4", comparison="45公斤")


class ModelPublicIntent(PublicIntent):
    semantic = True


if __name__ == "__main__":
    unittest.main(verbosity=2)
