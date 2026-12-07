# 简易购物自动问答系统 · 实验图表

本目录保存报告使用的八幅 PDF、逐题结果、题目面板及生成脚本。读图时可以先看模型找到的字段是否正确，再看这份资料是否使顾客得到正确答复。

| 报告内容 | 观测单位与比较口径 | 数据与图 |
| --- | --- | --- |
| 证据排序与读取 | 同一订单行中的候选字段、注意力与字段得分 | 模型结构（`01-问答模型结构.pdf`） · 模型观测（`P01-字段分数.json`） |
| 成交问答 | 固定问题和订单，比较冻结与微调模型的逐题回答 | 分题型比较（`02-分题型消融.pdf`） · 覆盖、验证与商品泛化（`端到端同题结果.json`） · 原订单与迁移订单（`新增问答配对.json`） |
| 跨商品问法与耗时 | 商品全称和指代问法共享成交规格；接口耗时按同题配对 | 商品与耗时（`03-商品泛化与回答耗时.pdf`） · 全称（`全字段核查结果.json`） · 指代（`选中商品全字段复测.json`） · 跨商品问法（`新增商品问答结果.json`） |
| 排序语料 | 每组有一个问题和多条候选，按来源、对话轮数及候选数统计 | 训练与开发分布（`04-排序语料结构.pdf`） · [训练数据说明](../../数据说明.md) |
| 对话意图 | 五类意图共用同一编码器，比较训练问法和独立问法下的类别分数 | 训练与复测（`05-当前模型意图分布.pdf`） · 非训练问法（`05-非训练问法复测.pdf`） · 逐条预测（`意图原型同题对照.json`） |
| 相同候选上的字段排序 | 比较词法匹配、双编码器、冻结及微调交叉编码器的名次 | 模型对照（`06-独立模型同题排序.pdf`） · 排序预测（`同题排序结果.json`） · 成交规格（`成交规格排序补测.json`） · 四路比较（`优势与未见四路排序补测.json`） |
| 扩展实验 | 461 道字段排序、215 种商品的规格问答、1,113 条包装问法分别统计 | 扩展比较（`07-扩展样本同题比较.pdf`） · 字段（`公共字段全量排序.json`） · 规格（`商城目录规格问答配对.json`） · 包装（`包装语义全开发集.json`） · 汇总（`扩展评测汇总.json`） |

[图注](图注.md)说明每幅图中颜色、计数和分母的含义。[课程报告复现](../课程报告复现/README.md)给出按题源和轮数分层的统计方法、完整查询与仅使用当前问题的配对推理，以及 A100 训练和恢复命令。

## 从逐题结果生成报告插图

在仓库根目录运行。制图使用 Windows 字体目录中的微软雅黑、等线、楷体和数学标注所用的西文字体。PDF 内已嵌入字体，可直接插入文稿。脚本读取本目录的逐题 JSON 和仓库内的训练数据，重新生成同名图、汇总结果及总览。

```sh
python -m pip install -r requirements-windows-cpu.txt
python -m pip install matplotlib==3.10.8 PyMuPDF==2.2
python -X utf8 "训练与实验/报告图表/绘图.py" --compact
```

## 用模型重新预测

先按[运行说明](../../README.md)安装商城依赖并执行 `python prepare_models.py`。以下命令从仓库根目录执行，生成本次推理的 JSON。各脚本默认使用 CPU；重新计时宜依次运行，各实验的线程设置可在逐题结果中查看。

```sh
python -X utf8 "训练与实验/报告图表/复跑公共字段全量排序.py" --output field-results.json
python -X utf8 "训练与实验/报告图表/复跑商城目录规格问答.py" --output catalogue-results.json
python -X utf8 "训练与实验/报告图表/复跑意图原型对照.py" --output intent-results.json
python -X utf8 "训练与实验/报告图表/复跑成交问答.py" --output purchased-results.json
python -X utf8 "训练与实验/报告图表/复跑新增成交问答.py" --output transfer-results.json
python -X utf8 "训练与实验/报告图表/复跑包装语义全开发集.py"
```

