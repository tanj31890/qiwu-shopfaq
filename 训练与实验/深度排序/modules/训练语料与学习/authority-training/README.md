# 来源训练

来源训练用于组织训练输入并学习问法与证据的对应关系。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `calibration/` | 校准。包含 2 个 JSONL 文件、2 个 JSON 文件。 |
| `cpu-resume/` | CPU断点恢复。包含 1 个 JSON 文件。 |
| `dataset/` | 数据集。包含 3 个 JSON 文件、2 个 JSONL 文件。 |
| `assemble_intents.py` | Build menu-identical intent contrasts from the existing training families. |
| `audit.json` | 核对记录。可查看 `disjoint`、`fit`、`labels_read`、`panel_overlap`。 |
| `authority_metrics.py` | Check complete evidence menus with stable or content-addressed card IDs. |
| `calibrate.py` | Freeze a recognition threshold against the full calibration menu. |
| `check.py` | Check same-menu supervision and whole-menu calibration without running the ranker. |
| `checkpoint_integrity.py` | Resume only checkpoint payloads that reached the durable training journal. |
| `engine-input.json` | 引擎输入记录。可查看 `train_groups`、`natural_groups`、`natural_candidate_pairs`、`calibration_options`。 |
| `package.py` | Package the complete simulated acceptance and separately sealed model assets. |
| `plan.py` | 方案的 Python 实现。 可从 `plan`、`authorize` 读取具体处理过程。 |
| `postflight.py` | Compare the three model arms under a whole-menu calibration threshold. |
| `profile_gpu.py` | Pick the fastest safe microbatch for the fixed effective batch on the allocated GPU. |
| `run107.sh` | Shell 脚本，用于run107。 |
| `train_entry.py` | 训练集入口的 Python 实现。 |

## 配置与使用

阅读样本可直接打开数据文件。完整排序训练使用 Linux 和单张 A100 80 GB。在仓库根目录安装 requirements-training.txt 中的依赖，运行 `python prepare_models.py`，再用 `python reproduce.py train --out runs/ranker` 训练；开发集选出的参数保存为 selected.pt。
