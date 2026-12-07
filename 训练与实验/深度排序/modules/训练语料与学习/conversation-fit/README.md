# 对话拟合

对话拟合用于组织训练输入并学习问法与证据的对应关系。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `dataset/` | 数据集。包含 3 个 JSON 文件、2 个 JSONL 文件。 |
| `audit.json` | 核对记录。可查看 `disjoint`、`fit`、`labels_read`、`panel_overlap`。 |
| `build.py` | Append longer dialogues that retain the last customer-confirmed catalogue scope. |

## 配置与使用

阅读样本可直接打开数据文件。完整排序训练使用 Linux 和单张 A100 80 GB。在仓库根目录安装 requirements-training.txt 中的依赖，运行 `python prepare_models.py`，再用 `python reproduce.py train --out runs/ranker` 训练；开发集选出的参数保存为 selected.pt。
