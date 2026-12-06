"""Verify scoped quantitative evidence, missing measurements and follow-ups across purchased products."""
import argparse
from importlib import import_module
from urllib.parse import urlsplit


suite = import_module("store-order-consultation")
store = suite.store

# Each entry is a dialogue. Expected values are from the manufacturer's fields
# for this variant. Exclusions identify a different component, unit or order.
CASES = [
    ("RETAIL-umbra-39820328337544", "Umbra", [
        ("其中一个置物篮最多能放多重的瓶瓶罐罐？", ("单篮承重", "4.5 千克"), ("9 千克",)),
        ("两只篮一块装最多能装多少公斤？", ("未列整体总承重",), ("4.5 千克", "9 千克")),
        ("一只的承重是多少？另外两只加起来，厂家有写总上限吗？", ("4.5 千克", "未列整体总承重"), ("9 千克",)),
    ]),
    ("RETAIL-yamazaki-32460070486103", "Yamazaki Home", [
        ("小推车旁边一个挂钩最多能吊几磅？", ("小钩承重", "1.1 磅"), ("8.8 磅",)),
        ("每一层能压多重的东西？", ("单层承重", "8.8 磅"), ("1.1 磅",)),
        ("那侧边的小钩子呢？", ("小钩承重", "1.1 磅"), ("8.8 磅",)),
        ("我问的是空车自己重多少，不算车上放的东西。", ("未列商品自重",), ("1.1 磅", "8.8 磅")),
    ]),
    ("RETAIL-umbra-40967889780872", "Umbra", [
        ("整架连着用，东西加起来最多能放多少公斤？", ("总承重", "55 千克"), ("10 千克",)),
        ("下面那一层最多压多少公斤？", ("底层承重", "15 千克"), ("55 千克",)),
        ("上面那根挂衣服的杆子呢？", ("挂杆承重", "10 千克"), ("15 千克",)),
        ("它自己的重量和整架的承重分别多少？", ("未列商品自重", "总承重为 55 千克"), ()),
    ]),
    ("RETAIL-alpaka-46615703290018", "ALPAKA", [
        ("那个侧袋能塞进去的水瓶，最粗是多少厘米？", ("水瓶直径", "不超过 8 厘米"), ("8.3 英寸",)),
        ("随身带平板的话，最大能放几寸的？", ("平板舱", "8.3 英寸"), ("8 厘米",)),
        ("这包自己多大容量？", ("容量为 2.5 升",), ("8.3 英寸",)),
        ("那瓶子最多装多少毫升水？", ("未列水瓶容量",), ("2.5 升", "8 厘米")),
    ]),
    ("RETAIL-blackwing-56736541573492", "Blackwing", [
        ("一本里面有多少页可以写？", ("48 页",), ("100 克/平方米",)),
        ("那纸是多少克重的？", ("纸张定量", "100 克/平方米"), ("48 页",)),
        ("这一本连封面总共多少克？", ("未列商品自重",), ("100 克/平方米", "48 页")),
    ]),
    ("RETAIL-eeboo-45853852205254", "eeBoo", [
        ("整幅拼完，桌上要留多宽多长？", ("拼成尺寸", "23 × 23 英寸"), ()),
        ("那外包装盒子也是这么大吗？", ("未列包装盒尺寸",), ("23 × 23",)),
        ("到底有多少块需要拼？", ("1000 片",), ("¥",)),
    ]),
    ("RETAIL-twelvesouth-46286594179129", "Twelve South", [
        ("这根随附的线拉直有多长？", ("线长", "5 英尺"), ("60 瓦",)),
        ("它标的功率上限是几瓦？", ("额定最高功率", "60 瓦"), ("5 英尺",)),
        ("那数据传东西最快几 Gbps？", ("未列标示传输速率",), ("60 瓦", "5 英尺")),
    ]),
    ("RETAIL-umbra-39308771950728", "Umbra", [
        ("我家门厚要控制在多少厘米以内才能挂上？", ("适配门厚", "3.8 厘米"), ("2.3 千克",)),
        ("每个钩子最多能吊几公斤？", ("单钩承重", "2.3 千克"), ("3.8 厘米",)),
        ("门顶得预留多宽的缝才不蹭？", ("未列安装所需门缝",), ("3.8 厘米",)),
    ]),
    ("RETAIL-keychron-47519675875417", "Keychron", [
        ("这个鼠标灵敏度最高多少 DPI？", ("2,400 DPI",), ("34 毫米",)),
        ("拇指拨的那颗球直径多少毫米？", ("34 毫米拇指球",), ("2,400 DPI",)),
        ("滚轮本身直径多少？", ("未列滚轮直径",), ("34 毫米",)),
    ]),
    ("RETAIL-simplehuman-46651849539715", "simplehuman", [
        ("每一瓶大概装多少液量盎司？", ("单瓶标示容量", "30 液量盎司"), ()),
        ("连瓶子一起称多少盎司？", ("未列含包装重量",), ("30 液量盎司",)),
    ]),
    ("RETAIL-yamazaki-17669564432435", "Yamazaki Home", [
        ("中间那层最多能压多少磅？", ("中层", "6.6 磅"), ("13.2 磅", "8.82 磅")),
        ("那底下那层板呢？", ("下层", "13.2 磅"), ("6.6 磅", "8.82 磅")),
        ("车本身的自重是多少？", ("自重", "8.82 磅"), ("13.2 磅",)),
    ]),
    ("RETAIL-yamazaki-39761839652951", "Yamazaki Home", [
        ("盒子主体和内层架子各能承重几磅？", ("主体承重为 12 磅", "内架承重为 4.4 磅"), ()),
        ("那整个盒子连内架一起最多能承重多少？", ("未列整体总承重",), ("12 磅", "4.4 磅")),
    ]),
    ("RETAIL-yamazaki-17444341415987", "Yamazaki Home", [
        ("我家门厚4厘米可以挂吗？", ("3.5 厘米", "4 厘米超过"), ("1.6 毫米",)),
        ("那3厘米的呢？", ("3.5 厘米", "3 厘米未超过"), ()),
        ("门顶得留几毫米的缝？", ("所需门缝", "1.6 毫米"), ("3.5 厘米",)),
    ]),
    ("RETAIL-twelvesouth-50787131424825", "Twelve South", [
        ("它内置那根线放出来有多少厘米？", ("内置线长", "75 厘米"), ("65 瓦",)),
        ("另外买的线是多长？", ("未列另配线材长度",), ("75 厘米",)),
        ("这款标注的最高功率是多少瓦？", ("65 瓦",), ("75 厘米",)),
        ("插着我的手机，实际一定能充到65瓦吗？", ("未列", "实际充电功率"), ("一定可以",)),
    ]),
    ("RETAIL-blackwing-56708816765300", "Blackwing", [
        ("这一本的纸张克重是什么？", ("80 克/平方米",), ("100 克/平方米",)),
        ("这本称下来重多少克？", ("未列商品自重",), ("80 克/平方米",)),
    ]),
]
SHARK = "RETAIL-kleankanteen-51721133883764"


