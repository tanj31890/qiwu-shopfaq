"""Exercise source-backed specifications on the regular loopback HTTP entry points."""

from pathlib import Path
import json
import tempfile
import unittest
from urllib.parse import urlencode

from public_catalog import PublicCatalog
from verify_backend import BASE, Fixture


class PublicRuntime(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = PublicCatalog()
        temp = tempfile.TemporaryDirectory(prefix="shopfaq-public-verify-")
        cls.addClassCleanup(temp.cleanup)
        cls.fixtures = Fixture(Path(temp.name))
        server = cls.fixtures.running()
        cls.base = server.__enter__()
        cls.addClassCleanup(server.__exit__, None, None, None)

    def request(self, suffix, data=None):
        return self.fixtures.request(self.base, suffix, data)

    def ask(self, question, product_id=None):
        body = {"question": question}
        if product_id:
            body["product_id"] = product_id
        code, reply = self.request(BASE + "/public-specs", body)
        self.assertEqual(code, 200, reply)
        return reply

    def test_every_source_family_has_a_verifiable_http_answer(self):
        # One direct fact per independent source family verifies the entire service path.
        selected = {}
        for row in self.catalog.docs.values():
            selected.setdefault(row["family"], row)
        self.assertGreaterEqual(len(selected), 8)
        for name, row in selected.items():
            with self.subTest(family=name):
                result = self.ask(f'{row["product_name"]}的{row["label"]}是什么？')
                self.assertEqual(result["action"], "answer", result)
                self.assertEqual(result["facts"]["public_fields"][row["field"]],
                                 {"value": row["value"], "unit": row["unit"]})
                ref = next(item for item in result["citations"] if item["id"] == "PUBLIC/" + row["id"])
                url = "/api/evidence?" + urlencode({"id": ref["id"], "version": ref["version"]})
                code, source = self.request(url)
                self.assertEqual((code, source["source_url"], source["body"]),
                                 (200, row["source_url"], ref["body"]))
                self.assertEqual(self.request(url.replace(ref["version"], "public-spec-invalid"))[0], 404)

    def test_catalogue_and_merchant_inventory_have_separate_authority(self):
        row = next(iter(self.catalog.docs.values()))
        name = row["product_name"]
        result = self.ask(f'{name}的{row["label"]}多少？店里现在有货吗？')
        self.assertEqual([part["action"] for part in result["parts"]], ["answer", "uncovered"], result)
        self.assertIn(row["field"], result["parts"][0]["facts"]["public_fields"])
        self.assertFalse(result["parts"][1]["citations"])
        question = {"messages": [{"role": "user", "content": f'{name}还有货吗？'}]}
        code, visitor = self.request("/api/chat", question)
        self.assertEqual((code, visitor["action"]), (200, "uncovered"), visitor)
        self.assertNotIn("inventory_variants", visitor["facts"])

    def test_exact_model_corrections_and_unknown_editions(self):
        row = next(iter(self.catalog.docs.values()))
        name = row["product_name"]
        different = next(doc for doc in self.catalog.docs.values() if doc["product_id"] != row["product_id"])
        result = self.ask(f'刚才的 {name} 不用，改问 {different["product_name"]} 的{different["label"]}。')
        self.assertEqual(result["facts"]["public_product_id"], different["product_id"], result)
        self.assertEqual(self.ask(f'{name} pro的{row["label"]}多少？')["action"], "clarify")
        self.assertEqual(self.ask(f'这款的另一个型号，{row["label"]}多少？',
                                  row["product_id"])["action"], "clarify")
        clash = self.ask(f'{different["product_name"]}的{different["label"]}是多少？', row["product_id"])
        self.assertEqual(clash["action"], "clarify", clash)

    def test_conflicting_public_record_requires_version(self):
        row = next(iter(self.catalog.docs.values()))
        with tempfile.TemporaryDirectory() as tmp:
            new = Path(tmp) / "fixtures.jsonl"
            conflicting = dict(row, id="independent-conflict", value="other certified value")
            new.write_text("\n".join(json.dumps(value, ensure_ascii=False) for value in (row, conflicting)),
                           encoding="utf-8")
            product = PublicCatalog(new)
            result = product.answer(f'{row["product_name"]}的{row["label"]}是多少？')
            self.assertEqual(result["action"], "clarify")
            self.assertEqual(result["missing"], ["source_version"])
            self.assertFalse(result["citations"])

    def test_certificate_scope_never_substitutes_for_other_measurements(self):
        for question in (
            "KSTAW08INV-HC 带外包装运过来多重？",
            "KSTAW08INV-HC 遥控器多重？",
            "KSTAW08INV-HC 窗口要多宽？",
            "LG LCE3610SBE 安装开孔要多宽？",
            "明年我要一直开 KSTAW08INV-HC，你保证一年用电413.8度？",
        ):
            with self.subTest(question=question):
                answer = self.ask(question)
                self.assertEqual(answer["action"], "uncovered", answer)
                self.assertFalse(answer["citations"])
        certified = self.ask("KSTAW08INV-HC 一年用多少度电？")
        self.assertEqual(certified["action"], "answer", certified)
        self.assertIn("实际使用量", certified["text"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
