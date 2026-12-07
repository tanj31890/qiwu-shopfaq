# 对话售后售后

对话售后售后用于定位顾客问题对应的资料、订单或对话记录。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `check.py` | Exercise true SQLite create, quote, and cancellation across shop snapshots. |
| `replacement-correction-baseline.json` | 替换更正对照记录。可查看 `order`、`allowed_actions`、`correction_http`、`void_http`。 |
| `verify_exchange_delivery.py` | 验证换货配送的 Python 实现。 可从 `transition`、`receive` 读取具体处理过程。 |
| `verify_inspection_custody.py` | Verify warehouse custody after rejection against a real catalogue and temporary SQLite store. |
| `verify_replacement_correction.py` | Exercise replacement waybill recovery through an extracted release and its SQLite database. |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
