# 对话数据

对话数据用于组织训练输入并学习问法与证据的对应关系。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `cases.json` | 用例记录。可查看 `axis`、`family`、`before`、`edit`。 |
| `check.py` | 检查的 Python 实现。 可从 `legacy_render`、`variants` 读取具体处理过程。 |
| `receipt.json` | 数据处理回执。可查看 `challenges`、`identical_prompt_pairs`、`identical_same_card_encodings`。 |

## 配置与使用

阅读样本可直接打开数据文件。完整排序训练使用 Linux 和单张 A100 80 GB。在仓库根目录安装 requirements-training.txt 中的依赖，运行 `python prepare_models.py`，再用 `python reproduce.py train --out runs/ranker` 训练；开发集选出的参数保存为 selected.pt。
