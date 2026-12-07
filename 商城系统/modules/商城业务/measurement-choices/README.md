# 测量选项

测量选项用于处理商品选择、交易状态与顾客操作。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `locked-replay/` | 固定题集回放。按接口响应等内容分目录查看。 |
| `rule-controls/` | 规则控制条件。包含 1 个 JSON 文件。 |
| `business.log` | 程序运行时保存的日志。 |
| `host.py` | Serve the verified manufacturer choices with deterministic catalogue rules. |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
