# 数据

商品目录服务用于把商品来源、规格与可查询的资料关联起来。本层保存数据材料。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `cases/` | 用例。包含 4 个 JSONL 文件。 |
| `commerce-demo.json` | 交易演示记录。可查看 `scope`、`products`、`customers`、`orders`。 |
| `demo-inventory-variants.json` | 数据记录。可查看 `scope`、`as_of`、`listings`。 |
| `facts.json` | 事实记录。可查看 `products`、`policies`、`orders`。 |
| `gold.jsonl` | 正确答案与人工标注。可查看 `id`、`paraphrase_group`、`family`、`messages`。 |
| `guidance-demo.json` | 引导演示记录。可查看 `products`。 |
| `manifest.json` | 清单记录。可查看 `splits`、`provenance`、`split_rule`、`evaluation_status`。 |
| `market-purchase-demo.json` | 集市购买演示记录。可查看 `products`、`orders`。 |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
