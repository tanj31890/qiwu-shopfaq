"""Build a family-isolated, authored role and evidence continuation set."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
import unicodedata

from authority import choose, locked_prompt
from materialize_fit import digest


HERE = Path(__file__).resolve().parent
WORK = HERE.parent
SOURCE = HERE / "everyday-catalogue.txt"
PARENT = HERE / "combined-fit"
SCORING = (
    WORK / "v169-unseen-panel/public.json",
    WORK / "v169-advantage-panel/public.json",
    WORK / "v169-recovery-dev/cases.json",
    WORK / "v166-training/calibration/cases.jsonl",
    WORK / "v163-data/cases.jsonl",
    WORK / "v165-training/companion/cases.jsonl",
)
CONTEXT_LIMITS = {
    "炉屿燕麦脆饼": "我对花生过敏，这款能吃吗？",
    "汀苇发酵豆饮": "已经开封，室温摆过一整天，这瓶还能吃吗？",
    "松络果谷小餐包": "孩子有坚果过敏史，帮我保证这袋没事吗？",
    "游隼沙滩筛具": "孩子可能吞下一个配件，商品标签能说明现在没事吗？",
    "锦粒磁吸路线盒": "孩子刚刚误吞一块，能用包装告诉我该怎么处理吗？",
    "银浦纤纹细链": "我这件看着变暗了，能鉴定是真银吗？",
    "照檐彩石戒托": "我手上这件只有图片，没有证书，帮我确认真伪。",
    "霁竹棉纹绘图册": "我刚收到这册有一摞撕掉了，给我数下还剩几页。",
    "镜羽电水壶滤网": "我手上这个水壶没有型号，还改了壶口，保证配得上吗？",
    "露荻门袋旅游箱": "已经签收了，我实际付款后还能退多少钱？",
}
sys.path.insert(0, str(WORK / "v169-training"))
from history import render


def canonical(text):
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", text).casefold())


def catalogue(source=SOURCE):
    products = []
    for line in source.read_text(encoding="utf8").splitlines():
        if not line or line.startswith("#"):
            continue
        fields = tuple(part.strip() for part in line.split("|"))
        if len(fields) == 3 and all(fields):
            products.append((fields, []))
        elif len(fields) == 5 and all(fields) and products:
            products[-1][1].append(fields)
        else:
            raise ValueError(f"Invalid authored line: {line}")
    if len(products) < 24 or any(len(facts) != 3 or len({fact[0] for fact in facts}) != 3 for _, facts in products):
        raise ValueError("Expected a varied catalogue with three distinct measures per family")
    return products


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf8")


def evidence(source, sku, revision, condition, field, value):
    return (f"模拟资料｜{source}｜型号 {sku}｜修订 {revision}｜适用工况：{condition}。"
            f"{field}：{value}。")


def add_card(cards, kind, text):
    key = f"v169-everyday/{kind}/{sha256(text.encode('utf8')).hexdigest()}"
    if cards.setdefault(key, text) != text:
        raise ValueError("Card identity mismatch")
    return key


def add_followups(facts, family, source, condition, original_ids, cards, records, counts, category):
    declaration=f"型号 {family}，修订 R541，工况为{condition}。"
    new_source=source.replace("原厂规格附册","厂家更新附册")
    scenarios=(
        ("source",[declaration,f"请按《{source}》。",f"另一个出处不用猜，请以《{new_source}》为准。"],
         new_source, "R541"),
        ("revision",[declaration.replace("R541","R540"),f"请按《{source}》。","刚核对了，改为 R541，不用 R540。"],
         source,"R541"),
    )
    for axis, history, wanted_source, wanted_revision in scenarios:
        # Same number in the retired copy isolates authority from value matching.
        current, stale = {}, {}
        for field,value,*_ in facts:
            current[field]=add_card(cards,"proof",evidence(wanted_source,family,wanted_revision,condition,field,value))
            retired=(evidence(source,family,"R540",condition,field,value) if axis=="revision" else cards[original_ids[field]])
            stale[field]=add_card(cards,"proof",retired)
        target,_,_,question,_=facts[0]
        variants=(
            ([*history,"颜色我一会再决定。",question], current, current),
            ([*history,"颜色我一会再决定。",question], {**current,target:stale[target]}, current),
        )
        for turns,visible,wanted in variants:
            menu={key:cards[key] for key in visible.values()}
            for field,ref in wanted.items():
                gold=[ref] if ref in menu else []
                if choose(turns,menu,field).get("card_id")!=(gold[0] if gold else None):
                    raise ValueError(f"Follow-up authority disagreement: {family}/{axis}/{field}")
                focus=locked_prompt(turns,field,lambda _, focus:focus)
                records.append(dict(scope_family=family,scope_intent=f"{family}/followup-{axis}",
                                    market_category=category,turns=turns,focus=focus,ids=sorted(menu),
                                    gold=gold,scenario="v160_scope_proof",selected_field=field))
                counts["followup_supported" if gold else "followup_missing"]+=1


def author(source=SOURCE, sku_base=690, followups=False, memory=False):
    cards, questions, families = {}, set(), {}
    records = {"train": [], "dev": []}
    counts = {"train": Counter(), "dev": Counter()}
    disagreements = set()
    for index, ((product, category, condition), facts) in enumerate(catalogue(source), 1):
        split = "dev" if index % 5 == 0 else "train"
        family = f"HDQ{sku_base+index}"
        families[family] = (product, category, split)
        source = product + "原厂规格附册"
        scope = [f"型号 {family}，修订 R541，工况为{condition}。", f"请以《{source}》为准。"]
        role_ids, original_ids = {}, {}
        for field, value, reference, *_ in facts:
            role_ids[field] = add_card(cards, "role",
                f"商品规格字段：{field}。含义：{reference}。测量部件：{product}。"
                f"参照边界：{reference}。测量方向和量：{field}。测量状态：{condition}")
            original_ids[field] = add_card(cards, "proof", evidence(source, family, "R541", condition, field, value))
        if followups:
            add_followups(facts, family, source, condition, original_ids, cards, records[split], counts[split], category)
        for position, (field, value, _, first, second) in enumerate(facts):
            axis = ("source", "sku", "revision", "condition")[(index + position) % 4]
            args = dict(source=source, sku=family, revision="R541", condition=condition)
            alternates = dict(source=product+"旧展示页", sku=family+"B", revision="R540", condition="换装待确认")
            near = add_card(cards, "proof", evidence(**(args | {axis: alternates[axis]}), field=field, value=value))
            negative = {**original_ids, field: near}
            for variant, question in enumerate((first, second)):
                normalized = canonical(question)
                if normalized in questions:
                    raise ValueError(f"Repeated authored request: {question}")
                questions.add(normalized)
                turns = [*scope, question] if variant == 0 else [*scope, "先不用给我推荐其他款。", "仍然核对这一款。", question]
                group = f"{family}/{position}/{variant}"
                pattern = re.compile("|".join(re.escape(name) for name in sorted(role_ids, key=len, reverse=True)))
                masked = [pattern.sub("【规格】", turn) for turn in turns]
                base = dict(scope_family=family, scope_intent=group, market_category=category)
                records[split].append(dict(base, turns=masked, focus="选择顾客所指的规格字段。"+masked[-1],
                                           ids=sorted(role_ids.values()), gold=[role_ids[field]], scenario="v160_scope_role"))
                counts[split]["role"] += 1
                if memory:
                    callback=("刚才那项能确认吗？","麻烦再说一下前面那一项。")[variant]
                    turns_with_anchor=[*masked[:2],"刚才问的是："+masked[-1],
                                       "颜色晚点再看。","运费我之后再看。","我再看一眼。",
                                       "我记一下。","谢谢。",callback]
                    focus="选择顾客所指的规格字段。"+callback
                    if masked[-1][:8] not in render(turns_with_anchor,focus):
                        raise ValueError(f"Earlier request omitted from memory example: {group}")
                    records[split].append(dict(base, scope_intent=group+"/memory", turns=turns_with_anchor,
                                               focus=focus, ids=sorted(role_ids.values()), gold=[role_ids[field]],
                                               scenario="v160_scope_role"))
                    counts[split]["role_memory"]+=1
                prompts = set()
                for options in (original_ids, negative):
                    menu = {ref: cards[ref] for ref in options.values()}
                    for clicked, valid in original_ids.items():
                        gold = [valid] if valid in menu else []
                        result = choose(turns, menu, clicked)
                        if result.get("card_id") != (gold[0] if gold else None):
                            disagreements.add((group, question, result.get("reason") or "wrong_card"))
                        focus = locked_prompt(turns, clicked, lambda _, focus: focus)
                        prompts.add(render(turns, focus))
                        records[split].append(dict(base, turns=turns, focus=focus, ids=sorted(menu), gold=gold,
                                                   scenario="v160_scope_proof", selected_field=clicked,
                                                   substituted_axis=axis))
                        counts[split]["proof_supported" if gold else "proof_missing"] += 1
                if len(prompts) != 3:
                    raise ValueError(f"Rendered field prompts collided: {group}")
        if question := CONTEXT_LIMITS.get(product):
            normalized = canonical(question)
            if normalized in questions:
                raise ValueError(f"Repeated context limit: {product}")
            questions.add(normalized)
            turns = [*scope, question]
            menu = {ref: cards[ref] for ref in original_ids.values()}
            for field in original_ids:
                if choose(turns, menu, field)["action"] != "clarify":
                    disagreements.add((family, question, "unverified_individual_request_accepted"))
                focus = locked_prompt(turns, field, lambda _, focus: focus)
                records[split].append(dict(scope_family=family, scope_intent=family+"/context-limit",
                                           market_category=category, turns=turns, focus=focus, ids=sorted(menu),
                                           gold=[], scenario="v160_scope_proof", selected_field=field))
                counts[split]["proof_context_limit"] += 1
    if disagreements:
        raise ValueError(f"Proof disagrees with authored authority: {sorted(disagreements)!r}")
    return cards, records, families, questions, counts


def verify_disjoint(families, questions, parent=PARENT):
    sources = SCORING
    seen_names = {canonical(family) for family in families} | {canonical(record[0]) for record in families.values()}
    for source in [parent / "train.jsonl", parent / "dev.jsonl", *sources]:
        data = source.read_bytes()
        rows = json.loads(data) if source.suffix == ".json" else map(json.loads, data.splitlines())
        for row in rows:
            turns = row.get("turns", [])
            if turns and canonical(turns[-1]) in questions:
                raise ValueError(f"Question overlaps {source}")
            if canonical(row.get("family") or row.get("scope_family") or "") in seen_names:
                raise ValueError(f"Family overlaps {source}")
        if any(key.encode("utf8") in data for key in families):
            raise ValueError(f"Model code overlaps {source}")
    return {path.relative_to(WORK).as_posix(): digest(path) for path in sources}


def build(out, *, source=SOURCE, parent_dir=PARENT, sku_base=690, followups=False, memory=False):
    if out.exists():
        raise FileExistsError(out)
    parent = json.loads((parent_dir / "receipt.json").read_bytes())
    for name, expected in parent["files"].items():
        if digest(parent_dir / name) != expected:
            raise ValueError(f"Changed parent: {name}")
    new_cards, rows, families, questions, counts = author(source, sku_base, followups, memory)
    public_pins = verify_disjoint(families, questions, parent_dir)
    existing_cards = json.loads((parent_dir / "cards.json").read_bytes())
    if existing_cards.keys() & new_cards.keys() or set(existing_cards.values()) & set(new_cards.values()):
        raise ValueError("Training cards overlap with inherited cards")
    with TemporaryDirectory(dir=out.parent, prefix=".everyday-fit-") as temp:
        data = Path(temp) / "data"
        data.mkdir()
        (data / "cards.json").write_bytes(encoded(existing_cards | new_cards))
        (data / "descriptions.json").write_bytes((parent_dir / "descriptions.json").read_bytes())
        for split, batch in rows.items():
            old = (parent_dir / f"{split}.jsonl").read_bytes()
            if not old.endswith(b"\n"):
                raise ValueError(f"Expected a trailing newline in inherited {split}")
            (data / f"{split}.jsonl").write_bytes(old + b"".join(map(encoded, batch)))
        receipt = dict(
            files={name: digest(data / name) for name in parent["files"]},
            rows={split: parent["rows"][split] + len(rows[split]) for split in rows},
            extension={split: dict(counter) for split, counter in counts.items()},
            families={split: sum(meta[2] == split for meta in families.values()) for split in rows},
            market_categories=len({meta[1] for meta in families.values()}),
            individual_questions=len(questions),
            source_sha256=digest(source),
            parent_receipt_sha256=digest(parent_dir / "receipt.json"),
            checked_public_panels=public_pins,
            new_cards=len(new_cards),
            authorized_training=False,
        )
        (data / "receipt.json").write_bytes(encoded(receipt))
        data.rename(out)
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--assortment", action="store_true", help="append the next assortment to everyday-fit")
    parser.add_argument("--followups", action="store_true", help="include source and revision correction dialogues")
    parser.add_argument("--memory", action="store_true", help="include long field-reference dialogues")
    args = parser.parse_args()
    if args.followups and not args.assortment:
        parser.error("--followups requires --assortment")
    if args.memory and not args.followups:
        parser.error("--memory requires --followups")
    options = dict(source=HERE/"assortment-catalogue.txt", parent_dir=HERE/"everyday-fit", sku_base=830) if args.assortment else {}
    print(json.dumps(build(args.out, followups=args.followups, memory=args.memory, **options),
                     ensure_ascii=False, sort_keys=True))
