# 记忆拟合

订单证据用于定位顾客问题对应的资料、订单或对话记录。本层保存记忆拟合材料。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `cards.json` | 候选证据卡的正文，按样本中的证据编号查找。 |
| `descriptions.json` | 证据字段说明，与候选证据卡配合阅读。 |
| `dev.jsonl` | 开发划分，每行一条独立记录，用于训练期间的评估。 |
| `receipt.json` | 数据处理回执。可查看 `authorized_training`、`checked_public_panels`、`extension`、`families`。 |
| `train.jsonl` | 训练划分，每行一条独立记录。 |

## 配置与使用

从仓库根目录运行 `python reproduce.py ranking` 可对已保存的排序预测复算指标，结果写在 runs/ranking-comparison.json。完整训练的环境和参数见仓库根目录的训练指南.md。
