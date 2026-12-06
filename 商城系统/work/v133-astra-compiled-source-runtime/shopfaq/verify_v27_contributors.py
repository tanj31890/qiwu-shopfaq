"""Open HTTP checks for attribution of physical quantities to aggregate members."""

from pathlib import Path
import tempfile
import unittest

from verify_backend import Fixture
import verify_v10_dialogue as http


POT = ("映泉分享壶木柄版，", http.POT, "木柄版", "fill_limit", "dcb6af4acaca69087")
BENCH = ("巷口穿鞋凳平板款，", http.SHOE_STOOL, "平板款", "load_limit", "d97dd37a94d3f4498")
FILL = "，一起倒进同一只壶，一次能装下吗？"
LOAD = "，一起均匀平放在整个凳面上，会超过承重吗？"
CASES = (
    (POT, "红杯310毫升，蓝杯0.23升，黄杯70毫升，这次只取红杯和蓝杯" + FILL, True, "310毫升 + 0.23升"),
    (POT, "红杯310毫升，蓝杯0.23升，黄杯70毫升，这次三杯全用" + FILL, False, "310毫升 + 0.23升 + 70毫升"),
    (POT, "甲瓶实测0.41升，乙瓶称得100克，丙瓶量得0.14升，只把甲瓶和丙瓶一起倒进这只壶，一次能装下吗？", False, "0.41升 + 0.14升"),
    (POT, "甲瓶实测0.41升，乙瓶称得100克，丙瓶量得0.14升，只把甲瓶和乙瓶一起倒进这只壶，一次能装下吗？", None, ""),
    (POT, "甲瓶实测0.41升，乙瓶实测0.10升，只把乙瓶和丁瓶一起倒进这只壶，一次能装下吗？", None, ""),
    (POT, "第一杯280毫升，第二杯180毫升，第三杯还有，三杯合计一次能装下吗？", None, ""),
    (POT, "第一杯280毫升，第二杯180毫升，第三杯只称重70克，前三杯合计一次能装下吗？", None, ""),
    (POT, "第一杯280毫升，第二杯180毫升，第三杯只称重70克，这次只把前两杯一起倒进这只壶，一次能装下吗？", True, "280毫升 + 180毫升"),
    (POT, "第一杯280毫升，第二杯180毫升，三杯合计一次能装下吗？", None, ""),
    (POT, "红杯220毫升，蓝杯230毫升，银杯还没量，这次只把红杯和蓝杯一起倒进这只壶，一次能装下吗？", True, "220毫升 + 230毫升"),
    (POT, "红杯220毫升，蓝杯230毫升，银杯还没量，这次把三杯一起倒进这只壶，一次能装下吗？", None, ""),
    (POT, "甲壶重300克，体积量得0.28升，乙壶重460克，体积量得0.26升，两壶合计一次能装下吗？", True, "0.28升 + 0.26升"),
    (POT, "甲壶重300克，体积量得0.28升，乙壶重460克，乙壶的体积是同事举例说的0.26升，两壶合计一次能装下吗？", None, ""),
    (POT, "甲壶实测280毫升，乙壶假设是240毫升但还没确认，现在问两壶实际合计一次能装下吗？", None, ""),
    (POT, "假设甲壶是280毫升，乙壶是240毫升，按这个假设两壶合计一次能装下吗？", True, "280毫升 + 240毫升"),
    (BENCH, "甲箱重60公斤，乙箱重36公斤，丙箱重4公斤，这次只放甲箱和丙箱" + LOAD, True, "60公斤 + 4公斤"),
    (BENCH, "甲箱重60公斤，乙箱重37公斤，丙箱重4公斤，这次只放甲箱和乙箱" + LOAD, False, "60公斤 + 37公斤"),
    (BENCH, "白袋装了20升，红袋称出44公斤，两袋一起均匀平放在整个凳面上，会超过承重吗？", None, ""),
    (BENCH, "白袋装了20升，称出51公斤，红袋称出44公斤，两袋一起均匀平放在整个凳面上，会超过承重吗？", True, "51公斤 + 44公斤"),
    (POT, "茶杯量得260毫升，咖啡杯量得0.31升，这次只把咖啡杯倒进这只壶，一次能装下吗？", True, "0.31升"),
    (POT, "第一杯240毫升，重量还没称，第二杯0.30升，两杯合计一次能装下吗？", True, "240毫升 + 0.30升"),
    (POT, "第一杯重240克，体积还没量，第二杯我实测0.30升，两杯合计一次能装下吗？", None, ""),
    (POT, "装0.39升水和210克糖浆，一起倒进这只壶，一次能装下吗？", None, ""),
    (POT, "装0.39升水和150毫升糖浆，一起倒进这只壶，一次能装下吗？", True, "0.39升 + 150毫升"),
    (POT, "先放240毫升液体再加180毫升果汁，还有一瓶液体也一起倒进这只壶，一次能装下吗？", None, ""),
    (POT, "红杯300毫升，蓝杯240毫升，黄杯0.09升，黄杯不倒。这次其余两杯合计一次能装下吗？", True, "300毫升 + 240毫升"),
    (POT, "红杯300毫升，蓝杯240毫升，黄杯0.09升，蓝杯不倒。这次其余两杯合计一次能装下吗？", True, "300毫升 + 0.09升"),
    (POT, "第一杯260毫升，第二杯270毫升的说法只是猜的，现问两杯实际合计一次能装下吗？", None, ""),
    (POT, "第一杯260毫升，第二杯原先估计350毫升，第二杯现在我量出0.28升，两杯实际合计一次能装下吗？", True, "260毫升 + 0.28升"),
    (POT, "第一杯实测260毫升，第二杯实测0.28升，第三杯我实测0.30升。只选第三杯和第一杯，两杯合计一次能装下吗？", False, "0.30升 + 260毫升"),
    (POT, "红杯200毫升，蓝杯230毫升，只用红杯和蓝杯，再加150毫升，一起倒进这只壶，一次能装下吗？", False, "200毫升 + 230毫升 + 150毫升"),
    (BENCH, "两箱，第一箱装17升水重60斤，第二箱重66公斤，都均匀平放在整个凳面上，合计会超过承重吗？", True, "60斤 + 66公斤"),
    (POT, "甲瓶有0.26立方分米，乙瓶有280立方厘米，两瓶合计一次能装下吗？", True, "0.26立方分米 + 280立方厘米"),
    (POT, "甲瓶有260cm³，乙瓶有281cc，两瓶合计一次能装下吗？", False, "260cm3 + 281cc"),
    (POT, "甲瓶是190毫升/分钟，乙瓶是260毫升，两瓶合计一次能装下吗？", None, ""),
    (BENCH, "甲箱的标签是60公斤/立方米，乙箱实称35公斤，两箱合计均匀平放在整个凳面上，会超过承重吗？", None, ""),
    (POT, "甲杯之前是210毫升，这次还没量，乙杯我自己实测300毫升，两杯实际合计一次能装下吗？", None, ""),
    (POT, "甲杯之前是210毫升，这次还没量，甲杯现在我量出240毫升，乙杯我自己实测300毫升，两杯实际合计一次能装下吗？", True, "240毫升 + 300毫升"),
    (POT, "甲杯是0.3升也就是300毫升，乙杯量得240毫升，两杯合计一次能装下吗？", True, "0.3升 + 240毫升"),
    (POT, "甲杯是0.3升也就是310毫升，乙杯量得240毫升，两杯合计一次能装下吗？", None, ""),
)


