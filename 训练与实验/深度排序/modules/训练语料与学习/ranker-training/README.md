# 排序器训练

排序训练的启动与检查程序，包括训练数据准备、CPU 断点恢复测试和 GPU 资源测量。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `check.py` | Verify plan locking, staged scoring and actual tokenizer coverage on CPU. |
| `check_cpu.py` | Exercise the revised trainer and resume guard with a real four-step CPU fixture. |
| `completion.py` | 完成检查的 Python 实现。 可从 `config_for` 读取具体处理过程。 |
| `cpu-verification.json` | CPU验证记录。可查看 `device`、`reexport_additional_updates`、`resumed_at`、`selected_tensors_bitwise_equal`。 |
| `cpu-verification.log` | 程序运行时保存的日志。 |
| `history.py` | Keep scope-bearing customer text when older history would be clipped. |
| `plan.py` | Pin correction-turn fitting and the per-panel model acceptance policy. |
| `postflight.py` | 运行结果检查的 Python 实现。 可从 `evaluator`、`predict` 读取具体处理过程。 |
| `profile_gpu.py` | 属性GPU的 Python 实现。 |
| `run107.sh` | Shell 脚本，用于run107。 |
| `train_entry.py` | Run both profiling and training under the revised history renderer. |
| `verification.json` | 验证记录。可查看 `actual_warm_start_verified`、`approval_binding_verified`、`blind_labels_read`、`encoding`。 |

## 配置与使用

阅读样本可直接打开数据文件。完整排序训练使用 Linux 和单张 A100 80 GB。在仓库根目录安装 requirements-training.txt 中的依赖，运行 `python prepare_models.py`，再用 `python reproduce.py train --out runs/ranker` 训练；开发集选出的参数保存为 selected.pt。
