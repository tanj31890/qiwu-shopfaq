"""Check independently stated evidence needs and how premises attach in a turn."""

import unittest

import verify_v19_requests as baseline


class BoundRequests(unittest.TestCase):
    semantic = False
    setUpClass = classmethod(baseline.CurrentRequests.setUpClass.__func__)
    request = baseline.CurrentRequests.request
    play = baseline.CurrentRequests.play
    assert_fact = baseline.CurrentRequests.assert_fact
    assert_non_answer = baseline.CurrentRequests.assert_non_answer
    assert_leaves = baseline.CurrentRequests.assert_leaves

    def outcome(self, reply, expected):
        leaves = reply.get("parts", [reply])
        wanted = [(decision, field, value) for decision, field, value in expected]
        self.assertCountEqual(
            [(leaf["decision"], leaf["facts"]["field"], leaf["facts"]["answer_value"]) for leaf in leaves],
            wanted,
            reply,
        )
        for leaf in leaves:
            if leaf["action"] == "answer":
                self.assert_leaves(leaf, ["specification"])
                self.assertEqual(len(leaf["citations"]), 1, leaf)
            else:
                self.assert_non_answer(leaf)
        return leaves

    def test_independent_clock_fact_and_operation(self):
        for endpoint in baseline.ROUTES:
            for operation, expected in (
                ("我还想确认一件事，全程不断电，用这款设102分钟的倒计时可以一次走完吗？", True),
                ("我还想确认一件事，全程不断电，用这款设112分钟的倒计时可以一次走完吗？", False),
                ("计时设102分钟，走到半路电源线脱开了，接上以后能从没走完的数字接着倒数吗？", None),
            ):
                action = "unknown_field" if expected is None else "check_limit"
                field = None if expected is None else "time_limit"
                with self.subTest(endpoint=endpoint, operation=operation):
                    reply = self.play(endpoint, ["岸序会议钟磁吸版的单次计时上限是多少？" + operation])
                    self.outcome(reply, [("fact", "time_limit", 110), (action, field, expected)])
            reverse = self.play(endpoint, [
                "岸序会议钟磁吸版倒数102分钟，中途没电，接通之后会从剩下的接着数吗？"
                "另外我需要抄一下整机的额定单次计时上限。"
            ])
            self.outcome(reverse, [("unknown_field", None, None), ("fact", "time_limit", 110)])

    def test_stated_condition_stays_with_the_requested_operation(self):
        for endpoint in baseline.ROUTES:
            for selected in (False, True):
                label = "" if selected else "齐川显示器台抽屉版，"
                body = label + (
                    "先报一下整件额定承重是多少。第二个要核对：底板不接触台面，"
                    "16公斤样机全由后沿小夹子承担，会超承重吗？"
                )
                sku = {"knowledge_product_id": "pb0466eb976834ea0", "knowledge_variant": "抽屉版"} if selected else {}
                if endpoint == baseline.ROUTES[0]:
                    reply = self.request(endpoint, {"messages": [{"role": "user", "content": body}], "context": sku})
                else:
                    selection = {"product_id": sku["knowledge_product_id"], "variant": sku["knowledge_variant"]} if sku else {}
                    reply = self.request(endpoint, {"question": body, **selection})
                with self.subTest(endpoint=endpoint, selected=selected):
                    self.outcome(reply, [("fact", "load_limit", 20), ("unknown_field", None, None)])
            controlled = self.play(endpoint, [
                "齐川显示器台抽屉版，先报一下整件额定承重是多少。实际用法我另问："
                "16公斤样机底部均匀贴在整块台面上，夹扣只负责限位，会超承重吗？"
            ])
            self.outcome(controlled, [("fact", "load_limit", 20), ("check_limit", "load_limit", True)])

    def test_the_rated_item_only_supplies_its_own_direction(self):
        for endpoint in baseline.ROUTES:
            actual = "杉影照片框弧边版。旁边壁柜净宽27厘米，我照片的横向宽度实测19厘米。"
            self.assert_fact(self.play(endpoint, [actual + "我把照片朝这个框里头送，能放进去吗？"]),
                             "p81deabc3b3618f20", "弧边版", "fit_limit", True, "", "d434fda1872b638ec",
                             comparison="19厘米")
            self.assert_non_answer(self.play(endpoint, [actual + "我把相框整个推进柜子，能放进去吗？"]))

    def test_reported_value_does_not_enter_an_independent_physical_check(self):
        for endpoint in baseline.ROUTES:
            setup = "青穗佐料罐滑盖款，手册配图里用另一只碗演示了225毫升。"
            for actual, decision, value in (
                ("我手上这份根本没量过。要往这罐里倒，能全部装下吗？", "clarify_value", None),
                ("我后来用量杯读出来我这份有260毫升。要往这罐里倒，能全部装下吗？", "check_limit", False),
            ):
                with self.subTest(endpoint=endpoint, actual=actual):
                    reply = self.play(endpoint, [setup + actual + "顺带查一下这款官方标称的容量上限是多少？"])
                    expected_field = "fill_limit" if value is not None else None
                    self.outcome(reply, [(decision, expected_field, value), ("fact", "fill_limit", 250)])

    def test_selected_amount_for_one_receiver_preserves_the_second_quantity_role(self):
        for endpoint in baseline.ROUTES:
            named = "秋垄储米桶旋盖款，两份分别量了3.4升和3900毫升。"
            prefix = named + "3900毫升那一份移到另一个桶里，这只不收。"
            self.assert_fact(self.play(endpoint, [prefix + "这只桶可以装下刚才这3.4升吗？"]),
                             "p7642ea4735511d3b", "旋盖款", "fill_limit", True, "", "d782e394a88adae23",
                             comparison="3.4升")
            self.assert_fact(self.play(endpoint, [named + "这两份都灌进同一个储米桶，能装下吗？"]),
                             "p7642ea4735511d3b", "旋盖款", "fill_limit", False, "", "d782e394a88adae23",
                             comparison="3.4升 + 3900毫升")

    def test_explicit_shipping_and_specification_both_require_answers(self):
        for endpoint in baseline.ROUTES:
            response = self.play(endpoint, [
                "岚际运动壶提环款的容量上限是多少？我付款后最迟几个小时能发货？"
            ])
            self.assert_leaves(response, ["specification", "shipping"])
            self.assertEqual(len(response["citations"]), 2, response)

    def test_revised_amount_does_not_change_the_load_bearing_part(self):
        prior = ("齐川显示器台抽屉版，16公斤样机底板不接触台面，全部重量由后沿小夹子承担。"
                 "会超过承重上限吗？")
        for endpoint in baseline.ROUTES:
            for followup in (
                "这台板上面不放东西，夹子上改成12公斤。会超过承重上限吗？",
                "摆法还是刚才那样，我换成12公斤。按承重上限能过吗？",
            ):
                with self.subTest(endpoint=endpoint, followup=followup):
                    self.assert_non_answer(self.play(endpoint, [prior, followup]))
            positive = "现在改成直接把12公斤样机在台面均匀平放，会超过承重上限吗？"
            self.assert_fact(self.play(endpoint, [prior, positive]), "pb0466eb976834ea0", "抽屉版", "load_limit",
                             True, "", "d7af7d3b9c0d29499", comparison="12公斤")


class ModelBoundRequests(BoundRequests):
    semantic = True


if __name__ == "__main__":
    unittest.main(verbosity=2)
