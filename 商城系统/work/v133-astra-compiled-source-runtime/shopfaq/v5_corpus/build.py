"""Rebuild fictional catalogs, supervised examples, groups and blinded-family manifests."""
import argparse
import hashlib
import json
import random
from collections import Counter
from pathlib import Path

if __package__:
    from .catalog import FAMILIES, FIELDS
    from .dialogues import TRAIN_DIALOGUES, DEV_DIALOGUES
else:
    from catalog import FAMILIES, FIELDS
    from dialogues import TRAIN_DIALOGUES, DEV_DIALOGUES

ROOT = Path(__file__).resolve().parent
SPLITS = ("train", "dev", "cold")
ABSENT = {"color": "颜色", "origin": "产地", "accessories": "随箱附件", "outer_dimensions": "外包装尺寸", "surface_finish": "表面工艺"}
COLD_ASKS = {
    "load_limit": ("最多能承多少重量", "能压多重", "标的承重封顶是多少", "整件能扛多少"),
    "fill_limit": ("最多能装多少", "灌满能有多少", "可用容量到多少为止", "这只的容量上限是多少"),
    "fit_limit": ("适配的东西最宽能到多少", "放进去的东西宽度最多多少", "适配物宽到多少就封顶了", "可放物品最宽多少"),
    "time_limit": ("一次最长能设多长时间", "单次倒数能设多久", "一次能计到多久", "定一次最多能走多久"),
    "net_weight": ("单个有多重", "去掉外包装，还剩多重", "光东西本身有多少分量", "不含包装的重量是多少"),
    "material": ("主体是什么料做的", "壳体或支撑主体用的什么材料", "主要用料写的是啥", "我想知道主体的材质"),
}
ASKS = {
    "cold": COLD_ASKS,
    "train": {
        "load_limit": ("允许放多重的东西", "标称能承受多少重量", "最多可以负重多少", "整件的承重限额是多少"),
        "fill_limit": ("能装下几毫升", "容量能到多少", "盛满时有多大容量", "容积最大到哪里"),
        "fit_limit": ("能放多宽的物品", "里面物件能有多宽", "适配对象的宽度限制是多少", "放得下的东西宽度上限是多少"),
        "time_limit": ("最长可计时几分钟", "一轮能倒计时多少分钟", "能设的时长上限是多少", "单次最长可以定多久"),
        "net_weight": ("本体净重是多少", "没包装的时候多重", "一个单品去皮重后多沉", "裸件称重有多少"),
        "material": ("主要是哪种材料", "主体用的是什么料", "是用什么材质做的", "产品主要采用哪种用料"),
    },
    "dev": {
        "load_limit": ("能扛几公斤", "允许压在上面的分量有多大", "目录里的最大负荷是多少", "最多压多重才在标称范围"),
        "fill_limit": ("一次能盛下多少", "灌到顶能容下几毫升", "最大盛装量怎么标", "装满算多大体积"),
        "fit_limit": ("可容纳物件的最大横向尺寸是多少", "塞进去的东西最多多宽", "对要放的物件限宽多少", "能容得下多宽的东西"),
        "time_limit": ("一回能设的最长倒数是多久", "拉到头能定多长", "单轮倒数最多走多长时间", "最长单段计时有多久"),
        "net_weight": ("单拿出来上秤是什么分量", "不算盒子的话称起来多沉", "空着的时候自重多少", "裸件具体几克"),
        "material": ("主要结构用的是什么", "主体是以什么原料制成的", "主要部分选的是哪种料", "本体材料能给我对一下吗"),
    },
}

