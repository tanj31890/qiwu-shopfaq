"""Replay assembly state changes without letting historical damage become an active operand."""

import unittest

import verify_v19_requests as http
from verify_v23_physical_context import CART


class AssemblyProjection(unittest.TestCase):
    semantic = False
    setUpClass = classmethod(http.CurrentRequests.setUpClass.__func__)
    request = http.CurrentRequests.request
    play = http.CurrentRequests.play
    assert_fact = http.CurrentRequests.assert_fact
    assert_non_answer = http.CurrentRequests.assert_non_answer
    assert_leaves = http.CurrentRequests.assert_leaves

    product = "叶桥收纳车围栏款"
    damaged = "已拆下一只支脚，原先28公斤箱子全部挂在卡扣上，这个摆法会超承重吗？"
    restored = "我把原来的支脚全装回到位了。现在19公斤箱子底面均匀平放在整个托盘上，侧边卡扣只用于限位。这个摆法会超承重吗？"
    nominal = "另外查一下这款的标称承重上限。"

    def test_restoration_preserves_identity_and_uses_current_weight(self):
        for route in http.ROUTES:
            initial = self.product + "，" + self.damaged
            for between in ([], ["收到，我去检查一下。"]):
                with self.subTest(route=route, between=between):
                    answer = self.play(route, [initial, *between, self.restored])
                    self.assert_fact(answer, *CART[:3], True, "", CART[3], comparison="19公斤")

    def test_full_placement_can_precede_the_distribution_verb(self):
        initial = self.product + "，原先载物平稳，我把托板底下一个支脚拆下后，28公斤东西全压在侧边悬空。这个承重是不是超了？"
        revised = "这次重新把全部支脚装回到位。我把19公斤箱子在整面托盘均匀平铺，侧面的夹片仅限位。按现在会超承重吗？"
        for route in http.ROUTES:
            answer = self.play(route, [initial, revised])
            self.assert_fact(answer, *CART[:3], True, "", CART[3], comparison="19公斤")

    def test_unrelated_or_partial_restoration_does_not_reactivate_actual_rating(self):
        tail = "现在19公斤箱子均匀平放在整个托盘上，这个摆法会超承重吗？"
        for route in http.ROUTES:
            initial = self.product + "，" + self.damaged
            for change in ("我把固定扣装回来了。", "支脚没有装回去。", "视频里的车把全部支脚装回到位了。",
                           "师傅建议把所有支脚装齐。", "我会把全部支脚装回去。",
                           "我已把全部支脚装回到位，承重横梁还没装。"):
                with self.subTest(route=route, change=change):
                    answer = self.play(route, [initial, change + tail])
                    self.assert_non_answer(answer)

    def test_actual_pending_and_nominal_lookup_are_separate(self):
        head = self.product + "，" + self.damaged
        query = "支脚仍没装回去。实际19公斤按这个摆法会超承重吗？" + self.nominal
        for route in http.ROUTES:
            result = self.play(route, [head, query])
            parts = self.assert_leaves(result, ["specification", "specification"])
            self.assertEqual([part["action"] for part in parts], ["uncovered", "answer"], result)
            self.assertEqual(parts[1]["facts"]["answer_value"], 24, result)
            self.assertEqual(len(result["citations"]), 1, result)

    def test_returning_after_a_policy_question_preserves_an_unresolved_repair(self):
        initial = self.product + "，" + self.damaged
        intervening = "付款后多久发货？"
        actual = "回到刚才那款。现在19公斤箱子底面均匀平放在整个托盘上，会超承重吗？"
        repair = "回到刚才那款。" + self.restored
        for route in http.ROUTES:
            self.assert_non_answer(self.play(route, [initial, intervening, actual]))
            result = self.play(route, [initial, intervening, repair])
            self.assert_fact(result, *CART[:3], True, "", CART[3], comparison="19公斤")

    def test_prior_product_cannot_follow_a_withdrawal_or_new_item(self):
        for route in http.ROUTES:
            initial = self.product + "，" + self.damaged
            for pivot in ("刚才那一轮取消，不查那款了。", "换成另一件不同型号的收纳车了。"):
                with self.subTest(route=route, pivot=pivot):
                    answer = self.play(route, [initial, pivot, self.restored])
                    self.assert_non_answer(answer)

    def test_only_a_nonoperative_acknowledgement_preserves_a_measurement(self):
        initial = self.product + "，我把19公斤箱子在整面托盘均匀平铺，侧面的夹片仅限位。会超承重吗？"
        for route in http.ROUTES:
            plus = "再加2公斤呢？"
            reply = self.play(route, [initial, "收到，我先查一下。", plus])
            self.assert_fact(reply, *CART[:3], True, "", CART[3], comparison="21千克")
            for status in ("好的，我先把数字作废。", "收到，我先把箱子倒空了。",
                           "收到，我去把箱子搬到另一个架子上。", "好的，我先把板面弄湿了。"):
                with self.subTest(route=route, status=status):
                    self.assert_non_answer(self.play(route, [initial, status, plus]))

    def test_an_old_measurement_cannot_replace_the_current_unmeasured_item(self):
        first = "澄野随行壶按扣款，我实测440毫升，能一次装下吗？"
        current = "先查壶的标称容量，再问这次换了另外一杯，还没量，能一次装下吗？"
        for route in http.ROUTES:
            result = self.play(route, [first, "收到", current])
            parts = self.assert_leaves(result, ["specification", "specification"])
            self.assertEqual([part["action"] for part in parts], ["answer", "clarify"], result)
            self.assertEqual(parts[0]["facts"]["answer_value"], 480, result)
            self.assertEqual(parts[1]["missing"], ["measurement"], result)
            self.assertEqual(len(result["citations"]), 1, result)


class OriginalModelAssemblyProjection(AssemblyProjection):
    semantic = True


if __name__ == "__main__":
    unittest.main(verbosity=2)
