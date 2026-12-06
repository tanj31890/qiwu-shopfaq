"""Check that each public claim uses the right actor, operand and evidence."""

import unittest

import verify_v19_requests as fixture


class EvidenceProvenance(unittest.TestCase):
    semantic = False
    setUpClass = classmethod(fixture.CurrentRequests.setUpClass.__func__)
    request = fixture.CurrentRequests.request
    play = fixture.CurrentRequests.play
    assert_leaves = fixture.CurrentRequests.assert_leaves
    assert_fact = fixture.CurrentRequests.assert_fact
    assert_non_answer = fixture.CurrentRequests.assert_non_answer

    def test_selected_variant_and_adopted_time_question_remain_independent(self):
        for endpoint in fixture.ROUTES:
            for stance, expected_topics in (
                ("这一段只是交代出处。", ["specification"]),
                ("这句我先放着，不过这个问题我现在也想问。", ["specification", "shipping"]),
                ("这个问题我现在也想问。", ["specification", "shipping"]),
                ("这句话也是我现在想问的。", ["specification", "shipping"]),
                ("这个问题我现在也想问，但后来决定先不问这句。", ["specification"]),
            ):
                prompt = ("小岩香料罐勺盖款。店内培训例题写着「付款后一般什么时候才发货？」"
                          + stance + "再问额定容量有多少？")
                with self.subTest(endpoint=endpoint, stance=stance):
                    reply = self.play(endpoint, [prompt])
                    parts = {part["topic"]: part for part in self.assert_leaves(reply, expected_topics)}
                    self.assertEqual(parts["specification"]["facts"]["answer_value"], 220, reply)
                    if "shipping" in expected_topics:
                        self.assertEqual(parts["shipping"]["facts"]["dispatch_hours"], 24, reply)

    def test_comma_alone_preserves_demo_source_until_the_actual_buyer_measurement(self):
        marker = "使用手册的配图里面，左侧是蓝杯，示范用的那一杯盛了84毫升。"
        reading = "我现场用量筒读出的是手边这份107毫升。"
        for endpoint in fixture.ROUTES:
            for premise in (marker + reading, reading + marker, marker[:-1] + "，我手边这杯有107毫升。"):
                question = ("泊站分装瓶掀盖款。" + premise
                            + "打算把自己这份装进瓶，能装完吗？再告诉我这个款式在册的容量上限多少。")
                with self.subTest(endpoint=endpoint, premise=premise):
                    reply = self.play(endpoint, [question])
                    parts = self.assert_leaves(reply, ["specification", "specification"])
                    self.assertCountEqual([part["facts"]["answer_value"] for part in parts], [False, 100], reply)
                    compared = next(part for part in parts if part["decision"] == "check_limit")
                    self.assertIn("107毫升", compared["text"], reply)
                    self.assertNotIn("84毫升", compared["text"], reply)
            self.assert_non_answer(self.play(endpoint, [
                "泊站分装瓶掀盖款。" + marker + "我自己这一杯还没量过，倒进去能装完吗？",
            ]))
            self.assert_non_answer(self.play(endpoint, [
                "泊站分装瓶掀盖款。" + marker + "手边这杯打算装进去，能装完吗？",
            ]))

    def test_whole_load_fact_and_applied_load_each_keep_their_scope(self):
        start = "丘原分层车浅盘款，先给我整车标称的载重上限是多少，21公斤器材"
        for endpoint in fixture.ROUTES:
            for setup, action, comparison in (
                ("整个底面平放在整块托盘上、均匀受力", "answer", True),
                ("底面悬离托盘，后沿金属小夹固定并承担全部重量", "uncovered", None),
            ):
                question = start + setup + "，照这样会不会超承重？"
                with self.subTest(endpoint=endpoint, setup=setup):
                    reply = self.play(endpoint, [question])
                    parts = self.assert_leaves(reply, ["specification", "specification"])
                    fact = next(leaf for leaf in parts if leaf["decision"] == "fact")
                    other = next(leaf for leaf in parts if leaf["decision"] != "fact")
                    self.assertEqual(fact["facts"]["answer_value"], 32, reply)
                    self.assertEqual(other["action"], action, reply)
                    self.assertIs(other["facts"]["answer_value"], comparison, reply)
                    if comparison is None:
                        self.assertFalse(other["citations"], reply)
                    else:
                        self.assertIn("21公斤", other["text"], reply)

    def test_amount_batches_do_not_describe_a_product_revision(self):
        stem = "稻湾密封桶旋盖款，水龙头接出来一批8.1升，另一批4.2升。"
        for endpoint in fixture.ROUTES:
            for assignment, expected, amount in (
                ("两批都准备灌进这只桶里，容量够装吗？", False, "8.1升 + 4.2升"),
                ("两批水现在都要灌进这只桶，容量够装吗？", False, "8.1升 + 4.2升"),
                ("两批水并不都要灌进这只桶，这只桶里只倒8.1升水，容量够装吗？", True, "8.1升"),
                ("4.2升那批移进另一只桶。这只桶可以装下刚才这8.1升吗？", True, "8.1升"),
            ):
                with self.subTest(endpoint=endpoint, assignment=assignment):
                    self.assert_fact(self.play(endpoint, [stem + assignment]), "p3205a7c15a89a3b4", "旋盖款",
                                     "fill_limit", expected, "", "dae07c7938e915fd7", comparison=amount)
            self.assert_non_answer(self.play(endpoint, [
                "稻湾密封桶旋盖款是这批改了内胆的批号B821，能装下8.1升吗？",
            ]))


class ModelEvidenceProvenance(EvidenceProvenance):
    semantic = True


if __name__ == "__main__":
    unittest.main(verbosity=2)
