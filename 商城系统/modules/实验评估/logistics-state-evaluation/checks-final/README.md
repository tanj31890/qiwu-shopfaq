# 测试最终

物流状态评估用于复查同一批题目在给定条件下的输出。本层保存测试最终材料。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `confirmed/` | 已确认。包含 3 个 JSON 文件。 |
| `adjudicated.json` | 裁定记录。可查看 `routes`。 |
| `evidence-chat.json` | 证据对话记录。可查看 `status`、`stale`、`id`、`body`。 |
| `evidence-knowledge.json` | 证据知识记录。可查看 `status`、`stale`、`id`、`body`。 |
| `summary.json` | 汇总记录。可查看 `release`、`provider`、`code_before`、`code_after`。 |

## 配置与使用

结果文件可直接阅读。复查在线操作时，在仓库根目录准备商城模型，再运行 `python 商城系统/start.py --demo-login --port 18849 --state-dir runs/browser-store`。用浏览器访问本机 18849 端口；独立状态目录保存本次测试订单。
