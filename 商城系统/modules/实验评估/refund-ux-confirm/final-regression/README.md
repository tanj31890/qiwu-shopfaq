# 最终回归

退款交互确认用于复查同一批题目在给定条件下的输出。本层保存最终回归材料。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `responses.json` | 响应记录。可查看 `id`、`kind`、`route`、`pass_all`。 |
| `sources-chat.json` | 来源对话记录。可查看 `status`、`stale`、`id`、`body`。 |
| `sources-knowledge.json` | 来源知识记录。可查看 `status`、`stale`、`id`、`body`。 |
| `summary.json` | 汇总记录。可查看 `panel`、`routes`、`passed`。 |

## 配置与使用

结果文件可直接阅读。复查在线操作时，在仓库根目录准备商城模型，再运行 `python 商城系统/start.py --demo-login --port 18849 --state-dir runs/browser-store`。用浏览器访问本机 18849 端口；独立状态目录保存本次测试订单。
