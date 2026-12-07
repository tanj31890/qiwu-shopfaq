# 场景场景运行逻辑

场景场景运行逻辑用于处理商品选择、交易状态与顾客操作。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `source_guard/` | 来源约束。包含 2 个 PY 文件。 |
| `compact.py` | Rank only the display order of signed public choices and ask for missing matrix axes. |
| `host.py` | Launch the compact public catalogue and anonymous account-order guidance. |
| `page_facets.py` | Signed product-page choices for a published value whose table has several measurement conditions. |
| `public_host.py` | 公开服务端的 Python 实现。 |
| `replay.py` | Use the frozen simulation scorer, changing only the host passed to the original runner. |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
