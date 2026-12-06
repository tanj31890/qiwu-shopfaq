"""Exercise selected size, cap and temperature claims through the public store endpoint."""

import json
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request, urlopen


def ask(origin, variant, question, quantity=1):
    data = json.dumps(dict(sku="RETAIL-kleankanteen-" + variant, question=question, quantity=quantity,
                           catalogue_context=None)).encode()
    request = Request(origin + "/api/store/consult", data, {"Content-Type": "application/json"})
    for _ in range(60):
        with urlopen(request, timeout=40) as stream:
            result = json.load(stream)
        if not result.get("model_preparing"):
            return result
        time.sleep(1)
    raise AssertionError("field model did not finish loading")


def main(origin):
    cases = [
        ("54611525239156", "这个壶能装多少毫升？", "换算约 532 毫升", "容量"),
        ("54611525239156", "装上热水能保温吗？", "单层壶身", "杯壶结构"),
        ("56512347603316", "配提环盖这个能装多少水？", "592 毫升", "容量"),
        ("37912212078787", "装咖啡能保温几个小时？", "保热最长 14 小时、加冰保冷最长 47 小时", None),
        ("51721193357684", "同款吸管壶能保冰多久？", "加冰保冷最长 59 小时", None),
        ("51721193357684", "喝水是用吸管吗？", "可重复使用的钢吸管", "盖型"),
        ("55249204806004", "盖上以后横着塞包里会漏吗？", "不防漏", None),
        ("37912212078787", "盖紧会漏水吗？", "原配盖标为防漏", None),
        ("37912212078787", "咖啡杯的杯盖本身也保温吗？", "对应整只杯壶", None),
        ("42488268193987", "买这个杯子也给盖子吗？", "没有把这两款盖子列为随杯附送", None),
        ("54303866159476", "拧紧放包里会漏水吗？", "未核实", None),
        ("54303866159476", "能保冰几个小时？", "未核实", "杯壶结构"),
    ]
    compound = ask(origin, "54303866159476", "壶上那个20盎司是能装多少水？空壶称起来也有这么重吗？")
    messages = [part["message"] for part in compound["questions"]]
    assert len(messages) == 2 and "591 毫升" in messages[0] and "不能据容量推算" in messages[1], compound
    # The same request fits one selected bottle but exceeds the other's capacity.
    for variant, question, expected in (
            ("54611525239156", "我需要装550毫升水，一杯够不够？", "一杯装不下"),
            ("56512347603316", "我需要装550毫升水，一杯够不够？", "一杯能装下"),
            ("54303866159476", "591毫升水能装下吗？", "余量很小")):
        answer = ask(origin, variant, question)
        assert expected in answer.get("qualification", ""), (variant, question, answer)
    for sku, question, expected, proof in cases:
        answer = ask(origin, sku, question)
        assert expected in (answer.get("qualification") or answer.get("message", "")), (question, answer)
        if proof:
            assert proof in answer["recommendation"]["fields"], (question, answer)
    answer = ask(origin, "37912212078787", "这款保温杯厂家的货号怎么查？")
    assert answer["recommendation"] == {"basis": "model", "fields": ["品牌货号"]}, answer
    care_cases = [
        ("56694667346292","我怕花纹洗花，壶体和盖儿该分开怎么清理？",("保护金色印花","原配拱形提环盖"),"arch"),
        ("52347082277236","竹盖清洁后，能放盆里一直浸着吗？",("不要浸泡","立即擦干"),"bamboo"),
        ("52347082277236","竹盖泡水后会不会开裂并保修？",("不要浸泡","无法判定损坏原因和保修范围"),"bamboo"),
        ("56694667346292","喝完以后能不能把盖子和杯身一起放进洗碗机？",("瓶身手洗","拱形提环盖","可放入洗碗机"),"arch"),
        ("56694667346292","原配盖子能机洗吗？",("拱形提环盖","可放入洗碗机"),"arch"),
        ("56694667346292","花纹瓶身怎么洗好？",("保护金色印花","手洗"),None),
        ("52346350272884","瓶身和盖子可以一起机洗吗？",("瓶身可放入洗碗机","拱形提环盖"),"arch"),
        ("52346466795892","保温瓶该怎么洗？",("瓶身可放入洗碗机","拱形提环盖"),"arch"),
        ("52347082277236","盖和瓶身都能机洗吗？",("瓶身可放入洗碗机","竹盖只能手洗","不要浸泡"),"bamboo"),
        ("52347121009012","这个盖子可以泡水清洗吗？",("竹盖只能手洗","立即擦干","不要浸泡"),"bamboo"),
        ("52347092435316","只问瓶身，可以用洗碗机吗？",("瓶身可放入洗碗机",),None),
        ("56694667346292","洗碗机要选哪个消毒程序？",("未确认",),None),
    ]
    for sku,q,expected,cap in care_cases:
        answer=ask(origin,sku,q)
        text=answer.get("qualification") or answer.get("message","")
        assert all(s in text for s in expected) and answer.get("bottle_care_cap")==cap,(q,answer)
        assert answer.get("brand_reference"),(q,answer)
    unverified=ask(origin,"54303866159476","这款杯盖和瓶身怎么洗？")
    assert "bottle_care_cap" not in unverified and "拱形提环盖" not in unverified.get("qualification","")
    for sku, phrase, expected, forbidden, cap in [
        ("56566332752244","狐狸图案和盖子怎么洗？","保护图案","金色","cafe"),
        ("51674493518196","瓶身和吸管盖可以机洗吗？","高温机洗可能使图案褪色","金色","twist"),
        ("54964642677108","我的原配盖能放洗碗机下层吗？","只能放在洗碗机上层","竹盖","chug"),
        ("56565943697780","随杯的盖子可以机洗吗？","尚未核实这只盖子","原配拱形",None),
        ("56275331481972","杯盖和杯身怎么洗？","未列为随杯附送","原配拱形",None),
        ("54835060474228","这款的盖子怎么清洗？","翻扣运动盖","竹盖","sport"),
        ("57050921402740","这款的盖子怎么清洗？","尚未核实所选规格","翻扣运动盖",None),
        ("52346350272884","这种有颜色的涂层瓶身能机洗吗？","平时以手洗为主","金色",None),
        ("56454021054836","瓶子和盖拆开洗，各有什么注意的？可以机洗吗？","瓶身可放入洗碗机","褪色","bamboo"),
        ("51674493583732","迷彩花纹会淡吗？我能整套机洗吗？","瓶身标为可机洗","金色","twist"),
        ("56694667346292","金色花纹瓶身能机洗吗？","瓶身标为可机洗","未确认其可机洗",None),
        ("56566332752244","冬季狐狸图案的瓶身机洗合适吗？","未确认其可机洗","标为可机洗",None),
    ]:
        answer=ask(origin,sku,phrase)
        text=answer.get("qualification") or answer.get("message") or "".join(
            part.get("qualification") or part.get("message","") for part in answer.get("questions",[]))
        assert expected in text and forbidden not in text and answer.get("bottle_care_cap")==cap,(sku,phrase,answer)

    with urlopen(origin+"/api/store/catalogue",timeout=40) as stream:
        catalogue=json.load(stream)["products"]
    with urlopen(origin+"/store-bottle-care.json",timeout=20) as stream:
        care=json.load(stream)
    items=[(v["id"],p["source_url"],min(1,v["stock"])) for p in catalogue if p["brand"]=="Klean Kanteen" for v in p["variants"]]
    def verify(item):
        sku,source,quantity=item
        product=care["products"].get(source,{})
        a=ask(origin,sku.split("-")[-1],"杯身和原配盖各要怎么洗？",quantity)
        text=a.get("qualification") or a.get("message","")
        if sku not in product.get("verified_skus",[]):
            assert "尚未核实所选规格" in text and not a.get("bottle_care_cap"),(sku,a)
            return "unverified_sku"
        assert product["vessel"] in text and a.get("brand_reference"),(sku,a)
        state=product["cap_status"]
        assert a.get("bottle_care_cap")==product["cap"],(sku,a)
        if state=="verified":
            assert care["caps"][product["cap"]]["method"] in text,(sku,a)
        elif state=="compatible_only":
            assert "未列为随杯附送" in text,(sku,a)
        else:
            assert "尚未核实这只盖子" in text,(sku,a)
        return state
    with ThreadPoolExecutor(max_workers=4) as pool:
        results=Counter(pool.map(verify,items))
    assert results=={"verified":175,"compatible_only":20,"unverified":34,"unverified_sku":4},results
    print(f"{len(cases)} product questions, model control, {len(care_cases)+13} care questions and {sum(results.values())} real variants passed: {dict(results)}")


if __name__ == "__main__":
    main(sys.argv[1].rstrip("/"))
