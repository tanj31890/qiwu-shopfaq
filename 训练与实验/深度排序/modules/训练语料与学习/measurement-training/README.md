# 测量训练

测量训练用于组织训练输入并学习问法与证据的对应关系。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `cpu-resume/` | CPU断点恢复。包含 1 个 JSON 文件。 |
| `dataset/` | 数据集。包含 3 个 JSON 文件、2 个 JSONL 文件。 |
| `profile-smoke/` | 属性基本功能。包含 2 个 JSON 文件。 |
| `assemble_data.py` | Append newly authored product families and preserve the existing fit publication. |
| `authority_metrics.py` | Score every possible field click by the authority established in each sealed pair. |
| `check.py` | Verify that scope errors on alternate clicks and unequal probes cannot pass. |
| `check_reserve.py` | Verify all visible options on the newly authored non-fitting reserve. |
| `engine-input.json` | 引擎输入记录。 |
| `package.py` | 包装的 Python 实现。 可从 `selected`、`pack` 读取具体处理过程。 |
| `plan.py` | 方案的 Python 实现。 可从 `plan`、`authorize` 读取具体处理过程。 |
| `postflight.py` | 运行结果检查的 Python 实现。 可从 `receipt`、`manifest` 读取具体处理过程。 |
| `probe_workload.py` | Measure an actual 24-group update at each candidate microbatch size. |
| `profile_gpu.py` | Pick the fastest safe microbatch for the fixed effective batch on the allocated GPU. |
| `reserve.json` | 预留记录。可查看 `cases`、`families`、`menus`、`visible_clicks`。 |
| `run107.sh` | Shell 脚本，用于run107。 |
| `separation.json` | 分离记录。可查看 `case_count`、`categories`、`counts`、`families`。 |
| `train_entry.py` | Use the unchanged training loop and compare real effective-batch profiles. |

## 配置与使用

阅读样本可直接打开数据文件。完整排序训练使用 Linux 和单张 A100 80 GB。在仓库根目录安装 requirements-training.txt 中的依赖，运行 `python prepare_models.py`，再用 `python reproduce.py train --out runs/ranker` 训练；开发集选出的参数保存为 selected.pt。
