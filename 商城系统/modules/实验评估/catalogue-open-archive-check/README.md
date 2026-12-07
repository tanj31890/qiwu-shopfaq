# 商品目录开放归档检查

商品目录开放归档检查用于复查同一批题目在给定条件下的输出。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `archive_gate.py` | Source-only gate. The HTTP client must never control confirmed identity or attestations. |
| `originals.py` | Reread only the five pinned manufacturer originals at the nominated physical cells. |
| `source-lexemes.json` | 数据记录。可查看 `schema`、`entries`。 |

## 配置与使用

结果文件可直接阅读。复查在线操作时，在仓库根目录准备商城模型，再运行 `python 商城系统/start.py --demo-login --port 18849 --state-dir runs/browser-store`。用浏览器访问本机 18849 端口；独立状态目录保存本次测试订单。
