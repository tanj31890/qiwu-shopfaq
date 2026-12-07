# 上下文商品数据

上下文商品数据用于组织训练输入并学习问法与证据的对应关系。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `raw/` | 原始资料。包含 7 个 SOURCE 文件、2 个 MD 文件。 |
| `build.py` | Rebuild a training-only, source-bound supplier corpus with standard Python. |
| `evidence.jsonl` | 证据记录。可查看 `conditions`、`doc`、`family`、`file`。 |
| `exclusions.json` | 数据记录。可查看 `families`、`publishers`。 |
| `facts.py` | Source selectors. Every board field, table row and column is checked in build.py. |
| `receipt.json` | 数据处理回执。可查看 `documents`、`families`、`groups`、`human_reviewers`。 |
| `scenarios.txt` | 场景的文本资料。 |
| `sources.json` | 来源记录。可查看 `ble`、`camera`、`esp`、`giga`。 |
| `train-spans.jsonl` | 训练集文本片段记录。可查看 `focus`、`group`、`id`、`owner_name`。 |
| `train-synthetic.jsonl` | 训练集构造记录。可查看 `candidates`、`families`、`focus`、`group`。 |
| `verification.json` | 验证记录。可查看 `independent_cell_spotchecks`、`live_source_byte_matches`、`rows`、`scenario_groups`。 |
| `verify.py` | Independent traversal of the exported records, reference cells and learner adapters. |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
