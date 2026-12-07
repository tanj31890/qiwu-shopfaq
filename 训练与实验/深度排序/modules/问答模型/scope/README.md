# 范围

范围用于定位顾客问题对应的资料、订单或对话记录。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `verified/` | 已核实。包含 4 个 JSON 文件、1 个 JSONL 文件。 |
| `baseline-expanded.json` | 对照扩展记录。可查看 `total`、`passed`、`checks`。 |
| `candidate.json` | 候选记录。可查看 `total`、`passed`、`checks`。 |
| `check_measurement.py` | Development controls for final field/source directives and live catalogue changes. |
| `check_regressions.py` | Replay earlier development controls through the public candidate API. |
| `first-expanded.json` | 首次扩展记录。可查看 `total`、`passed`、`checks`。 |
| `measurement_scope.py` | Distinguish an unquoted measurement request from a named catalogue source. |
| `prior.json` | 数据记录。可查看 `tests`、`totals`。 |
| `replay_exposed.py` | 回放开放的 Python 实现。 可从 `predict` 读取具体处理过程。 |

## 配置与使用

从仓库根目录运行 `python reproduce.py ranking` 可对已保存的排序预测复算指标，结果写在 runs/ranking-comparison.json。完整训练的环境和参数见仓库根目录的训练指南.md。
