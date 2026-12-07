# 包装训练

包装训练用于组织训练输入并学习问法与证据的对应关系。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `check.py` | Exercise completion checks with a real four-step CPU run and disposable copies. |
| `check_launch.py` | Run both Bash entry points with mocked allocation and an empty training child. |
| `completion.py` | Verify the selected adapter against the approved plan and final journaled state. |
| `launcher-verification.json` | 数据记录。可查看 `exit_codes`、`process_fixture`、`gpu_used`、`blind_labels_opened`。 |
| `verification.json` | 验证记录。可查看 `completed_cpu_fixture_verified`、`previous_terminal_copy_verified`、`rejected`、`gpu_used`。 |

## 配置与使用

阅读样本可直接打开数据文件。完整排序训练使用 Linux 和单张 A100 80 GB。在仓库根目录安装 requirements-training.txt 中的依赖，运行 `python prepare_models.py`，再用 `python reproduce.py train --out runs/ranker` 训练；开发集选出的参数保存为 selected.pt。
