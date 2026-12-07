# 商品目录训练

商品目录训练用于组织训练输入并学习问法与证据的对应关系。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `cpu-resume/` | CPU断点恢复。包含 1 个 JSON 文件。 |
| `dataset/` | 数据集。包含 3 个 JSON 文件、2 个 JSONL 文件。 |
| `adapter-check.json` | 适配器检查记录。可查看 `fixture_complete`、`invalid_controls_rejected`、`real_base_expected_tensors`、`pretrained_weights_loaded`。 |
| `adapter_validation.py` | Inspect adapter completeness without loading pretrained backbone weights. |
| `audit_separation.py` | Verify model-only test isolation using public input files and no labels. |
| `build_temporal.py` | 实现本文件所述功能的 Python 模块。 可从 `key`、`card` 读取具体处理过程。 |
| `check_release.py` | Check the new temporal pairs, prediction seal and approval boundary on CPU. |
| `engine-input.json` | 引擎输入记录。 |
| `package.py` | 包装的 Python 实现。 可从 `publication_files`、`assemble` 读取具体处理过程。 |
| `plan.py` | 方案的 Python 实现。 可从 `final_plan`、`authorize` 读取具体处理过程。 |
| `postflight.py` | Run the final model panel with separate, sealed prediction and scoring inputs. |
| `profile_gpu.py` | Pick the fastest safe microbatch for the fixed effective batch on the allocated GPU. |
| `run107.sh` | Shell 脚本，用于run107。 |
| `separation.json` | 分离记录。可查看 `case_count`、`categories`、`counts`、`families`。 |
| `train_entry.py` | 训练集入口的 Python 实现。 |

## 配置与使用

阅读样本可直接打开数据文件。完整排序训练使用 Linux 和单张 A100 80 GB。在仓库根目录安装 requirements-training.txt 中的依赖，运行 `python prepare_models.py`，再用 `python reproduce.py train --out runs/ranker` 训练；开发集选出的参数保存为 selected.pt。
