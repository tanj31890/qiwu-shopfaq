# ShopFAQ v141 结构化监督数据

本目录用于本地验证训练接口及训练小样。买家话轮来自已有编写用例或新合成反事实，产品资料均指向已归档厂商原件。真实买家对话数为 0。

| 文件 | 子问 | 对照组 | 原件 | 发布方 |
|---|---:|---:|---:|---|
| train.jsonl | 76 | 26 | 5 | Brother、Canon、Makita |
| dev.jsonl | 27 | 10 | 1 | TP-Link |
| test.jsonl | 18 | 6 | 1 | Humanscale |
| train-synthetic.jsonl | 54 | 13 | 4 | Brother、Canon、Makita |

前三个文件在发布方、商品家族、原件 SHA-256、对照组及规范化完整话轮上均无交集。旧 Sony、Cisco、Steelcase 46 条全部排除，删除与 4B/9B 冻结面板话轮重叠的 10 条同组记录，再排除 6 条跨发布方记录。De’Longhi、Haworth、Osprey 三品牌也完全隔离。合成文件只复用训练原件，建议低权重独立加载并保留有无合成数据的消融。

Humanscale 是本轮拟合留出的已有资料家族和话术。全新独立原件或独立作者话术的封存验收规模仍为 0。独立评审应从额外原件编写自然话轮并冻结预期动作、引文和条件，解封前固定模型、阈值和 HTTP 评分口径。

## 监督字段

每行给出子问 ID、对照组、原话、问题跨度、发布方、家族、原件哈希及候选。候选均有真实 PUBLIC 引用和线上同版六行描述。supervised:false 表示未审候选，训练及评分须屏蔽。经确认的 unknown 表示条件未定或明确撤回。no_evidence 表示该候选原件不支持当前口径。候选顺序按行和引用哈希排列。

| 监督标签 | support | conflict | unknown | no_evidence |
|---|---:|---:|---:|---:|
| train | 44 | 5 | 7 | 7 |
| dev | 17 | 1 | 3 | 3 |
| test | 11 | 1 | 2 | 2 |
| train-synthetic | 26 | 26 | 52 | 4 |

带 -spans 的文件独立保留每条原话的本地坐标和状态目标。候选训练以 turns、可选 focus 和候选 text 作为输入，追溯字段与标签用于分桶和监督。合成组固定末问，分别明确选 A、改选 B、未定和撤回。另有两条 Canon 只留存储卡且不装电池的无证案例。54 条变体来自 13 个模板组。

运行 python -B work/v141-data/build.py 复现。脚本依赖 v141 HTTP 共享的候选描述渲染器，需要支持 str.removeprefix 的 Python。回执记录输入输出哈希和七份实际读取的厂商原件。

## 开发集近邻竞争

dev-contrast.jsonl 另含 11 组、22 条新编开发问题，每一条都有人可回读的同型号真源与一个冲突候选。包括 3 组同字段异条件的竞争。与原开发集合并后共 49 条，39 条有确证可答，22 条可计算有已审竞争的排序指标。候选来源与原开发集共用一份 TP-Link 原件。生成脚本 dev_contrast.py，回执 dev-contrast-receipt.json，原文值和来源位置仅出现在 dev-contrast-audit.jsonl。
