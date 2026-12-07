# 退款交互确认

退款交互确认用于复查同一批题目在给定条件下的输出。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `final/` | 最终。包含 4 个 JSON 文件。 |
| `final-regression/` | 最终回归。包含 4 个 JSON 文件。 |
| `lock.json` | 锁定记录。可查看 `panel`、`runner`、`facts`、`prior`。 |
| `panel.json` | 题组记录。可查看 `id`、`kind`、`page`、`ask`。 |
| `pins.json` | 配置记录。可查看 `path`。 |
| `verify.py` | Seal two fresh completion tasks and two guards, then run both normal HTTP entry points. |

## 配置与使用

结果文件可直接阅读。复查在线操作时，在仓库根目录准备商城模型，再运行 `python 商城系统/start.py --demo-login --port 18849 --state-dir runs/browser-store`。用浏览器访问本机 18849 端口；独立状态目录保存本次测试订单。