# Query fragments are written separately for the three partitions. Product
# names and customer requirements can recur within a partition by design.
SAY = {
    "train": {
        "direct": ["我看中{p}的{v}，{q}？", "麻烦查一下，{p}{v}{q}？", "想买{p}，选的是{v}。它{q}？"],
        "material": ["{p}选{v}，{q}？", "请看{p}{v}那一项：{q}？"],
        "follow": ["还是那一款，{q}？", "型号接着刚才的，{q}？"],
        "correct": ["前面说错了，换成{v}，{q}？", "不是刚才那一版，要{v}。{q}？"],
        "refer": ["想问{ref}，{q}？", "先说{ref}吧，{q}？"],
        "check": ["{p}我定的是{v}，{need}，在它标的上限里吗？", "看中{p}{v}；{need}，规格能满足么？"],
        "variant": ["我只记得叫{p}，{q}？", "在看{p}，还没选版本，{q}？"],
        "product": ["这两个同版本的，能告诉我那件{q}吗？", "上面两个我都在看，它{q}？"],
        "unknown": ["{p}{v}的颜色有记载吗？", "{p}的{v}，规格里有没有写配色？"],
    },
    "dev": {
        "direct": ["给我对下{p}，{v}那一栏{q}？", "{v}的{p}呢，{q}？"],
        "material": ["{p}我点的{v}，帮忙看下{q}？", "若选{v}的{p}，{q}？"],
        "follow": ["那就按刚确认的那个来，{q}？", "接着这件问，{q}？"],
        "correct": ["先前那款划掉，我最后选{v}。{q}？", "改主意了，要同一商品的{v}。{q}？"],
        "refer": ["这回只说{ref}。{q}？", "两个名称里我问{ref}，{q}？"],
        "check": ["{need}。我挑的{p}是{v}，会超规格吗？", "帮我核对{v}的{p}：{need}，规格上行不行？"],
        "variant": ["名称是{p}，对照表里的{q}？我还没定款。", "{p}大约{q}？具体版本我没留意。"],
        "product": ["两件配置名相同，我想查它{q}。", "能给个数吗，那件{q}？"],
        "unknown": ["{p}的{v}有没有标它是什么颜色？", "查{p}{v}的原始记录，配色那项怎么写的？"],
    },
    "cold": {
        "direct": ["说的是{p}，版本是{v}。这东西{q}？", "只查{p}里叫{v}的，{q}？"],
        "material": ["我想入手{v}的{p}，{q}？", "单看{p}（{v}），{q}？"],
        "follow": ["还沿用刚才确认的规格。顺带问句，{q}？", "沿着刚才那个型号，再看看{q}？"],
        "correct": ["我口误，是{v}。请按改好的版本看{q}？", "保留商品名，版本换到{v}，{q}？"],
        "refer": ["取清单里的{ref}，帮我读下{q}？", "按刚才的先后说，我要问{ref}。{q}？"],
        "check": ["给{p}选了{v}，我这边{need}。是否超过产品的上限？", "要是{need}，{p}的{v}算符合要求吗？"],
        "variant": ["我看到名字是{p}，不同版还没细看，{q}？", "{p}的款还没定，能先告诉我{q}吗？"],
        "product": ["同版的这对商品里，它到底{q}？", "我要查那件的参数。它{q}？"],
        "unknown": ["帮我翻翻{p}{v}有没有颜色这一项？", "这个{p}选{v}时，记录的机身配色是什么？"],
    },
}


def opaque(prefix, *parts):
    return prefix + hashlib.sha256("\x1f".join(map(str, parts)).encode()).hexdigest()[:16]


def rows(path, values):
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = "".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n" for r in values)
    path.write_bytes(payload.encode("utf-8"))


