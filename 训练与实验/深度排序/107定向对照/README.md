# 107定向对照

这里集中保存107定向对照的配套材料。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `dataset/` | 数据集。包含 2 个 JSON 文件、2 个 JSONL 文件。 |
| `input-manifest.txt` | 训练包输入清单，供启动脚本识别配套文件。 |
| `launch107.sh` | Shell 脚本，用于launch107。 |
| `launch_continuation107.sh` | Shell 脚本，用于启动continuation107。 |
| `public.json` | 公开记录。可查看 `family`、`fields`、`id`、`menu`。 |
| `score107.sh` | Shell 脚本，用于score107。 |
| `score_models.py` | Record logits from the pinned model arms using public evaluation inputs only. |
| `train-and-score.sh` | Shell 脚本，用于训练集与评分。 |

## 配置与使用

从仓库根目录运行 `python reproduce.py ranking` 可对已保存的排序预测复算指标，结果写在 runs/ranking-comparison.json。完整训练的环境和参数见仓库根目录的训练指南.md。
