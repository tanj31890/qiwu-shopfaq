# 公开回退

公开回退用于定位顾客问题对应的资料、订单或对话记录。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `final-context/` | 最终上下文。包含 1 个 JSON 文件。 |
| `final-contrast/` | 最终对照。包含 1 个 JSON 文件。 |
| `final-fresh/` | 最终独立。包含 1 个 JSON 文件。 |
| `final-historical/` | 最终对照。包含 1 个 JSON 文件。 |
| `final-independent/` | 最终独立。包含 1 个 JSON 文件。 |
| `final-opened_audit/` | 最终已打开核对。包含 2 个 JSON 文件。 |
| `final-order/` | 最终订单。包含 1 个 JSON 文件。 |
| `final-privacy/` | 最终隐私。包含 1 个 JSON 文件。 |
| `final-signed/` | 最终签名。包含 1 个 JSON 文件。 |
| `business.log` | 程序运行时保存的日志。 |
| `host.py` | 服务端的 Python 实现。 |
| `merchant_collision.py` | A shop product card cannot establish the observed contents of a customer's own article. |
| `verify.py` | Replay the frozen tests and the normal product, physical item and signed-order checks. |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
