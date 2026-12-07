# 范围迁移

这里集中保存范围迁移的配套材料。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `baseline.json` | 对照记录。可查看 `origin`、`complete`、`access_isolation_verified`、`model_status_before`。 |
| `eval.py` | Compare a frozen order-service transfer panel over the normal authenticated HTTP path. |
| `panel.tsv` | 按制表符分列。 |

## 配置与使用

结果文件可直接阅读。复查在线操作时，在仓库根目录准备商城模型，再运行 `python 商城系统/start.py --demo-login --port 18849 --state-dir runs/browser-store`。用浏览器访问本机 18849 端口；独立状态目录保存本次测试订单。
