# 训练语料与学习

这里按职责组织训练语料与学习，便于从商城操作找到实现。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `catalogue-source-conditioned-data/` | 商品目录来源条件下的数据。包含 2 个 JSONL 文件、1 个 JSON 文件。 |
| `context-domain-data/` | 上下文领域数据。包含 3 个 JSONL 文件、1 个 PY 文件。 |
| `context-product-data/` | 上下文商品数据。包含 4 个 JSON 文件、3 个 PY 文件。 |
| `context-state-training/` | 上下文状态训练。包含 11 个 PY 文件、3 个 JSON 文件。 |
| `fallback-fit/` | 回退拟合。包含 1 个 LOG 文件。 |
| `logistics-train-data/` | 物流训练集数据。包含 3 个 JSONL 文件、1 个 JSON 文件。 |
| `ranker-training/` | 排序器训练。包含 1 个 PY 文件。 |
| `spans-data/` | 文本片段数据。包含 8 个 JSONL 文件、2 个 JSON 文件。 |
| `spans-training/` | 文本片段训练。包含 10 个 PY 文件、3 个 JSON 文件。 |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
