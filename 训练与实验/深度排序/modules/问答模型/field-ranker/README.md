# 字段排序器

字段排序器用于定位顾客问题对应的资料、订单或对话记录。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `bge.json` | BGE记录。可查看 `repo`、`files`、`bytes`。 |
| `check_fields.py` | Public comparison-menu CPU replay. All turns use the simulated storefront directory. |
| `check_http.py` | Follow real CPU-ranked field buttons through the released local HTTP server. |
| `check_release.py` | Exercise the release boundaries and actual CPU LoRA restoration on a tiny BERT. |
| `field_suggestions.py` | Rank field names in a buyer-selected comparison scope. Never fetch fact values. |
| `frozen-cpu.json` | 冻结CPU记录。可查看 `device`、`base`、`weights`、`cases`。 |
| `http-cpu.json` | 接口响应CPU记录。可查看 `device`、`model`、`request_seconds`、`examples`。 |
| `promote.py` | Issue a local field-order adapter only after training, panel and menu checks. |
| `verification.json` | 验证记录。可查看 `official_candidate_issued`、`sealed_labels_read`、`gpu_used`、`directory`。 |

## 配置与使用

从仓库根目录运行 `python reproduce.py ranking` 可对已保存的排序预测复算指标，结果写在 runs/ranking-comparison.json。完整训练的环境和参数见仓库根目录的训练指南.md。
