# 数据集

这里集中保存数据集的配套材料。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `cards.json` | 候选证据卡的正文，按样本中的证据编号查找。 |
| `descriptions.json` | 证据字段说明，与候选证据卡配合阅读。 |
| `dev.jsonl` | 开发划分，每行一条独立记录，用于训练期间的评估。 |
| `train.jsonl` | 训练划分，每行一条独立记录。 |

## 配置与使用

阅读样本可直接打开数据文件。完整排序训练使用 Linux 和单张 A100 80 GB。在仓库根目录安装 requirements-training.txt 中的依赖，运行 `python prepare_models.py`，再用 `python reproduce.py train --out runs/ranker` 训练；开发集选出的参数保存为 selected.pt。
