# 退款运行逻辑

退款运行逻辑用于处理商品选择、交易状态与顾客操作。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `business-final-pins.json` | 业务最终配置记录。 |
| `business-start-pins.json` | 业务启动配置记录。可查看 `Path`。 |
| `host.py` | Launch the compact public catalogue and anonymous account-order guidance. |
| `release-pins.json` | 交付配置记录。 |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
