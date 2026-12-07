# 对比运行逻辑

对比运行逻辑用于处理商品选择、交易状态与顾客操作。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `check.py` | Replay the independently sourced compound reads and confirmation drafts. |
| `host.py` | Keep independent inventory and customer requests visible in the same reply. |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
