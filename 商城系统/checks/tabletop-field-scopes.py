"""Verify retail puzzle and card-game recommendations against the selected SKU."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from importlib import import_module

shopper = import_module("compound-shopper")

CASES = [
    ("eeboo-45853852205254", "做完要裱起来，整幅得用多大的框？", "拼成尺寸", "23 × 23 英寸"),
    ("eeboo-45853850206406", "拼完铺桌面上，横着竖着各占多少地方？", "拼成尺寸", "15 × 11 英寸"),
    ("eeboo-45853851484358", "把所有小块合好以后，最后那张图的长宽各是多少？", "拼成尺寸", "24 × 16 英寸"),
    ("eeboo-45853850206406", "拆盒有多少个零散小板块要拼？", "片数", "20 片"),
    ("eeboo-45853851484358", "一盒里面总共有多少块要对起来？", "片数", "100 片"),
    ("eeboo-45853848666310", "这盒拼图由几块小板组成？", "片数", "500 片"),
    ("eeboo-45853852205254", "这幅印在拼图上的画出自哪位画师？", "插画作者", "Uta Krogmann"),
    ("eeboo-45853937434822", "封面上的这幅图是谁执笔画的？", "插画作者", "Victoria Ball"),
    ("eeboo-45853852139718", "画拼图那幅图的是哪位画师？", None, "插画作者"),
    ("eeboo-43781769298118", "把拼图拼好以后整幅的长宽分别是多少？", None, "拼成尺寸"),
    ("eeboo-45853852205254", "这盒还没拆，外包装盒的长宽各是多少？", None, "包装盒"),
    ("eeboo-45853850206406", "一小块拼图本身有几毫米厚？", None, "单片厚度"),
    ("mudpuppy-44113281351768", "一桌最多能坐几个人一块儿玩？", "人数", "2–6 人"),
    ("mudpuppy-42894183759960", "最少叫上几个人就能玩起来？", "人数", "2–4 人"),
    ("mudpuppy-44113281351768", "打开这副牌，把所有卡片点一遍有几张？", "牌数", "40 张"),
    ("mudpuppy-42920457535576", "这副牌是怎么配对来玩的？", "玩法", "Go Fish 配对"),
    ("mudpuppy-42894183759960", "这个游戏的年龄门槛是几岁？", "品牌适用年龄", "4 岁及以上"),
    ("mudpuppy-42920457535576", "凑一桌玩这个最少需要几个人？", None, "游戏人数"),
    ("mudpuppy-44113281351768", "每个玩家开局先发几张牌？", None, "每位玩家"),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--baseline", action="store_true")
    args = parser.parse_args()

    def replay(case):
        variant, question, expected, value = case
        sku = "RETAIL-" + variant
        answer = shopper.ask(args.origin, dict(id=variant, sku=sku, question=question), selected_quantity=0)
        recommendation = answer.get("recommendation", {})
        top = next(iter(recommendation.get("fields", [])), None)
        basis = recommendation.get("basis")
        if expected:
            claim = shopper.api(args.origin, "proof", dict(sku=sku, field=expected, quantity=0))["claim"]
            passed = (top == expected and basis == "model" and claim["status"] == "answered"
                      and claim["citations"] == [sku] and claim["value"] == value)
        else:
            passed = top is None and answer["mode"] == "clarify" and value in answer.get("message", "")
        passed = passed and not any(answer.get(key) for key in ("questions", "after_sales", "buying", "offer_switch"))
        return passed, basis, top, question, answer.get("message", "")

    with ThreadPoolExecutor(2) as pool:
        rows = list(pool.map(replay, CASES))
    for row in rows:
        print(*row)
    print(f"{sum(row[0] for row in rows)}/{len(rows)} tabletop field scopes", flush=True)
    if not args.baseline:
        assert all(row[0] for row in rows)


if __name__ == "__main__":
    main()
