# 数据集

排序综合用于定位顾客问题对应的资料、订单或对话记录。本层保存数据集材料。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `receipt.json` | 数据处理回执。可查看 `development_groups`、`evaluations`、`groups`、`training`。 |

## 配置与使用

阅读样本可直接打开数据文件。完整排序训练使用 Linux 和单张 A100 80 GB。在仓库根目录安装 requirements-training.txt 中的依赖，运行 `python prepare_models.py`，再用 `python reproduce.py train --out runs/ranker` 训练；开发集选出的参数保存为 selected.pt。
