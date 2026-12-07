# 既有回放

这里集中保存既有回放的配套材料。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `archive-acceptance.json` | 归档验收记录。可查看 `verified_manifest_entries`、`external_base`、`isolated_archive_launch`、`verified`。 |
| `compound-followup-archive.json` | 复合追问归档记录。可查看 `id`、`sku`、`question`、`expected`。 |
| `line-service-browser-archive.json` | 商品行服务浏览器归档记录。可查看 `browser`、`width`、`order`、`cancelled`。 |
| `retail-scope-panel-archive.json` | 零售范围题组归档记录。可查看 `label`、`sku`、`question`、`target`。 |
| `retail-scoped-language-archive-browser.json` | 零售指定范围语言归档浏览器记录。可查看 `engine`、`width`、`case`、`sku`。 |
| `store-journey-archive.json` | 商城购物流程归档记录。可查看 `engine`、`width`、`order`、`total_cents`。 |
| `variant-document-archive.json` | 规格文档归档记录。可查看 `id`、`sku`、`question`、`expected`。 |

## 配置与使用

结果文件可直接阅读。复查在线操作时，在仓库根目录准备商城模型，再运行 `python 商城系统/start.py --demo-login --port 18849 --state-dir runs/browser-store`。用浏览器访问本机 18849 端口；独立状态目录保存本次测试订单。
