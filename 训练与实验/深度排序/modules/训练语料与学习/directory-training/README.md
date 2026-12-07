# 目录训练

目录训练用于组织训练输入并学习问法与证据的对应关系。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `cpu-resume/` | CPU断点恢复。包含 1 个 JSON 文件。 |
| `dataset/` | 数据集。包含 3 个 JSON 文件、2 个 JSONL 文件。 |
| `build_extension.py` | 构建扩展的 Python 实现。 可从 `normalized`、`menu_for_verifier` 读取具体处理过程。 |
| `check_extension.py` | Exercise author-held-out scope pairs through the public choice interface. |
| `check_postflight.py` | Replay balanced good and faulty model responses through the final scorer. |
| `package.py` | Publish the final data, evaluator, launcher and verification receipts. |
| `plan.py` | 方案的 Python 实现。 可从 `final_plan`、`authorize` 读取具体处理过程。 |
| `postflight.py` | Measure field selection and applicability without exposing test labels to inference. |
| `profile_gpu.py` | Pick the fastest safe microbatch for the fixed effective batch on the allocated GPU. |
| `reserve.json` | 预留记录。可查看 `supported`、`missing`、`all_visible_buttons`、`families`。 |
| `run107.sh` | Shell 脚本，用于run107。 |
| `train_entry.py` | 训练集入口的 Python 实现。 |

## 配置与使用

阅读样本可直接打开数据文件。完整排序训练使用 Linux 和单张 A100 80 GB。在仓库根目录安装 requirements-training.txt 中的依赖，运行 `python prepare_models.py`，再用 `python reproduce.py train --out runs/ranker` 训练；开发集选出的参数保存为 selected.pt。
