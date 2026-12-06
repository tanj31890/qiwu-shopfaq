"""Check counts against exchangeable catalogues, including unseen labels and units."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "work/v169-recovery"))
from package_evidence import grounded_package, usage_answer


def answer(frame, fields):
    return grounded_package(frame, {"fields": fields}, "组合商品",
                            {f:str(meta["value"]) for f,meta in fields.items()})


def test():
    checks = 0
    for item in ("描图夹", "折页垫", "拓印片", "桌垫环", "卡槽条"):
        for unit in ("箱", "袋", "盒", "套"):
            frame = dict(kind="count", unit=unit, object=item)
            other = dict(value=77, package_unit=unit, counted_item="标签")
            for n in (0, 1, 13):
                meta = dict(value=n, package_unit=unit, counted_item=item)
                for pair in ([("所含件数", meta), ("标签数", other)], [("标签数", other), ("所含件数", meta)]):
                    f, text, method = answer(frame, dict(pair))
                    assert f == "所含件数" and method == "model" and str(n) in text and "77" not in text
                    checks += 1
                reply = answer(dict(frame, kind="included"), {"所含件数":meta})
                assert ("没有" if n == 0 else "内有") in reply[1]
                checks += 1
            for fields in ({}, {"标签数":other}, {"重量":dict(value=77,unit="g")},
                           {"所含件数":dict(meta,package_unit="桶")},
                           {"所含件数":meta,"另一版件数":dict(meta,value=2)},
                           {"所含件数":dict(meta,value=-3)}, {"所含件数":dict(meta,value="NaN")}):
                _, text, method = answer(frame, fields)
                assert method == "clarify" and item in text and "77" not in text
                checks += 1
    for item in ("帐钉", "挂片", "替换夹", "圆盘"):
        scopes = {"随附件数":"package", "使用耗材数":"required", "最大容纳数":"capacity"}
        fields = {field:dict(value=n, unit="count", count_scope=scope, counted_item=item, package_unit="盒")
                  for n, (field,scope) in enumerate(scopes.items(), start=2)}
        receipt = {"fields": fields}
        values = {f:str(v["value"]) for f,v in fields.items()}
        for field, scope in scopes.items():
            frame = {"kind":"count" if scope == "package" else scope, "object":item, "unit":"盒"}
            resolve = grounded_package if scope == "package" else usage_answer
            assert resolve(frame, receipt, "商品", values)[0] == field
            reduced = {f:v for f,v in fields.items() if f != field}
            assert resolve(frame, {"fields":reduced}, "商品", values)[2] == "clarify"
            checks += 2
    # A liquid's net contents and the volume of an accessory can both exist.
    receipt = {"fields": {"单瓶净含量":{"value":330, "unit":"mL"}, "顶盖容量":{"value":35, "unit":"mL"}}}
    values = {"单瓶净含量":"330mL", "顶盖容量":"35mL"}
    for item, query, expected in (("果汁", "这瓶果汁倒出来有多少毫升", "单瓶净含量"),
                                  ("顶盖", "顶盖最多能装几毫升", "顶盖容量"),
                                  ("夹层", "夹层能装几毫升", "容积")):
        field = usage_answer({"kind":"volume", "object":item}, receipt, "苹果汁", values, query)[0]
        assert field == expected
        checks += 1
    print(f"{checks} evidence layer assertions passed (no language model evaluated).")


if __name__ == "__main__":
    test()
