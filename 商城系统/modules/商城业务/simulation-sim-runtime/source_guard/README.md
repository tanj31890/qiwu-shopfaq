# 来源约束

场景场景运行逻辑用于处理商品选择、交易状态与顾客操作。本层保存来源约束材料。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `host.py` | Start the frozen public host with explicit whole-question source filtering. |
| `scoped_publication.py` | Filter an issued public source menu by an explicit whole-inquiry publication limit. |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
