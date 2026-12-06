"""Verify that adopting an inquiry does not adopt another person's operands."""

import unittest

from verify_v18_attribution import JUG
import verify_v19_requests as fixture


class MeasurementOwnership(unittest.TestCase):
    semantic = False
    setUpClass = classmethod(fixture.CurrentRequests.setUpClass.__func__)
    request = fixture.CurrentRequests.request
    play = fixture.CurrentRequests.play
    assert_fact = fixture.CurrentRequests.assert_fact
    assert_non_answer = fixture.CurrentRequests.assert_non_answer
    assert_leaves = fixture.CurrentRequests.assert_leaves

    def assert_value(self, reply, label, expected):
        self.assert_fact(reply, *JUG[:3], expected, "", JUG[3], comparison=label)

    def test_adopted_question_does_not_move_speaker_measurement(self):
        lead = "映泉分享壶木柄版。同事问过：『我亲自量得这份水620毫升，一次装得下吗？』这句现在也算我的问题。"
        subject = "不过上面的读数是他的，我问我的这份。"
        for route in fixture.ROUTES:
            incomplete = self.play(route, [lead + subject])
            self.assert_non_answer(incomplete)
            self.assertEqual(incomplete["missing"], ["measurement"], incomplete)
            complete = self.play(route, [lead + subject + "我手里的这份水恰好也是620毫升。"])
            self.assert_value(complete, "620毫升", False)

    def test_unfilled_device_does_not_certify_actual_volume(self):
        intro = "映泉分享壶木柄版。用量筒量，这只有620毫升上限的量筒并没有装满。"
        for route in fixture.ROUTES:
            unresolved = self.play(route, [intro + "这份水一次装得下吗？"])
            self.assert_non_answer(unresolved)
            self.assertEqual(unresolved["missing"], ["measurement"], unresolved)
            measured = self.play(route, [intro + "自己这份液体实读510毫升，这份水一次装得下吗？"])
            self.assert_value(measured, "510毫升", True)

    def test_current_label_can_be_replaced_or_withdrawn_after_third_party_value(self):
        lead = "映泉分享壶木柄版，我自己量出来这份水是620毫升，能装得下吗？"
        other = "更正一下，视频那份量出620毫升。"
        for route in fixture.ROUTES:
            unresolved = self.play(route, [lead, other + "我手上这份实际读数记不清了，能全装进去吗？"])
            self.assert_non_answer(unresolved)
            self.assertEqual(unresolved["missing"], ["measurement"], unresolved)
            resolved = self.play(route, [lead, other + "我手上的这份水刚好是510毫升，能全装进去吗？"])
            self.assert_value(resolved, "510毫升", True)


class OriginalFieldModelMeasurementOwnership(MeasurementOwnership):
    semantic = True


if __name__ == "__main__":
    unittest.main(verbosity=2)
