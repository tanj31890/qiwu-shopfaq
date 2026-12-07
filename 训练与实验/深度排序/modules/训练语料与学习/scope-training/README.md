# 范围训练

范围训练用于组织训练输入并学习问法与证据的对应关系。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `companion/` | 配套。包含 2 个 JSON 文件、2 个 JSONL 文件。 |
| `cpu-resume/` | CPU断点恢复。包含 1 个 JSON 文件。 |
| `dataset/` | 数据集。包含 3 个 JSON 文件、2 个 JSONL 文件。 |
| `assemble.py` | Build the expanded fit publication and hold back whole families for model testing. |
| `audit.json` | 核对记录。可查看 `disjoint`、`fit`、`labels_read`、`panel_overlap`。 |
| `audit.py` | Check both model-only sets against the complete fit data without reading labels. |
| `check.py` | Exercise combined scoring and the prediction seal using synthetic cases. |
| `checkpoint_integrity.py` | Resume only checkpoint payloads that reached the durable training journal. |
| `engine-input.json` | 引擎输入记录。可查看 `model_public_inputs`。 |
| `package.py` | 包装的 Python 实现。 可从 `selected`、`pack` 读取具体处理过程。 |
| `panels.py` | Provide the model a merged copy of public inputs without either label file. |
| `plan.py` | Bind approval to the full fit data, both model panels and the checkpoint journal. |
| `postflight.py` | Run the model once across both frozen panels and score them separately. |
| `profile_gpu.py` | Pick the fastest safe microbatch for the fixed effective batch on the allocated GPU. |
| `run107.sh` | Shell 脚本，用于run107。 |
| `train_entry.py` | 训练集入口的 Python 实现。 |

## 配置与使用

阅读样本可直接打开数据文件。完整排序训练使用 Linux 和单张 A100 80 GB。在仓库根目录安装 requirements-training.txt 中的依赖，运行 `python prepare_models.py`，再用 `python reproduce.py train --out runs/ranker` 训练；开发集选出的参数保存为 selected.pt。
