"""Exercise operation changes across turns and independent sibling requests."""

import unittest

import verify_v19_requests as http
from verify_v23_physical_context import CART


class OperationalScope(unittest.TestCase):
    semantic = False
    setUpClass = classmethod(http.CurrentRequests.setUpClass.__func__)
    request = http.CurrentRequests.request
    play = http.CurrentRequests.play
    assert_fact = http.CurrentRequests.assert_fact
    assert_non_answer = http.CurrentRequests.assert_non_answer
    assert_leaves = http.CurrentRequests.assert_leaves

    product = "叶桥收纳车围栏款"
    earlier = "23公斤机器的底面整个悬空了，全部压在侧面一边。会超过承重吗？"
    changed = "我现在把重量改成20公斤，让设备底面均匀平放在整个托盘上，定位销只负责限位。按这个摆法会超过承重吗？"
    same = "把重量改成20公斤，照刚才的摆法，会超过承重吗？"

    def test_explicit_contact_replaces_old_suspension_but_weight_only_does_not(self):
        for route in http.ROUTES:
            initial = self.product + "，" + self.earlier
            self.assert_non_answer(self.play(route, [initial, self.same]))
            updated = self.play(route, [initial, self.changed])
            self.assert_fact(updated, *CART[:3], True, "", CART[3], comparison="20公斤")

    def test_new_contact_keeps_environmental_and_structural_constraints(self):
        for route in http.ROUTES:
            for condition in ("在室外雨淋后板面还湿", "原先托盘表面潮湿", "为了搬运拆下了一只支脚"):
                with self.subTest(route=route, condition=condition):
                    initial = self.product + "，" + condition + "，" + self.earlier
                    current = self.product + "，其余用法都照旧。" + self.changed
                    reply = self.play(route, [initial, current])
                    self.assert_non_answer(reply)
                    self.assertIn(reply["action"], {"clarify", "uncovered"})

    def test_later_point_load_updates_full_contact(self):
        first = self.product + "，设备重20公斤，设备底面均匀平放在整个托盘上，会超承重吗？"
        follow = "我维持20公斤，但是把设备改为悬挂，重量全部压在一侧定位销上。按这个摆法会超过承重吗？"
        for route in http.ROUTES:
            updated = self.play(route, [first, follow])
            self.assert_non_answer(updated)

    def test_environment_qualifies_surface_not_contents_of_payload(self):
        placement = "我把工具箱转了个方向才让箱底均匀平放在整块托盘上，20公斤会超承重吗？"
        for route in http.ROUTES:
            for condition in ("板面潮湿", "地面倾斜", "漏装一颗连接螺丝"):
                with self.subTest(route=route, condition=condition):
                    self.assert_non_answer(self.play(route, [self.product + "，" + condition + "，" + placement]))
            payload_wet = self.play(route, [self.product + "，箱里有条湿毛巾，" + placement])
            self.assert_fact(payload_wet, *CART[:3], True, "", CART[3], comparison="20公斤")

    def test_a_dry_floor_does_not_establish_a_dry_support_surface(self):
        initial = self.product + "，放在室外，托盘潮湿，" + self.earlier
        for route in http.ROUTES:
            current = self.product + "，现在已移到室内，地面干燥。" + self.changed
            self.assert_non_answer(self.play(route, [initial, current]))
            current = self.product + "，现在已移到室内，托盘已经擦干了。" + self.changed
            reply = self.play(route, [initial, current])
            self.assert_fact(reply, *CART[:3], True, "", CART[3], comparison="20公斤")

    def test_actual_support_and_nominal_rating_are_independent(self):
        statement = self.product + "，" + self.earlier
        ask = "另给我这款的标称承重上限。"
        for route in http.ROUTES:
            reply = self.play(route, [statement + ask])
            parts = self.assert_leaves(reply, ["specification", "specification"])
            self.assertCountEqual([part["action"] for part in parts], ["answer", "uncovered"], reply)
            reported = next(part for part in parts if part["action"] == "answer")
            self.assertEqual(reported["facts"]["field"], CART[2], reply)
            self.assertEqual(len(reply["citations"]), 1, reply)

    def test_load_and_rated_support_cannot_reverse_roles(self):
        for route in http.ROUTES:
            current = self.product + "，收纳车压在工具箱上，箱盖能承受20公斤吗？"
            self.assert_non_answer(self.play(route, [current]))
            current = self.product + "，工具箱压在收纳车上，20公斤会超过承重吗？"
            self.assert_fact(self.play(route, [current]), *CART[:3], True, "", CART[3], comparison="20公斤")

    def test_alternative_load_requests_share_the_payload_but_not_the_contact(self):
        for route in http.ROUTES:
            query = self.product + "，20公斤的工具箱，只靠挂钩悬空能承受吗？均匀平放在整块托盘上能承受吗？"
            reply = self.play(route, [query])
            parts = self.assert_leaves(reply, ["specification", "specification"])
            self.assertEqual([part["action"] for part in parts], ["uncovered", "answer"], reply)
            self.assertIn("20公斤", parts[1]["text"], reply)
            self.assertEqual(len(parts[1]["citations"]), 1, reply)
            query = self.product + "，20公斤的工具箱，只靠挂钩悬空能承受吗？均匀平放另一只重多少未量的箱子能承受吗？"
            reply = self.play(route, [query])
            parts = self.assert_leaves(reply, ["specification", "specification"])
            self.assertTrue(all(not part["citations"] for part in parts), reply)


class OriginalFieldModelOperationalScope(OperationalScope):
    semantic = True


if __name__ == "__main__":
    unittest.main(verbosity=2)
