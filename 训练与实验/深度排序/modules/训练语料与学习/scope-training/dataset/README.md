# 数据集

范围训练用于组织训练输入并学习问法与证据的对应关系。本层保存数据集材料。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `cards.json` | 候选证据卡的正文，按样本中的证据编号查找。 |
| `descriptions.json` | 证据字段说明，与候选证据卡配合阅读。 |
| `dev.jsonl` | 开发划分，每行一条独立记录，用于训练期间的评估。 |
| `receipt.json` | 数据处理回执。可查看 `companion_families`、`companion_rows`、`companion_rows_in_fitting`、`files`。 |
| `train.jsonl` | 训练划分，每行一条独立记录。 |

## 配置与使用

阅读样本可直接打开数据文件。完整排序训练使用 Linux 和单张 A100 80 GB。在仓库根目录安装 requirements-training.txt 中的依赖，运行 `python prepare_models.py`，再用 `python reproduce.py train --out runs/ranker` 训练；开发集选出的参数保存为 selected.pt。
