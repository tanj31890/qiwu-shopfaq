# 交易上下文

交易上下文用于处理商品选择、交易状态与顾客操作。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `host.py` | An explicit fresh public product picker for unresolved manufacturer enquiries. |
| `verify.py` | 验证的 Python 实现。 可从 `fresh_actions`、`product_actions` 读取具体处理过程。 |
| `web_overlay.py` | Serve the original workbench with a small, source-pinned product picker integration. |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
