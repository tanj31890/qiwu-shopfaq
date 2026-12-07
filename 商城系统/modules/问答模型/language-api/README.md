# 语言接口

语言接口用于定位顾客问题对应的资料、订单或对话记录。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `checks.py` | Replay normal HTTP using an explicitly supplied trained checkpoint or isolated test peer. |
| `proposal.py` | A learned selection may nominate a verified record or offer a signed user choice. |
| `test_host.py` | Fault injection for the local integration controls; no checkpoints or test data in product code. |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
