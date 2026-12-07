# 物流状态评估

物流状态评估用于复查同一批题目在给定条件下的输出。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `checks-final/` | 测试最终。包含 4 个 JSON 文件。 |
| `checks-frozen/` | 测试冻结。包含 3 个 JSON 文件。 |
| `cases.json` | 用例记录。可查看 `id`、`capability`、`arms`。 |
| `context-measurement.json` | 上下文测量记录。可查看 `legacy_false_clarification_credit`、`paired_dev`、`paired_reported_heldout_step`、`paired_heldout_rows`。 |
| `diagnose_old.py` | 诊断对照的 Python 实现。 可从 `audit` 读取具体处理过程。 |
| `evaluate.py` | Run only blind buyer messages through each public HTTP entry point; score on the client. |
| `freeze.json` | 冻结记录。可查看 `groups`、`dialogues`、`subasks`、`supported`。 |
| `freeze.py` | 冻结的 Python 实现。 可从 `manifest` 读取具体处理过程。 |
| `rescore.py` | Re-adjudicate immutable HTTP observations, preserving original run receipts. |

## 配置与使用

结果文件可直接阅读。复查在线操作时，在仓库根目录准备商城模型，再运行 `python 商城系统/start.py --demo-login --port 18849 --state-dir runs/browser-store`。用浏览器访问本机 18849 端口；独立状态目录保存本次测试订单。
