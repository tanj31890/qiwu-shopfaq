"""Public contrast cases for component completion and ownership of a load limit."""
import unittest

import verify_v19_requests as http
from verify_v23_physical_context import CART


class AssemblyAuthority(unittest.TestCase):
    semantic = False
    setUpClass = classmethod(http.CurrentRequests.setUpClass.__func__)
    request = http.CurrentRequests.request
    play = http.CurrentRequests.play
    assert_fact = http.CurrentRequests.assert_fact
    assert_non_answer = http.CurrentRequests.assert_non_answer
    assert_leaves = http.CurrentRequests.assert_leaves

    cart = "叶桥收纳车围栏款，"
    damage = "我拆下了一只支脚。"
    actual = "现在17公斤的箱子均匀平放在整个托盘上。按这个摆法会超过承重吗？"
    nominal = "另给我这款的标称承重上限。"

    def check_load(self, route, turns, applicable):
        reply = self.play(route, turns)
        if applicable:
            self.assert_fact(reply, *CART[:3], True, "", CART[3], comparison="17公斤")
        else:
            self.assert_non_answer(reply)

    def test_repair_status_and_its_object(self):
        history = self.cart + self.damage + self.actual
        for route in http.ROUTES:
            for update, applicable in (
                ("全部支脚临时装回原位试了一下。", False),
                ("全部支脚装回了但螺栓还没拧紧。", False),
                ("等所有支脚装回到位再说。", False),
                ("支脚旁边的所有横梁都已装回到位。", False),
                ("我把备用车的全部支脚装回原位了。", False),
                ("所有支脚装回原位后又拆下来了。", False),
                ("剩下的支脚都装回原位了。", False),
                ("我把全部支脚装回原位并锁紧了。", True),
                ("已装回全部支脚并固定到位。", True),
            ):
                with self.subTest(route=route, update=update):
                    self.check_load(route, [history, update + self.actual], applicable)

    def test_unresolved_fastening_before_and_after_stated_completion(self):
        for route in http.ROUTES:
            for status, applicable in (
                ("全部支脚临时装回原位试了一下。", False),
                ("全部支脚临时装回原位试了一下。随后把所有支脚重新装好并锁紧了。", True),
                ("所有支脚都装回到位了，连接螺丝还有两颗没锁紧。", False),
                ("所有支脚都装回到位了，连接螺丝还有两颗没锁紧。随后所有连接螺丝都已锁紧到位。", True),
                ("横梁已经装好，但定位销只插进一半。", False),
                ("定位销还没有扣紧。所有定位销都装好了。", False),
                ("定位销还没有扣紧。所有定位销都扣紧了。", True),
            ):
                with self.subTest(route=route, status=status):
                    self.check_load(route, [self.cart + status + self.actual], applicable)

    def test_qualified_repairs_clear_only_the_correct_side(self):
        for route in http.ROUTES:
            first = self.cart + "拆下了左侧支脚。" + self.actual
            for update, applicable in (
                ("所有右侧支脚都装回原位了。", False),
                ("所有左侧支脚都装回原位了。", True),
                ("所有支脚都装回原位了。", True),
            ):
                with self.subTest(route=route, update=update):
                    self.check_load(route, [first, update + self.actual], applicable)

    def test_planned_placement_cannot_supersede_current_suspension(self):
        first = self.cart + "设备目前仅用卡扣挂在侧面。"
        for route in http.ROUTES:
            for placement, applicable in (
                ("打算下周把设备底面均匀平放在整个托盘上", False),
                ("现在已把设备底面均匀平放在整个托盘上", True),
            ):
                with self.subTest(route=route, placement=placement):
                    self.check_load(route, [first + placement + "。设备重17公斤，按现在的摆法会超过承重吗？"], applicable)

    def test_identify_the_actual_bearing_object(self):
        for route in http.ROUTES:
            for arrangement, applicable in (
                ("用木箱托住整辆收纳车，木箱承受17公斤会超承重吗？", False),
                ("用收纳车托住整个木箱，收纳车承受17公斤会超承重吗？", True),
                ("把整辆收纳车放在木箱上，17公斤会超承重吗？", False),
                ("把木箱放在收纳车上，17公斤会超承重吗？", True),
                ("用折叠台托住整辆收纳车，折叠台承受17公斤会超承重吗？", False),
                ("用折叠台托住整辆收纳车，17公斤会超承重吗？", False),
                ("用收纳车托住折叠台，17公斤会超承重吗？", True),
                ("没有用木箱托住整辆收纳车。现在用收纳车托住木箱，17公斤会超承重吗？", True),
            ):
                with self.subTest(route=route, arrangement=arrangement):
                    self.check_load(route, [self.cart + arrangement], applicable)

    def test_partial_restoration_and_nominal_sibling(self):
        for route in http.ROUTES:
            with self.subTest(route=route):
                report = self.play(route, [self.cart + self.damage + self.actual,
                                           "支脚旁边的所有横梁都已装回到位。" + self.actual + self.nominal])
                parts = self.assert_leaves(report, ["specification", "specification"])
                self.assertEqual([part["action"] for part in parts], ["uncovered", "answer"], report)
                self.assertEqual(parts[1]["facts"]["answer_value"], 24, report)
                self.assertEqual(len(report["citations"]), 1, report)

    def test_nameplate_mention_inside_operating_check(self):
        first = self.cart + self.damage + self.actual
        for route in http.ROUTES:
            for ask in ("请给我按标称承重判断17公斤会不会超。", "请告诉我额定承重够不够17公斤。"):
                with self.subTest(route=route, ask=ask):
                    self.assert_non_answer(self.play(route, [first, ask]))
            for ask in (self.nominal, "请告诉我额定承重是不是24公斤。"):
                with self.subTest(route=route, ask=ask):
                    report = self.play(route, [first, ask])
                    self.assert_fact(report, *CART[:3], 24, "千克", CART[3])


class OriginalFieldModelAssemblyAuthority(AssemblyAuthority):
    semantic = True


if __name__ == "__main__":
    unittest.main(verbosity=2)
