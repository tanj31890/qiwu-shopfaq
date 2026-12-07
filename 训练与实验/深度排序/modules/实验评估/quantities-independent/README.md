# 数量独立

数量独立用于复查同一批题目在给定条件下的输出。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `build_panel.py` | Build and seal the independent fictional workflow panel. |
| `cases.jsonl` | 用例记录。可查看 `category`、`family`、`fields`、`id`。 |
| `catalogue.json` | 商品目录记录。可查看 `wf160-01`、`wf160-02`、`wf160-03`、`wf160-04`。 |
| `families.txt` | 商品族的文本资料。 |
| `labels.jsonl` | 标注记录。可查看 `id`、`pair_id`、`supporting_card_ids`、`target_field`。 |
| `seal.json` | 封存记录。可查看 `counts`、`format`。 |

## 配置与使用

从仓库根目录运行 `python reproduce.py ranking` 可对已保存的排序预测复算指标，结果写在 runs/ranking-comparison.json。完整训练的环境和参数见仓库根目录的训练指南.md。
