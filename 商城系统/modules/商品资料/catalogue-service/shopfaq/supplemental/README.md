# 补充

商品目录服务用于把商品来源、规格与可查询的资料关联起来。本层保存补充材料。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `raw/` | 原始资料。包含 3 个 PDF 文件、2 个 HTML 文件。 |
| `catalogue-records.json` | 商品目录记录记录。可查看 `documents`。 |
| `facts.jsonl` | 事实记录。可查看 `id`、`product_id`、`product_name`、`category`。 |
| `source-conflicts.json` | 来源冲突记录。可查看 `groups`、`independent_axes`。 |
| `source-inventory.json` | 来源库存记录。可查看 `sources`。 |
| `source-scope.jsonl` | 来源范围记录。可查看 `ref`、`product`、`publisher`、`document`。 |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
