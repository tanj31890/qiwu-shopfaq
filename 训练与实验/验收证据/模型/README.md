# 模型

这里集中保存模型的配套材料。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `purchased-model-results.json` | 已购商品模型结果记录。可查看 `runs`、`transfer`、`coverage`、`validation`。 |
| `purchased-package-results.json` | 已购商品包装结果记录。可查看 `previous`、`tuned`、`blind`、`scope_transfer`。 |
| `定向对照-封稿重算.json` | 定向对照封稿重算记录。可查看 `arms`、`diagnostic_ranks`、`new_family_followup_top1_improved`、`optimizer_steps`。 |

## 配置与使用

结果文件可直接阅读。复查在线操作时，在仓库根目录准备商城模型，再运行 `python 商城系统/start.py --demo-login --port 18849 --state-dir runs/browser-store`。用浏览器访问本机 18849 端口；独立状态目录保存本次测试订单。
