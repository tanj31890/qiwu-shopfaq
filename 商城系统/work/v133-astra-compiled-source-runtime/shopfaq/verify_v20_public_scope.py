"""Keep a stated load on its own support and honor the one adopted request."""

import unittest

import verify_v19_requests as fixture


class PublicScope(unittest.TestCase):
    semantic = False
    setUpClass = classmethod(fixture.CurrentRequests.setUpClass.__func__)
    request = fixture.CurrentRequests.request
    play = fixture.CurrentRequests.play
    assert_fact = fixture.CurrentRequests.assert_fact
    assert_non_answer = fixture.CurrentRequests.assert_non_answer
    assert_leaves = fixture.CurrentRequests.assert_leaves

    def test_only_a_load_supported_by_the_deck_uses_the_rating(self):
        for endpoint in fixture.ROUTES:
            noun = "齐川显示器台抽屉版，16公斤的样机"
            supported = noun + "底部整块均匀落在台面上，小夹扣只用来定位。会超过承重上限吗？"
            self.assert_fact(self.play(endpoint, [supported]), "pb0466eb976834ea0", "抽屉版", "load_limit",
                             True, "", "d7af7d3b9c0d29499", comparison="16公斤")
            for placement in (
                "底板不接触台面，全部重量由后沿那个小夹子承担。",
                "跟台面完全没接触，只用最末端的夹扣承受所有重力。",
            ):
                with self.subTest(endpoint=endpoint, placement=placement):
                    reply = self.play(endpoint, [noun + placement + "会超过承重上限吗？"])
                    self.assert_non_answer(reply)
                    self.assertIn("接触点", reply["text"], reply)

    def test_two_quoted_requests_resolve_only_the_adopted_one(self):
        for endpoint in fixture.ROUTES:
            for ask_dispatch in (False, True):
                dispatch = '以前聊天的原话是「付款后还要等多久才发货？」'
                product = '旧留言记录了「岚际运动壶提环款的容量上限是多少？」'
                wants = "这句我这次也想知道。"
                drops = "这句先不用答。"
                with self.subTest(endpoint=endpoint, ask_dispatch=ask_dispatch):
                    reply = self.play(endpoint, [dispatch + (wants if ask_dispatch else drops)
                                                 + product + (drops if ask_dispatch else wants)])
                    leaves = self.assert_leaves(reply, ["shipping" if ask_dispatch else "specification"])
                    expected = ("dispatch_hours", 24) if ask_dispatch else ("answer_value", 550)
                    self.assertEqual(leaves[0]["facts"].get(expected[0]), expected[1], reply)


class ModelPublicScope(PublicScope):
    semantic = True


if __name__ == "__main__":
    unittest.main(verbosity=2)
