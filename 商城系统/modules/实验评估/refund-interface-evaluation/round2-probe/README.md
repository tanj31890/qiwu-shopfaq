# round2探查

退款界面评估用于复查同一批题目在给定条件下的输出。本层保存round2探查材料。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `browser.json` | 浏览器记录。可查看 `case`、`steps`、`readers`、`passed_transport`。 |
| `http.json` | 接口响应记录。可查看 `case`、`route`、`kind`、`signed`。 |
| `report.json` | 报告记录。可查看 `edge`。 |
| `sources-chat.json` | 来源对话记录。可查看 `status`、`stale`、`id`、`body`。 |
| `sources-knowledge.json` | 来源知识记录。可查看 `status`、`stale`、`id`、`body`。 |

## 配置与使用

结果文件可直接阅读。复查在线操作时，在仓库根目录准备商城模型，再运行 `python 商城系统/start.py --demo-login --port 18849 --state-dir runs/browser-store`。用浏览器访问本机 18849 端口；独立状态目录保存本次测试订单。
