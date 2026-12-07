# 从提问到可核对的回答

对“你刚才说的是什么”，需要先确定顾客要回看哪一方的发言；对“这盒里有几袋”，则需要在当前规格的候选资料中找到包装件数。这里的模型与读取程序分别处理请求类型、候选字段和最终答复。

同一咖啡机的“能做几种饮品”和“能做哪些饮品”共享商品和话题，正确字段却分别是数量和菜单。先在候选列表中找到两项，再沿订单行读取对应值，便能看清字段排序在回答中的作用。

## 从候选名次到成交资料

[字段排序与置信度](field-ranker/README.md)中的 `field_suggestions.py` 对顾客问句与候选资料评分。报告用首位命中衡量这一步。排序确定可能的字段后，商城还要检查资料能否支持回答，再从成交商品或订单中取得实际值。`order-evidence/` 衔接这个过程，接口实验核对顾客最终拿到的答复。

在仓库根目录运行 `python prepare_models.py` 后，可用 `python 训练与实验/课程报告复现/rescore_context.py --threads 6 --out context-local.json` 比较同一候选集在加入前文前后的顺序。若要理解排在首位的字段如何变成顾客看到的数量、单位或原话，阅读[已购商品的证据读取](order-evidence/README.md)。

想只观察字段选择时，可以从仓库根目录运行 `python 训练与实验/课程报告复现/stratify.py --out field-summary-local.json`，读取随附预测的 `pooled` 和 `turns`。要观察模型现场对一句追问打分，则准备权重后运行同目录的 `rescore_context.py --out context-local.json`。

上一级：[商城问答的实现](../README.md)。
