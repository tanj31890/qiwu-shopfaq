# 回退状态接口响应

回退状态接口响应用于定位顾客问题对应的资料、订单或对话记录。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `frozen-fresh/` | 冻结独立。包含 1 个 JSON 文件。 |
| `frozen-historical/` | 冻结对照。包含 1 个 JSON 文件。 |
| `frozen-independent/` | 冻结独立。包含 1 个 JSON 文件。 |
| `frozen-opened_audit/` | 冻结已打开核对。包含 2 个 JSON 文件。 |
| `frozen-order/` | 冻结订单。包含 1 个 JSON 文件。 |
| `frozen-privacy/` | 冻结隐私。包含 1 个 JSON 文件。 |
| `frozen-signed/` | 冻结签名。包含 1 个 JSON 文件。 |
| `pre-old-audit/` | 前置对照核对。包含 1 个 JSON 文件。 |
| `authority_route.py` | Select the authority for an active anonymous question, without reading a private record. |
| `check_signed.py` | Compare both real signed-chat hosts to each authenticated order-read endpoint. |
| `context_checks.py` | Exercise ownership, source switching, physical evidence and genuine manufacturer counterexamples. |
| `host.py` | 服务端的 Python 实现。 可从 `install` 读取具体处理过程。 |
| `signed_summary.py` | Project a two-field, whole-order summary from an already authorized read snapshot. |
| `verify.py` | Run frozen project, privacy and state controls against the current HTTP executable. |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
