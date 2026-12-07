# 物流状态接口响应

物流状态接口响应用于定位顾客问题对应的资料、订单或对话记录。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `boundary-receipts/` | 边界回执。包含 1 个 JSON 文件。 |
| `final-fresh/` | 最终独立。包含 1 个 JSON 文件。 |
| `final-historical/` | 最终对照。包含 1 个 JSON 文件。 |
| `final-independent/` | 最终独立。包含 1 个 JSON 文件。 |
| `final-privacy/` | 最终隐私。包含 1 个 JSON 文件。 |
| `final-state-controls/` | 最终状态控制条件。包含 1 个 JSON 文件。 |
| `registry/` | 索引。包含 3 个 JSON 文件。 |
| `release-fresh/` | 交付独立。包含 1 个 JSON 文件。 |
| `release-historical/` | 交付对照。包含 1 个 JSON 文件。 |
| `release-independent/` | 交付独立。包含 1 个 JSON 文件。 |
| `release-privacy/` | 交付隐私。包含 1 个 JSON 文件。 |
| `release-registries-and-order/` | 交付索引与订单。包含 1 个 JSON 文件。 |
| `release-registry-http/` | 交付索引接口响应。包含 1 个 JSON 文件。 |
| `release-state-controls/` | 交付状态控制条件。包含 1 个 JSON 文件。 |
| `boundaries.py` | 实现本文件所述功能的 Python 模块。 可从 `peer` 读取具体处理过程。 |
| `host.py` | 服务端的 Python 实现。 可从 `install` 读取具体处理过程。 |
| `mixed_delivery.py` | Answer explicit document and personal fulfillment clauses through separate authorities. |
| `registry_basis.py` | 实现本文件所述功能的 Python 模块。 可从 `VerifiedBytes`、`install` 读取具体处理过程。 |
| `registry_http.py` | 索引接口响应的 Python 实现。 |
| `release_checks.py` | Check restored registry failure isolation and anonymous fulfillment through both HTTP routes. |
| `storage_fields.py` | Verify published containment relations and device sizes against a sealed PDF column. |
| `verify.py` | Replay two normal endpoints and check the answer's value, source, unit and authorization action. |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
