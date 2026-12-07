# 模型数据

商品目录服务用于把商品来源、规格与可查询的资料关联起来。本层保存模型数据材料。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `category-holdout-scenarios.json` | 类目留出集场景记录。可查看 `key`、`name`、`docs`、`q`。 |
| `category-holdout.jsonl` | 类目留出集记录。可查看 `id`、`family`、`pattern_id`、`query`。 |
| `challenge-scenarios.json` | 挑战场景记录。可查看 `key`、`name`、`docs`、`q`。 |
| `daily-dev-scenarios.json` | 日常开发集场景记录。可查看 `key`、`name`、`category`、`docs`。 |
| `daily-train-scenarios.json` | 日常训练集场景记录。可查看 `key`、`name`、`category`、`docs`。 |
| `dev.jsonl` | 开发划分，每行一条独立记录，用于训练期间的评估。 |
| `guidance-challenge.jsonl` | 引导挑战记录。可查看 `id`、`category`、`q`、`action`。 |
| `manifest.json` | 清单记录。可查看 `profile`、`inputs`、`frozen_train_prefix`、`limitations`。 |
| `train.jsonl` | 训练划分，每行一条独立记录。 |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
