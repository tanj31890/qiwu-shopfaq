# 退款

退款用于处理商品选择、交易状态与顾客操作。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `check.py` | Compare ordinary and patched anonymous HTTP for explicit refund-status requests. |
| `comparison.json` | 对比记录。可查看 `route`、`case`、`changed`、`before`。 |
| `host.py` | 服务端的 Python 实现。 |
| `refund.py` | Guide anonymous, explicit own-order refund status reads to account orders. |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
