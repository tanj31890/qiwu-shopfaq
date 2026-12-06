"""Exercise the local semantic reader using prepaid items and their order fields."""

import argparse
import json
import re
from time import monotonic, sleep
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


def call(origin, path, body=None, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    request = Request(origin + path, json.dumps(body).encode() if body is not None else None, headers)
    with urlopen(request, timeout=60) as response:
        return json.load(response)


def main(origin):
    deadline = monotonic() + 150
    while True:
        try:
            if call(origin, "/api/commerce/field-suggestions").get("ready"):
                break
        except URLError:
            pass
        if monotonic() >= deadline:
            raise RuntimeError("商品模型未就绪。")
        sleep(1)

    cases = (
        (1, "CO-1105", "L3", "准备量车里的空位，从吊扣最上边连同容器量到底，整个多长？", ("280毫米",), (), "model"),
        (1, "CO-1105", "L2", "我想量猫下脚的网格面，从左沿量到右沿，外边框不用算，横向多宽？", ("28厘米",), ("34厘米",), "model"),
        (1, "CO-1105", "L2", "那整块都算上呢，外侧两端之间多宽？", ("34厘米",), ("28厘米",), "model"),
        (1, "CO-1101", "L2", "晾完收起来贴墙放，离墙多远就能留出整件的位置？", ("78毫米",), ("111厘米",), "model"),
        (1, "CO-1103", "L2", "拼船壳的时候，两片壳子靠扣子咬合还是需要胶粘？", ("卡扣拼接",), (), "model"),
        (1, "CO-1101", "L1", "营养表上写了每份另外加进去多少克糖吗？", ("每份", "糖"), ("重量", "称量"), "missing"),
        (2, "CO-1102", "L3", "这瓶配料表里写了些什么？", ("配料表",), ("过敏原", "含大豆"), "missing"),
        (1, "CO-1103", "L2", "船头的发光件额定接几伏？", ("电压",), ("七号电池",), "missing"),
        (1, "CO-1103", "L1", "筛上面小方孔，一条边有几毫米？", ("孔",), ("5件",), "missing"),
        (2, "CO-1104", "L1", "这条链扣到最紧那格，最小能围多大一圈？", ("最|下限",), ("43厘米",), "missing"),
        (1, "CO-1101", "L3", "这件雨衣肩缝到袖口那段到底有多长？", ("袖",), ("62厘米",), "missing"),
    )
    tokens = {account: call(origin, "/api/store/demo-login", {"account": f"demo-0{account}"})["token"]
              for account in (1, 2)}
    failures = []
    for account, order, sku, question, wanted, forbidden, method in cases:
        reply = call(origin, "/api/store/orders/consult", {"order_id": order, "sku": sku, "question": question}, tokens[account])
        compact = "".join(reply["text"].split())
        if not (all(re.search(pattern, compact) for pattern in wanted) and not any(text in compact for text in forbidden)
                and len(reply["parts"]) == 1 and reply["parts"][0]["method"] == method):
            failures.append((question, reply))
        print(question, reply["text"], flush=True)
    assert not failures, failures


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    args = parser.parse_args()
    target = urlsplit(args.origin.rstrip("/"))
    if target.scheme != "http" or target.hostname != "127.0.0.1" or not target.port or target.path or target.query or target.fragment:
        parser.error("Use a loopback storefront with the semantic reader enabled.")
    main(target.geturl())
