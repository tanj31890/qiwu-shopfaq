# 对话意图分类头

“我刚才问的是什么”和“你刚才怎么回答的”都提到上一轮，却分别指向顾客和客服的发言。报告的对话意图实验考查这个区别。商城先用本目录的中文编码器表示问句，再用课程训练得到的 `intent.json` 判定意图。对话原文由商城按账号和当前商品查询。

## 目录结构

| 文件或子目录 | 作用 |
| --- | --- |
| `config.json`、`MODEL-CARD.md` | 编码器结构配置与公开基座说明。 |
| `tokenizer.json`、`tokenizer_config.json`、`special_tokens_map.json`、`vocab.txt` | 分词器、分词配置、特殊词元和词表。 |
| `intent.json` | 课程意图头的类别、中心、权重与偏置，供商城判断对话操作。 |
| `README.md` | 本页，说明目录内容、使用入口与示例。 |

首次运行根目录的 `prepare_models.py` 后，本目录还会生成 `model.safetensors`，供商城加载中文编码器权重。

### 分类参数中的标签怎样对应操作

| 标签 | 顾客在寻找什么 | 训练问法数 |
| --- | --- | ---: |
| `recent` | 最近一条顾客发言 | 122 |
| `older` | 指定较早轮次的顾客发言 | 21 |
| `assistant` | 客服先前给出的回复 | 67 |
| `recheck` | 取回旧问题并重新核对 | 29 |
| `business` | 当前商品或订单的业务信息 | 65 |

这些数值来自 `intent.json` 的 `training_rows`。读取预测分数时，以同一文件的 `labels` 顺序对应类别；计算各类别表现时使用评测题组各自的题数。

## 加载编码器与复算分类参数

例如“你刚才怎么回答的”指向客服的上一条消息。分词配置决定输入如何编码，`model.safetensors` 提供编码器权重，`intent.json` 配合意图判别。在五类追问的对照中，可以沿“客服原答”一行查看两种分类方法对同一句话的判断。

`config.json` 描述编码器结构，`vocab.txt`、`tokenizer.json` 及配套配置决定如何把问句切成词元。`MODEL-CARD.md` 说明基座来源。从仓库根目录执行 `python prepare_models.py` 获取权重，随后执行 `python reproduce.py dialogue --out dialogue-local.json`，可用训练问法重新拟合分类头。独立问法的预测见 `训练与实验/对话意图/实验`。

在 `intent.json` 中，先读 `labels` 了解输出类别及其顺序，再看 `center`、`weight`、`bias` 与 `scale`。重建时把 `--out` 指向单独的 JSON；商城继续读取此目录中的分类参数，实验输出可与它并排比较。

## 从分类输出找到实际消息

`intent.json` 保存类别及分类参数。要看这些类别在自然问法上的表现，在实验目录的 `calibration-results.json` 中并读同一行的问句、标注与预测。随后从订单页复述同一句话，核对取回的是顾客发言还是客服答复。

上一级：[商城使用的两个编码器](../README.md)。
