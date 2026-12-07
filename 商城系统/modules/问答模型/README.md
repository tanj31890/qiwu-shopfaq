# 从提问到可核对的回答

对“你刚才说的是什么”，需要先确定顾客要回看哪一方的发言；对“这盒里有几袋”，则需要在当前规格的候选资料中找到包装件数。这里的模型与读取程序分别处理请求类型、候选字段和最终答复。

## 目录结构

| 文件或子目录 | 作用 |
| --- | --- |
| [field-ranker/](field-ranker/README.md)、[order-evidence/](order-evidence/README.md) | 前者选择可能回答问题的字段，后者在所选订单行读取事实并组织答复。 |
| `catalogue-conditional-clarification/`、`catalogue-native-http/`、`catalogue-native-request-profile/`、`selection-catalogue-selection/` | 目录问法、条件澄清、请求信息与选定商品的处理。 |
| `context-routing/`、`context-state-http/`、`dialogue-state/`、`conversation-after-sales/` | 跟踪当前上下文、对话状态与售后会话。 |
| `intent-routing/`、`routing-semantic/`、`language-api/`、`spans-model-http/` | 意图与语义路由、语言接口和片段模型的接口材料。 |
| `evidence-verified-scope/`、`grounded-answers/`、`grounded-generalization/`、`fallback-state-http/`、`public-fallback/` | 取证范围、有据回复和资料不足时的处理。 |
| `logistics-rank/`、`logistics-state-http/`、`workflow-sim-flow/`、`simulation-sim-combined/`、`simulation-sim-e2e/` | 物流查询与状态、业务流程及端到端场景材料。 |
| `order-blind.jsonl` | 逐行保存的订单盲测题。 |
| `README.md` | 本页，说明目录内容、使用入口与示例。 |

### 候选排名与实际回复怎样配对

字段排序实验保存问题、正确字段和各方法给出的名次；商城回放还保存订单号、商品行以及 `product_answer`。用前者检查是否理解了“问哪项”，用后者检查该字段的实际取值和单位。单独看回复里的数字，无法区分每盒数量与整单数量。

## 从候选名次到成交资料

同一咖啡机的“能做几种饮品”和“能做哪些饮品”共享商品和话题，正确字段却分别是数量和菜单。先在候选列表中找到两项，再沿订单行读取对应值，便能看清字段排序在回答中的作用。

[字段排序与置信度](field-ranker/README.md)中的 `field_suggestions.py` 对顾客问句与候选资料评分。报告用首位命中衡量这一步。排序确定可能的字段后，商城还要检查资料能否支持回答，再从成交商品或订单中取得实际值。`order-evidence/` 衔接这个过程，接口实验核对顾客最终拿到的答复。

在仓库根目录运行 `python prepare_models.py` 后，可用 `python 训练与实验/课程报告复现/rescore_context.py --threads 6 --out context-local.json` 比较同一候选集在加入前文前后的顺序。若要理解排在首位的字段如何变成顾客看到的数量、单位或原话，阅读[已购商品的证据读取](order-evidence/README.md)。

想只观察字段选择时，可以从仓库根目录运行 `python 训练与实验/课程报告复现/stratify.py --out field-summary-local.json`，读取随附预测的 `pooled` 和 `turns`。要观察模型现场对一句追问打分，则准备权重后运行同目录的 `rescore_context.py --out context-local.json`。

## 同一句问题在两层如何判断

例如询问椅子的宽度，字段排序回答“座面前宽和整椅外宽中，哪一项更符合问句”；证据读取回答“当前成交规格把这项宽度记为多少”。复现前者要固定候选及标注，复现后者还要固定规格、订单行和可用资料。

上一级：[商城问答的实现](../README.md)。
