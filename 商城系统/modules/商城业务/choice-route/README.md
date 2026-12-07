# 选择分流

选择分流用于处理商品选择、交易状态与顾客操作。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `final/` | 最终。包含 1 个 JSON 文件。 |
| `history-controls/` | 历史消息控制条件。包含 1 个 JSON 文件。 |
| `open-routing/` | 开放分流。按接口响应等内容分目录查看。 |
| `probe/` | 探查。包含 1 个 JSON 文件。 |
| `browser_check.py` | Exercise the actual browser chat including assistant messages and the renewed second button. |
| `business.log` | 程序运行时保存的日志。 |
| `check.py` | Exercise explicit source changes, sibling question continuation, and the camera configuration matrix. |
| `choice.py` | Sign buyer-initiated source changes and reissue other public choices after each selection. |
| `host.py` | Run the ordinary local commerce host with an optional source-constrained public selector. |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