class Contributors(unittest.TestCase):
    model = None
    request = http.DialogueAcceptance.request
    play = http.DialogueAcceptance.play
    assert_fact = http.DialogueAcceptance.assert_fact
    assert_non_answer = http.DialogueAcceptance.assert_non_answer

    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory(prefix="shopfaq-v27-contributors-")
        cls.addClassCleanup(scratch.cleanup)
        fixture = cls.fixture = Fixture(scratch.name)
        server = fixture.running(operator=False, semantic_model=cls.model)
        cls.base = server.__enter__()
        cls.addClassCleanup(server.__exit__, None, None, None)

    def test_contributors(self):
        for route in (http.CHAT, http.KNOWLEDGE):
            for sku, scenario, expected, expression in CASES:
                prefix, product, variant, field, doc = sku
                with self.subTest(route=route, question=scenario):
                    result = self.play(route, [prefix + scenario])
                    if expected is None:
                        self.assert_non_answer(result)
                    else:
                        verdict = "没有超过" if expected else "超过"
                        self.assert_fact(result, product, variant, field, expected, "", doc,
                                         comparison=f"比较结果，{expression}{verdict}该项在册上限")


class ModelContributors(Contributors):
    model = Path(__file__).parent / "v5_models" / "field-router.json"


if __name__ == "__main__":
    unittest.main()
