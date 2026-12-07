# 测量范围

测量范围用于定位顾客问题对应的资料、订单或对话记录。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `exposed/` | 开放。包含 1 个 JSON 文件。 |
| `baseline.json` | 对照记录。可查看 `total`、`passed`、`wrong_quotes`、`visible_wrong_quotes`。 |
| `candidate.json` | 候选记录。可查看 `total`、`passed`、`wrong_quotes`、`visible_wrong_quotes`。 |
| `check-old.json` | 检查对照记录。可查看 `tests`、`totals`。 |
| `check_dialogue.py` | Compare public menu and subsequent click against hand-authored current originals. |
| `check_regressions.py` | Replay earlier development controls through the public candidate API. |
| `dialogue_scope.py` | Bind a catalogue scope with a conversational measurement request to current originals. |
| `r1-catalogue.json` | 数据记录。可查看 `total`、`passed`、`wrong_quotes`、`visible_wrong_quotes`。 |
| `r1-measurement.json` | 数据记录。可查看 `total`、`passed`、`wrong_quotes`、`visible_wrong_quotes`。 |
| `r2-candidate-check.json` | 数据记录。可查看 `total`、`passed`、`wrong_quotes`、`visible_wrong_quotes`。 |
| `r2-catalogue.json` | 数据记录。可查看 `total`、`passed`、`wrong_quotes`、`visible_wrong_quotes`。 |
| `r2-first-implementation.json` | 数据记录。可查看 `total`、`passed`、`wrong_quotes`、`visible_wrong_quotes`。 |
| `regression.json` | 回归记录。可查看 `tests`、`totals`。 |
| `replay_exposed.py` | 回放开放的 Python 实现。 可从 `predict` 读取具体处理过程。 |

## 配置与使用

从仓库根目录运行 `python reproduce.py ranking` 可对已保存的排序预测复算指标，结果写在 runs/ranking-comparison.json。完整训练的环境和参数见仓库根目录的训练指南.md。
