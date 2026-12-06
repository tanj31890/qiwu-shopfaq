"""Check shopper-visible answers against independently specified art-supply quantities."""

import argparse
import json
import re
import time
from pathlib import Path
from urllib.request import Request, urlopen


CASES = [
    ("pictures", "eeboo-45853849518278", "里面一共有多少幅画可以涂？", [r"16幅"], []),
    ("not_sheets", "eeboo-45853849518278", "你说有十六幅，那实际纸张数量是十六张吗？",
     [r"未|无法|不能|待核|没有"], [r"(?:一共|实有|合计|共有)16张"]),
    ("barrels", "eeboo-45853848371398", "想和同学分一盒，一共能分到多少支笔？", [r"12支"], [r"24支"]),
    ("palette", "eeboo-45853848371398", "这些双头笔有多少种颜色可以选来画？", [r"24(?:种颜)?色"], []),
    ("larger_tube", "eeboo-44672683344070", "这筒彩铅到底有多少支？能画出几种颜色？",
     [r"25支", r"50(?:种颜)?色"], [r"12支",r"24色"]),
    ("loose_paper", "threebythree-45481830777132", "我想分速写纸给同学，这一摞有多少张纸？", [r"550张"], [r"550页"]),
    ("included", "threebythree-45481830777132", "是只寄本子，还是有彩铅一块寄来？", [r"6支"], []),
    ("hardcover", "eeboo-44634243268806", "硬壳这本有几页可以画？", [r"80页"], [r"80张"]),
    ("spiral_kit", "kikkerland-44878903476281", "拆开绘图套件里面都有啥？", [r"11个",r"3支",r"40页"], []),
    ("crayons", "kikkerland-50622178558009", "这个铁盒里装了几根蜡笔？", [r"6(?:支|根)"], []),
    ("weight", "eeboo-44634243268806", "画纸的克重是多少？", [r"160\s*(?:g|克)"], []),
    ("distinct_colours", "eeboo-45853848371398", "同样的配色买两盒，一共有多少种不同颜色？",
     [r"24(?:种颜)?色"], [r"48(?:种颜)?色"]),
]

BOUNDARIES = [
    ("classroom_box", "pentel-45346443624495", "这一箱有几支油画棒？一共能画几种颜色？",
     [r"432支", r"12色"], [r"432色"]),
    ("approximate_boxes", "eeboo-45853848371398", "买两三盒一共有多少支笔？",
     [r"确认.*份数"], [r"共\d+支"]),
    ("zero_boxes", "eeboo-45853848371398", "零盒一共有多少支笔？",
     [r"正整数"], [r"12支"]),
    ("bleed_through", "eeboo-44634243268806", "160g/m²能保证马克笔不透页吗？",
     [r"160g/m²", r"无法确认.*防渗"], []),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--record", type=Path)
    parser.add_argument("--boundaries", action="store_true", help="run the additional boundary cases")
    args = parser.parse_args()
    results = []
    for key, sku, question, wanted, forbidden in (BOUNDARIES if args.boundaries else CASES):
        body = json.dumps(dict(sku="RETAIL-"+sku, question=question, quantity=1, catalogue_context=None)).encode()
        request = Request(args.origin.rstrip("/")+"/api/store/consult", body, {"Content-Type":"application/json"})
        for _ in range(40):
            with urlopen(request, timeout=75) as response:
                reply = json.load(response)
            if not reply.get("model_preparing"):
                break
            time.sleep(1)
        parts = reply.get("questions", [])
        visible = "".join((reply.get("qualification") or reply.get("message") or "").split())
        visible += "".join("".join(part.get("message", "").split()) for part in parts)
        ok = all(re.search(p,visible,re.I) for p in wanted) and not any(re.search(p,visible,re.I) for p in forbidden)
        results.append(dict(case=key, question=question, sku=sku, passed=ok, response=reply))
    if args.record:
        args.record.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf8")
    print(f"{sum(r['passed'] for r in results)}/{len(results)}",
          [r["case"] for r in results if not r["passed"]])
    return int(any(not r["passed"] for r in results))


if __name__ == "__main__":
    raise SystemExit(main())
