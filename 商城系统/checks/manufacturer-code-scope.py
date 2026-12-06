"""Verify that every retail variant exposes only its brand's documented part number."""
import argparse
from importlib import import_module
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "work/v169-runtime"))
from store_catalogue import sourced_products

shopper = import_module("compound-shopper")
CASES = [
    ("super7-42949069209733", "这个规格在厂家那边的货号是什么？"),
    ("eastfork-67804961341519", "我想核对一下，这个规格在厂家那边的货号是什么？"),
    ("eastfork-67804960522319", "请问当前规格的厂商料号是多少？"),
    ("westpaw-44436245840070", "帮我查一下这款商品的品牌货号。"),
    ("denman-57668572512639", "这个规格的制造商编号是什么？"),
    ("tombihn-48122076004541", "请问这款的原厂货号是多少？"),
    ("gorjana-67988770586755", "当前所选规格的货号是什么？"),
    ("tenlittle-63407235760497", "这款的原厂货号是多少？"),
    ("brooklinen-42723525001306", "帮我查一下厂商料号。"),
    ("brooklinen-67814366871642", "这个规格的制造商编号是多少？"),
]
CONFIRMATIONS = [
    ("primary-43821397606459", "这件的品牌货号是 UA2W01Y1304 吗？", "货号一致"),
    ("primary-43821397606459", "这款的货号是不是 UA2W01Y1305？", "货号不同"),
    ("denman-57668572512639", "我手上的货号是 x014bbelle，跟这款一样吗？", "货号一致"),
    ("tombihn-48122076004541", "这款的品牌货号是 TB1825BA 对吗？", "货号不同"),
    ("pablo-52817758683416", "这款的品牌货号是 BOLA SPH 4 BRA 吗？", "货号一致"),
    ("brooklinen-42723525001306", "这款的货号是 DNU 吗？", None),
    ("eastfork-67804961341519", "这个规格的厂商编号是 123456 吗？", None),
]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--baseline", action="store_true")
    args = parser.parse_args()
    sources = {}
    placeholders = 0
    for item in sourced_products():
        for variant in item["variants"]:
            code = (variant.get("sku") or "").strip()
            if ((item["brand"], code) in {("Ten Little", "HOLD"), ("Brooklinen", "DNU")}
                    or item["brand"] == "Brooklinen" and code.startswith("color1=")):
                code = ""
                placeholders += 1
            sources[variant["id"]] = code
    public = {v["id"]: v for item in shopper.api(args.origin, "catalogue")["products"] for v in item["variants"]}
    errors = []
    missing = 0
    for sku, code in sources.items():
        offer = public[sku]
        documented = bool(code and code != sku)
        missing += not documented
        actual = [entry["value"] for entry in offer["details"].get("品牌货号", [])]
        if actual != ([code] if documented else []) or ("品牌货号" in offer["fields"]) != documented:
            errors.append(sku)
    print(f"{len(sources)} retail variants, {missing} without a manufacturer code, {len(errors)} catalogue mismatches")
    passes = 0
    for suffix, question in CASES:
        sku = "RETAIL-" + suffix
        answer = shopper.ask(args.origin, dict(id=sku, sku=sku, question=question), selected_quantity=0)
        rec = answer.get("recommendation", {}).get("fields", [])
        if code := sources[sku]:
            proof = shopper.api(args.origin, "proof", dict(sku=sku, field="品牌货号", quantity=0))["claim"]
            ok = rec == ["品牌货号"] and proof["status"] == "answered" and proof["citations"] == [sku] and proof["value"] == code
        else:
            ok = answer["mode"] == "clarify" and "未列出厂商货号" in answer.get("message", "") and not rec
        passes += ok
        print(sku, answer["mode"], rec, bool(ok))
    print(f"{passes}/{len(CASES)} manufacturer code conversations", flush=True)
    confirmed = 0
    for suffix, question, expected in CONFIRMATIONS:
        sku = "RETAIL-" + suffix
        answer = shopper.ask(args.origin, dict(id=sku, sku=sku, question=question), selected_quantity=0)
        rec = answer.get("recommendation", {}).get("fields", [])
        if expected:
            text = answer.get("qualification", "")
            ok = rec == ["品牌货号"] and expected in text and sources[sku] in text
            proof = shopper.api(args.origin, "proof", dict(sku=sku, field="品牌货号", quantity=0))["claim"]
            ok = ok and proof["citations"] == [sku] and proof["value"] == sources[sku]
        else:
            ok = not rec and answer["mode"] == "clarify" and "未列出厂商货号" in answer.get("message", "")
        confirmed += ok
        print(sku, expected, bool(ok))
    print(f"{confirmed}/{len(CONFIRMATIONS)} part number confirmations", flush=True)
    if not args.baseline:
        assert placeholders == 134
        assert not errors and passes == len(CASES) and confirmed == len(CONFIRMATIONS), errors[:4]

if __name__ == "__main__":
    main()
