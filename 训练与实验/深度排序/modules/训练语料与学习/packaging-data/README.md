# 包装数据

包装数据用于组织训练输入并学习问法与证据的对应关系。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `dataset/` | 数据集。包含 3 个 JSON 文件、2 个 JSONL 文件。 |
| `build.py` | 构建的 Python 实现。 可从 `read_catalogue`、`card` 读取具体处理过程。 |
| `catalogue.txt` | 商品目录的文本资料。 |
| `disjointness.json` | 数据记录。可查看 `disjoint`、`fit`、`labels_read`、`panel_overlap`。 |

## 配置与使用

阅读样本可直接打开数据文件。完整排序训练使用 Linux 和单张 A100 80 GB。在仓库根目录安装 requirements-training.txt 中的依赖，运行 `python prepare_models.py`，再用 `python reproduce.py train --out runs/ranker` 训练；开发集选出的参数保存为 selected.pt。
