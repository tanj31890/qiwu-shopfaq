# 包装训练

包装训练用于组织训练输入并学习问法与证据的对应关系。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `check.py` | Check the candidate plan and evaluation wiring without a GPU or held-out labels. |
| `check_encoding.py` | Check the enlarged fit against the actual BGE tokenizer without loading tensors. |
| `encoding-verification.json` | 编码验证记录。可查看 `dev_prepared`、`max_pair_tokens`、`new_groups`、`new_null_groups`。 |
| `plan.py` | Bind the expanded fit data, model controls and final-run verifier to approval. |
| `postflight.py` | 运行结果检查的 Python 实现。 可从 `evaluator`、`predict` 读取具体处理过程。 |
| `run107.sh` | Shell 脚本，用于run107。 |

## 配置与使用

阅读样本可直接打开数据文件。完整排序训练使用 Linux 和单张 A100 80 GB。在仓库根目录安装 requirements-training.txt 中的依赖，运行 `python prepare_models.py`，再用 `python reproduce.py train --out runs/ranker` 训练；开发集选出的参数保存为 selected.pt。
