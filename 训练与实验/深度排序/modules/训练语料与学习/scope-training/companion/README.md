# 配套

范围训练用于组织训练输入并学习问法与证据的对应关系。本层保存配套材料。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `cases.jsonl` | 用例记录。可查看 `category`、`family`、`fields`、`id`。 |
| `catalogue.json` | 商品目录记录。可查看 `MXQ505`、`MXQ510`、`MXQ515`、`MXQ524`。 |
| `labels.jsonl` | 标注记录。可查看 `id`、`pair_id`、`supporting_card_ids`、`target_field`。 |
| `seal.json` | 封存记录。 |

## 配置与使用

阅读样本可直接打开数据文件。完整排序训练使用 Linux 和单张 A100 80 GB。在仓库根目录安装 requirements-training.txt 中的依赖，运行 `python prepare_models.py`，再用 `python reproduce.py train --out runs/ranker` 训练；开发集选出的参数保存为 selected.pt。
