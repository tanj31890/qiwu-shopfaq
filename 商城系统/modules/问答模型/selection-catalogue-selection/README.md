# 选择商品目录选择

选择商品目录选择用于定位顾客问题对应的资料、订单或对话记录。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `vendor/` | 第三方组件。包含 1 个 TXT 文件、1 个 WHL 文件。 |
| `audit.py` | Replay public requests and every offered navigation path without label-driven selection. |
| `catalogue_browser.py` | Opt-in navigation of manufacturer fields with an archived original and sealed contract. |
| `host.py` | 服务端的 Python 实现。 可从 `install` 读取具体处理过程。 |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
