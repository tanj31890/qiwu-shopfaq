# 退款选择

退款选择用于处理商品选择、交易状态与顾客操作。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `catalogue/` | 商品目录。包含 1 个 JSON 文件。 |
| `fault-candidate/` | 故障候选。包含 1 个 JSON 文件。 |
| `fault-final/` | 故障最终。包含 1 个 JSON 文件。 |
| `fault-initial/` | 故障初始。包含 1 个 JSON 文件。 |
| `final-catalogue/` | 最终商品目录。包含 1 个 JSON 文件。 |
| `final-replay/` | 最终回放。按接口响应等内容分目录查看。 |
| `final-source-switch/` | 最终来源切换。包含 1 个 JSON 文件。 |
| `locked-replay/` | 固定题集回放。按接口响应等内容分目录查看。 |
| `measurement-baseline/` | 测量对照。按接口响应等内容分目录查看。 |
| `post-initial/` | 后置初始。包含 1 个 JSON 文件。 |
| `probe/` | 探查。按接口响应等内容分目录查看。 |
| `release-catalogue/` | 交付商品目录。包含 1 个 JSON 文件。 |
| `round2-catalogue/` | round2商品目录。包含 1 个 JSON 文件。 |
| `round2-controls/` | round2控制条件。包含 1 个 JSON 文件。 |
| `round2-fault/` | round2故障。包含 1 个 JSON 文件。 |
| `round2-open/` | round2开放。按接口响应等内容分目录查看。 |
| `ship-fault/` | 发货故障。包含 1 个 JSON 文件。 |
| `ship-page/` | 发货页面。包含 1 个 JSON 文件。 |
| `compact.py` | Rank only the display order of signed public choices and ask for missing matrix axes. |
| `fault_controls.py` | Regression checks using only ordinary public conversation HTTP. |
| `host.py` | 服务端的 Python 实现。 |
| `identity_controls.py` | 身份控制条件的 Python 实现。 |
| `matrix.py` | Track buyer-owned axes of a published camera-body mass matrix. |
| `page_facets.py` | Signed product-page choices for a published value whose table has several measurement conditions. |
| `post_audit_probe.py` | 后置核对探查的 Python 实现。 |
| `signed_page_controls.py` | Page-scope controls. Use the native public endpoints with a single verified SKU. |
| `source_switch.py` | Keep source changes voluntary and re-sign the unanswered question after a click. |
| `verify_catalogue.py` | Open the same-source menu on every eligible signed product page and read each actual field. |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
