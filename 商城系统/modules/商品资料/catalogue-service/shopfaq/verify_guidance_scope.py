"""Development regressions for item editions and measurements belonging to a person."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from product_guidance import DATA, ProductGuidance


def main():
    engine = ProductGuidance()
    checks = []

    def check(question, action, expected_slots, missing=(), fragment=None, source=None, **selection):
        reply = engine.answer(dict(question=question, **selection))
        assert reply["action"] == action, (question, reply)
        assert reply["slots"] == expected_slots, (question, reply)
        assert set(missing) <= set(reply["missing"]), (question, reply)
        if fragment:
            assert fragment in reply["text"], (question, reply)
        if "product_id" in missing:
            assert reply["product_id"] is None and not reply["evidence"], (question, reply)
        if source:
            assert reply["product_id"] == source.split("/")[0], (question, reply)
            assert any(ref["id"] == source and ref["version"] == engine.version
                       for ref in reply["evidence"]), (question, reply)
        if action == "clarify":
            assert not any(part["topic"] == "fit" and part["action"] == "answer"
                           for part in reply.get("parts", [])), (question, reply)
        checks.append(question)

    for q, slot in [
        ("晴栈升降椅，我哥90公斤，我爸能坐吗？", "load_kg"),
        ("想给二宝买栀叶磁片拼搭盒，大宝已经8岁，二宝能玩吗？", "age_years"),
        ("不是给我穿的，我净胸围96厘米，岚湾通勤外套送给我爸选什么码？", "chest_cm"),
        ("晴栈椅，我爸90公斤，另一个人能坐吗？", "load_kg"),
        ("栀叶磁片，我妈照顾的宝宝7岁，我的外甥能玩吗？", "age_years"),
        ("晴栈椅，我哥90公斤，李大爷能坐吗？", "load_kg"),
        ("晴栈椅，任铭90公斤，周雨能坐吗？", "load_kg"),
        ("晴栈椅，我哥90公斤，我爸115公斤，他能坐吗？", "load_kg"),
        ("晴栈椅，我哥90公斤，我爸95公斤，量错了其实115公斤，给我爸能用吗？", "load_kg"),
        ("杉堤胸背，小狗胸围42厘米，我家猫能穿吗？", "girth_cm"),
        ("晴栈升降椅，我爸90公斤是上个月的数，我想知道他现在能坐吗？", "load_kg"),
        ("岚湾通勤外套，我净胸围96厘米是去年量的，现在穿几码？", "chest_cm"),
    ]:
        check(q, "clarify", {}, [slot])
    check("我哥90公斤，我爸能坐吗？", "clarify", {}, ["load_kg"],
          product_id="GD-CHAIR", slots={"load_kg": 90})
    check("晴栈椅，哥哥90公斤，爸爸115公斤，我问我爸能坐吗？", "answer",
          {"load_kg": 115}, fragment="不在该款资料", source="GD-CHAIR/fit")
    check("晴栈椅，我爸能坐吗？我哥90公斤，爸爸体重105公斤。", "answer",
          {"load_kg": 105}, fragment="在该椅标称", source="GD-CHAIR/fit")
    check("晴栈椅给我爸用。他体重220斤。能坐吗？", "answer", {"load_kg": 110},
          fragment="在该椅标称", source="GD-CHAIR/fit")
    check("晴栈椅，哥哥90公斤，爸爸也是90公斤。给我爸能用吗？", "answer",
          {"load_kg": 90}, source="GD-CHAIR/fit")
    check("晴栈椅，任铭90公斤，任铭能坐吗？", "answer", {"load_kg": 90}, source="GD-CHAIR/fit")
    check("桥汀鞋，我自己的脚长245毫米，选什么尺码？", "answer", {"foot_mm": 245},
          fragment="建议 40 码", source="GD-SHOES/fit")
    check("桥汀鞋，我脚长244.5毫米，选什么尺码？", "answer", {"foot_mm": 244.5},
          fragment="不在该款资料", source="GD-SHOES/fit")
    for q in [
        "昼岩电水壶迷你旅行版，客服说换了小内胆，能烧1.4升吗？",
        "这是新包装的澜梢声波牙刷，这批盒里还是两个刷头吗？",
        "我是去年买的晴栈升降椅儿童版，92公斤能坐吗？",
        "网上刚出的昼岩旅行电水壶，能烧1升吗？",
        "官网昼岩电水壶 Lite 能烧1.4升吗？",
        "晴栈升降椅星河版，100公斤能坐吗？",
        "看中晴栈升降椅2027款，100公斤能坐吗？",
        "我说的是澜梢声波牙刷第二代，盒里都有啥？",
        "晴栈升降椅Z99X的承重是110公斤吗？",
        "背面的编号是GD-CHAIR-XS，这把能坐92公斤吗？",
        "笔盒上写的批号变了，墨桥旋动铅笔能塞0.5毫米吗？",
    ]:
        check(q, "clarify", {}, ["product_id"])
    check("看中的不是常规的，我要儿童版，能坐90公斤吗？", "clarify", {}, ["product_id"],
          product_id="GD-CHAIR")
    check("昼岩电水壶能烧1.4升吗？", "answer", {"fill_ml": 1400},
          fragment="500–1500", source="GD-KETTLE/fit")
    check("我家澜梢声波牙刷盒里有啥？", "answer", {},
          fragment="刷头两个", source="GD-BRUSH/packing")

    with TemporaryDirectory() as stage:
        path = Path(stage) / "unseen-catalog.json"
        for revision, cap, inside in [("A", 72, False), ("B", 81, True)]:
            catalog = json.loads(DATA.read_text(encoding="utf-8"))
            base = next(row for row in catalog["products"] if row["id"] == "GD-CHAIR")
            variant = dict(base, id="NEW-FOLD-CHAIR", name=base["name"] + "旅行版",
                           packing="短气杆一支、折叠座面一件。")
            variant["fit"] = dict(base["fit"], rows=[[1, cap, "这个版本在记录内"]])
            catalog["products"].append(variant)
            catalog["version"] = "unseen-" + revision
            path.write_text(json.dumps(catalog, ensure_ascii=False), encoding="utf-8")
            engine = ProductGuidance(path)
            check("晴栈升降椅旅行版，我体重74公斤，能坐吗？", "answer", {"load_kg": 74},
                  fragment="这个版本在记录内" if inside else "不在该款资料", source="NEW-FOLD-CHAIR/fit")
            check("晴栈升降椅旅行版，盒里有啥？", "answer", {}, fragment="折叠座面",
                  source="NEW-FOLD-CHAIR/packing")
            check("晴栈升降椅，我体重74公斤，能坐吗？", "answer", {"load_kg": 74},
                  fragment="在该椅标称", source="GD-CHAIR/fit")
            check("晴栈升降椅旅行版新批次能坐74公斤吗？", "clarify", {}, ["product_id"])
            check("晴栈升降椅和晴栈升降椅旅行版，哪个承重高？", "clarify", {}, ["product_id"])
    print(json.dumps({"scope_checks_passed": len(checks), "scope_checks_total": len(checks),
                      "cold_catalog_revisions": 2}))


if __name__ == "__main__":
    main()
