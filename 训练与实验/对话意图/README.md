# 对话意图

顾客回看自己的问题、回看客服答复和发起新咨询时，需要读取不同内容。这里训练区分这些意图的分类头。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `实验/` | 实验。包含 9 个 JSON 文件。 |
| `初轮意图头.json` | 初轮意图头记录。可查看 `labels`、`center`、`weight`、`bias`。 |
| `续训意图分类.py` | 续训意图分类的 Python 实现。 可从 `passed`、`report` 读取具体处理过程。 |
| `角色训练起点.json` | 角色训练起点记录。可查看 `labels`、`center`、`weight`、`bias`。 |
| `训练意图分类.py` | 在随包的中文编码器上重建售后问句的五类意图分类头。 |
| `训练角色区分.py` | Fit speaker contrasts while retaining how the dialogue head handles other questions. |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，运行 `python prepare_models.py`，再运行 `python reproduce.py dialogue --out dialogue-local.json`。脚本重新拟合分类头，可与商城使用的 intent.json 对照。
