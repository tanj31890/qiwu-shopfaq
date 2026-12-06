"""Exercise quantity-only chat turns with the same history and context as the store."""

import argparse
import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    origin = parser.parse_args().origin.rstrip("/")
    with urlopen(origin + "/api/store/catalogue", timeout=40) as response:
        products = json.load(response)["products"]
    skus = {item["source_url"].split("/")[-1]: item["variants"][0]["id"] for item in products if item["source_url"]}
    lead = skus["pentel-refill-lead-red-0-5mm-fine-12-pcs-tube-3-pk"]
    pencil = skus["seaside-peeps-double-sided-color-pencils"]
    sketches = skus["capybara-sun-sketchbook"]
    paper = skus["jotblock-small-chunky-sketchpad"]
    picture = skus["wild-animals-square-coloring-book"]

    def ask(sku, text, history, context):
        body = dict(sku=sku, question=text, quantity=1, history=history, catalogue_context=context)
        req = Request(origin + "/api/store/consult", json.dumps(body).encode(), {"Content-Type": "application/json"})
        with urlopen(req, timeout=90) as response:
            return json.load(response)

    def chat(sku, turns):
        history, context = [], None
        for text, expected in turns:
            reply = ask(sku, text, history, context)
            answer = reply.get("qualification", "")
            if expected is None:
                assert reply["mode"] == "clarify" and not reply.get("recommendation"), (text, reply)
            elif expected:
                assert all(target in answer for target in expected), (text, reply)
            if reply["mode"] == "history":
                assert reply["brand_reference"] and reply["recommendation"]["basis"] == "history"
            history.append(text)
            context = reply.get("catalogue_context")
        return history, context

    history, context = chat(lead, [("一包有多少根铅芯？", ["36 根"]), ("那两包呢？", ["72 根"]),
                                   ("如果改买三包呢？", ["108 根"]), ("那两管呢？", ["24 根"])])
    chat(lead, [
        ("一整包红铅芯拆开，三管数在一起是几根？", ["36 根"]),
        ("如果我拿四包回去分呢？", ["144 根"]),
        ("重新问单管的支数。", ["12 根"]),
        ("那我只拿五管的话呢？", ["60 根"]),
    ])
    chat(lead, [("每管多少根？", ["12 根"]), ("那两包呢？", ["72 根"]), ("那1000包呢？", ["36000 根"])])
    chat(pencil, [("一盒彩铅几种颜色？", ["24 色"]), ("那两盒呢？", ["仍是 24 色"])])
    chat(pencil, [("每盒有几支笔？", ["12 支"]), ("那两盒呢？", ["24 支"])])
    chat(sketches, [("这本有几页？", ["60 页"]), ("那两本呢？", ["120 页"])])
    chat(paper, [("每本多少张纸？", ["550 张"]), ("那两本呢？", ["1100 张"])])
    chat(picture, [("里面有几幅图案？", ["16 幅"]), ("那两本呢？", ["32 幅", "16 种"])])
    chat(lead, [("一包有多少根铅芯？", ["36 根"]), ("它是什么颜色？", ["红色"]), ("那两包呢？", None)])
    chat(lead, [("红铅芯是多粗的？这一包一共有多少根？", []), ("那两包呢？", None)])
    chat(picture, [("这本一共有几页？", None), ("那两本呢？", None)])
    chat(pencil, [("那两盒呢？", None)])
    try:
        ask(pencil, "那两盒呢？", history, context)
    except HTTPError as error:
        assert error.code == 400 and "范围" in json.loads(error.read())["error"]
    else:
        raise AssertionError("An old SKU scope must be rejected")
    print("13 dialogues passed across package counts, palettes, paper, histories and SKU changes")


if __name__ == "__main__":
    main()
