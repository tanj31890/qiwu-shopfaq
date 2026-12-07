# 文本片段数据

文本片段数据用于组织训练输入并学习问法与证据的对应关系。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `new-independent/` | 新增独立。包含 3 个 JSON 文件、2 个 PY 文件。 |
| `dev-contrast-receipt.json` | 开发集对照收货记录。可查看 `rows`、`contrast_groups`、`supervised_candidate_labels`、`merged_query_rows`。 |
| `dev-contrast.jsonl` | 开发集对照记录。可查看 `candidates`、`families`、`focus`、`group`。 |
| `dev-spans.jsonl` | 开发集文本片段记录。可查看 `dataset`、`families`、`focus`、`group`。 |
| `dev.jsonl` | 开发划分，每行一条独立记录，用于训练期间的评估。 |
| `receipt.json` | 数据处理回执。可查看 `exclusions`、`test_status`、`real_customer_dialogues`、`verified_raw_archives`。 |
| `test-spans.jsonl` | 测试文本片段记录。可查看 `dataset`、`families`、`focus`、`group`。 |
| `test.jsonl` | 测试记录。可查看 `candidates`、`families`、`focus`、`group`。 |
| `train-spans.jsonl` | 训练集文本片段记录。可查看 `dataset`、`families`、`focus`、`group`。 |
| `train-synthetic.jsonl` | 训练集构造记录。可查看 `arm`、`candidates`、`families`、`focus`。 |
| `train.jsonl` | 训练划分，每行一条独立记录。 |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
