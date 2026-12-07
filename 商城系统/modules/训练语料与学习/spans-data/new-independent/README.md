# 新增独立

文本片段数据用于组织训练输入并学习问法与证据的对应关系。本层保存新增独立材料。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `commerce-baseline/` | 交易对照。包含 1 个 JSON 文件。 |
| `authored.json` | 数据记录。 |
| `cases.json` | 用例记录。可查看 `id`、`pair`、`provenance`、`publisher`。 |
| `freeze.json` | 冻结记录。可查看 `dialogues`、`gold_answer`、`gold_clarify`、`groups`。 |
| `freeze.py` | Freeze fresh speech over reused, signed public manufacturer archives. |
| `replay.py` | Replay the frozen holdout through both public HTTP routes and score first replies. |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