包装实验直接写入本目录的 `包装语义全开发集.json`。端到端回放在临时目录建立顾客与订单，分别用冻结模型和课程 LoRA 回答相同问题。耗时单位为毫秒；更换 CPU 或同时运行其他推理任务会改变耗时。字段排名、回答类别、拒答和澄清可按题号与已发布结果配对比较。

### 按图选择推理入口

以下路径相对于本目录。在此目录运行时，使用已装好商城依赖的 Python 解释器。模型和题目路径按脚本位置解析。

| 要复现的比较 | 命令 | 对应输入 |
| --- | --- | --- |
| 同一款饼干的配料字段得分及模型内部观测 | `python 复算字段分数.py` | 同一订单行的字段候选、公开基座和商城适配器 |
| 跨商品口语问法 | `python 复跑新增商品问答.py --output product-results.json` | 商品题面与期望字段（`新增商品问答面板.tsv`） |
| 商品全称与“这件商品” | 先运行 `python 复跑新增商品问答.py --explicit-fields --output named.json`，再加 `--omit-product-name` 并将输出改为 `pronoun.json` | 两次使用相同的 54 个成交规格字段 |
| 目标字段与成交规格排序 | `python 独立排序对照.py --out rank.json`、`python 复跑成交规格排序.py --output purchase-rank.json` | 同一题目的候选资料与金标准字段 |
| 已有商品家族与新商品家族 | `python 复跑优势与未见排序.py --output paired-rank.json`、`python 复跑优势与未见四路排序.py --output four-rank.json` | 后者从本目录随附的固定配对结果读取题面，加入 BM25 和双编码器 |
| 意图分类的训练问法与非训练问法 | `python 复算意图分差.py`、`python 复跑对话意图.py` | 功能问法（`意图功能用例.tsv`）、场景问法（`意图模拟压力面板.tsv`）及中文编码器 |

