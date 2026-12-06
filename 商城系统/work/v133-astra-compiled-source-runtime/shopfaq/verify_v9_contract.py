"""HTTP regressions for numeric ranges, continued requests, and partial support."""

import tempfile
import unittest
from urllib.parse import urlencode

from verify_backend import BASE, Fixture


class EvidenceContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory(prefix="shopfaq-v9-contract-")
        cls.addClassCleanup(scratch.cleanup)
        cls.fixture = Fixture(scratch.name)
        server = cls.fixture.running(operator=False)
        cls.url = server.__enter__()
        cls.addClassCleanup(server.__exit__, None, None, None)

    def post(self, endpoint, body):
        status, reply = self.fixture.request(self.url, endpoint, body)
        self.assertEqual(status, 200, reply)
        return reply

    def chat_turns(self, questions):
        messages, context = [], {}
        for question in questions:
            messages.append({"role": "user", "content": question})
            reply = self.post("/api/chat", {"messages": messages, "context": context})
            context = reply["context"]
            messages.append({"role": "assistant", "content": reply["text"]})
        return reply

    def check_source(self, item):
        self.assertTrue(item["citations"], item)
        ref = item["citations"][0]
        endpoint = "/api/evidence?" + urlencode({"id": ref["id"], "version": ref["version"]})
        status, readback = self.fixture.request(self.url, endpoint)
        self.assertEqual(status, 200, readback)
        self.assertEqual(readback["body"], ref["body"])

    def test_numeric_decisions_are_monotone_against_published_limit(self):
        tests = (
            ("装539到540毫升，会超吗？", True),
            ("装0.539升至540毫升，会超吗？", True),
            ("装540–541毫升，会超吗？", None),
            ("装541到542毫升，会超吗？", False),
            ("装超过539毫升，会超吗？", None),
            ("装超过540毫升，会超吗？", False),
            ("装至少540毫升，会超吗？", None),
            ("装540毫升以下，会超吗？", True),
            ("装541毫升以下，会超吗？", None),
            ("装约500毫升，会超吗？", None),
            ("装大概500毫升，会超吗？", None),
            ("装二分之一升，会超吗？", None),
            ("装负五毫升以下，会超吗？", None),
            ("装540毫升大概会超吗？", True),
        )
        for clause, expected in tests:
            with self.subTest(clause=clause):
                reply = self.post(BASE + "/knowledge", {"question": f"映泉分享壶木柄版，{clause}"})
                if expected is None:
                    self.assertNotEqual(reply["decision"], "check_limit", reply)
                    self.assertFalse(reply["citations"], reply)
                else:
                    self.assertEqual(reply["decision"], "check_limit", reply)
                    self.assertIs(reply["facts"]["answer_value"], expected, reply)
                    self.check_source(reply)

    def test_missing_measurement_or_explicit_new_value_continue_only_that_request(self):
        first = "映泉分享壶木柄版，要装的水还没量，能装完吗？"
        reply = self.chat_turns([first, "541毫升"])
        self.assertIs(reply["facts"]["answer_value"], False, reply)
        self.check_source(reply)
        reply = self.chat_turns([first, "541毫升", "那换成0.54升，会超吗？"])
        self.assertIs(reply["facts"]["answer_value"], True, reply)
        self.check_source(reply)
        direct = self.post(BASE + "/knowledge", {"question": "那541毫升呢？", "history": [
            {"role": "user", "content": "映泉分享壶木柄版，装540毫升，会超吗？"},
        ]})
        self.assertIs(direct["facts"]["answer_value"], False, direct)
        reply = self.chat_turns([first, "先不问这个了，改问净重", "541毫升"])
        self.assertIsNot(reply.get("facts", {}).get("answer_value"), False, reply)
        self.assertFalse(reply["citations"], reply)

    def test_variant_switch_uses_only_previously_confirmed_property(self):
        reply = self.chat_turns(["映泉分享壶木柄版的容量是多少？", "换成圈柄版的呢？"])
        self.assertEqual(reply["facts"]["knowledge_variant"], "圈柄版", reply)
        self.assertEqual(reply["facts"]["field"], "fill_limit", reply)
        self.assertEqual(reply["facts"]["answer_value"], 680, reply)
        self.check_source(reply)

    def test_partial_support_and_withdrawal(self):
        reply = self.chat_turns(["映泉分享壶木柄版，请提供主体材质和单件净重"])
        self.assertEqual({leaf["facts"]["field"] for leaf in reply["parts"]}, {"material", "net_weight"}, reply)
        self.assertEqual(len(reply["citations"]), 2, reply)
        reply = self.chat_turns(["映泉分享壶木柄版，我需要净重和保修期"])
        self.assertEqual([leaf["action"] for leaf in reply["parts"]], ["answer", "uncovered"], reply)
        self.check_source(reply["parts"][0])
        self.assertFalse(reply["parts"][1]["citations"], reply)
        reply = self.chat_turns(["映泉分享壶木柄版，先告诉我容量，壶盖材质另查"])
        self.assertEqual(reply["facts"]["field"], "fill_limit", reply)
        self.assertEqual(len(reply["citations"]), 1, reply)


if __name__ == "__main__":
    unittest.main(verbosity=2)

