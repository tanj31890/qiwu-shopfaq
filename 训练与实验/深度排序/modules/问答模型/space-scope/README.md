# 空间范围

空间范围用于定位顾客问题对应的资料、订单或对话记录。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `check.py` | Retest inherited scope controls and independent correction families. |
| `corrections.py` | Bind a confirmed scope correction before constructing or resolving field choices. |
| `spot-result.json` | 抽查结果记录。可查看 `passed`、`total`、`rows`。 |
| `verification.json` | 验证记录。可查看 `additional_interaction_checks`、`inherited`、`new_cases`、`positive_or_safe`。 |

## 配置与使用

从仓库根目录运行 `python reproduce.py ranking` 可对已保存的排序预测复算指标，结果写在 runs/ranking-comparison.json。完整训练的环境和参数见仓库根目录的训练指南.md。
