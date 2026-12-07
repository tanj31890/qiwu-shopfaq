# BGE 证据排序模型

排序器把问题与一条候选资料拼成一对，逐对评分；商城再按分数选出能够支持回答的字段。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `config.json` | 模型结构或模块配置，具体参数保存在文件中。 |
| `sentencepiece.bpe.model` | 排序模型使用的 SentencePiece 分词模型。 |
| `special_tokens_map.json` | 输入序列中特殊词元的名称映射。 |
| `tokenizer.json` | 分词器词表与处理规则。 |
| `tokenizer_config.json` | 分词器加载配置。 |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
