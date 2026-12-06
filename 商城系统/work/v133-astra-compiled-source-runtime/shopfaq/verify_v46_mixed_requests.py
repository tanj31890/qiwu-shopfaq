"""Exercise separate catalogue questions and transaction gates through public HTTP."""

from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest
from urllib.parse import urlencode

from verify_backend import BASE, Fixture


ROOT = Path(__file__).resolve().parent
FACET_A = "v7-ikea-60455083-lid_fit"
FACET_B = "v7-bosch-06019g80l0-battery_bundle"
FACET_C = "v7-topeak-trda-1-mount_bracket"


class MixedRequests(unittest.TestCase):
    model = None

    def test_bounded_requests_keep_order_and_authority(self):
        rows = {row["id"]: row for line in (ROOT / "v7_catalog/facts.jsonl").read_bytes().splitlines()
                if (row := json.loads(line))}

        def field(key, suffix="是什么？"):
            row = rows[key]
            return f'{row["product_name"]}，{row["label"]}{suffix}'

        pay = "这笔 CO-1007 当时实际付了多少钱？"
        refund = "订单 CO-1007 已经退回银行卡多少？"
        unknown = rows[FACET_A]["product_name"] + "，包装封口贴纸的厚度是多少？"
        cases = (
            (field(FACET_A) + pay + "最后，" + field(FACET_C), (FACET_A, None, FACET_C)),
            (field(FACET_B, "可以查一下吗？") + refund + "最后还有，" + field(FACET_A),
             (FACET_B, None, FACET_A)),
            (field(FACET_C) + pay + field(FACET_A), (FACET_C, None, FACET_A)),
            (pay + field(FACET_A) + field(FACET_C), (None, FACET_A, FACET_C)),
            (field(FACET_A) + field(FACET_C) + refund, (FACET_A, FACET_C, None)),
            (field(FACET_A) + refund + unknown, (FACET_A, None, None)),
        )
        with tempfile.TemporaryDirectory() as scratch:
            directory = Path(scratch)
            fixture = Fixture(directory)
            with fixture.running(operator=False, semantic_model=self.model) as host:
                def fingerprints():
                    return {item.name: sha256(item.read_bytes()).hexdigest()
                            for item in directory.glob("*.sqlite3*")}

                before = fingerprints()
                for route in ("/api/chat", BASE + "/knowledge"):
                    def ask(text, token=None):
                        payload = {"question": text} if route.endswith("knowledge") else {
                            "messages": [{"role": "user", "content": text}]}
                        status, result = fixture.request(host, route, payload, token=token)
                        self.assertEqual(status, 200, result)
                        return result

                    for question, expected in cases:
                        with self.subTest(route=route, question=question):
                            answer = ask(question)
                            self.assertEqual(answer, ask(question, token=fixture.a))
                            parts = answer["parts"]
                            self.assertEqual(len(parts), len(expected), answer)
                            for part, key in zip(parts, expected, strict=True):
                                self.assertFalse(any(k == "order_id" or k.endswith("_cents") for k in part["facts"]), part)
                                expected_ids = ["PUBLIC/" + key] if key else []
                                self.assertEqual([cite["id"] for cite in part["citations"]], expected_ids, part)
                                if key:
                                    citation, = part["citations"]
                                    path = "/api/evidence?" + urlencode({"id": citation["id"], "version": citation["version"]})
                                    code, evidence = fixture.request(host, path)
                                    self.assertEqual(code, 200, evidence)
                                    self.assertEqual(citation, {k: evidence[k] for k in citation})
                                    row = rows[key]
                                    self.assertEqual(part["facts"]["public_fields"], {row["field"]: {"value": row["value"], "unit": row["unit"]}})
                                else:
                                    self.assertIn(part["action"], {"uncovered", "clarify"}, part)
                    named = rows[FACET_A]["product_name"]
                    unconfirmed = (f"{named}仅作参照。我自己的实物货号辨认不了。"
                                   "问我手上这个盖，适配的盒体容量是什么？")
                    self.assertFalse(ask(unconfirmed)["citations"])
                    self.assertTrue(ask(field(FACET_A))["citations"])
                self.assertEqual(before, fingerprints())


class OriginalModelMixedRequests(MixedRequests):
    model = ROOT / "v5_models/field-router.json"


if __name__ == "__main__":
    unittest.main(verbosity=2)
