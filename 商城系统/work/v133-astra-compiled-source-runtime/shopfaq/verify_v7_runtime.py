"""Exercise new source, clarification and import paths through the shipped service."""

from pathlib import Path
import tempfile
import unittest
from urllib.parse import urlencode

from verify_backend import BASE, Fixture


class ApplicationReadback(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = tempfile.TemporaryDirectory(prefix="shopfaq-v7-http-")
        cls.addClassCleanup(temporary.cleanup)
        cls.fixture = Fixture(Path(temporary.name))
        server = cls.fixture.running(operator=False)
        cls.base = server.__enter__()
        cls.addClassCleanup(server.__exit__, None, None, None)

    def chat(self, question, history=None, context=None):
        body = {"messages": [*(history or []), {"role": "user", "content": question}],
                "context": context or {}}
        status, result = self.fixture.request(self.base, "/api/chat", body)
        self.assertEqual(status, 200, result)
        return result

    def ask(self, question):
        status, result = self.fixture.request(self.base, BASE + "/public-specs", {"question": question})
        self.assertEqual(status, 200, result)
        return result

    def spec(self, question, field, value, unit):
        reply = self.ask(question)
        self.assertEqual(reply["action"], "answer", reply)
        self.assertEqual(reply["facts"]["public_fields"][field], {"value": value, "unit": unit}, reply)
        self.assertTrue(reply["citations"], reply)
        evidence = reply["citations"][0]
        query = urlencode({"id": evidence["id"], "version": evidence["version"]})
        status, source = self.fixture.request(self.base, "/api/evidence?" + query)
        self.assertEqual((status, source["body"]), (200, evidence["body"]))
        self.assertTrue(source["source_url"].startswith("https://"))
        return reply

    def resume_context(self, start, selection):
        first = self.chat(start)
        self.assertEqual(first["action"], "clarify", first)
        history = [{"role": "user", "content": start}, {"role": "assistant", "content": first["text"]}]
        return self.chat(selection, history, first["context"])

    def test_exact_model_and_different_load_ratings(self):
        self.spec("902.867.53 每块搁板承重多少？", "shelf_load", "10", "公斤")
        self.spec("905.252.73 每块搁板承重多少？", "shelf_load", "30", "公斤")
        result = self.ask("902.867.53 和 905.252.73 各自的承重是多少，哪个更高？")
        self.assertEqual(result["action"], "answer", result)
        self.assertIn("更高", result["text"])
        self.assertEqual(len(result["citations"]), 2)
        unresolved = self.ask("毕利备用搁板承重多少？")
        self.assertEqual(unresolved["action"], "clarify", unresolved)
        self.assertFalse(unresolved["citations"], unresolved)
        other_model = self.ask("Topeak Roadie DA G 每次推拉气量是多少？")
        self.assertEqual(other_model["action"], "clarify", other_model)
        self.assertFalse(other_model["citations"], other_model)

    def test_supplier_facts_keep_scope_and_regions(self):
        result = self.ask("8649342 容量多少？")
        self.assertEqual(result["action"], "answer", result)
        self.assertEqual({v["value"] for v in result["facts"]["public_fields"].values()}, {"23", "25"})
        self.spec("604.550.83 可以在室外用吗？", "lid_environment", "仅室内", "")
        self.spec("505.708.61 室外温度要求是多少？",
                  "pot_environment", "高于 0 °C 时可放室内或户外", "")
        self.spec("Darn Tough 1466 欧码42", "sock_eu_medium", "41–42", "EU")
        for query in ("902.867.53 单角突然冲击能承重多少？", "902.867.53 垂直安装的承重？",
                      "905.252.73 现在有货吗？", "501.788.35 花盆水箱能装多少水？"):
            with self.subTest(query=query):
                result = self.ask(query)
                self.assertEqual(result["action"], "uncovered", result)
                self.assertFalse(result["citations"], result)

    def test_supplier_inquiry_resumes_after_model_confirmation(self):
        reply = self.resume_context("啥料的呀？", "604.550.83")
        self.assertEqual(reply["action"], "answer", reply)
        self.assertIn("聚丙烯", reply["text"])
        reply = self.resume_context("毕利备用搁板承重多少？", "902.867.53")
        self.assertEqual(reply["action"], "answer", reply)
        self.assertIn("10 公斤", reply["text"])

    def test_merchant_inquiry_resumes_after_variant_confirmation(self):
        result = self.resume_context("巷口穿鞋凳的净重是多少？", "软垫款")
        self.assertEqual(result["action"], "answer", result)
        self.assertEqual(result["facts"]["knowledge_variant"], "软垫款")
        self.assertEqual(result["facts"]["field"], "net_weight")

    def test_scope_and_amount_use_typed_evidence(self):
        for question, decision, value in (
            ("映泉分享壶木柄版，先盛270毫升再加270毫升，能一起装吗？", "check_limit", True),
            ("映泉分享壶木柄版，先盛270毫升再加271毫升，能一起装吗？", "check_limit", False),
            ("映泉分享壶木柄版，有两杯，每杯280毫升，一次只倒一杯能装吗？", "check_limit", True),
            ("映泉分享壶木柄版，每杯280毫升，手头两杯，合在一起能装下吗？", "check_limit", False),
            ("岸序会议钟支脚版，一小时十九分五十九秒能设吗？", "check_limit", True),
            ("岸序会议钟支脚版，一小时二十分一秒能设吗？", "check_limit", False),
            ("苇线画纸夹拉链款，宽34厘米的纸能夹吗？", "check_limit", True),
            ("苇线画纸夹拉链款，长34厘米的纸能夹吗？", "unknown_field", None),
            ("巷口穿鞋凳软垫款，左边螺帽什么料？", "unknown_field", None),
            ("巷口穿鞋凳软垫款，只靠左边两根腿的话能顶80公斤吗？", "unknown_field", None),
        ):
            with self.subTest(question=question):
                status, reply = self.fixture.request(self.base, BASE + "/knowledge", {"question": question})
                self.assertEqual((status, reply["decision"], reply["facts"]["answer_value"]),
                                 (200, decision, value), reply)
                self.assertEqual(bool(reply["citations"]), decision == "check_limit", reply)


if __name__ == "__main__":
    unittest.main(verbosity=2)

