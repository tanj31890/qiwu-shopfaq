# 中文对话编码器

顾客说“我刚问什么”和“你刚怎么答的”时，系统用同一中文编码器提取句子表示，再由分类头确定要读取哪一方的发言。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `config.json` | 模型结构或模块配置，具体参数保存在文件中。 |
| `intent.json` | 商城识别五类对话意图所用的分类头及编码器配置。 |
| `MODEL-CARD.md` | 中文编码器与意图分类头的分工、复现命令及上游模型卡。 |
| `special_tokens_map.json` | 输入序列中特殊词元的名称映射。 |
| `tokenizer.json` | 分词器词表与处理规则。 |
| `tokenizer_config.json` | 分词器加载配置。 |
| `vocab.txt` | 按词元编号排列的中文编码器词表。 |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，运行 `python prepare_models.py`，再运行 `python reproduce.py dialogue --out dialogue-local.json`。脚本重新拟合分类头，可与商城使用的 intent.json 对照。
