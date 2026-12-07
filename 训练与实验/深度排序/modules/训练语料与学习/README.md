# 训练语料与学习

这里按职责组织训练语料与学习，便于从商城操作找到实现。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `authority-training/` | 来源训练。包含 10 个 PY 文件、2 个 JSON 文件。 |
| `catalogue-data/` | 商品目录数据。包含 2 个 JSON 文件、2 个 PY 文件。 |
| `catalogue-training/` | 商品目录训练。包含 9 个 PY 文件、3 个 JSON 文件。 |
| `conversation-data/` | 对话数据。包含 2 个 JSON 文件、1 个 PY 文件。 |
| `conversation-fit/` | 对话拟合。包含 1 个 JSON 文件、1 个 PY 文件。 |
| `conversation-targeted-fit/` | 对话定向拟合。包含 2 个 JSONL 文件、2 个 JSON 文件。 |
| `directory-data/` | 目录数据。包含 2 个 JSON 文件、1 个 JSONL 文件。 |
| `directory-training/` | 目录训练。包含 8 个 PY 文件、1 个 JSON 文件。 |
| `measurement-data/` | 测量数据。包含 2 个 TXT 文件、2 个 JSON 文件。 |
| `measurement-training/` | 测量训练。包含 10 个 PY 文件、3 个 JSON 文件。 |
| `packaging-data/` | 包装数据。包含 1 个 PY 文件、1 个 TXT 文件。 |
| `packaging-trainfix/` | 包装训练。包含 3 个 PY 文件、2 个 JSON 文件。 |
| `packaging-training/` | 包装训练。包含 4 个 PY 文件、1 个 JSON 文件。 |
| `quantities-data/` | 数量数据。包含 4 个 JSONL 文件、1 个 TXT 文件。 |
| `quantities-training/` | 数量训练。包含 5 个 PY 文件、1 个 JSON 文件。 |
| `ranker-training/` | 排序训练的启动与检查程序，包括训练数据准备、CPU 断点恢复测试和 GPU 资源测量。 |
| `scope-data/` | 范围数据。包含 2 个 PY 文件、2 个 TXT 文件。 |
| `scope-training/` | 范围训练。包含 10 个 PY 文件、2 个 JSON 文件。 |
| `space-data/` | 空间数据。包含 2 个 PY 文件、2 个 JSON 文件。 |
| `space-fit/` | 空间拟合。包含 1 个 JSON 文件、1 个 PY 文件。 |
| `space-training/` | 空间训练。包含 3 个 PY 文件、1 个 SH 文件。 |

## 配置与使用

阅读样本可直接打开数据文件。完整排序训练使用 Linux 和单张 A100 80 GB。在仓库根目录安装 requirements-training.txt 中的依赖，运行 `python prepare_models.py`，再用 `python reproduce.py train --out runs/ranker` 训练；开发集选出的参数保存为 selected.pt。
