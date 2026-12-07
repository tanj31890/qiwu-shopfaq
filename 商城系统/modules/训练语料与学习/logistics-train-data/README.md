# 物流训练集数据

物流训练集数据用于组织训练输入并学习问法与证据的对应关系。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `build.py` | 构建的 Python 实现。 可从 `fingerprint`、`read_rows` 读取具体处理过程。 |
| `dev.jsonl` | 开发划分，每行一条独立记录，用于训练期间的评估。 |
| `receipt.json` | 数据处理回执。可查看 `cross_split_overlap`、`inputs`、`outputs`、`protected_dialogues_used`。 |
| `test.jsonl` | 测试记录。可查看 `candidates`、`families`、`focus`、`group`。 |
| `train.jsonl` | 训练划分，每行一条独立记录。 |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
