# 证据外部验收

证据外部验收用于复查同一批题目在给定条件下的输出。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `vendor/` | 第三方组件。包含 1 个 PY 文件。 |
| `http_adapter.py` | Install a nominations-only hook in an isolated ShopFAQ process. |
| `retrieval.py` | Retrieve cited product records. Scores nominate candidates; they cannot authorize answers. |

## 配置与使用

结果文件可直接阅读。复查在线操作时，在仓库根目录准备商城模型，再运行 `python 商城系统/start.py --demo-login --port 18849 --state-dir runs/browser-store`。用浏览器访问本机 18849 端口；独立状态目录保存本次测试订单。
