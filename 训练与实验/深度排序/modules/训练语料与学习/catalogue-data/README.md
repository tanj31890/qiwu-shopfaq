# 商品目录数据

商品目录数据用于组织训练输入并学习问法与证据的对应关系。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `build_panel.py` | Build a sealed fictional panel from independently written product questions. |
| `cases.jsonl` | 用例记录。可查看 `category`、`family`、`fields`、`id`。 |
| `catalogue.json` | 商品目录记录。可查看 `wf163-01`、`wf163-02`、`wf163-03`、`wf163-04`。 |
| `families.txt` | 商品族的文本资料。 |
| `labels.jsonl` | 标注记录。可查看 `id`、`pair_id`、`supporting_card_ids`、`target_field`。 |
| `seal.json` | 封存记录。 |
| `verify_panel.py` | Validate authority pairs through the postflight reader and an independent text oracle. |

## 配置与使用

阅读样本可直接打开数据文件。完整排序训练使用 Linux 和单张 A100 80 GB。在仓库根目录安装 requirements-training.txt 中的依赖，运行 `python prepare_models.py`，再用 `python reproduce.py train --out runs/ranker` 训练；开发集选出的参数保存为 selected.pt。
