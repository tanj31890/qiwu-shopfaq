# 字段选择

字段选择用于复查同一批题目在给定条件下的输出。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `cuda-decisions.json` | CUDA决策记录。可查看 `arms`、`proof_mode`。 |
| `labels.json` | 标注记录。可查看 `unseen-01-0-full`、`unseen-01-0-full-memory`、`unseen-01-0-missing`、`unseen-01-0-missing-memory`。 |
| `public.json` | 公开记录。可查看 `family`、`fields`、`id`、`menu`。 |
| `result.json` | 结果记录。可查看 `arms`、`diagnostic_ranks`、`new_family_followup_top1_improved`、`optimizer_steps`。 |
| `runtime-verification.json` | 运行逻辑验证记录。可查看 `manifest_files`、`panels`、`catalogue`、`expanded`。 |
| `seal.json` | 封存记录。 |

## 配置与使用

从仓库根目录运行 `python reproduce.py ranking` 可对已保存的排序预测复算指标，结果写在 runs/ranking-comparison.json。完整训练的环境和参数见仓库根目录的训练指南.md。
