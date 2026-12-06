"""Public regressions for source model declarations and intentional lookup."""
import argparse
import json
from pathlib import Path
import tempfile
import unittest

import verify_v26_identity_scope as identity

W, WH, BUTTON = identity.PICO_W, identity.PICO_WH, identity.WATER
LOOP = "p09c88f3887fa2fb4/d4ad841bd025d2422"
CASES = [
    ("reported_correction", "我的实物核实是 Pico W。对照图把板型改成 Pico WH。我这块板的排针预焊了吗？", [W]),
    ("reported_variant_correction", "手里的是澄野随行壶按扣款。对照图把壶改成提环款。我的那只容量是多少？", [BUTTON]),
    ("cross_correction", "实物确认是澄野随行壶按扣款。插图里改成 Pico WH。我自己这只的标称容量是多少？", [BUTTON]),
    ("inline_document", "我的实物已经确认是 Pico WH 而对照图改成 Pico W。我这块板的排针预装了吗？", [WH]),
    ("inline_report_then_own", "参考图上是 Pico WH 但我的实物确认是 Pico W。我这块有没有预装排针？", [W]),
    ("inline_other_target", "我的板是 Pico WH 但朋友的板是 Pico W。我只查朋友那块的预装排针状态。", [W]),
    ("confirmed_then_hypothesis", "我的实物是 Pico W。假设换成 Pico WH。还是问我自己的板预装排针吗？", [W]),
    ("hypothetical_lookup", "我的板是 Pico W。如果换成 Pico WH，那款预装排针吗？", [WH]),
    ("comparison_with_own", "我手里的板是 Pico W。比较我这块和 Pico WH 的预焊排针，二者分别如何？", [W,WH]),
    ("comparison_via_references", "我的板是 Pico W。朋友手里的是 Pico WH。比较这两块的预装排针，二者分别如何？", [W,WH]),
    ("two_references", "我自己的型号还没确认。同学的板是 Pico W。朋友的板是 Pico WH。只查同学那块的预装排针状态。", [W]),
    ("guess_then_own_question", "我已确认实际型号是 Pico WH。假如换成 Pico W。我自己的板有没有预装排针？", [WH]),
    ("own_then_example", "手里的实物已核实是 Pico W。对照图用的是 Pico WH。我这块的排针预焊了吗？", [W]),
    ("own_then_quote", "实物已核实是 Pico WH。包装对照表写的是「Pico W」。我手里这块板出厂预装排针吗？", [WH]),
    ("own_then_other_guess", "我手上的是 Pico W。同学猜他的板可能是 Pico WH。我这块有无预装排针？", [W]),
    ("own_then_reference", "我手里这块确认是 Pico WH，教程里拿 Pico W 当例子。我这块出厂预焊排针吗？", [WH]),
    ("own_then_example_question", "我自己用的是 Pico W。说明书里举的例子是“Pico WH 是否预装排针？”。我这块出厂预焊排针吗？", [W]),
    ("own_then_source_hypothesis", "实物型号我查过了，是 Pico W。帖子里有人猜是 Pico WH。我这块出厂预装排针吗？", [W]),
    ("before_actual", "展示图标的是 Pico WH。我的实物确认是 Pico W，出厂有无预焊排针？", [W]),
    ("same_variant_abbreviated", "手里的澄野随行壶确认是按扣款。对照表写的是提环款。我手里这只标称容量多少？", [BUTTON]),
    ("same_variant_full", "我的壶已核实是澄野随行壶提环款。样例里写的是澄野随行壶按扣款。我这只标称容量多少？", [LOOP]),
    ("same_variant_reference_question", "实物型号是澄野随行壶按扣款。说明书例题写着“澄野随行壶提环款容量是多少？”。想查我这只的标称容量。", [BUTTON]),
    ("cross_reference", "手边这块确认是 Pico W。对照图上是澄野随行壶按扣款。我的板有没有预装排针？", [W]),
    ("cross_other_way", "我确认手里是澄野随行壶提环款。教程图注标的是 Pico WH。我的壶标称容量是多少？", [LOOP]),
    ("cross_mixed", "我的板已核实是 Pico W。对照图标着 Pico WH。我这块预焊排针了吗？另问澄野随行壶按扣款的标称容量是多少？", [W, BUTTON]),
    ("unknown", "对照图是 Pico WH。我的实物型号没有确认。我自己这块有无预装排针？", []),
    ("explicit_other", "我手边的板是 Pico W。这次只查同学的 Pico WH 的预装排针状态。", [WH]),
    ("other_by_reference", "我的板是 Pico W。同学用的是 Pico WH。只查同学那块的预装排针情况。", [WH]),
    ("comparison", "我手边的是 Pico W。只比较 Pico WH 和 Pico W 的预装排针，二者分别如何？", [WH,W]),
    ("actual_followed_by_named_lookup", "我的 Pico W 有无预焊排针？同学的 Pico WH 的排针是否预焊？", [W,WH]),
    ("other_first_active", "同学的 Pico WH 有没有预装排针？我手里这块 Pico W 出厂有没有焊好排针？", [WH,W]),
]


def replay(model, route):
    with tempfile.TemporaryDirectory(prefix="v28-identity-") as tmp:
        directory = Path(tmp)
        fixture = identity.Fixture(directory)
        with identity.local_server(directory, model) as server:
            before = identity.database_snapshot(directory)
            rows = []
            for key, question, expected in CASES:
                payload = {"question": question}
                if route == identity.CHAT:
                    payload = {"messages": [{"role": "user", "content": question}]}
                code, result = fixture.request(server, route, payload)
                assert code == 200, result
                for cite in result["citations"]:
                    route_query = identity.urlencode({"id": cite["id"], "version": cite["version"]})
                    code, source = fixture.request(server, "/api/evidence?" + route_query)
                    assert code == 200 and cite == {field: source.get(field) for field in cite}, source
                ids = [cite["id"] for cite in result["citations"]]
                actions = [part["action"] for part in result.get("parts", [result])]
                part_count = 1 if key.startswith("comparison") else len(expected)
                expected_actions = ["answer"] * part_count if expected else ["clarify"]
                ok = ids == expected and actions == expected_actions
                if not expected:
                    ok = ok and "product_id" in result["missing"]
                rows.append(dict(key=key, ids=ids, actions=actions, ok=ok,
                                 expected=expected, text=result["text"]))
            assert before == identity.database_snapshot(directory)
            return rows


class ReferenceBindingTest(unittest.TestCase):
    def test_http_identity(self):
        for model in (False, True):
            for route in (identity.CHAT, identity.KNOWLEDGE):
                for row in replay(model, route):
                    with self.subTest(model=model, route=route, key=row["key"]):
                        self.assertTrue(row["ok"], row)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.report:
        results = {f"{model}-{route}": replay(model, route)
                   for model in (False, True) for route in (identity.CHAT, identity.KNOWLEDGE)}
        args.report.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf8")
        for setting, rows in results.items():
            print(setting, sum(row["ok"] for row in rows), "/", len(rows))
    else:
        unittest.main()