def verify(origin):
    target = urlsplit(origin)
    assert target.scheme == "http" and target.hostname == "127.0.0.1" and target.port not in {None, 8761, 8768}
    suite.wait_for_model(origin)
    buyer, other = (store.customer(origin, i) for i in (1, 2))
    orders, last = {}, {}
    skus = [row[0] for row in CASES] + [SHARK]
    for i in range(0, len(skus), 5):
        batch = skus[i:i + 5]
        order = store.order(origin, buyer, [(sku, 1) for sku in batch], received=True)
        orders.update(dict.fromkeys(batch, order))
    count = 0

    def check(sku, question, expected, excluded=(), *, source=None, prior=None, methods=None, prepaid=None):
        nonlocal count
        order = {"id": prepaid} if prepaid else orders[sku]
        result = suite.ask(origin, buyer, order, sku, question, previous=prior)
        assert all(text in result["text"] for text in expected) and all(
            text not in result["text"] for text in excluded), (sku, question, result)
        if source:
            assert all(part.get("source") == source for part in result["parts"]), (sku, question, result)
            if source.endswith("商品页"):
                assert all(part.get("url", "").startswith("https://") for part in result["parts"]), result
        if methods:
            assert [part["method"] for part in result["parts"]] == methods, result
        count += 1
        return result

    for sku, brand, dialogue in CASES:
        prior = None
        for question, expected, excluded in dialogue:
            response = check(sku, question, expected, excluded, source=brand + " 商品页", prior=prior)
            prior = response["context_question"]
        last[sku] = response

    rack = CASES[2][0]
    pair = last[rack]
    assert [p["method"] for p in pair["parts"]] == ["missing", "facts"]
    check(rack, "只核对后者的依据", ("总承重", "55 千克"), ("商品自重",), prior=pair["context_question"])
    check(rack, "只核对前者的依据", ("未列商品自重",), ("55 千克",), prior=pair["context_question"])
    sling = CASES[3][0]
    diameter = check(sling, "水瓶直径最多是多少？", ("8 厘米",), source="ALPAKA 商品页")
    check(sling, "那90毫米的呢？", ("90 毫米超过",), prior=diameter["context_question"])
    check(sling, "那80毫米的呢？", ("80 毫米未超过",), prior=diameter["context_question"])
    puzzle = CASES[5][0]
    line = next(row for row in orders[puzzle]["lines"] if row["sku"] == puzzle)
    paid = f"¥{line['subtotal_cents'] / 100:.2f}"
    check(puzzle, "这盒拼图我当时花了多少块？", (paid,), source="商城订单成交记录")
    check(puzzle, "这盒拼图我当时花了多少块？另外到底有多少块需要拼？", (paid, "片数为 1000 片"), methods=["facts", "facts"])
    check(SHARK, "核对成交规格", ("墨镜鲨鱼",), ("sharks in shades", "Sharks in Shades"), source="商城订单成交记录")
    check(SHARK, "这件成交的颜色是什么？", ("墨镜鲨鱼",), ("sharks in shades",), source="商城订单成交记录")
    snapshot = "成交商品资料"
    rack_pair = check("L2", "折叠总高和折叠外厚分别多少？", ("折叠总高为 111 厘米", "折叠外厚为 78 毫米"),
                      prepaid="CO-1101", source=snapshot, methods=["facts", "facts"])
    assert "111 厘米" in rack_pair["parts"][0]["text"] and "78 毫米" in rack_pair["parts"][1]["text"]
    check("L2", "只核对后者的依据", ("折叠外厚为 78 毫米",), ("111 厘米",), prepaid="CO-1101",
          source=snapshot, prior=rack_pair["context_question"])
    check("L2", "上网有效宽和整板外宽分别是多少？", ("上网有效宽为 28 厘米", "整板外宽为 34 厘米"),
          prepaid="CO-1105", source=snapshot, methods=["facts", "facts"])
    check("L1", "底板孔中心距和轮子总直径分别多少？", ("底板孔中心距为 39 毫米", "轮子总直径为 60 毫米"),
          prepaid="CO-1105", source=snapshot, methods=["facts", "facts"])
    mixed = check("L1", "底板孔中心距和轮轴实际长度分别多少？", ("底板孔中心距为 39 毫米", "未列轮轴实际长度"),
                  ("60 毫米",), prepaid="CO-1105", source=snapshot, methods=["facts", "missing"])
    check("L1", "只核对后者的依据", ("未列轮轴实际长度",), ("39 毫米", "60 毫米"),
          prepaid="CO-1105", source=snapshot, prior=mixed["context_question"], methods=["missing"])
    other_sku = CASES[1][0]
    wrong = suite.ask(origin, buyer, orders[rack], rack, f"{other_sku} 那个小钩能承重几磅？")
    assert wrong["method"] == "scope" and "1.1" not in wrong["text"]
    denied = suite.ask(origin, other, orders[rack], rack, "挂杆承重是多少？", status=404)
    assert "55 千克" not in str(denied)
    print(f"Passed {count + 2} purchase-scoped measurement, follow-up, pricing, localization and ownership HTTP checks "
          f"on {len(skus)} newly purchased SKUs and three prepaid lines.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    verify(parser.parse_args().origin.rstrip("/"))
