"""Check that natural purchase questions follow applicable catalogue records."""

import json
from pathlib import Path
import tempfile
import unittest

from public_catalog import PublicCatalog
from purchase_intent import purchase_field


COVERED = (
    ("v7-ikea-90286753-shelf_hardware", "买回去准备装到架子上，随板会一起给架住板子的那些紧固件吗？"),
    ("v7-ikea-50570861-watering_inlet", "要给完整的这款花盆补水，往哪一个口倒水？"),
    ("v7-decathlon-8649342-laptop_slot", "原厂资料标的电脑夹袋能放进去几英寸的机器？"),
    ("v7-ikea-50178835-pot_max_diameter", "厂商标的套在里面的小盆最大多少厘米直径？"),
)


class PurchaseEvidence(unittest.TestCase):
    def test_answer_uses_versioned_value_and_same_product(self):
        source = PublicCatalog()
        for identifier, request in COVERED:
            with self.subTest(identifier=identifier):
                card = source.docs[identifier]
                query = card["product_name"] + "，" + request
                answer = source.answer(query)
                self.assertEqual(answer["action"], "answer", answer)
                self.assertEqual([item["id"] for item in answer["citations"]], ["PUBLIC/" + identifier], answer)
                self.assertEqual(answer["facts"]["public_fields"],
                                 {card["field"]: {"value": card["value"], "unit": card["unit"]}})
                for cite in answer["citations"]:
                    self.assertEqual(source.evidence(cite["id"], cite["version"]), cite)

    def test_remove_or_replace_only_supporting_record(self):
        source = PublicCatalog()
        identifier, request = COVERED[0]
        card = source.docs[identifier]
        other_rows = [row for row in source.products[card["product_id"]]["facts"] if row["id"] != identifier]
        self.assertTrue(other_rows)
        question = card["product_name"] + "，" + request
        with tempfile.TemporaryDirectory(prefix="purchase-evidence-") as temporary:
            path = Path(temporary) / "facts.jsonl"

            def catalogue(rows):
                path.write_text("\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n", encoding="utf-8")
                return PublicCatalog(path=path)

            original = catalogue([*other_rows, card])
            removed = catalogue(other_rows)
            alternate = "配有四个支撑件。"
            replaced = catalogue([*other_rows, dict(card, value=alternate)])
            self.assertFalse(removed.answer(question)["citations"])
            self.assertNotEqual(original.version, replaced.version)
            answer = replaced.answer(question)
            self.assertEqual(answer["facts"]["public_fields"][card["field"]]["value"], alternate)
            self.assertEqual(answer["citations"][0]["version"], replaced.version)

    def test_different_part_and_unverified_actual_instance(self):
        self.assertIsNone(purchase_field("袜口那个松紧带是用什么材料织成的？", {"sock_fiber"}))
        self.assertIsNone(purchase_field("已经改装了，夹袋能放几英寸的电脑吗？", {"laptop_slot"}))
        self.assertIsNone(purchase_field("缺件了，实际收到这件时有没有盖板一起给？", {"box_lid_purchase"}))
        self.assertIsNone(purchase_field("夹袋一般能收几英寸的电脑？", {"laptop_slot"}))

    def test_segmented_ask_preserves_actual_condition(self):
        source = PublicCatalog()
        card = source.docs["v7-decathlon-8649342-laptop_slot"]
        fragment = "厂商标的这个背包电脑夹袋能收几英寸的机器？"
        known_product = card["product_id"]
        context = "我把原来分隔的薄垫卸掉了，又重新缝了这个夹袋。" + fragment
        without_context = source.answer(fragment, known_product)
        actual = source.answer(fragment, known_product, scope_source=context)
        nominal = source.answer("只查原厂资料：" + fragment, known_product, scope_source=context)
        other = source.docs["v7-ikea-90286753-shelf_hardware"]["product_name"]
        unaffected = source.answer(fragment, known_product, scope_source=f"我把{other}的支架拆下了。{fragment}")
        self.assertEqual([c["id"] for c in without_context["citations"]], ["PUBLIC/" + card["id"]])
        self.assertFalse(actual["citations"], actual)
        self.assertEqual([c["id"] for c in nominal["citations"]], ["PUBLIC/" + card["id"]])
        self.assertEqual([c["id"] for c in unaffected["citations"]], ["PUBLIC/" + card["id"]])


if __name__ == "__main__":
    unittest.main(verbosity=2)
