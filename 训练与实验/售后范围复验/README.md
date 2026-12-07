# 售后咨询的证据范围

顾客在售后页既可能问商品规格，也可能问当前订单能否退换。两种回答所需的证据范围不同。本实验固定编码器、训练材料和独立盲测题，考查系统能否选对取证范围。它补充了报告中的商城接口实验，可用于解释回答流程中的分流环节。

## 目录结构

| 文件或子目录 | 作用 |
| --- | --- |
| `modules/` | 售后取证范围与意图识别的训练实现及配套材料。 |
| `encoder.json`、`environment.json` | 分别指定编码器和复现实验的软件环境。 |
| `after_scope_reproduce.py`、`reference-report.json` | 训练与盲测入口，以及可逐题对读的参考预测和汇总。 |
| `file-manifest.json` | 复现程序读取的材料清单。 |
| `README.md` | 本页，说明目录内容、使用入口与示例。 |

### 范围分类和售后办理的输出

盲测的一条记录同时保留顾客文本、标注类别和模型给出的范围分数。要判断模型是否把耳机退货问题送到正确入口，可查 `cases` 中的 `label` 与 `model`；要查看具体订单获准退换的状态，则需回到商城的申请记录。

## 题组、环境与参考结果

选一条售后问法时，先确认它涉及当前订单、已选商品还是其他订单。再结合 `reference-report.json` 阅读同类样本的结果。`environment.json` 记录运行环境，`after_scope_reproduce.py` 是重新计算的入口。

`modules/问答模型/` 提供训练程序、语料和分类参数；`encoder.json` 指定中文编码器，`environment.json` 给出参考 CPU 环境及依赖。`reference-report.json` 保存参考成绩，`file-manifest.json` 由复现程序读取。

## 配置编码器并运行盲测

先在仓库根目录运行 `python prepare_models.py`。按 `environment.json` 准备 Python 3.12 CPU 环境，在本目录运行：

```sh
python after_scope_reproduce.py run --encoder ../../商城系统/models/bge-small-zh-dialogue
```

程序离线训练并评估 160 条盲测题。查看 `reproduction-result.json` 中的 `metrics_match` 可了解两次运行是否得到相同指标；逐题类别和范围分数在 `reference-report.json`。

读 `reference-report.json` 时先看 `count` 确认题数，再从 `cases` 选一道有代表性的题。汇总中的 `baseline` 和 `model` 给出两种设置，`scope_threshold` 和 `type_thresholds` 分别记录范围判断及类别判断的阈值。这样能把一次取证选择和整组结果联系起来。

## 读一条退货资格预测

参考结果里，“拆封试了两分钟的降噪耳机还能走七天退吗”标注为 `eligibility`。在这条记录中，`scope_score` 约为 0.975，`model` 也选择了资格判断。该实验测量的是问题应进入哪个处理范围；具体商品能否退，还要结合当前订单与适用条件。

## 换环境时保留哪份输入

在 `environment.json` 中查看参考 CPU 软件环境，在 `encoder.json` 中查看编码器配置；运行命令的 `--encoder` 应指向本地相应模型目录。运行结束后，可以用参考结果中同一句售后问法，对读范围分数、预测类别和标签。

上一级：[如何从训练材料读到报告结论](../README.md)。
