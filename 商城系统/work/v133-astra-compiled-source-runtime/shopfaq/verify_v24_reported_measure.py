"""Verify that a copied statement cannot become an observed amount on adoption."""

import unittest

import verify_v19_requests as http
from verify_v18_attribution import JUG


class ReportedMeasure(unittest.TestCase):
    semantic = False
    setUpClass = classmethod(http.CurrentRequests.setUpClass.__func__)
    request = http.CurrentRequests.request
    play = http.CurrentRequests.play
    assert_fact = http.CurrentRequests.assert_fact
    assert_non_answer = http.CurrentRequests.assert_non_answer

    def test_adopted_question_leaves_declarative_amount_with_original_source(self):
        sentence = "映泉分享壶木柄版。朋友问过：「手边那份水有620毫升，一次装得下吗？」这句现在也算我的问题。"
        for route in http.ROUTES:
            missing = self.play(route, [sentence + "原话是别人的，我自己的这份还没量过。"])
            self.assert_non_answer(missing)
            self.assertEqual(missing["missing"], ["measurement"], missing)
            measured = self.play(route, [sentence + "我自己这份液体实读510毫升。"])
            self.assert_fact(measured, *JUG[:3], True, "", JUG[3], comparison="510毫升")

    def test_explicit_hypothetical_operand_is_part_of_the_question(self):
        sentence = "映泉分享壶木柄版。朋友问过：「假设要倒620毫升的水，一次装得下吗？」这句现在也算我的问题。"
        for route in http.ROUTES:
            hypothetical = self.play(route, [sentence])
            self.assert_fact(hypothetical, *JUG[:3], False, "", JUG[3], comparison="620毫升")

    def test_declared_missing_buyer_reading_is_not_an_extra_nominal_question(self):
        sentence = ("映泉分享壶木柄版，手边借的量筒标到620毫升，"
                    "我不清楚待倒这杯究竟有多少。能一次装下我的这份吗？再单独查壶的标称容量。")
        for route in http.ROUTES:
            result = self.play(route, [sentence])
            parts = http.CurrentRequests.assert_leaves(self, result, ["specification", "specification"])
            self.assertEqual([part["action"] for part in parts], ["clarify", "answer"], result)
            self.assertEqual(parts[0]["missing"], ["measurement"], result)
            self.assertEqual(parts[1]["facts"]["answer_value"], 540, result)
            self.assertEqual(len(result["citations"]), 1, result)


class OriginalModelReportedMeasure(ReportedMeasure):
    semantic = True


if __name__ == "__main__":
    unittest.main(verbosity=2)
