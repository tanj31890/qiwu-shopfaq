# 库存修订

库存修订用于处理商品选择、交易状态与顾客操作。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `check.py` | Replay stock scope and transaction controls over the real loopback HTTP host. |
| `host.py` | 服务端的 Python 实现。 |
| `stock_correction.py` | Keep only the affirmed size in an explicit, local inventory correction. |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
