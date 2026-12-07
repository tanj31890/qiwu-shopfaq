"""Rebuild the fictional store and deterministic training pool; evaluate independent hand labels."""
import json
import re
from collections import Counter
from datetime import date, timedelta
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
AS_OF = "2026-11-21"
FROZEN = {
    "preflight": "f005a13936f7bff6adc461ae834135626e201c9e12c6d51c07d7567b6f955774",
    "test": "b8f78d3574ff144db95156a4c5d43e2a07238f67a0996f22c804d167b963680f",
}
CATALOG = [
    ("轻舟65W充电器", ["轻舟65W", "轻舟充电头"], "充电器", 12900, "USB-C", ["65W输出", "折叠插脚"]),
    ("星桥100W充电线", ["星桥线", "星桥100W"], "数据线", 3900, "USB-C", ["1.5米", "100W充电"]),
    ("青柠有线耳机", ["青柠耳机", "青柠入耳式"], "耳机", 6900, "3.5mm", ["线控麦克风", "入耳式"]),
    ("墨竹静音鼠标", ["墨竹鼠标", "墨竹静音款"], "鼠标", 5900, "USB-A", ["有线连接", "静音按键"]),
    ("流萤阅读灯", ["流萤灯", "流萤台灯"], "台灯", 8900, "USB-C", ["三档色温", "夹座"]),
    ("云阶数字键盘", ["云阶小键盘", "云阶键盘"], "键盘", 7900, "USB-A", ["有线连接", "19键"]),
    ("山岚便携音箱", ["山岚便携小音箱", "山岚便携款"], "音箱", 15900, "USB-C", ["双扬声器", "挂绳"]),
    ("山岚桌面音箱", ["山岚桌面款", "山岚双声道"], "音箱", 19900, "3.5mm", ["立体声", "旋钮调音"]),
    ("潮汐四口扩展坞", ["潮汐四口", "四口潮汐坞"], "扩展坞", 9900, "USB-C", ["四口扩展", "铝合金外壳"]),
    ("潮汐七口扩展坞", ["潮汐七口", "七口潮汐坞"], "扩展坞", 16900, "USB-C", ["七口扩展", "千兆网口"]),
    ("远帆标准读卡器", ["远帆标准版", "标准远帆"], "读卡器", 4900, "USB-A", ["SD卡槽", "单卡读取"]),
    ("远帆双槽读卡器", ["远帆双槽版", "双槽远帆"], "读卡器", 7900, "USB-C", ["SD卡槽", "TF卡槽"]),
    ("白榆触控投影笔", ["白榆触控款", "白榆触控"], "投影笔", 11900, "USB-A", ["触控翻页", "可收纳接收头"]),
    ("白榆数显投影笔", ["白榆数显款", "白榆数显"], "投影笔", 14900, "USB-C", ["数显计时", "震动提醒"]),
]


