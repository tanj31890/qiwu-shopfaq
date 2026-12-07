"""Verify direction, bounds, and evidence changes for natural catalogue requests."""

from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from public_catalog import PublicCatalog


POT = "v7-ikea-50178835-pot_max_diameter"
BAG = "v7-decathlon-8649342-bag_volume_core"


class CatalogueReadingTest(unittest.TestCase):
    def test_reviewed_record_is_bound_to_the_exact_catalogue_bytes(self):
        original = PublicCatalog().docs["epa-2318570-low_speed_power"]
        new_url = "https://example.com/specifications/62sgz-l.pdf"
        row = dict(original, id="record-test", source_url=new_url, source_record="guide-test", source_section="Power",
                   scope_proof={"subject": "fan", "subject_terms": ["风扇"], "ask_terms": ["运行几瓦", "低速功耗"],
                                "assumptions": ["最低速度档位"], "conflict_terms": ["照明灯单独计量"]})
        data = (json.dumps(row, ensure_ascii=False) + "\n").encode("utf8")
        manifest = {"schema_version": 1, "catalog_sha256": sha256(data).hexdigest(), "documents": {"guide-test": {
            "publisher_id": "example", "publisher_host": "example.com", "source_url": new_url,
            "source_sha256": sha256(b"test document").hexdigest(), "issuer": "manufacturer",
            "publication": "specification", "year": "2025", "quarter": "3", "month": "7",
        }}}
        with TemporaryDirectory(prefix="reviewed-catalogue-") as folder:
            cards, sources = (Path(folder) / name for name in ("catalogue.jsonl", "sources.json"))
            cards.write_bytes(data)
            sources.write_text(json.dumps(manifest), encoding="utf8")
            with self.assertRaisesRegex(ValueError, "Unapproved public evidence"):
                PublicCatalog(path=cards)
            catalogue = PublicCatalog(path=cards, record_manifests=[sources])
            old = "62SGZ-L，按2025年的规格指南，低速档功耗是多少？"
            old_ref, = catalogue.answer(old)["citations"]
            self.assertEqual(old_ref["source_record"]["year"], "2025")
            self.assertEqual(old_ref["scope_proof"]["assumptions"], ["最低速度档位"])
            self.assertEqual(catalogue.evidence(old_ref["id"], old_ref["version"]), old_ref)
            self.assertEqual(catalogue.answer("62SGZ-L，风扇最低那一档运行几瓦？")["citations"], [old_ref])
            self.assertFalse(catalogue.answer("62SGZ-L，照明灯单独计量时低速档功耗是多少？")["citations"])
            self.assertEqual(catalogue.answer(old.replace("2025年", "2025年7月"))["citations"], [old_ref])
            self.assertFalse(catalogue.answer(old.replace("2025年", "2025年8月"))["citations"])
            missing = catalogue.answer("62SGZ-L，按2026年的规格指南，低速档功耗是多少？")
            self.assertFalse(missing["citations"])
            manifest["documents"]["guide-test"]["year"] = "2026"
            sources.write_text(json.dumps(manifest), encoding="utf8")
            updated = PublicCatalog(path=cards, record_manifests=[sources])
            self.assertIsNone(updated.evidence(old_ref["id"], old_ref["version"]))
            self.assertFalse(updated.answer(old)["citations"])
            cards.write_bytes(data.replace(b"test", b"tamp"))
            with self.assertRaisesRegex(ValueError, "does not match any loaded catalogue"):
                PublicCatalog(path=cards, record_manifests=[sources])

    def test_a_document_can_be_background_or_the_requested_source(self):
        catalogue = PublicCatalog()
        target = "PUBLIC/v7-topeak-trda-1-pump_pressure"
        for question, expected in (
            ("我看过随车的那张折页。TRDA-1 的气压上限是多少？", [target]),
            ("随车的那张折页里，TRDA-1 的气压上限是多少？", []),
            ("TRDA-1，气压上限在随车的那张折页里写的是多少？", []),
            ("订单已付完了，我想核对 TRDA-1 的气压上限。", [target]),
        ):
            with self.subTest(question=question):
                reply = catalogue.answer(question)
                self.assertNotIn("parts", reply)
                self.assertEqual([ref["id"] for ref in reply["citations"]], expected, reply)

    def test_separate_catalogue_asks_do_not_join_source_proofs(self):
        catalogue = PublicCatalog()
        reply = catalogue.answer("想分别问62SGZ-L拨到最慢合多少瓦，以及AWVW210ESBT的冷端接出来的水是多少华氏度？")
        self.assertEqual([[ref["id"] for ref in part["citations"]] for part in reply["parts"]], [
            ["PUBLIC/epa-2318570-low_speed_power"], ["PUBLIC/epa-2390437-cold_water_temp"],
        ])
        reply = catalogue.answer("TRDA-1 的气压上限是多少？再帮我看看随车那张折页上的气嘴类型。")
        first, second = reply["parts"]
        self.assertEqual([ref["id"] for ref in first["citations"]], ["PUBLIC/v7-topeak-trda-1-pump_pressure"])
        self.assertEqual(second["action"], "uncovered")
        self.assertFalse(second["citations"])

    def test_excluded_source_is_not_reinstated_by_field_fallback(self):
        catalogue = PublicCatalog()
        for request, allowed in (
            ("不按能源之星，", False),
            ("不要用认证库。", False),
            ("不按能源之星上一版的记录，", False),
            ("不按厂家官网，只按能源之星，", True),
            ("不要按公开库记录编号2318570；", False),
            ("不按公开库记录编号2318571，只按公开库记录编号2318570，", True),
            ("按能源之星。不要按公开库记录编号2318570。", False),
        ):
            with self.subTest(request=request):
                result = catalogue.answer("62SGZ-L，" + request + "最低档耗电功率是多少？")
                expected = ["PUBLIC/epa-2318570-low_speed_power"] if allowed else []
                self.assertEqual([ref["id"] for ref in result["citations"]], expected, result)

    def test_source_scope_distinguishes_region_publication_and_issue(self):
        catalogue = PublicCatalog()
        groups = (
            ("v7-theordinary-100436-formula_ph", "只查{axis}站配方标示 pH 范围是多少？", "芬兰", ("日本", "美国")),
            ("v7-ikea-00522047-assembled_dimensions", "按宜家{axis}商品页的商品尺寸，组好以后多大？", "中国", ("德国", "加拿大")),
            ("v7-birkenstock-520791-eu_size_range", "以{axis}季度的专业目录为准，欧标从最小到最大都有哪些号？",
             "2023年第一", ("2024年第一", "2023年第二")),
            ("epa-2318570-low_speed_power", "以{axis}为准，拨到最慢合多少瓦？", "能源之星公开的认证值",
             ("能源之星2018年公布的数据", "能源之星产品列表第三次修订的那份", "仓库那份测试台账")),
        )
        for identifier, query, matching, other in groups:
            product = catalogue.docs[identifier]["product_name"]
            for axis in (matching, *other):
                with self.subTest(identifier=identifier, axis=axis):
                    answer = catalogue.answer(product + "，" + query.format(axis=axis))
                    expected = ["PUBLIC/" + identifier] if axis == matching else []
                    self.assertEqual([ref["id"] for ref in answer["citations"]], expected, answer)

    def test_record_selection_precedes_equal_value_resolution(self):
        identifier = "epa-2318570-low_speed_power"
        original = PublicCatalog().docs[identifier]
        different = dict(original, id="scope-other-row", snapshot_row_id="2318571",
                         source_url=original["source_url"].replace("2318570", "2318571"))
        question = "62SGZ-L，参照能源之星公开库记录编号2318570；低速档功耗多少？"
        with TemporaryDirectory(prefix="catalogue-original-record-") as scratch:
            path = Path(scratch) / "catalogue.jsonl"
            for rows, expected in (([different, original], [identifier]), ([original, different], [identifier]),
                                   ([different], []), ([dict(original, source_url=different["source_url"])], [])):
                path.write_text("\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n", encoding="utf-8")
                catalogue = PublicCatalog(path=path)
                answer = catalogue.answer(question)
                self.assertEqual([ref["id"] for ref in answer["citations"]], ["PUBLIC/" + ref for ref in expected], answer)
                for ref in answer["citations"]:
                    self.assertEqual(catalogue.evidence(ref["id"], ref["version"]), ref)

    def test_test_basis_must_match_the_source_field(self):
        catalogue = PublicCatalog()
        for condition, expected in (
            ("满载", "epa-2312821-full_load_runtime"),
            ("半载", "epa-2312821-half_load_runtime"),
            ("七成负载", None),
            ("低电温报警", None),
        ):
            with self.subTest(condition=condition):
                product = catalogue.docs["epa-2312821-half_load_runtime"]["product_name"]
                answer = catalogue.answer(product + f"，在{condition}工况下，靠电池供电能顶多久？")
                self.assertEqual([ref["id"] for ref in answer["citations"]], ["PUBLIC/" + expected] if expected else [], answer)

    def test_negated_scope_does_not_act_like_a_required_condition(self):
        catalogue = PublicCatalog()
        for question, expected in (
            ("06019G80L0，机身不去掉电池有多重？", None),
            ("06019G80L0，我没有去掉电池，机身多重？", None),
            ("06019G80L0，不要去掉电池的工具机身多重？", None),
            ("TRDA-1，不用转接头，原厂气筒能接哪种气嘴？", "v7-topeak-trda-1-valve_fit"),
            ("60455083，不考虑第三方盒身，这个盖能配合的原装盒体容量是多少升？", "v7-ikea-60455083-lid_fit"),
            ("62SGZ-L，不按厂家官网，只按能源之星，最低档耗电功率是多少？", "epa-2318570-low_speed_power"),
            ("50178835，找个花盆，把这只花盆放进本款，花盆的最大直径是多少？", POT),
        ):
            with self.subTest(question=question):
                answer = catalogue.answer(question)
                self.assertEqual([ref["id"] for ref in answer["citations"]],
                                 ["PUBLIC/" + expected] if expected else [], answer)

    def test_source_command_updates_only_its_intended_subquestions(self):
        catalogue = PublicCatalog()
        for question, count in (
            ("62SGZ-L，按厂家官网。风扇开到最快是多少瓦？", 1),
            ("62SGZ-L，风扇开到最快是多少瓦？只查厂家官网。", 1),
            ("62SGZ-L，两个问题都按厂家官网，风扇开到最快是多少瓦？另外，拨到最慢时又是多少瓦？", 2),
        ):
            with self.subTest(question=question):
                answer = catalogue.answer(question)
                parts = answer.get("parts", [answer])
                self.assertEqual([part["action"] for part in parts], ["uncovered"] * count)
                self.assertFalse(answer["citations"], answer)

    def test_only_the_requested_source_and_conditions_support_a_card(self):
        catalogue = PublicCatalog()
        request = "风扇开到最快时几瓦？"
        for context, expected in (
            ("", ["epa-2318570-high_speed_power"]),
            ("按能源之星公开的认证记录，", ["epa-2318570-high_speed_power"]),
            ("按厂商自己公布的数据，", ["epa-2318570-high_speed_power"]),
            ("按厂家随箱说明书，", []),
            ("同款欧洲版，", []),
            ("在 220 V 电压下，", []),
            ("按室内实际读到的插座电表，", []),
        ):
            with self.subTest(context=context):
                answer = catalogue.answer("62SGZ-L，" + context + request)
                self.assertEqual([ref["id"] for ref in answer["citations"]],
                                 ["PUBLIC/" + identifier for identifier in expected], answer)

    def test_discards_related_fields_when_the_object_or_measure_changes(self):
        catalogue = PublicCatalog()
        for identifier, question in (
            ("epa-2318570-low_speed_power", "不是最慢那挡，风扇运行几瓦？"),
            ("epa-2318570-low_speed_power", "调到最快，低速档功耗增加了多少瓦？"),
            ("epa-2318570-low_speed_power", "只量风扇内的灯，让风扇在最低挡运行，合多少瓦？"),
            (POT, "我的花盆要把这个花盆整个套进去，外面那只盆最大直径多少？"),
            ("v7-ikea-60455083-lid_fit", "第三方家做的盒身，得几升才扣得上这个盖？"),
            ("v7-topeak-trda-1-valve_fit", "通过转接头能接哪种气嘴？"),
        ):
            with self.subTest(question=question):
                result = catalogue.answer(catalogue.docs[identifier]["product_name"] + "，" + question)
                self.assertFalse(result["citations"], result)

    def test_nominal_condition_is_interpreted_instead_of_discarded(self):
        catalogue = PublicCatalog()
        for identifier, question in (
            ("v7-bosch-06019g80l0-tool_body_mass", "机身去掉电池多重？"),
            ("v7-ikea-50178835-pot_inside", "内沿从一边到另一边多宽？"),
            ("epa-2390437-hot_water_rate", "按每杯6美制液量盎司，一个小时能接几杯热水？"),
        ):
            with self.subTest(question=question):
                row = catalogue.docs[identifier]
                self.assertTrue(catalogue.accepts(question, {"public_product_id": row["product_id"]}))
                result = catalogue.answer(question, row["product_id"])
                self.assertEqual([ref["id"] for ref in result["citations"]], ["PUBLIC/" + identifier], result)
        outside = catalogue.answer("AWVW210ESBT，按每杯300毫升，一个小时能接几杯热水？")
        self.assertFalse(outside["citations"], outside)

    def test_scopes_are_bound_to_only_their_subquestion(self):
        catalogue = PublicCatalog()
        result = catalogue.answer("62SGZ-L，按随箱说明书，风扇开到最快是多少瓦？另外，拨到最慢时又是多少瓦？")
        first, second = result["parts"]
        self.assertEqual(first["action"], "uncovered")
        self.assertFalse(first["citations"])
        self.assertEqual([ref["id"] for ref in second["citations"]], ["PUBLIC/epa-2318570-low_speed_power"])

    def test_source_wording_is_not_part_of_the_measurement(self):
        catalogue = PublicCatalog()
        for prefix in ("", "按认证资料，", "按制造商自己公布的产品数据，"):
            with self.subTest(prefix=prefix):
                query = "62SGZ-L，" + prefix + "拨到最慢那一挡，运行时合多少瓦？"
                answer = catalogue.answer(query)
                self.assertNotIn("parts", answer)
                self.assertEqual([ref["id"] for ref in answer["citations"]],
                                 ["PUBLIC/epa-2318570-low_speed_power"])
        observed = catalogue.answer("62SGZ-L，我家这台现场测最低挡，实测要多少瓦？")
        self.assertFalse(observed["citations"])

    def test_same_field_with_same_value_retains_the_specific_applicable_row(self):
        original = PublicCatalog().docs["epa-2318570-low_speed_power"]

        def example(suffix, condition):
            return dict(original, id="scope-test-" + suffix, applicability={
                "target": "product", "target_terms": [], "conditions": [[condition]]
            })

        cool = example("cool", "低温条件")
        warm = example("warm", "高温条件")
        question = "62SGZ-L，低温条件下拨到最慢那一挡合多少瓦？"
        with TemporaryDirectory(prefix="catalogue-source-scope-") as scratch:
            path = Path(scratch) / "catalogue.jsonl"
            for cards, expected in (([cool, warm], ["PUBLIC/scope-test-cool"]),
                                    ([warm, cool], ["PUBLIC/scope-test-cool"]),
                                    ([warm], [])):
                path.write_text("\n".join(json.dumps(card, ensure_ascii=False) for card in cards) + "\n", encoding="utf-8")
                catalogue = PublicCatalog(path=path)
                answer = catalogue.answer(question)
                self.assertEqual([ref["id"] for ref in answer["citations"]], expected, answer)
                for ref in answer["citations"]:
                    self.assertEqual(ref, catalogue.evidence(ref["id"], ref["version"]))

    def test_power_and_energy_are_different_quantities(self):
        catalogue = PublicCatalog()
        prefix = "62SGZ-L，按认证资料，拨到最慢那一挡，记录多少"
        supported = catalogue.answer(prefix + "瓦？")
        self.assertEqual([ref["id"] for ref in supported["citations"]], ["PUBLIC/epa-2318570-low_speed_power"])
        for unit in ("瓦时", "瓦特时", "瓦特小时", "瓦特·小时", "Wh", "千瓦时"):
            with self.subTest(unit=unit):
                outside = catalogue.answer(prefix + unit + "？")
                self.assertEqual(outside["action"], "uncovered", outside)
                self.assertFalse(outside["citations"])

    def test_holder_and_upper_bound_have_separate_meanings(self):
        catalogue = PublicCatalog()
        product = catalogue.docs[POT]["product_name"]
        for question, expected in (
            ("厂家标明可以放进去的内盆，最大直径是多少？", [POT]),
            ("官方资料，被装进本款的内盆最多可以有多宽？", [POT]),
            ("厂家标明可以放进去的内盆，最小直径是多少？", []),
            ("厂家标明把本款放进另一只内盆，另一只盆最大直径是多少？", []),
            ("厂家标明要把本款放进内盆，作为外套的盆最小直径是多少？", []),
        ):
            with self.subTest(question=question):
                answer = catalogue.answer(f"{product}，{question}")
                self.assertEqual([ref["id"] for ref in answer["citations"]], ["PUBLIC/" + item for item in expected])
                if not expected:
                    self.assertIn(answer["action"], {"uncovered", "clarify"})

    def test_withdrawal_cannot_change_which_measurement_was_requested(self):
        full = PublicCatalog()
        fact = full.docs[BAG]
        other_rows = [row for row in full.products[fact["product_id"]]["facts"] if row["id"] != BAG]
        question = fact["product_name"] + "，按厂商口径，只数中间那块主仓，不带周边插水瓶的地方，合几公升？"
        with TemporaryDirectory(prefix="catalogue-reading-") as scratch:
            path = Path(scratch) / "catalogue.jsonl"

            def load(rows):
                path.write_text("\n".join(json.dumps(row, ensure_ascii=False) for row in rows), encoding="utf-8")
                return PublicCatalog(path=path)

            original = load([*other_rows, fact])
            before = original.answer(question)
            self.assertEqual([ref["id"] for ref in before["citations"]], ["PUBLIC/" + BAG])
            removed = load(other_rows)
            self.assertFalse(removed.answer(question)["citations"])
            updated = load([*other_rows, dict(fact, value="24")])
            after = updated.answer(question)
            self.assertNotEqual(original.version, updated.version)
            self.assertEqual(after["facts"]["public_fields"], {fact["field"]: {"value": "24", "unit": fact["unit"]}})
            ref, = after["citations"]
            self.assertEqual(ref["version"], updated.version)
            self.assertEqual(updated.evidence(ref["id"], ref["version"]), ref)


if __name__ == "__main__":
    unittest.main(verbosity=2)
