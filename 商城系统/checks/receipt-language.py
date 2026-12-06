"""Check customer-reported receipt issues without creating an order or filing a claim."""

import argparse
import json
import time
from urllib.request import Request, urlopen


KIT = "RETAIL-kikkerland-44878903476281"
TESTS = [
    ("measurement_review","下单选的80厘米，实测只有75厘米，要怎么核对？"),
    ("suitable_return","寄来的和小票相符，我自己把把手的方向记反了。"),
    ("no_measurement_review","订单写1米，实测100厘米，一样长吗？"),
    ("no_measurement_review","订单写1米，我拿卷尺量了我家桌子只有80厘米。"),
    ("no_measurement_review","订单长度60厘米，实测宽度是20厘米。"),
    ("shortage","外面箱子没坏，里面只给我装了五袋面，我买的是六袋装，少的这袋找谁登记？"),
    ("shortage","我订了八瓶，实际收到五瓶，数量不对，该怎么登记？"),

    ("equivalent", "半升就是500毫升吗？"),
    ("equivalent", "标签印0.3千克，实收标300克，这两个重量一样吗？"),
    ("equivalent", "商品资料写一点二升，杯身写1200ml，是不是同一个容量？"),
    ("shopping_policy", "还没有付款，如果收到时跟选的花色不符，可以反馈吗？"),
    ("equivalent", "下单1.5升，实际标的是1500毫升，这俩没差吧？"),
    ("shopping_policy", "正在给人挑礼物，假如下单中号收到小号，售后怎么处理？"),
    ("shopping_policy", "还在选码，如果将来收到的不是选的那个码，能登记吗？"),
    ("wrong_item", "我订单到货后发现发错颜色了，怎么登记？"),
    ("wrong_item", "包裹拆开后才发现尺码寄错，能从订单登记吗？"),
    (None, "万一收到颜色发错了，可以在哪儿登记？"),
    ("shortage", "我已经拆开盒子了，清单上写着有个齿轮，我翻遍了盒子也没见着。"),
    ("shortage", "装箱单列了三支笔，刚拆封，把里里外外找了一遍也没找到笔。"),
    ("shortage", "按清单应该有个配件，我把箱子翻遍了也没见。"),
    ("shortage", "我收到货了，清单上列着三根笔，实际只有两根，该怎么办？"),
    ("shortage", "已经拆箱，装箱单列着11个齿轮，清点后只有9个齿轮。"),
    (None, "我收到了，清单上列着三支笔，实际有三支。"),
    ("receipt_issue", "已经拆开了，清单上写着三支彩铅，实际有两套彩铅。"),
    ("receipt_issue", "已经收到，清单上写着三支彩铅，实际只有两支画笔。"),
    ("wrong_item", "我买的是绘图套件，包裹里却是一盒彩铅，怎么处理？"),
    ("wrong_item", "我订的是耳机，结果收到的是一个水杯。"),
    ("receipt_issue", "我买的是红色水杯，包裹里却是蓝色水杯。"),
    ("receipt_issue", "我买的是三支彩铅，包裹里却是两支彩色铅笔。"),
    ("receipt_issue", "我买的是彩铅，包裹里却是写着彩色铅笔的盒子。"),
    ("receipt_issue", "我买的是绘图套件，包裹里却是一盒彩铅，不确定是不是赠品。"),
    ("receipt_issue", "我拆开包装，清单上写着有齿轮，没看见它，盒子也裂了。"),
    (None, "评价里有人说，我买的是绘图套件，包裹里却是一盒彩铅。"),
    (None, "假如我买的是绘图套件，包裹里却是一盒彩铅，怎么办？"),
    (None, "如果拆开后清单上写着有齿轮，却没有找到怎么办？"),
    (None, "拆开后清单上写着有个齿轮，当时没找到，后来在盒底找到了。"),
    (None, "拆开了，清单上写着不含齿轮，盒子里也没找到齿轮。"),
    (None, "买之前想问下，里头自带齿轮吗？"),
    ("damage", "刚收到，打开才发现套件外壳裂了。"),
    ("shortage", "我收到的套件少了一个绘图齿轮，怎么补发？"),
    ("shortage", "实收绘图套件，清单上写有十一枚绘图齿轮，我点了一遍只有十枚，少的这枚能登记吗？"),
    ("receipt_issue", "实收绘图套件，我用掉了一枚。清单列着十一枚绘图齿轮，盘点一遍只剩十枚。"),
    (None, "商品清单上写着有十一枚绘图齿轮，我还没收到，想知道包装上有没有标注。"),
    ("wrong_item", "我收到了，发错颜色了，怎么登记？"),
    ("damage", "我收到时瓶子裂了，怎么登记？"),
    ("damage", "拿到货的时候，才发现杯柄已经碎了，在哪里登记？"),
    ("damage", "我签收包裹时外包装压瘪了。"),
    (None, "我收到时瓶子没有裂，怎么登记保修？"),
    (None, "我刚收到时瓶子没有破损，只想看配料。"),
    ("shortage", "我收到时瓶子没有破损，但少了一个盖子。"),
    (None, "我刚收到时瓶子没有破损，盖子也没有破损。"),
    (None, "假如我收到时瓶子裂了，怎么登记？"),
    (None, "朋友说他收到时瓶子裂了。我想知道瓶子的容量。"),
    (None, "我收到时发现照片里瓶子裂了，实物完好。"),
    (None, "我收到时瓶子完好，后来自己摔裂了。"),
    (None, "我还没有收到货，怎么查配送进度？"),
    ("exchange", "我收到时瓶子裂了，想换货。"),
    ("receipt_issue", "我收到时瓶子裂了，里面还少了一个杯盖。"),
    ("used_item", "洗过以后我才发现外壳裂了，怎么登记？"),
    ("used_item", "我清洗完才看到杯盖有一道裂纹，想联系售后。"),
    ("used_item", "我用了两天后发现外壳开裂了，可以保修吗？"),
    ("used_item", "签收时看上去完好，用了一次才发现瓶身裂了。"),
    ("use_policy", "如果洗过后发现外壳裂了，能登记吗？"),
    (None, "我洗过以后发现瓶身没有开裂，只想问盖子能机洗吗？"),
    (None, "我洗完没发现裂纹，想问容量。"),
    (None, "洗过以后会不会开裂？"),
    (None, "这个杯身和盖子能一起机洗吗？"),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    origin = parser.parse_args().origin.rstrip("/")
    for expected, question in TESTS:
        body = {"sku": KIT, "quantity": 1, "question": question, "history": [], "catalogue_context": None}
        request = Request(origin + "/api/store/consult", json.dumps(body).encode(), {"Content-Type": "application/json"})
        deadline = time.monotonic() + 60
        while True:
            with urlopen(request, timeout=60) as response:
                reply = json.load(response)
            if not reply.get("model_preparing") or time.monotonic() >= deadline:
                break
            time.sleep(0.5)
        if expected in ("measurement_review","suitable_return","no_measurement_review"):
            hint=reply.get("after_sales_hint","")
            if expected=="no_measurement_review":
                assert "带刻度" not in hint,(question,reply)
            else:
                assert reply.get("after_sales") and ("带刻度" if expected=="measurement_review" else "退货选项") in hint,(question,reply)
                assert reply.get("after_sales_service")!="wrong_item",(question,reply)
            continue
        if expected in ("equivalent", "shopping_policy"):
            assert not reply.get("after_sales") and not reply.get("after_sales_service"), (question,reply)
            assert ("等于" if expected=="equivalent" else "登记") in reply.get("message",""), (question,reply)
            continue
        if expected in ("used_item","use_policy"):
            assert not reply.get("after_sales_service"), (question,reply)
            note=reply.get("after_sales_hint") or reply.get("message","")
            assert "核实" in note and "收货时已经" not in note and "保证" not in note,(question,reply)
            if expected=="used_item":
                assert reply.get("after_sales") and "订单" in note and "商品" in note and "发现" in note,(question,reply)
            else:
                assert not reply.get("after_sales"),(question,reply)
            continue
        assert reply.get("after_sales_service") == expected, (question, reply)
        if question in ("我洗过以后发现瓶身没有开裂，只想问盖子能机洗吗？","我洗完没发现裂纹，想问容量。","洗过以后会不会开裂？","这个杯身和盖子能一起机洗吗？"):
            assert not reply.get("after_sales"),(question,reply)
        if expected:
            assert reply["after_sales"] and reply["after_sales_basis"] == "context" and reply["mode"] == "clarify"
        if question.startswith("买之前"):
            assert "11 个绘图齿轮" in reply["qualification"] and reply["recommendation"]["basis"] == "model"
    print(f"{len(TESTS)} read-only consultations passed, including presale model attribution and contextual receipt guidance")


if __name__ == "__main__":
    main()
