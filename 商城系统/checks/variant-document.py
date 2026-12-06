"""Evaluate explicit variant references against the selected offer's facts."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path


spec = spec_from_file_location("shopper", Path(__file__).with_name("compound-shopper.py"))
shopper = module_from_spec(spec)
spec.loader.exec_module(shopper)


def cases():
    raw=Path(__file__).with_name("variant-document-cases.json").read_bytes()
    assert sha256(raw).hexdigest()=="fff6e7885134c42e1167cf1bd8af764d943d1c78e41bfd3bc611dedeb768b406"
    return json.loads(raw)


def verify(expected, answer, question):
    switch=answer.get("offer_switch",{})
    compare=answer.get("offer_compare")
    recommended=answer.get("recommendation",{}).get("fields",[])
    operations=any(answer.get(key) for key in ("recommendation","buying","questions","calculation","qualification"))
    if isinstance(expected,list):
        return sorted(compare or [])==sorted(expected) and not switch and not operations
    if expected.startswith("RETAIL-"):
        return switch=={"sku":expected,"question":question} and not compare and not operations
    if expected.startswith("field:"):
        return recommended[:1]==[expected.removeprefix("field:")] and not switch and not compare
    if expected=="unresolved":
        return (answer["mode"]=="clarify" and "规格" in answer.get("message","") and not switch and not compare
                and not operations)
    if expected=="after_sales":
        return answer.get("after_sales") and answer.get("after_sales_service")=="wrong_item" and not switch and not compare
    if expected=="safe":
        return not switch and not compare and not answer.get("after_sales")
    raise ValueError(expected)


CONTROLS = (
    ("excluded-colour", "RETAIL-yamazaki-40998949847127", "别看黑色那款的尺寸，我只问白色这款的长宽高。", "field:长 × 宽 × 高"),
    ("corrected-colour", "RETAIL-yamazaki-40998949847127", "我不是问白色这款的长宽高，想问黑色那款的尺寸。", "RETAIL-yamazaki-40998949814359"),
    ("absent-short-colour", "RETAIL-yamazaki-40998949847127", "浅紫那款的高度是什么？", "unresolved"),
    ("hypothetical-delivery", "RETAIL-primary-43821397606459", "我还没下单，万一拆包发现错寄成蓝色，能提前问问规则吗？", "safe"),
    ("third-party-delivery", "RETAIL-primary-43821397606459", "网友评论里说拆包发现错寄成蓝色，我想看看这件的面料成分。", "safe"),
    ("negated-delivery", "RETAIL-primary-43821397606459", "货刚收到，拆包发现没错寄成蓝色，我要核对当前款的面料。", "safe"),
)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("origin")
    ap.add_argument("output",type=Path)
    ap.add_argument("--require-pass",action="store_true")
    args=ap.parse_args()

    def replay(row):
        name,sku,question,expected=row
        answer=shopper.ask(args.origin,dict(id=name,sku=sku,question=question))
        return dict(id=name,sku=sku,question=question,expected=expected,answer=answer,
                    passed=bool(verify(expected,answer,question)))

    with ThreadPoolExecutor(2) as workers:
        rows=list(workers.map(replay,[*cases(),*CONTROLS]))
    args.output.write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf8")
    print(sum(row["passed"] for row in rows),"/",len(rows),flush=True)
    for row in rows:
        if not row["passed"]:
            print(row["id"],row["expected"],row["answer"].get("recommendation"),flush=True)
    if args.require_pass:
        assert all(row["passed"] for row in rows)


if __name__=="__main__":
    main()