统计图与训练的运行环境可分开安装。在仅需阅读结果的设备上，直接打开本目录的 PDF 即可。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `01-问答模型结构.pdf` | 报告插图，可直接排入正文。 |
| `02-分题型消融.pdf` | 报告插图，可直接排入正文。 |
| `03-商品泛化与回答耗时.pdf` | 报告插图，可直接排入正文。 |
| `04-排序语料结构.pdf` | 报告插图，可直接排入正文。 |
| `05-当前模型意图分布.pdf` | 报告插图，可直接排入正文。 |
| `05-非训练问法复测.pdf` | 报告插图，可直接排入正文。 |
| `06-独立模型同题排序.pdf` | 报告插图，可直接排入正文。 |
| `07-扩展样本同题比较.pdf` | 报告插图，可直接排入正文。 |
| `P01-字段分数.json` | P01字段分数记录。可查看 `case`、`fields`、`question`、`edition`。 |
| `优势与未见四路排序补测.json` | 优势与未见四路排序补测记录。可查看 `device`、`threads`、`protocol`、`panels`。 |
| `优势与未见排序补测.json` | 优势与未见排序补测记录。可查看 `device`、`threads`、`protocol`、`panels`。 |
| `全字段核查结果.json` | 全字段核查结果记录。可查看 `complete`、`device`、`torch_threads`、`checkout_commit`。 |
| `公共字段全量排序.json` | 公共字段全量排序记录。可查看 `device`、`threads`、`training_overlap`、`panels`。 |
| `包装语义全开发集.json` | 包装语义全开发集记录。可查看 `excluded`、`rows`、`training_rows`。 |
| `同题排序结果.json` | 同题排序结果记录。可查看 `rows`、`summary`、`seal`、`official_rank_differences`。 |
| `商城目录规格问答配对.json` | 商城目录规格问答配对记录。可查看 `complete`、`device`、`torch_threads`、`transport`。 |
| `图注.md` | 报告各图的比较对象、面板顺序、计数单位与读图方法。 |
| `复算字段分数.py` | 复算字段分数的 Python 实现。 可从 `attention_labels` 读取具体处理过程。 |
| `复算意图分差.py` | 在本地发布模型上计算图 6 中的两组意图分差。 |
| `复跑优势与未见四路排序.py` | Add BM25 and frozen BGE-small to the two existing CPU reranker panels. |
| `复跑优势与未见排序.py` | Recompute the evidenced field ranks on both fixed panels with the deployed LoRA. |
| `复跑公共字段全量排序.py` | Re-evaluate fixed course field panels on the deployed BGE and LoRA checkpoints. |
| `复跑包装语义全开发集.py` | Replay the released package-semantic development splits with and without neural parsing. |
| `复跑商城目录规格问答.py` | Retest one sourced specification per eligible category in the released retail catalogue. |
| `复跑对话意图.py` | Score the released five-way intent head on training and regression texts. |
| `复跑意图原型对照.py` | Compare cosine class prototypes and the shipped intent head on identical CPU embeddings. |
| `复跑成交规格排序.py` | CPU ranking replay for the two frozen retail purchased-product panels. |
| `复跑成交问答.py` | Replay the sealed purchased-item panels in base and released LoRA modes. |
| `复跑新增商品问答.py` | Replay 26 frozen purchased-product questions with the released answer component. |
| `复跑新增成交问答.py` | Replay the 40 impact and 24 transfer questions in both released CPU modes. |
| `意图分布图.py` | Render training and retrospective intent diagnostics in the same layout. |
| `意图功能用例.tsv` | 按制表符分列。主要列为 `label`、`question`、`source`。 |
| `意图原型同题对照.json` | 意图原型同题对照记录。可查看 `labels`、`train_counts`、`protocol`、`summary`。 |
| `意图商品分差.json` | 意图商品分差记录。可查看 `labels`、`rows`。 |
| `意图复测分差.json` | 意图复测分差记录。可查看 `labels`、`rows`、`excluded_training_overlap`。 |
| `意图模拟压力面板.tsv` | 按制表符分列。 |
| `意图训练分差.json` | 意图训练分差记录。可查看 `labels`、`rows`。 |
| `成交规格排序补测.json` | 成交规格排序补测记录。可查看 `protocol`、`ranker_settings`、`inputs`、`excluded`。 |
| `扩展评测制图.py` | Compose the three extended evaluations at their own denominators. |
| `扩展评测汇总.json` | 扩展评测汇总记录。可查看 `field_ranking`、`catalogue`、`packaging`。 |
| `排序语料补充核验.json` | 排序语料补充核验记录。可查看 `multi_turn`、`independent_evaluation`。 |
| `收紧图版.py` | Join the vector artwork across verified blank gutters without scaling it. |
| `新增商品问答结果.json` | 新增商品问答结果记录。可查看 `complete`、`device`、`torch_threads`、`checkout_commit`。 |
| `新增商品问答面板.tsv` | 按制表符分列。 |
| `新增问答配对.json` | 新增问答配对记录。可查看 `complete`、`device`、`torch_threads`、`parallel_arms`。 |
| `方法图.py` | 已购商品字段问答的方法图；图内观测均来自同一订单行和已发布权重。 |
| `独立排序对照.py` | CPU comparison of four rankers on the sealed targeted field queries. |
| `独立模型制图.py` | 绘制单页正文组合图，字段排序与端到端回答分别取自各自的配对试验。 |
| `端到端同题结果.json` | 端到端同题结果记录。可查看 `complete`、`device`、`torch_threads`、`parallel_panels`。 |
| `绘图.py` | 绘图的 Python 实现。 可从 `tidy`、`label` 读取具体处理过程。 |
| `语料组合图.py` | 语料组合图的 Python 实现。 可从 `normalized_turns`、`character_count` 读取具体处理过程。 |
| `选中商品全字段复测.json` | 选中商品全字段复测记录。可查看 `complete`、`device`、`torch_threads`、`checkout_commit`。 |
| `问答配对制图.py` | 已购商品同题回答比较；面积显示基座和 LoRA 对同一问题的配对结果。 |
