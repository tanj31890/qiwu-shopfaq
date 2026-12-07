# 对话意图分类头

“我刚才问的是什么”和“你刚才怎么回答的”都提到上一轮，却分别指向顾客和客服的发言。报告的对话意图实验考查这个区别。商城先用本目录的中文编码器表示问句，再用课程训练得到的 `intent.json` 判定意图。对话原文由商城按账号和当前商品查询。

例如“你刚才怎么回答的”指向客服的上一条消息。分词配置决定输入如何编码，`model.safetensors` 提供编码器权重，`intent.json` 配合意图判别。在五类追问的对照中，可以沿“客服原答”一行查看两种分类方法对同一句话的判断。

## 加载编码器与复算分类参数

`config.json` 描述编码器结构，`vocab.txt`、`tokenizer.json` 及配套配置决定如何把问句切成词元。`MODEL-CARD.md` 说明基座来源。从仓库根目录执行 `python prepare_models.py` 获取权重，随后执行 `python reproduce.py dialogue --out dialogue-local.json`，可用训练问法重新拟合分类头。独立问法的预测见 `训练与实验/对话意图/实验`。

在 `intent.json` 中，先读 `labels` 了解输出类别及其顺序，再看 `center`、`weight`、`bias` 与 `scale`。重建时把 `--out` 指向单独的 JSON；商城继续读取此目录中的分类参数，实验输出可与它并排比较。

上一级：[商城使用的两个编码器](../README.md)。
