# 数量数据

数量数据用于组织训练输入并学习问法与证据的对应关系。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `ABCD-LICENSE.txt` | 上游材料的许可条款与署名要求。 |
| `build_abcd.py` | 实现本文件所述功能的 Python 模块。 可从 `normalized`、`dump` 读取具体处理过程。 |
| `dev.action.jsonl` | 数据记录。可查看 `action`、`action_source_turn`、`customer_turns`、`cutoff_source_turn`。 |
| `dev.dialogue.jsonl` | 数据记录。可查看 `customer_turns`、`dialogue_id`、`flow`、`intent`。 |
| `manifest.json` | 清单记录。可查看 `commit`、`corpus`、`cross_split`、`license`。 |
| `train.action.jsonl` | 数据记录。可查看 `action`、`action_source_turn`、`customer_turns`、`cutoff_source_turn`。 |
| `train.dialogue.jsonl` | 数据记录。可查看 `customer_turns`、`dialogue_id`、`flow`、`intent`。 |

## 配置与使用

阅读样本可直接打开数据文件。完整排序训练使用 Linux 和单张 A100 80 GB。在仓库根目录安装 requirements-training.txt 中的依赖，运行 `python prepare_models.py`，再用 `python reproduce.py train --out runs/ranker` 训练；开发集选出的参数保存为 selected.pt。