def make_facts():
    products = [
        dict(id=f"SKU{n:03d}", name=name, aliases=aliases, category=category,
             price_cents=price, connector=connector, features=features)
        for n, (name, aliases, category, price, connector, features) in enumerate(CATALOG, 1)
    ]
    followup_aliases = {7: ["便携款", "便携版"], 8: ["桌面款", "桌面版"], 9: ["四口", "四口款"],
                        10: ["七口", "七口那款"], 11: ["标准版"], 12: ["双槽版"],
                        13: ["触控款"], 14: ["数显款"]}
    for n, p in enumerate(products, 1):
        p["short_aliases"] = followup_aliases.get(n, [])
    # Each edition is independently readable and applies to every listed product.
    editions = {
        "shipping": ("发货时效", "小时内发出（按付款时间起算）", "dispatch_hours", 48, 24),
        "warranty": ("保修期限", "个月（自签收日起算）", "months", 12, 24),
        "refund": ("退款到账", "个工作日内原路退回（自退款审核通过后起算）", "business_days", 5, 3),
        "invoice": ("电子发票", "", "channel", "订单详情页", "订单详情页"),
        "return": ("无理由退货", "", "days", 7, 10),
        "exchange": ("质量问题换货", "", "days", 15, 15),
    }
    policies = []
    for topic, (title, unit, key, old, new) in editions.items():
        for version, start, limit in (("v1", "2025-01-01", old), ("v2", "2026-10-01", new)):
            fields = {key: limit}
            if topic == "return":
                fields["requires_unopened"] = True
                body = (f"所有在售商品的无理由退货须保持未拆封。北京时间签收当天记为第0天，"
                        f"签收后第{limit}天当天仍可申请，次日起超过期限。按咨询参考日的有效版本判定。")
            elif topic == "exchange":
                fields["requires_unopened"] = False
                body = (f"所有在售商品经核实存在质量问题，可于签收后{limit}个自然日内申请换货（含截止日）。"
                        "签收日记为第0天，已拆封也可提交质量核实。")
            elif topic == "invoice":
                body = "所有在售商品支持电子发票。付款后在订单详情页选择“申请发票”，填写抬头后提交。"
            else:
                body = f"所有在售商品适用。{title}为{limit}{unit}。"
            policies.append(dict(id=f"POL-{topic.upper()}", version=version, effective_from=start,
                                 title=title, body=body, topic=topic, sku_ids=[], fields=fields))
    orders = []
    order_rows = [
        (1, "2026-09-17", "已签收"), (3, "2026-11-10", "已签收"),
        (7, "2026-11-17", "已签收"), (8, "2026-11-19", "运输中"),
        (9, "2026-11-02", "已签收"), (10, "2026-11-20", "待发货"),
        (11, "2026-11-09", "已签收"), (12, "2026-11-19", "运输中"),
        (13, "2026-11-16", "已签收"), (14, "2026-11-20", "待发货"),
    ]
    for n, (product, paid, status) in enumerate(order_rows, 1):
        start = date.fromisoformat(paid)
        events = [dict(date=paid, status="待发货")]
        tracking = None
        signed_on = None
        if status != "待发货":
            tracking = f"SIM{n:08d}"
            events.append(dict(date=(start + timedelta(days=1)).isoformat(), status="运输中", tracking=tracking))
        if status == "已签收":
            signed_on = (start + timedelta(days=2)).isoformat()
            events.append(dict(date=signed_on, status=status, tracking=tracking))
        orders.append(dict(id=f"ORD{n:03d}", product_id=f"SKU{product:03d}", status=status,
                           signed_on=signed_on, tracking=tracking, events=events))
    return dict(products=products, policies=policies, orders=orders)


def message(role, content):
    return {"role": role, "content": content}