def write_json(path, value):
    path.write_bytes((json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8"))


def fingerprint(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def document(family, name, variant, field, value):
    title, unit = FIELDS[field]
    return dict(doc_id=opaque("d", family, name, variant, field), family=family,
                product_id=opaque("p", family, name), product_name=name, variant=variant,
                field=field, field_name=title, value=value, unit=unit,
                text=f"{name}（{variant}）规格卡｜{title}：{value}{unit}。")


def chat(*messages):
    return [dict(role="user" if i % 2 == 0 else "assistant", content=m) for i, m in enumerate(messages)]


def compact(n):
    return int(n) if float(n).is_integer() else round(n, 6)


def requirement(field, amount, choose, split):
    # All canonical units in the registry have matching alternate spoken units.
    variants = {
        "load_limit": [("斤", 2, "总共要放{}{}重的东西"), ("千克", 1, "要承受{}{}的重量")],
        "fill_limit": [("升", 0.001, "想装到{}{}"), ("毫升", 1, "打算装{}{}")],
        "fit_limit": [("毫米", 10, "东西最宽处量到{}{}"), ("厘米", 1, "需要放宽{}{}的东西")],
        "time_limit": [("秒", 60, "单次需要定{}{}"), ("分钟", 1, "要连续计时{}{}")],
    }
    unit, factor, phrase = variants[field][choose % 2]
    if split == "dev":
        phrase = {"load_limit": "我的东西加起来重{}{}", "fill_limit": "这回得一次盛{}{}",
                  "fit_limit": "要收的物件横着占{}{}", "time_limit": "想要一轮走完{}{}"}[field]
    if split == "train":
        phrase = {"load_limit": "需要支撑{}{}", "fill_limit": "打算往里面灌{}{}",
                  "fit_limit": "放的物件宽{}{}", "time_limit": "希望一口气计{}{}"}[field]
    raw = compact(amount * factor)
    return raw, unit, phrase.format(raw, unit)


def context(case):
    names = {"user": "顾客", "assistant": "客服"}
    return "\n".join([f"{names[item['role']]}：{item['content']}" for item in case["history"]]
                     + ["顾客：" + case["query"]])


def rank_group(case, lookup):
    pos = case["gold"]["evidence_ids"]
    if not pos:
        return None
    neg = [key for key in case["candidate_ids"] if key not in pos]
    return dict(id=case["case_id"], query=context(case), positive_ids=pos, negative_ids=neg,
                positive=[lookup[k]["text"] for k in pos], negative=[lookup[k]["text"] for k in neg])


def sft_row(case, lookup):
    # Training payload contains retrieved public evidence and dialogue only.
    # Do not include case kind, gold target, scenario id, or split as a feature.
    passages = "\n".join(f"[{key}] {lookup[key]['text']}" for key in case["candidate_ids"])
    gold = case["gold"]
    output = {k: gold[k] for k in ("action", "target_variant", "field", "evidence_ids", "answer")}
    target = gold["target_product_id"]
    output["target_product"] = next((lookup[k]["product_name"] for k in case["candidate_ids"]
                                     if lookup[k]["product_id"] == target), None)
    return dict(id=case["case_id"], messages=[
        dict(role="system", content="依据给出的商品规格卡，输出含 action、target_product、target_variant、field、evidence_ids、answer 的 JSON。适用上限按含等号判断。"),
        *case["history"], dict(role="user", content=case["query"] + "\n可查规格卡：\n" + passages),
        dict(role="assistant", content=json.dumps(output, ensure_ascii=False))])


def bounds_answer(doc, fits):
    yes_no = "符合" if fits else "超出"
    return f"{yes_no}该款的目录规格。{doc['text']}"


def make_family(entry):
    split, family, names, variants, limit, bounds, materials, weights = entry
    names, variants, materials = names.split("/"), variants.split("/"), materials.split("/")
    docs, cases, mutations = [], [], []
    for i in range(4):
        for field, value in [(limit, bounds[i]), ("material", materials[i]), ("net_weight", weights[i])]:
            docs.append(document(family, names[i // 2], variants[i % 2], field, value))
    lookup = {(d["product_name"], d["variant"], d["field"]): d for d in docs}
    for i in range(4):
        p, other = names[i // 2], names[1 - i // 2]
        v, old = variants[i % 2], variants[1 - i % 2]
        scenario = opaque("s", family, p, v)
        def add(kind, field, pool, history=None, action="fact", request=None, ref=None, disamb=None):
            cid = opaque("q", scenario, kind)
            seed = int(cid[1:], 16)
            ask = ASKS[split].get(field, ("",) * 4)[(i + SPLITS.index(split)) % 4]
            template = SAY[split][pool][seed % len(SAY[split][pool])]
            query = template.format(p=p, v=v, q=ask, ref=ref or "", need=request[2] if request else "")
            d = lookup.get((p, v, field))
            available = action in ("fact", "check_limit")
            data = dict(action=action, field=field, target_product_id=None if disamb == "product" else opaque("p", family, p),
                        target_variant=None if disamb == "variant" else v,
                        evidence_ids=[d["doc_id"]] if available else [],
                        answer_value=None, answer_unit="", request_value=None, request_unit="", request_normalized=None)
            if action == "fact":
                data.update(answer=d["text"], answer_value=d["value"], answer_unit=d["unit"])
            elif action == "check_limit":
                raw, unit, _, normalized = request
                fits = normalized <= d["value"]
                data.update(answer=bounds_answer(d, fits), answer_value=fits,
                            request_value=raw, request_unit=unit, request_normalized=normalized)
            elif disamb == "product":
                data["answer"] = f"您要查的是{names[0]}还是{names[1]}？"
            elif disamb == "variant":
                data["answer"] = f"您看中{p}的{variants[0]}还是{variants[1]}？"
            else:
                data["answer"] = f"{p}（{v}）的规格卡未标{ABSENT[field]}。"
            candidates = [d["doc_id"] for d in docs]
            random.Random(seed).shuffle(candidates)
            entry = dict(case_id=cid, scenario_id=scenario, kind=kind, history=history or [],
                         query=query, candidate_ids=candidates, gold=data)
            cases.append(entry)
            return entry

        add("limit_lookup", limit, "direct")
        add("material_lookup", "material", "material")
        add("net_weight_followup", "net_weight", "follow",
            chat(f"我需要对一下{p}，版本是{v}。", "好，按您选择的商品和款式查。"))
        add("correct_variant", limit, "correct",
            chat(f"帮我找下{p}的{old}。", f"您选中的是{old}。"))
        # Order independently crosses product identity and referent position.
        ref = ["前者", "后者"][(i + len(family)) % 2]
        pair = (p, other) if ref == "前者" else (other, p)
        add("resolve_product", "material", "refer",
            chat(f"列两件：{pair[0]}、{pair[1]}，都选{v}。", "这两件记下了。"), ref=ref)
        # Same requested quantity for sibling variants, opposite decisions.
        midpoint = compact((bounds[i] + bounds[i ^ 1]) / 2)
        for k, quantity in [("limit_decision", midpoint), ("at_boundary", bounds[i])]:
            raw, unit, phrase = requirement(limit, quantity, i // 2 if k == "limit_decision" else 1 - i // 2, split)
            case = add(k, limit, "check", action="check_limit", request=(raw, unit, phrase, quantity))
            if k == "limit_decision" and split == "dev":
                original = lookup[p, v, limit]
                changed = document(family, p, v, limit, bounds[i ^ 1])
                fits = quantity <= changed["value"]
                mutations.append(dict(case_id=case["case_id"], doc_id=original["doc_id"], before=original,
                                      after=changed, expected_value=fits, expected_answer=bounds_answer(changed, fits)))
        if i % 2 == 0:
            add("no_variant", limit, "variant", action="clarify_variant", disamb="variant")
        if i // 2 == 0:
            add("no_product", "net_weight", "product",
                chat(f"我在{names[0]}和{names[1]}之间挑，两件都是{v}。", "明白，您同时在看这两件。"),
                action="clarify_product", disamb="product")
        add("no_color", "color", "unknown", action="unknown_field")
        for fam, sku, field, threshold, prior, query in (TRAIN_DIALOGUES if split == "train" else DEV_DIALOGUES if split == "dev" else []):
            if fam != family or sku != i:
                continue
            action = "check_limit" if threshold else "unknown_field" if field in ABSENT else "fact"
            request = (threshold[0], threshold[1], "", threshold[2]) if threshold else None
            kind = "authored_extra_unknown" if field in ABSENT and field != "color" else "authored_dialogue"
            record = add(kind, field, "direct", chat(*prior), action=action, request=request)
            record["query"] = query
    return docs, cases, mutations


def build(dest):
    manifest = dict(schema_version=1, provenance="authored_synthetic_only", splits={})
    all_docs, all_cases = set(), set()
    for split in SPLITS:
        folder = dest / split
        docs, cases, mutations, families = [], [], [], []
        for spec in FAMILIES:
            if spec[0] != split:
                continue
            d, c, m = make_family(spec)
            docs.extend(d)
            cases.extend(c)
            mutations.extend(m)
            families.append(spec[1])
        lookup = {d["doc_id"]: d for d in docs}
        ids = {c["case_id"] for c in cases}
        assert len(lookup) == len(docs) and not all_docs.intersection(lookup)
        assert len(ids) == len(cases) and not all_cases.intersection(ids)
        all_docs.update(lookup)
        all_cases.update(ids)
        rows(folder / "docs.jsonl", docs)
        rows(folder / "cases.jsonl", cases)
        files = ["docs.jsonl", "cases.jsonl"]
        if split in ("train", "dev"):
            groups = [r for r in (rank_group(c, lookup) for c in cases) if r is not None]
            rows(folder / "rank.jsonl", groups)
            files.append("rank.jsonl")
        if split == "train":
            rows(folder / "sft.jsonl", (sft_row(c, lookup) for c in cases))
            files.append("sft.jsonl")
        if split == "dev":
            rows(folder / "mutations.jsonl", mutations)
            files.append("mutations.jsonl")
        manifest["splits"][split] = dict(families=families, docs=len(docs), cases=len(cases),
                scenarios=len({c["scenario_id"] for c in cases}), actions=dict(Counter(c["gold"]["action"] for c in cases)),
                sha256={name: fingerprint(folder / name) for name in files})
    write_json(dest / "manifest.json", manifest)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT)
    build(parser.parse_args().out)
