"""HTTP regressions for mixed-dimension and counted physical aggregates."""

from pathlib import Path
import tempfile
import unittest

from verify_backend import Fixture
import verify_v10_dialogue as http


ROUTES = (http.CHAT, http.KNOWLEDGE)
PREFIX = "映泉分享壶木柄版，"
FACT = (http.POT, "木柄版", "fill_limit", "", "dcb6af4acaca69087")


class AggregateScope(unittest.TestCase):
    model = None
    request = http.DialogueAcceptance.request
    play = http.DialogueAcceptance.play
    assert_fact = http.DialogueAcceptance.assert_fact
    assert_non_answer = http.DialogueAcceptance.assert_non_answer

    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory(prefix="shopfaq-aggregate-")
        cls.addClassCleanup(scratch.cleanup)
        cls.fixture = Fixture(scratch.name)
        server = cls.fixture.running(operator=False, semantic_model=cls.model)
        cls.base = server.__enter__()
        cls.addClassCleanup(server.__exit__, None, None, None)

    def test_each_contributor_requires_its_own_compatible_measurement(self):
        cases = (
            "第一杯实称300克，第二杯量出250毫升，我会把两杯都倒进同一只壶，一次能装下吗？",
            "第一杯250毫升，另有200毫升，和一杯称出90克的液体都一起倒进去，能一次装下吗？",
            "我打算盛480毫升水，再加100克另一杯没量过的液体，这两份合计，能一次装下吗？",
            "两杯各150毫升，另有一杯称重250克但没量体积，三杯加起来能一次装吗？",
        )
        for route in ROUTES:
            for question in cases:
                with self.subTest(route=route, question=question):
                    self.assert_non_answer(self.play(route, [PREFIX + question]))

    def test_all_measured_participants_give_a_dimension_correct_total(self):
        cases = (
            ("第一杯实称300克，也实际量出280毫升；第二杯量出250毫升。两杯一起倒进同一只壶，一次能装下吗？",
             True, "280毫升 + 250毫升"),
            ("我打算先倒0.31升，再倒230毫升，两份合计能一次装下吗？", True, "0.31升 + 230毫升"),
            ("我打算先倒0.31升，再倒231毫升，两份合计能一次装下吗？", False, "0.31升 + 231毫升"),
            ("两杯每杯150毫升，另外三瓶每瓶80毫升，都倒进同一只壶，能一次装下吗？",
             True, "两杯 × 150毫升 + 三瓶 × 80毫升"),
            ("两杯每杯150毫升，另外三瓶每瓶81毫升，都倒进同一只壶，能一次装下吗？",
             False, "两杯 × 150毫升 + 三瓶 × 81毫升"),
        )
        for route in ROUTES:
            for question, fits, comparison in cases:
                with self.subTest(route=route, question=question):
                    self.assert_fact(self.play(route, [PREFIX + question]), *FACT[:3], fits, *FACT[3:],
                                     comparison=comparison)

    def test_other_dimension_for_same_object_does_not_become_a_contributor(self):
        cases = (
            ("这份水总质量500克，体积实测500毫升。我只查实际体积，能一次装下吗？", "500毫升"),
            ("水量过是530毫升，秤上连同容器总重700克只是随手记录，能把这份倒进去吗？", "530毫升"),
        )
        for route in ROUTES:
            for question, comparison in cases:
                with self.subTest(route=route, question=question):
                    self.assert_fact(self.play(route, [PREFIX + question]), *FACT[:3], True, *FACT[3:],
                                     comparison=comparison)

    def test_subtracting_after_counted_groups_requires_explicit_current_total(self):
        prefix = PREFIX + "两杯每杯150毫升，另外三瓶每瓶81毫升，都倒进同一只壶，后来倒掉了5毫升。"
        for route in ROUTES:
            with self.subTest(route=route, case="net amount missing"):
                pending = self.play(route, [prefix + "能一次装下吗？"])
                self.assert_non_answer(pending)
            with self.subTest(route=route, case="net amount measured"):
                resolved = self.play(route, [prefix + "我现在实测一共538毫升，能一次装下吗？"])
                self.assert_fact(resolved, *FACT[:3], True, *FACT[3:], comparison="538毫升")

    def test_supported_surface_requires_the_mass_of_every_group(self):
        prefix = "巷口穿鞋凳平板款，"
        request = "全部均匀平放在整个凳面上，合计会超过承重吗？"
        cases = (
            ("两箱每箱25公斤，另有三袋每袋15公斤，", True, "两箱 × 25公斤 + 三袋 × 15公斤"),
            ("两箱每箱25公斤，另有三袋每袋16公斤，", False, "两箱 × 25公斤 + 三袋 × 16公斤"),
            ("第一箱称重45公斤，第二箱称重55公斤，", False, "45公斤 + 55公斤"),
            ("第一箱称重45公斤，第二箱只量出55升，", None, None),
            ("两箱每箱25公斤，另有三桶每桶400毫升只量了体积，", None, None),
        )
        for route in ROUTES:
            for load, fits, comparison in cases:
                with self.subTest(route=route, load=load):
                    result = self.play(route, [prefix + load + request])
                    if fits is None:
                        self.assert_non_answer(result)
                    else:
                        self.assert_fact(result, http.SHOE_STOOL, "平板款", "load_limit", fits, "", "d97dd37a94d3f4498",
                                         comparison=comparison)


class OriginalFieldModelAggregateScope(AggregateScope):
    model = Path(__file__).resolve().parent / "v5_models" / "field-router.json"


if __name__ == "__main__":
    unittest.main(verbosity=2)
