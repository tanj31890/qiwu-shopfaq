# 数量训练

数量训练用于组织训练输入并学习问法与证据的对应关系。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `dataset/` | 数据集。包含 3 个 JSON 文件、2 个 JSONL 文件。 |
| `build.py` | Add field selection and evidence applicability groups to the inherited ranker data. |
| `evaluate_scope.py` | Compare frozen, incumbent and candidate on isolated development categories. |
| `external-intent-svc.json` | 数据记录。可查看 `train`、`dev`、`common_nonoverlapping_dev`、`unseen_dev_intents`。 |
| `plan.py` | Inspect the exact warm-start recipe before authorizing a 107 run. |
| `profile_gpu.py` | Pick the fastest safe microbatch for the fixed effective batch on the allocated GPU. |
| `run107.sh` | Shell 脚本，用于run107。 |
| `train_entry.py` | Reuse the warm-start ranker with separate field selection and evidence tasks. |

## 配置与使用

阅读样本可直接打开数据文件。完整排序训练使用 Linux 和单张 A100 80 GB。在仓库根目录安装 requirements-training.txt 中的依赖，运行 `python prepare_models.py`，再用 `python reproduce.py train --out runs/ranker` 训练；开发集选出的参数保存为 selected.pt。
