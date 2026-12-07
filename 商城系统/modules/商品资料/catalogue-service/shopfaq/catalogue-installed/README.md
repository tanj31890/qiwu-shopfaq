# 商品目录已收录

商品目录服务用于把商品来源、规格与可查询的资料关联起来。本层保存商品目录已收录材料。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `independent-verified/` | 独立已核实。包含 3 个 JSON 文件、1 个 JSONL 文件。 |
| `manufacturer-reviewed/` | 制造商已复核。包含 3 个 JSON 文件、1 个 JSONL 文件。 |
| `product-reviewed/` | 商品已复核。包含 3 个 JSON 文件、1 个 JSONL 文件。 |
| `raw/` | 原始资料。包含 4 个 HTML 文件。 |
| `catalogue-records.json` | 商品目录记录记录。可查看 `documents`。 |
| `facts.jsonl` | 事实记录。可查看 `id`、`product_id`、`product_name`、`category`。 |
| `field-contracts.json` | 字段约定记录。可查看 `contracts`。 |
| `source-inventory.json` | 来源库存记录。可查看 `sources`。 |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
