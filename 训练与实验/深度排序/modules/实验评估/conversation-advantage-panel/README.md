# 对话比较题组

对话比较题组用于复查同一批题目在给定条件下的输出。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `labels.json` | 标注记录。可查看 `fa-0117c082`、`fa-0c160b2d`、`fa-0d039abf`、`fa-14e76119`。 |
| `public.json` | 公开记录。可查看 `id`、`family`、`category`、`turns`。 |

## 配置与使用

从仓库根目录运行 `python reproduce.py ranking` 可对已保存的排序预测复算指标，结果写在 runs/ranking-comparison.json。完整训练的环境和参数见仓库根目录的训练指南.md。