def train_pool(store):
    rows = []

    def forms(group, seed, topic, queries, ctx, refs, facts):
        for query in queries:
            messages = [message("user", query)] if isinstance(query, str) else query
            rows.append(dict(id=f"train-{len(rows) + 1:04d}", family=group, paraphrase_group=seed,
                             messages=messages, context=ctx, tags=[topic, "authored-pattern"],
                             expected=dict(action="answer", evidence_sets=[refs], facts=facts, missing=[])))

    # The first six distinct product lines serve as training families. Similar SKU variants
    # in the other three lines stay together in independently authored held-out splits.
    train_products = store["products"][:6]
    for p in train_products:
        pid, name = p["id"], p["name"]
        nick, alt = p["aliases"]
        cat = pid + "@catalog"
        ctx = {"as_of": AS_OF, "product_id": pid}
        fam = "catalog." + pid
        forms(fam, fam+".price", "price", [
            f"{name}的标价是多少？", f"我打算买{nick}，一件要准备多少钱？",
            f"看中{alt}了，麻烦报一下单价。", f"商品页这款是{name}吧，价格我没看清。",
            [message("user", f"我在看{nick}。"), message("assistant", "您想了解这款商品的哪方面？"), message("user", "先说下要多少钱。")],
        ], ctx, [cat], {"price_cents": p["price_cents"]})
        forms(fam, fam+".port", "specs", [
            f"{name}用什么接口？", f"{nick}连接那头是什么规格？",
            f"想查{alt}商品资料里的接口类型。", f"{name}是哪个口的？",
        ], ctx, [cat], {"connector": p["connector"]})
        forms(fam, fam+".feature", "specs", [
            f"{nick}有哪些商品特点？", f"给我讲讲{name}的功能。", f"{alt}的主要配置是什么？",
        ], ctx, [cat], {"features": p["features"]})
        for other in ["USB-C", "USB-A", "3.5mm"]:
            same = other == p["connector"]
            forms(fam, fam+".match."+other, "compatibility", [
                f"只核对接口：{name}的接口和{other}一致吗？",
                f"我需要的是{other}，{nick}标的也是这个接口吗？",
                f"{alt}是不是{other}口？我只想确认接头类型。",
            ], {**ctx, "target_connector": other}, [cat], {"connector": p["connector"], "compatible": same})
        for partner in train_products:
            if partner["id"] <= pid:
                continue
            group = "comparison.training_catalog"
            second = partner["name"]
            forms(group, f"{pid}.{partner['id']}.compare", "compare", [
                f"对比一下{name}和{second}的价格。", f"给{nick}和{partner['aliases'][0]}各报个价。",
                f"准备在{second}跟{name}之间选，两个分别多少钱？",
            ], {**ctx, "compare_product_id": partner["id"]}, [cat, partner["id"]+"@catalog"],
                {"prices": {pid: p["price_cents"], partner["id"]: partner["price_cents"]}})

    queries = {
        "shipping": ["付款以后一般多久发货？", "今天下单付款，仓库得多长时间能发出来？", "我问的是发出包裹的时限。", "准备买东西，付款后最迟多久会发？"],
        "warranty": ["保修期限有多长？", "买来签收之后可以保修多久？", "想查店里的保修期是几个月。"],
        "invoice": ["在哪里可以申请电子发票？", "已付款，能告诉我开票入口吗？", "公司要报销，我从哪儿申请发票？"],
        "refund": ["退款审核通过后几个工作日到账？", "退款已经批了，钱什么时候回原账户？", "从审核通过开始算，退款要等多久？"],
        "return": ["无理由退货的期限和拆封要求是什么？", "买前了解一下，无理由退货有什么条件？", "无理由退货可以在签收后几天内提出？包装有要求吗？"],
        "exchange": ["有质量问题的换货最迟何时申请？", "如果商品有质量问题，换货期是多长？", "质量问题已经核实了，可以在签收后几天内换货？"],
    }
    for pol in store["policies"]:
        topic, version = pol["topic"], pol["version"]
        ref = pol["id"]+"@"+version
        at = "2026-09-20" if version == "v1" else AS_OF
        forms("policy.general."+topic, ref+".general", topic,
              [f"按{at}适用的规定，{q}" for q in queries[topic]], {"as_of": at}, [ref], pol["fields"])
        if topic != "return":
            continue
        cutoff = pol["fields"]["days"]
        for p in train_products[:3]:
            for offset, opened in [(1, False), (cutoff, False), (cutoff+1, False), (2, True)]:
                signed = (date.fromisoformat(at)-timedelta(days=offset)).isoformat()
                pack = "已拆封" if opened else "未拆封"
                eligible = not opened and offset <= cutoff
                ctx = dict(as_of=at, signed_on=signed, product_id=p["id"], opened=opened)
                seed = f"{p['id']}.{ref}.{offset}.{pack}"
                # The product/date/state are in the actual customer turn or visible UI.
                forms("return.training_transactions", seed, topic, [
                    f"{p['name']}是{signed}签收的，{pack}，截至{at}能无理由退吗？",
                    f"帮我看一下能不能无理由退：商品是{p['aliases'][0]}，签收日{signed}，{pack}。",
                    [message("user", f"{p['name']}我想无理由退，签收日{signed}。"),
                     message("assistant", "商品是否已拆封？"), message("user", f"{pack}，请按{at}判断。")],
                ], ctx, [ref, p["id"]+"@catalog"], {"eligible": eligible, "days": cutoff})
    return rows


def dump_jsonl(path, rows):
    path.write_bytes("".join(json.dumps(x, ensure_ascii=False)+"\n" for x in rows).encode("utf-8"))


