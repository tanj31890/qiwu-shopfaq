# 退款界面评估

退款界面评估用于复查同一批题目在给定条件下的输出。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `baseline/` | 对照。包含 4 个 JSON 文件。 |
| `physical-properties/` | 实物属性。包含 5 个 JSON 文件。 |
| `refund-processing/` | 退款处理。包含 5 个 JSON 文件。 |
| `release/` | 交付。包含 5 个 JSON 文件。 |
| `round2-probe/` | round2探查。包含 5 个 JSON 文件。 |
| `browser.cjs` | Node.js 中的浏览器脚本。 |
| `cases.json` | 用例记录。可查看 `key`、`kind`、`sku`、`question`。 |
| `final-pins.json` | 最终配置记录。可查看 `path`。 |
| `lock.json` | 锁定记录。可查看 `panel`、`cases`、`targets`、`prior_ui_checked`。 |
| `protocol.json` | 协议记录。可查看 `path`。 |
| `run.py` | Exercise public choices with actual assistant messages, scoped first-page receipts and archived sources. |
| `seal.py` | 封存的 Python 实现。 可从 `cases`、`freeze` 读取具体处理过程。 |
| `summary.py` | 汇总的 Python 实现。 可从 `summary` 读取具体处理过程。 |

## 配置与使用

结果文件可直接阅读。复查在线操作时，在仓库根目录准备商城模型，再运行 `python 商城系统/start.py --demo-login --port 18849 --state-dir runs/browser-store`。用浏览器访问本机 18849 端口；独立状态目录保存本次测试订单。
