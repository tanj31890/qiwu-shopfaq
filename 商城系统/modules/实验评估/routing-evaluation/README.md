# 分流评估

分流评估用于复查同一批题目在给定条件下的输出。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `audit.py` | Independently evaluate real signed product pages, paired natural questions and authority boundaries. |
| `freeze.json` | 冻结记录。可查看 `groups`、`arms`、`subasks`、`facts`。 |
| `panel.json` | 题组记录。可查看 `group`、`setup`、`arms`。 |

## 配置与使用

结果文件可直接阅读。复查在线操作时，在仓库根目录准备商城模型，再运行 `python 商城系统/start.py --demo-login --port 18849 --state-dir runs/browser-store`。用浏览器访问本机 18849 端口；独立状态目录保存本次测试订单。
