# 封稿验收

商城交付时保存的顾客购物和连续咨询记录，可与本机操作结果逐项对照。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `consult-continuity.json` | 咨询连续性记录。可查看 `api`、`browser`、`resume`。 |
| `shopping-journey-final.json` | 购物购物流程最终记录。可查看 `api`、`browser`。 |
| `正式复核.json` | 正式复核记录。可查看 `endpoint`、`product`、`model`、`tests`。 |

## 配置与使用

结果文件可直接阅读。复查在线操作时，在仓库根目录准备商城模型，再运行 `python 商城系统/start.py --demo-login --port 18849 --state-dir runs/browser-store`。用浏览器访问本机 18849 端口；独立状态目录保存本次测试订单。
