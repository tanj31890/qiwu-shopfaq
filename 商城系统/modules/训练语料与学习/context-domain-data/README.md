# 上下文领域数据

上下文领域数据用于组织训练输入并学习问法与证据的对应关系。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `raw/` | 原始资料。包含 3 个 ZIP 文件、1 个 TXT 文件。 |
| `build_crosswoz.py` | Convert only official CrossWOZ annotations to prefix-to-state supervision. |
| `crosswoz-dev.jsonl` | 数据记录。 |
| `crosswoz-receipt.json` | 数据记录。可查看 `dataset`、`inputs`、`license`、`license_url`。 |
| `crosswoz-test.jsonl` | 数据记录。 |
| `crosswoz-train.jsonl` | 数据记录。 |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
