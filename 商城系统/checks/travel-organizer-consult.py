"""Independent public API acceptance cases for travel organizers and a model control."""

import argparse
import json
import re
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen


# Positive cases require facts visible in the reply, never a list of unrelated catalog fields.
CASES = [
    ("compression_pair", "eaglecreek-48360523399305", "这套拆开是一只还是一大一小两只？", ("2", "S", "M"), ()),
    ("single_s", "eaglecreek-42545709056137", "这一款随包也给中号吗，还是只有小号？", ("1", "S"), ("M号各1个",)),
    ("standard_set", "eaglecreek-45941624701065", "这个组合分别给哪几种大小？", ("XS", "S", "M"), ()),
    ("slim_trio", "eaglecreek-42545709514889", "窄款这一组收到的三个包都是同一个号吗？", ("3", "M"), ("XS、S、M",)),
    ("starter_board", "eaglecreek-42545708073097", "开箱后会有折衣服用的板子吗？", ("折衣板",), ()),
    ("zip_method", "eaglecreek-48360523399305", "出门还得带抽气泵才能把它压紧吗？", ("拉链", "无需抽气泵"), ()),
    ("standard_zip", "eaglecreek-45941624701065", "外面还有能再压一圈的拉链吗？", ("未标注", "压缩拉链"), ()),
    ("valve_method", "eaglecreek-41105398661257", "里面的空气具体怎么挤出去？", ("排气阀",), ()),
    ("roll_method", "kikkerland-45582170652729", "装完衣服后是怎么把空气弄掉的？", ("卷", "排气口"), ()),
    ("single_depth", "eaglecreek-42545709056137", "拉到最扁厚度大概多少？", ("2.5", "厘米"), ()),
    ("expand_depth", "eaglecreek-45952336396425", "这个完全撑开有多厚，平时厚多少？", ("8厘米", "16厘米"), ()),
    ("slim_dimensions", "eaglecreek-42545709514889", "我在量行李箱空隙，单只长宽厚分别多少？", ("36×13×4",), ()),
    ("cloud_set", "kikkerland-44878911897657", "云朵这套到手会有几只、几个大小？", ("3", "大", "中", "小"), ()),
    ("unknown_capacity", "eaglecreek-42545709056137", "这个袋子能放几条成人牛仔裤？", (), ()),
    ("single_slim_no_transfer", "eaglecreek-42545702240393", "我拍这一件会收到几个整理包？", ("1个", "M"), ("3个M号", "三个M号")),
    ("shoe_pack", "eaglecreek-48360431124617", "看着有两个隔间，那包裹里会有两只袋子吗？", ("1个", "鞋袋"), ()),
    ("shoe_pairs", "eaglecreek-48360431124617", "运动鞋和皮鞋各一双，放进去会不会挤在一起？", ("隔板", "两双"), ()),
    ("atomizer", "kikkerland-44878410874937", "我还要自己买灌香水的小漏斗吗？", ("附", "漏斗"), ()),
    ("ear_pairs", "kikkerland-44878911963193", "耳塞买一份够两个人各用一对吗？", ("4只", "2对"), ()),
    ("existing_model", "kleankanteen-37912212078787", "这款保温杯厂家的货号怎么查？", (), ()),
]


TRANSFER_CASES = [
    ("eaglecreek-48360380268681", "两边的小袋怎么分开放东西？", "拉链"),
    ("eaglecreek-42545707122825", "打包以后这个袋子自己收起来有多大尺寸？", "18×16×2.5"),
    ("eaglecreek-42545704468617", "这个包里线材和小电子设备怎么分开收纳？", "软垫"),
    ("eaglecreek-48360456880265", "出差住酒店，这个能挂起来用吗？", "挂"),
    ("eaglecreek-42545706467465", "我还要另买一块板来叠衬衣吗？", "折衣板"),
    ("eaglecreek-48360386625673", "一只鞋袋到底能装几双鞋？", "一双"),
    ("eaglecreek-45004461637769", "包的实物长宽厚多少，方便我量一下侧袋。", "25×18×1"),
    ("eaglecreek-42545705713801", "厚度是确定的吗？", "待确认"),
    ("eaglecreek-48360456880265", "酒店洗手台很窄，这个能挂起来吗？", "挂"),
    ("eaglecreek-42545703551113", "我的短充电线放进去怎么固定才不会乱？", "松紧带"),
    ("eaglecreek-42545706467465", "用这个叠衬衣还得另外配块板吗？", "折衣板"),
    ("kikkerland-44878911963193", "标着七厘米，是每一只耳塞都有这么长吗？", "单只耳塞尺寸未注明"),
]


def ask(origin, sku, question):
    body = json.dumps(dict(sku="RETAIL-" + sku, quantity=1, question=question,
                           catalogue_context=None)).encode()
    request = Request(origin.rstrip("/") + "/api/store/consult", body,
                      {"Content-Type": "application/json"})
    for _ in range(60):
        with urlopen(request, timeout=45) as response:
            answer = json.load(response)
        if not answer.get("model_preparing"):
            return answer
        time.sleep(1)
    raise TimeoutError("model still preparing")


def grade(case, response):
    key, _, _, required, forbidden = case
    visible = re.sub(r"\s+", "", response.get("qualification") or response.get("message") or "")
    if key == "existing_model":
        return response.get("recommendation") == {"basis": "model", "fields": ["品牌货号"]}
    if key == "unknown_capacity":
        return (bool(re.search("取决于|不能确定|未(?:标注|注明|核实)|没有.*(?:标注|确定|固定)|无法.*(?:确定|保证)|视.*而定", visible))
                and not re.search(r"[0-9一二两三四五六七八九十]+条", visible))
    return all(word in visible for word in required) and not any(word in visible for word in forbidden)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--record", type=Path)
    parser.add_argument("--transfer", action="store_true", help="run the additional multi-product phrasing checks")
    args = parser.parse_args()
    rows = []
    cases = ([(f"transfer_{n}", sku, q, (value,), ()) for n, (sku, q, value) in enumerate(TRANSFER_CASES, 1)]
             if args.transfer else CASES)
    for case in cases:
        try:
            response = ask(args.origin, case[1], case[2])
        except HTTPError as error:
            response = {"http_error": error.code, "detail": error.read().decode()}
        rows.append(dict(id=case[0], sku=case[1], question=case[2],
                         passed="http_error" not in response and grade(case, response),
                         response=response))
    if args.record:
        args.record.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{sum(row['passed'] for row in rows)}/{len(rows)} passed",
          ", ".join(row["id"] for row in rows if not row["passed"]))
    return int(any(not row["passed"] for row in rows))


if __name__ == "__main__":
    raise SystemExit(main())
