# 问答模型

这里按职责组织问答模型，便于从商城操作找到实现。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `catalogue-conditional-clarification/` | 商品目录条件澄清。包含 1 个 JSON 文件、1 个 PY 文件。 |
| `catalogue-native-http/` | 商品目录原始接口响应。包含 2 个 PY 文件。 |
| `catalogue-native-request-profile/` | 商品目录原始请求属性。包含 1 个 PY 文件。 |
| `context-routing/` | 上下文分流。包含 6 个 PY 文件、1 个 LOG 文件。 |
| `context-state-http/` | 上下文状态接口响应。包含 8 个 PY 文件、1 个 JSON 文件。 |
| `conversation-after-sales/` | 对话售后售后。包含 4 个 PY 文件、1 个 JSON 文件。 |
| `dialogue-state/` | 对话状态。包含 3 个 PY 文件。 |
| `evidence-verified-scope/` | 证据已核实范围。包含 1 个 PY 文件。 |
| `fallback-state-http/` | 回退状态接口响应。包含 6 个 PY 文件。 |
| `field-ranker/` | 把顾客的问句分别与候选字段配对、评分，再选择用于回答的字段。 |
| `grounded-answers/` | 有据答复。包含 4 个 PY 文件。 |
| `grounded-generalization/` | 有据泛化。包含 4 个 PY 文件、1 个 JSON 文件。 |
| `intent-routing/` | 意图分流。包含 2 个 PY 文件。 |
| `language-api/` | 语言接口。包含 3 个 PY 文件。 |
| `logistics-rank/` | 物流排名。包含 7 个 PY 文件、2 个 LOG 文件。 |
| `logistics-state-http/` | 物流状态接口响应。包含 8 个 PY 文件。 |
| `order-evidence/` | 将所选商品、成交规格和当前订单行关联起来。核对数量时，订单购买件数与每包内含件数分别取自订单和包装资料。 |
| `public-fallback/` | 公开回退。包含 3 个 PY 文件、1 个 LOG 文件。 |
| `routing-semantic/` | 分流语义。按交叉12000等内容分目录查看。 |
| `selection-catalogue-selection/` | 选择商品目录选择。包含 3 个 PY 文件。 |
| `simulation-sim-combined/` | 场景场景联合。包含 1 个 PY 文件。 |
| `simulation-sim-e2e/` | 场景场景端到端。包含 2 个 JSON 文件、1 个 PY 文件。 |
| `spans-model-http/` | 文本片段模型接口响应。包含 5 个 PY 文件。 |
| `workflow-sim-flow/` | 流程场景流程。包含 2 个 PY 文件、1 个 JSON 文件。 |
| `order-blind.jsonl` | 订单盲测记录。可查看 `id`、`buyer`、`order_id`、`line_id`。 |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
