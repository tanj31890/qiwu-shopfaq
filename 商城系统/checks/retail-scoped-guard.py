"""Verify corroborated model suggestions and keep explicit scope boundaries."""

import os
from pathlib import Path
import sys
from unittest.mock import patch


WORK = Path(__file__).resolve().parents[1] / "work"
sys.path[:0] = [str(WORK / "v169-model"), str(WORK / "v169-recovery")]
import field_suggestions as model
from retail_document_scope import scoped_retail_field, unavailable_topic


def source(category, fields):
    return dict(id="SKU", status="active", product="当前选中商品", condition="当前规格",
                category=category, store={"source_url": "https://example.test/"}, fields=fields,
                roles={field: (field, field, field) for field in fields})


def verify_scope():
    fixtures = (
        ("电脑外设", ["键盘布局"], "相对全尺寸键盘，这套百分比是什么？", "键盘布局"),
        ("电脑外设", ["键盘布局"], "全尺寸的那款从左到右有几厘米？", None),
        ("电脑外设", ["连接方式"], "蓝牙同时能配对几台主机？", None),
        ("电脑外设", ["连接方式"], "主机只有一个插口，还能用哪些办法连接？", "连接方式"),
        ("日常袜", ["纤维标示"], "这双袜子的纱线是用哪一种毛织的？", "纤维标示"),
        ("日常袜", ["纤维标示"], "这个纱线用什么纤维，我是想看羊毛的占比。", None),
        ("手链", ["镶石"], "排在环边的小石头，品牌写它属于哪一类？", "镶石"),
        ("手链", ["镶石"], "排在环边的小石头是什么材质，另外想知道有多少克拉。", None),
        ("绘画文具", ["纸面设计"], "印好的图看到了，背面那一张可以自己画吗？", "纸面设计"),
        ("绘画文具", ["纸面设计"], "画完以后背面会不会透墨？", None),
        ("女士鞋靴", ["靴筒高度"], "这个鞋帮从鞋面上来到开口，标的多少厘米？", "靴筒高度"),
        ("女士鞋靴", ["靴筒高度"], "靴帮到开口，里面绕一周的围度多少厘米？", None),
        ("女士鞋靴", ["靴筒高度"], "另一款鞋的靴筒高度是多少厘米？", None),
    )
    for category, fields, question, expected in fixtures:
        row = source(category, {field: {"value": "35 毫米", "unit": "code"} for field in fields})
        assert scoped_retail_field([row], question, fields) == expected, (question, expected)
        # The scope must never use a role on a different selected document.
        assert scoped_retail_field([row, row], question, fields) is None

    row = source("家居收纳", {"单钩承重": {"value": "5 磅", "unit": "code"}})
    question = "所有挂钩一起使用，商品说明有写整架总承重吗？"
    assert "未给出整架" in unavailable_topic([row], question, row["fields"])
    assert unavailable_topic([row], "只用单个钩，牌子上标了几斤？", row["fields"]) is None
    row["fields"]["总承重"] = {"value": "25 磅", "unit": "code"}
    assert unavailable_topic([row], question, row["fields"]) is None


def verify_model():
    catalogue = [source("电脑外设", {"键盘布局": {}, "连接方式": {}})]
    body = dict(product="当前选中商品", condition="当前规格", question="相对全尺寸键盘，这套百分比是什么？")
    scores = {"键盘布局": -3.2, "连接方式": -5.0}

    def rank(fields, *args, **kwargs):
        return [scores[field] for field in fields]

    with patch.dict(os.environ, {model.BASE_ENV: "isolated-test"}), patch.object(model, "_failed", False), \
            patch.object(model, "_preparing", False), patch.object(model, "_ranker", rank):
        def ask(scoped_field=None):
            return model.suggest(catalogue, body, acceptance=(-2.0, 3.0), scoped_field=scoped_field)

        assert ask()["mode"] == "directory"
        assert ask("键盘布局") == {"mode": "model", "fields": ["键盘布局", "连接方式"]}
        assert ask("连接方式")["mode"] == "directory"
        scores.update({"键盘布局": -3.2, "连接方式": -3.35})
        assert ask("键盘布局")["mode"] == "directory"
        scores.update({"键盘布局": -5.1, "连接方式": -8.6})
        assert ask("键盘布局")["mode"] == "directory"
        scores.update({"键盘布局": -1.1, "连接方式": -5.0})
        assert ask("连接方式")["mode"] == "model"


if __name__ == "__main__":
    verify_scope()
    verify_model()
    print("Retail scope, hard negatives, and v169 corroboration controls passed")