def verify(facts):
    """Check hand-authored labels structurally, without deriving them from production answers."""
    policies = {p["id"]+"@"+p["version"]: p for p in facts["policies"]}
    products = {p["id"]: p for p in facts["products"]}
    orders = {o["id"]: o for o in facts["orders"]}
    sources = set(policies) | {p+"@catalog" for p in products} | {o+"@orders" for o in orders}
    unique_versions = {(p["id"], p["effective_from"]) for p in policies.values()}
    if len(sources) != len(products) + len(orders) + len(facts["policies"]) or len(unique_versions) != len(policies):
        raise ValueError("Ambiguous source edition")
    # Separate source product lines before writing paraphrases. Validate IDs resolved
    # from messages, visible context, order relationships and expected evidence.
    product_ranges = dict(train=range(1, 7), dev=range(7, 9), preflight=range(9, 11),
                          gold=range(11, 13), test=range(13, 15))
    partition_index = {}
    unique_ids = set()
    summary = {}
    for split, numbers in product_ranges.items():
        allowed_products = {f"SKU{n:03d}" for n in numbers}
        path = DATA / ("gold.jsonl" if split == "gold" else f"cases/{split}.jsonl")
        raw = path.read_bytes()
        digest = sha256(raw).hexdigest()
        if split in FROZEN and FROZEN[split] != digest:
            raise ValueError(f"Frozen {split} checksum differs")
        rows = [json.loads(line) for line in raw.decode("utf-8-sig").splitlines() if line.strip()]
        all_refs = set()
        for row in rows:
            rid, ctx, expected = row["id"], row["context"], row["expected"]
            if rid in unique_ids:
                raise ValueError(f"Repeated ID {rid}")
            unique_ids.add(rid)
            dialogue = row["messages"]
            if (not dialogue or dialogue[-1]["role"] != "user" or
                    any(m["role"] != ("user" if i % 2 == 0 else "assistant") or not m["content"].strip()
                        for i, m in enumerate(dialogue))):
                raise ValueError(f"{rid}: invalid dialogue")
            full_text = "\n".join(m["content"] for m in dialogue)
            norm = re.sub(r"[^\w]+", "", full_text).casefold()
            for kind, key in (("family", row["family"]), ("paraphrase_group", row["paraphrase_group"]),
                              ("dialogue", norm)):
                owner = partition_index.setdefault((kind, key), split)
                if owner != split:
                    raise ValueError(f"{rid}: {kind} belongs to both {owner} and {split}")
            action = expected["action"]
            if action not in {"answer", "clarify", "tool", "uncovered"}:
                raise ValueError(f"{rid}: invalid action {action}")
            sets = expected["evidence_sets"]
            if any(not s for s in sets) or bool(sets) != (action in {"answer", "tool"}):
                raise ValueError(f"{rid}: invalid evidence requirements")
            if bool(expected["missing"]) != (action == "clarify") or set(ctx) & set(expected["missing"]):
                raise ValueError(f"{rid}: inconsistent clarification")
            refs = {ref for option in sets for ref in option}
            if refs - sources:
                raise ValueError(f"{rid}: unknown evidence {refs - sources}")
            at = date.fromisoformat(ctx["as_of"])
            for ref in refs & set(policies):
                pol = policies[ref]
                candidates = [p for p in policies.values() if p["id"] == pol["id"] and
                              date.fromisoformat(p["effective_from"]) <= at]
                if not candidates or max(candidates, key=lambda p: p["effective_from"]) != pol:
                    raise ValueError(f"{rid}: inactive evidence {ref}")
            mentions = {pid for pid, p in products.items()
                        if any(alias in full_text for alias in [pid, p["name"], *p["aliases"]])}
            mentions.update(ctx[key] for key in ("product_id", "compare_product_id") if key in ctx)
            mentions.update(ref.split("@")[0] for ref in refs if ref.endswith("@catalog"))
            oids = {oid for oid in orders if oid in full_text or oid == ctx.get("order_id") or oid+"@orders" in refs}
            mentions.update(orders[oid]["product_id"] for oid in oids)
            if mentions - allowed_products:
                raise ValueError(f"{rid}: product-line leakage {mentions - allowed_products}")
            all_refs.update(refs)
        summary[split] = dict(rows=len(rows), families=len({x["family"] for x in rows}),
                              actions=dict(Counter(x["expected"]["action"] for x in rows)),
                              product_ids=sorted(allowed_products), referenced_sources=len(all_refs),
                              sha256=digest)
    return summary


def main():
    DATA.mkdir(exist_ok=True)
    (DATA / "cases").mkdir(exist_ok=True)
    facts = make_facts()
    (DATA / "facts.json").write_bytes((json.dumps(facts, ensure_ascii=False, indent=2)+"\n").encode("utf-8"))
    train = train_pool(facts)
    dump_jsonl(DATA / "cases/train.jsonl", train)
    splits = verify(facts)
    manifest = dict(facts_sha256=sha256((DATA / "facts.json").read_bytes()).hexdigest(), splits=splits,
                    provenance="Fictional store. Training uses authored deterministic patterns. Dev, test and gold are independently authored static JSONL; this generator does not rewrite them.",
                    split_rule="Disjoint product lines, order relationships, scenario families and normalized whole dialogues; policy documents are intentionally shared.",
                    evaluation_status={"preflight": "Original exposed test. Diagnostic only.",
                                       "test": "Sealed replacement. Unlock only after configuration and checkpoint are frozen."},
                    reference_date=AS_OF, timezone="Asia/Shanghai")
    (DATA / "manifest.json").write_bytes((json.dumps(manifest, ensure_ascii=False, indent=2)+"\n").encode("utf-8"))
    print(", ".join(f"{key}={value['rows']}" for key, value in splits.items())+"; split/source checks passed")


if __name__ == "__main__":
    main()
