# 包装问答独立盲测

18 题共三组，每组 6 题。包装数量要求答对所选商品行、资料字段、数量和单位。成交资料未列明随附物品时，必须提到顾客所问的物品并说明资料缺失。对照题核对已购数量或售后查询入口。所有题只计首次回答，使用两个示例顾客的账号。三组结果分别反映包装数量、资料缺项和普通订单查询中的回答表现。

## 目录结构

| 文件或子目录 | 作用 |
| --- | --- |
| `panel.tsv`、`baseline.json` | 固定问题面板和参考商城逐题回复，可按题号对照。 |
| `evaluate.py` | 发起询问、判定单题、汇总成绩或比较两组输出。 |
| `purchased-model-coverage.py`、`purchased-model-impact.py` | 已购商品覆盖与模型影响评估的配套逻辑。 |
| `README.md` | 本页，说明目录内容、使用入口与示例。 |

### 读懂题面中的一行

`panel.tsv` 的六列依次是题组、订单号、商品行、问句、目标字段和回答所需词语。以 KB01 为例，目标字段是“每盒独立袋数”，所需词语是“6袋”。在回执中把 `case.field` 与 `response.product_answer.field` 对读，就能解释为什么这个数回答的是包装而非购买数量。

## 用同一组问题回放商城

在本目录运行以下命令。将端口改为使用 `--demo-login` 和独立状态目录启动的候选实例端口，等待模型就绪后执行。

```powershell
python -B -X utf8 evaluate.py http://127.0.0.1:8903 --output candidate.json
python -B -X utf8 evaluate.py --compare baseline.json candidate.json --output comparison.json
```

第一条命令在终端打印汇总，将顾客问句与实际回复写入 `candidate.json`。第二条命令按同一组题目比较两次回答，逐题结果保存在 `comparison.json`。

## 题目与结果怎样对应

报告的包装解析实验按问法检查类型、对象和单位；本目录把包装问题放回已购商品，用 `panel.tsv` 固定问题，从商城接口读取实际回答。`evaluate.py` 负责执行和比较，配套的 `purchased-model-coverage.py` 提供已购商品评测逻辑。阅读 `baseline.json` 和本机结果时，应逐题核对同一顾客与同一成交规格。

要定位两次回放的差别，可先读结果的 `summary` 找到变化的题组，再到 `rows` 查看实际答复。`model_status_before` 和 `model_status_after` 记录回放前后的模型状态，便于把运行配置与这批答复联系起来。

**如何读面板里的目标字段。** 普通字段名表示要从所选商品读取该字段。`-` 表示成交资料没有公布所问的随附内容；回复应说明缺少哪项信息。`@` 开头的目标表示订单服务意图，判定时看意图或所选商品行的服务计划。题面里的目标类型决定该读回执的哪一部分。

## 把一次正确回复追到成交规格

在 `baseline.json` 的 `rows` 中找 `KB01`。题目问订单 CO-1101 的饼干盒里有多少小袋，`case.field` 指定“每盒独立袋数”。回复的 `response.scope` 定位到商品行 L1，`product_answer` 位于 `response` 中，给出“6袋”及对应规格的资料出处。这样能分清单盒袋数与订单购买盒数。

## 题面、回复和比较文件

`panel.tsv` 固定要问的问题。`evaluate.py` 中的 `grade` 判定单条答复，`summarize` 汇总同一轮，`compare` 对齐两轮结果。若某道题的汇总发生变化，先回到同一题号的原始回复，再看是商品行、字段、数量还是单位改变。

上一级：[从模型预测到顾客操作](../README.md)。
