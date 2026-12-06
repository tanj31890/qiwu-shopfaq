"""Check garment consultation against the selected SKU and documented part."""
import argparse
from importlib import import_module
import json
from pathlib import Path


ask = import_module("compound-shopper").ask
DRESS = "RETAIL-primary-43821387907131"
SHIRT = "RETAIL-duckworth-49883583873344"
CASES = (
    ("cuff", DRESS, "袖口是松紧的还是有扣子？", ("未列出所选规格的袖口设计",), ("后领",)),
    ("front", DRESS, "裙子前面有拉链吗？", ("未单列前襟",), ()),
    ("dress-control", DRESS, "后领怎么打开？", ("后领开口用纽扣和扣袢固定",), ()),
    ("trim", DRESS, "纽扣用的什么材质？", ("没有单列这个部位的材料",), ()),
    ("front-pockets", DRESS, "胸前有口袋吗？", ("未另外列出前侧或胸前口袋",), ()),
    ("pocket-control", DRESS, "裙子口袋开在侧边吗？", ("口袋开在裙身侧缝",), ()),
    ("fastening-control", DRESS, "是套头穿的吗？", ("套头款",), ()),
    ("fit", DRESS, "我小孩身高125，想穿到膝盖，是不是得选大一号？", ("没有列出裙长实测值",), ()),
    ("sleeve", SHIRT, "从肩缝量到袖口有多长？", ("没有列出袖长实测值",), ()),
    ("fit-shape", SHIRT, "品牌写的是修身还是宽松剪裁？", (), ()),
    ("two", DRESS, "袖口是扣子吗？这件面料什么成分？", ("未列出所选规格的袖口设计",), ("后领",)),
)


def validate(case, reply):
    case_id, _, _, expected, excluded = case
    parts = reply.get("questions", [])
    messages = " ".join([reply.get("message", ""), reply.get("qualification", ""),
                         *(part.get("message", "") for part in parts)])
    if any(text not in messages for text in expected) or any(text in messages for text in excluded):
        return False
    if any(reply.get(key) for key in ("after_sales", "buying", "offer_switch")):
        return False
    fields = reply.get("recommendation", {}).get("fields", [])
    if case_id == "fit-shape":
        return reply["mode"] == "model" and fields[:1] == ["版型"]
    if case_id == "two":
        return len(parts) == 2 and parts[0]["fields"] == [] and parts[1]["fields"] == ["品牌页标示成分"]
    return reply["mode"] == "clarify" and not (fields or parts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("output", type=Path)
    parser.add_argument("--require-pass", action="store_true")
    args = parser.parse_args()
    results = []
    for case in CASES:
        case_id, sku, question, _, _ = case
        record = dict(id=case_id, sku=sku, question=question)
        answer = ask(args.origin.rstrip("/"), record)
        results.append(dict(record, passed=validate(case, answer), answer=answer))
    args.output.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    passed = sum(row["passed"] for row in results)
    print(f"{passed}/{len(results)}", [row["id"] for row in results if not row["passed"]], flush=True)
    if args.require_pass and passed != len(results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
