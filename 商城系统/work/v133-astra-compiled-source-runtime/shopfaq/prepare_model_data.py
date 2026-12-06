"""Build opt-in synthetic retrieval groups. Only the two allowlisted train files are read."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import unicodedata


ROOT = Path(__file__).resolve().parent
DEST = ROOT / "model-data"
BASE = ROOT / "training-input/train.jsonl"
CASES = ROOT / "data/cases/train.jsonl"


def records(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines()]


def json_bytes(data, *, indent=None):
    return (json.dumps(data, ensure_ascii=False, indent=indent) + "\n").encode("utf-8")


def norm(text):
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", text).casefold())


def base_groups():
    cases = {row["id"]: row for row in records(CASES)}
    result = []
    for row in records(BASE):
        case = cases[row["id"]]
        expected = set().union(*case["expected"]["evidence_sets"])
        if set(row["positive_ids"]) != expected or expected.intersection(row["negative_ids"]):
            raise ValueError(f"Original evidence mismatch for {row['id']}")
        tags = [case["tags"][0], "legacy_train"]
        # Some mined policy queries lost the consultation date available in their visible context.
        as_of = case["context"].get("as_of")
        if any(key.startswith("POL-") for key in expected) and as_of and as_of not in row["query"]:
            row["query"] += f"（咨询日期 {as_of}）"
        tags.append("multi_evidence" if len(expected) > 1 else "single_evidence")
        result.append(dict(row, family=case["family"], pattern_id=case["paraphrase_group"], tags=tags))
    return result


class Scenario:
    def __init__(self, split, key):
        self.split = split
        self.key = key
        self.family = f"demo.{split}.{key}"
        self.docs = {}
        self.rows = []

    def add(self, query, refs, negatives, tag, pattern, extra=()):
        # Candidates use an explicit whitelist per question. Documents outside the list
        # are unjudged, rather than implicitly negative.
        if len(set(refs + negatives)) != len(refs + negatives):
            raise ValueError(f"Overlapping candidate keys in {self.family}/{pattern}")
        prefix = self.family + "."
        self.rows.append({
            "id": f"{self.split}-{self.key}-{len(self.rows)+1:03d}",
            "family": self.family, "pattern_id": f"{self.split}.{pattern}",
            "query": query, "positive": [self.docs[k] for k in refs],
            "negative": [self.docs[k] for k in negatives],
            "positive_ids": [prefix+k for k in refs], "negative_ids": [prefix+k for k in negatives],
            "tags": [tag, "multi_evidence" if len(refs) > 1 else "single_evidence", *extra],
        })


# Each row defines two separately priced and equipped models in one fictional series.
# Fields are series, category, differentiating measurement, model labels, values,
# in-the-box accessories, and the two regular prices in yuan.
SERIES = [
    ("云屿","折叠支架","展开高度",("矮座","高座"),("12 厘米","21 厘米"),("防滑垫","束带"),(39,65)),
    ("澄谷","会议麦克风","拾音范围",("小圆","长桌"),("2 米","5 米"),("防喷罩","延长线"),(159,289)),
    ("岑木","便携标签机","可用标签宽度",("掌心","宽幅"),("12 毫米","24 毫米"),("白色试用带","透明试用带"),(109,189)),
    ("泊岸","卷尺","尺带全长",("短身","远量"),("3 米","8 米"),("挂绳","腰夹"),(19,45)),
    ("芦风","夹扇","风速档位",("柔风","劲风"),("三档","五档"),("桌夹","折叠底座"),(59,95)),
    ("杏川","桌面书架","内层净宽",("窄格","对开"),("28 厘米","52 厘米"),("隔板","背挡"),(69,119)),
    ("迟云","白板","书写区域",("案头","壁挂"),("20×30 厘米","45×60 厘米"),("立架","挂钩"),(35,89)),
    ("松砚","裁纸器","单次可裁纸数",("轻裁","厚裁"),("5 张","12 张"),("替换刀片","定位挡尺"),(49,99)),
    ("稻溪","整理箱","有效容积",("随手","层叠"),("8 升","18 升"),("分隔片","标记夹"),(29,55)),
    ("梧浦","计数器","最大显示位数",("扣环","台座"),("四位","六位"),("指环带","硅胶底垫"),(25,59)),
    ("竹津","阅读放大镜","固定倍率",("观字","细览"),("2 倍","4 倍"),("擦镜布","护镜套"),(45,79)),
    ("栖潮","描图板","照明区域",("随画","大幅"),("15×21 厘米","30×42 厘米"),("夹纸条","防滑板垫"),(89,169)),
]

# Train-only expressions. Choose a single wording per slot deterministically. A
# second expression, where present, stays inside the original series family.
TRAIN_TASKS = [
    ("price","price",["price"],["s_price","spec","box"], [
        "{n}单买一个多少钱？","我看上{nick}了，没用券时标多少钱？","给{n}问个价。"]),
    ("measure","specs",["spec"],["s_spec","price","box"], [
        "规格页上{nick}的{metric}是多少？","想核实{n}的{metric}，麻烦查一下。","{n}，我只关心{metric}。"]),
    ("contents","packing",["box"],["s_box","spec","parts"], [
        "打开{n}的包装，应该有些什么？","帮我查下{nick}这款的随箱物品。","{n}配件清单发一下。"]),
    ("missing","packing",["box","parts"],["s_box","spec","plain"], [
        "{n}箱子里没见到{acc}，这件本来该有吗，缺了在哪报？","我在核对{nick}：{acc}是标配吗？找谁登记少件？"]),
    ("plain","fulfillment",["plain"],["card","parts","price"], [
        "{n}没有附卡，付完款仓库一般多久交给快递？","{nick}走普通单，不用写卡，多久能寄？"]),
    ("gift","fulfillment",["card"],["plain","parts","box"], [
        "{nick}加了手写卡，什么时候起算寄出时限？","卡片内容刚给{n}确认好，最迟多久交寄？"]),
    ("invoice-person","invoice",["person"],["company","parts","card"], [
        "{n}开个人抬头，需要填写哪些信息？","买{nick}后要个人发票，入口和必填项在哪看？"]),
    ("invoice-org","invoice",["company"],["person","parts","plain"], [
        "{nick}要用公司抬头报销，申请时需要填什么？","公司采购{n}，电子票怎么提交单位资料？"]),
    ("parcel-price","price",["price","plain"],["s_price","card","box"], [
        "{n}什么价？不要附卡的话，付完钱等几天发？","想买{nick}普通单，报下单价和寄出时限吧。"]),
    ("metric-price","specs",["spec","price"],["s_spec","s_price","box"], [
        "先告诉我{nick}的{metric}，再报下它的价。","{n}卖多少钱，{metric}有标吗？"]),
    ("contents-metric","specs",["box","spec"],["s_box","s_spec","price"], [
        "麻烦一起查{n}的配件和{metric}。","{nick}都附带什么？{metric}也顺带说下。"]),
    ("gift-price","price",["price","card"],["s_price","plain","person"], [
        "{n}商品本身的标价多少？我选附卡，交寄时间从哪天起算？","想把{nick}当礼物，报下单件原价和确认卡片后的发货时间。"]),
    ("invoice-price","invoice",["price","company"],["s_price","person","spec"], [
        "给部门订{n}，需要知道标价和开单位票要准备的资料。","{nick}一件什么价，填公司抬头还要填什么？"]),
    ("parts-person","packing",["parts","person"],["company","plain","spec"], [
        "{n}少配件要去哪里反映？另外个人抬头的票从哪儿开？","买了{nick}发现少件，想登记，也要单独申请个人电子票。"]),
    ("quantity","price",["price"],["s_price","box","spec"], [
        "不凑活动，{n}按标价买两件合计多少？","{nick}给办公室配三个，不算运费一共多少商品款？"]),
    ("check-pack","packing",["box"],["s_box","price","parts"], [
        "我拿到{n}后看见{other_acc}的照片，是不是串了型号？查下这款的装箱明细。","{nick}这款原盒配的到底是{acc}还是{other_acc}？"]),
    ("dispatch-difference","fulfillment",["plain","card"],["parts","box","person"], [
        "{n}加手写卡和不加，两种单各从什么时候开始算交寄时间？","查{nick}普通单和附卡单的发货规则，我还没决定要不要写。"]),
    ("invoice-difference","invoice",["person","company"],["parts","box","card"], [
        "{nick}开个人票和企业票分别要填什么？","{n}还没决定用哪个抬头，个人的和公司的开票资料都告诉我吧。"]),
]


def training_scenarios():
    result = []
    for index, (brand, category, metric, labels, values, acc, prices) in enumerate(SERIES):
        s = Scenario("train", f"s{index+1:02d}")
        name = [brand+v+category for v in labels]
        alias = [brand+v for v in labels]
        pair = "和".join(name)
        s.docs.update({
            "plain": f"{brand}{category}普通现货单（未选择手写卡）：付款后 {1+index%3} 个工作日内交寄。",
            "card": f"{brand}{category}附手写卡订单：以买家确认卡片文案之日为起点，{2+index%4} 个工作日内交寄。",
            "parts": f"{brand}{category}少件登记：在订单售后中选择“包装少件”，附外箱标签和已收到物品的合照。",
            "person": f"{brand}{category}个人抬头电子发票：付款后到订单的发票栏，选择个人并填写抬头姓名。",
            "company": f"{brand}{category}单位抬头电子发票：付款后在订单发票栏选择单位，填写企业全称和纳税人识别号。",
        })
        for key in s.docs:
            s.docs[key] += f" 适用型号：{alias[0]}、{alias[1]}。"
        for m in range(2):
            s.docs[f"price{m}"] = f"{name[m]}（{alias[m]}）价目：常规单件标价 {prices[m]} 元，商品款按件数计算。"
            s.docs[f"spec{m}"] = f"{name[m]}（{alias[m]}）规格表：{metric}为{values[m]}。"
            s.docs[f"box{m}"] = f"{name[m]}（{alias[m]}）原盒清单：本体一件、{acc[m]}一件、使用说明一份。"
        for m in range(2):
            def resolve(k):
                if k.startswith("s_"):
                    return k[2:]+str(1-m)
                return k+str(m) if k in {"price","spec","box"} else k

            for t,(pattern, tag, refs, negs, forms) in enumerate(TRAIN_TASKS):
                variation = (index + m + t) % len(forms)
                query = forms[variation].format(n=name[m], nick=alias[m], metric=metric,
                                                acc=acc[m], other_acc=acc[1-m])
                s.add(query, list(map(resolve,refs)), list(map(resolve,negs)), tag,
                      f"{pattern}.{variation}", ("same_series",))
        for tag, typ, question in [
            ("comparison","price",f"{pair}两款单件各多少，贵的差多少？"),
            ("comparison","spec",f"我在两款{brand}{category}间犹豫，按{metric}对比一下{labels[0]}和{labels[1]}。"),
            ("comparison","box",f"{alias[0]}和{alias[1]}的盒内配件有什么不同？")]:
            others = [k for k in ("price","spec","box") if k != typ]
            s.add(question,[typ+"0",typ+"1"],[others[0]+"0",others[0]+"1",others[1]+"0"],
                  tag,"compare."+typ,("same_series",))
        result.extend(s.rows)
    return result


def authored_scenarios(packs, split):
    rows = []
    for pack in packs:
        scenario = Scenario(split, pack["key"])
        scenario.docs = {key: f"{pack['name']}｜{text}" for key,text in pack["docs"].items()}
        for number,(query, refs, negatives, tag) in enumerate(pack["q"], 1):
            if pack["name"][:2] not in query:
                query = f"商品页：{pack['name']}。{query}"
            source_tag = "authored_train" if split == "train" else "authored_challenge"
            tags = (source_tag, "missing_information") if tag == "clarification" else (source_tag,)
            scenario.add(query, refs.split(), negatives.split(), tag, f"{pack['key']}.case{number:02d}", tags)
        rows.extend(scenario.rows)
    return rows


def validate(splits):
    prior = {key: set() for key in ("family","document","pattern_id")}
    ids, queries = set(), set()
    for split, rows in splits.items():
        local = {key: set() for key in prior}
        documents = {}
        for row in rows:
            cleaned = norm(row["query"])
            if not cleaned or row["id"] in ids or cleaned in queries:
                raise ValueError(f"Duplicate row ID or normalized query: {row['id']}")
            ids.add(row["id"])
            queries.add(cleaned)
            for key in ("family","pattern_id"):
                local[key].add(row[key])
            candidates = row["positive"] + row["negative"]
            refs = row["positive_ids"] + row["negative_ids"]
            if (not row["positive"] or len(row["negative"]) < 3 or
                    len(row["positive_ids"]) != len(row["positive"]) or len(row["negative_ids"]) != len(row["negative"])
                    or len(set(refs)) != len(refs) or len(set(map(norm,candidates))) != len(candidates)):
                raise ValueError(f"Candidate length or duplicate/conflict in {row['id']}")
            for key, doc in zip(refs, candidates):
                if not doc.strip() or doc != documents.setdefault(key,doc):
                    raise ValueError(f"Empty or inconsistent passage for {key}")
                local["document"].add(norm(doc))
        for key in prior:
            if prior[key] & local[key]:
                raise ValueError(f"Cross-split {key} overlap in {split}")
            prior[key].update(local[key])


def build():
    source_names = ("challenge-scenarios", "daily-train-scenarios", "daily-dev-scenarios", "category-holdout-scenarios")
    source_paths = [DEST / (name+".json") for name in source_names]
    core, new_train, new_dev, held = [json.loads(p.read_text(encoding="utf-8")) for p in source_paths]
    previous = base_groups()+training_scenarios()
    previous_hash = sha256(b"".join(json_bytes(row) for row in previous)).hexdigest()
    if len(previous) != 749 or previous_hash != "ba5c5a0181067c16b09556938883a47aef555d80214f39cbd547e545080d45e3":
        raise ValueError("Frozen 749-row training prefix changed")
    splits = {"train": previous + authored_scenarios(new_train, "train"),
              "dev": authored_scenarios(core+new_dev, "dev"),
              "category-holdout": authored_scenarios(held, "category-holdout")}
    validate(splits)
    brands = [row[0] for row in SERIES] + [p["name"][:2] for p in core+new_train+new_dev+held]
    if len(set(brands)) != len(brands):
        raise ValueError("Overlapping synthetic series identities")
    for split,packs in [("dev",core+new_dev),("category-holdout",held)]:
        other_text = "\n".join(r["query"]+" ".join(r["positive"]+r["negative"])
                               for name,rows in splits.items() if name != split for r in rows)
        if any(p["name"][:2] in other_text for p in packs):
            raise ValueError(f"Series token from {split} in another split")
    category_by_family = {f"demo.train.s{i:02d}": s[1] for i,s in enumerate(SERIES,1)}
    core_categories = {"d01":"收纳凳","d02":"计时器","d03":"装订册","d04":"桌游收件盘",
                       "d05":"定制日期印章","d06":"拼图","d07":"资料夹","d08":"桌面播放器"}
    for name,packs in [("train",new_train),("dev",core+new_dev),("category-holdout",held)]:
        for p in packs:
            category_by_family[f"demo.{name}.{p['key']}"] = p.get("category") or core_categories[p["key"]]
    for i,category in enumerate(("充电器","数据线","有线耳机","鼠标","台灯","数字键盘"),1):
        category_by_family[f"catalog.SKU{i:03}"] = category
    category_by_family.update({"comparison.training_catalog":"跨类目比价","return.training_transactions":"跨类目售后"})
    output = {}
    manifest = {
        "schema_version": 1, "profile": "shopfaq-model-data-v3",
        "inputs": {str(p.relative_to(ROOT).as_posix()): sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
                   for p in (BASE,CASES,*source_paths)},
        "frozen_train_prefix": {"rows": len(previous), "sha256": previous_hash},
        "limitations": ["模拟中文买家问题，缺少真实流量分布与真人标注一致性。",
                        "难度分层依据所需证据数及补问条件，不代表模型错误概率。",
                        "每组为预先选取的候选集，检索正确率须另行评估。"],
        "splits": {},
    }
    for name, rows in splits.items():
        filename = name+".jsonl"
        blob = b"".join(json_bytes(row) for row in rows)
        manifest["splits"][name] = {
            "file": filename, "rows": len(rows), "families": len({r["family"] for r in rows}),
            "multi_positive": sum(len(r["positive"])>1 for r in rows),
            "primary_tags": dict(sorted(Counter(r["tags"][0] for r in rows).items())),
            "family_counts": dict(sorted(Counter(r["family"] for r in rows).items())),
            "category_counts": dict(sorted(Counter(category_by_family.get(r["family"],"店铺通用规则") for r in rows).items())),
            "difficulty_counts": dict(sorted(Counter("clarification" if "missing_information" in r["tags"]
                else "multi_evidence" if len(r["positive"])>1 else "single_evidence" for r in rows).items())),
            "sha256": sha256(blob).hexdigest(),
        }
        output[filename] = blob
    output["manifest.json"] = json_bytes(manifest,indent=2)
    return output, manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Validate and compare the existing UTF-8/LF artifacts without writing")
    args = parser.parse_args()
    output, manifest = build()
    for filename, blob in output.items():
        path = DEST / filename
        if args.check:
            if not path.is_file() or path.read_bytes() != blob:
                raise SystemExit(f"Stale or missing model data: {path}")
        else:
            path.write_bytes(blob)
    for split, stats in manifest["splits"].items():
        print(f"{split}: {stats['rows']} groups, {stats['families']} families, sha256={stats['sha256']}")


if __name__ == "__main__":
    main()
