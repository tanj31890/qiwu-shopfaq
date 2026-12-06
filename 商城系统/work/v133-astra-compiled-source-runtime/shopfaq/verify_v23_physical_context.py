"""Replay paired physical contexts through both public HTTP entry points."""

import unittest

import verify_v19_requests as fixture


CART = ("p7c7187c71a6b2e4c", "围栏款", "load_limit", "d8a2f58c5bc9f9d6d")
RACK = ("pfd40b7ecea7b73c3", "网层款", "load_limit", "d9ed2ea23d55df6fe")
TIMER = ("p42a7d826d3312acc", "磁吸版", "time_limit", "dc0cbfc8bb6f2456a")
STAND = ("pb0466eb976834ea0", "抽屉版", "material", "dc31a6f3d77490cbe")


class PhysicalContext(unittest.TestCase):
    semantic = False
    setUpClass = classmethod(fixture.CurrentRequests.setUpClass.__func__)
    request = fixture.CurrentRequests.request
    play = fixture.CurrentRequests.play
    assert_fact = fixture.CurrentRequests.assert_fact
    assert_non_answer = fixture.CurrentRequests.assert_non_answer

    def test_current_footprint_can_replace_old_contact_but_weight_alone_cannot(self):
        first = "叶桥收纳车围栏款，原先23公斤的箱子没贴底，只让一边的卡扣承受全部重量。会超承重吗？"
        change = "现在把重量改成20公斤，"
        for endpoint in fixture.ROUTES:
            for placement in (
                "照刚才的摆法",
                "视频里箱底均匀平放在整块托盘，我照刚才的摆法",
                "不让箱底均匀平放在整块托盘，照刚才的摆法",
            ):
                with self.subTest(endpoint=endpoint, placement=placement):
                    self.assert_non_answer(self.play(endpoint, [first, change + placement + "，会超承重吗？"]))
            supported = self.play(endpoint, [
                first,
                change + "让箱底均匀平放在整块托盘上，卡扣只用于限位。这个摆法会超承重吗？",
            ])
            self.assert_fact(supported, *CART[:3], True, "", CART[3], comparison="20公斤")

    def test_point_support_and_full_board_have_different_evidence(self):
        prefix = "禾巷库房架网层款，机器重62公斤，"
        question = "。会超过承重吗？"
        for endpoint in fixture.ROUTES:
            point = self.play(endpoint, [prefix + "底面不贴网板，重量只压在边缘定位销上" + question])
            self.assert_non_answer(point)
            complete = self.play(endpoint, [prefix + "机器底面均匀放在完整的网层板上，定位销不承担重量" + question])
            self.assert_fact(complete, *RACK[:3], True, "", RACK[3], comparison="62公斤")

    def test_named_body_applies_only_to_the_current_product(self):
        for endpoint in fixture.ROUTES:
            body = self.play(endpoint, ["齐川显示器台抽屉版，台身主体是什么材质？"])
            self.assert_fact(body, *STAND[:3], "钢板", "", STAND[3])
            for part in ("抽屉主体", "台身连接螺丝", "显示器主体"):
                with self.subTest(endpoint=endpoint, part=part):
                    self.assert_non_answer(self.play(endpoint, [f"齐川显示器台抽屉版，{part}是什么材质？"]))

    def test_new_countdown_does_not_prove_resume_of_an_interrupted_cycle(self):
        prefix = "席间发言钟磁吸版，原来那轮走到半程电源线滑出来了。"
        starting = "我把电源重新接牢了，这之后才从头开了个88分钟的新倒数。"
        for endpoint in fixture.ROUTES:
            resumed = self.play(endpoint, [
                prefix + "把电源插牢以后，能接上原来的倒计时进度吗？",
            ])
            self.assert_non_answer(resumed)
            self.assertIn("断电后", resumed["text"], resumed)
            new = self.play(endpoint, [prefix + starting + "这一轮可以完整计完吗？"])
            self.assert_fact(new, *TIMER[:3], True, "", TIMER[3], comparison="88分钟")
            interrupted_again = self.play(endpoint, [
                prefix + starting + "刚到一半插头又滑脱了，接牢以后能接上原来的倒计时进度吗？",
            ])
            self.assert_non_answer(interrupted_again)


class ModelPhysicalContext(PhysicalContext):
    semantic = True


if __name__ == "__main__":
    unittest.main(verbosity=2)
