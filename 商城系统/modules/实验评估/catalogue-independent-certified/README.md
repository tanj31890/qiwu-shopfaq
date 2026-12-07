# 商品目录独立核实

商品目录独立核实用于复查同一批题目在给定条件下的输出。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `cases.json` | 用例记录。可查看 `id`、`reason`、`pair`。 |
| `freeze.json` | 冻结记录。可查看 `suite_id`、`profile_path`、`official_source_documents`、`answer_fact_values`。 |

## 配置与使用

结果文件可直接阅读。复查在线操作时，在仓库根目录准备商城模型，再运行 `python 商城系统/start.py --demo-login --port 18849 --state-dir runs/browser-store`。用浏览器访问本机 18849 端口；独立状态目录保存本次测试订单。
