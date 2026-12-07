# 范围数据

范围数据用于组织训练输入并学习问法与证据的对应关系。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `build.py` | Compile and verify paired Chinese retail catalogue examples. |
| `cases.jsonl` | 用例记录。可查看 `authority_swap`、`category`、`family`、`fields`。 |
| `check_release.py` | Verify the authored publication from public turns and raw evidence. |
| `receipt.json` | 数据处理回执。可查看 `authority_checks`、`counts`、`families`、`families_by_split`。 |
| `round-1.txt` | 轮次1的文本资料。 |
| `round-2.txt` | 轮次2的文本资料。 |
| `seal.json` | 封存记录。 |

## 配置与使用

阅读样本可直接打开数据文件。完整排序训练使用 Linux 和单张 A100 80 GB。在仓库根目录安装 requirements-training.txt 中的依赖，运行 `python prepare_models.py`，再用 `python reproduce.py train --out runs/ranker` 训练；开发集选出的参数保存为 selected.pt。
