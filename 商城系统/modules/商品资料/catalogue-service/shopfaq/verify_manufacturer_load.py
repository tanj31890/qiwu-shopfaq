"""Exercise the physical scope of a published single-shelf load rating."""

import unittest

import verify_v24_real_catalog as real


class ShelfAuthority(unittest.TestCase):
    model = None
    setUpClass = classmethod(real.RealCatalogue.setUpClass.__func__)
    ask = real.RealCatalogue.ask
    assert_sources = real.RealCatalogue.assert_sources
    product = "宜家毕利白色书架 005.220.47"

    def test_same_sku_different_object_and_actual_assembly(self):
        for route in (real.CHAT, real.KNOWLEDGE, real.PUBLIC):
            for question in (
                "整架书柜总承重是多少公斤？",
                "这颗托钉承重是多少公斤？",
                "我把一枚搁板托钉拆掉了，这块搁板现在还能承重多少公斤？",
                "我把其中一块搁板锯短了，锯过的这块搁板承重是多少公斤？",
                "这一层只剩下靠里两枚支撑钉，放书前想比一下当前改过的单块搁板承重。",
            ):
                with self.subTest(route=route, question=question):
                    report = self.ask(route, self.product + "，" + question)
                    self.assertEqual(report["action"], "uncovered", report)
                    self.assert_sources(report, [])
            report = self.ask(route, self.product + "，原装每块搁板的额定承重是多少公斤？")
            self.assertEqual(report["facts"]["public_fields"]["shelf_load"], {"value": "30", "unit": "公斤"}, report)
            self.assert_sources(report, [real.SHELF])

    def test_whole_rack_and_single_shelf_are_independent_requests(self):
        query = self.product + "，整柜总承重是多少？另问单块搁板的额定承重是多少？"
        for route in (real.CHAT, real.KNOWLEDGE, real.PUBLIC):
            result = self.ask(route, query)
            self.assertEqual([part["action"] for part in result["parts"]], ["uncovered", "answer"], result)
            self.assert_sources(result, [real.SHELF])

    def test_restating_one_total_does_not_duplicate_the_missing_specification(self):
        query = "005.220.47，我想确认的是四层合在一起能放多少重物，整柜承重上限能给个数吗？"
        for route in (real.CHAT, real.KNOWLEDGE, real.PUBLIC):
            result = self.ask(route, query)
            self.assertEqual([part["action"] for part in result.get("parts", [result])], ["uncovered"], result)
            self.assert_sources(result, [])

    def test_yes_or_no_public_fact_survives_a_private_order_request(self):
        query = "005.220.47 每块搁板的额定承重是不是 30 公斤？另请核对订单CO-1007那时实际付掉了多少钱？"
        for route in (real.CHAT, real.KNOWLEDGE, real.PUBLIC):
            for token in (None, self.fixture.a, self.fixture.b):
                with self.subTest(route=route, token_present=token is not None):
                    reply = self.ask(route, query, token=token)
                    self.assertEqual(reply["parts"][0]["action"], "answer", reply)
                    self.assert_sources(reply, [real.SHELF])
                    self.assertNotIn("CO-1007", reply["text"], reply)
                    self.assertTrue(all("paid_cents" not in part["facts"] for part in reply["parts"]), reply)


class OriginalFieldModelShelfAuthority(ShelfAuthority):
    model = real.ROOT / "v5_models" / "field-router.json"


if __name__ == "__main__":
    unittest.main(verbosity=2)
