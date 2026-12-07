# 目录复核

目录复核用于复查同一批题目在给定条件下的输出。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `exposed-regression/` | 开放回归。包含 3 个 JSON 文件。 |
| `after.json` | 售后记录。可查看 `passed`、`total`、`checks`。 |
| `axes-controls.json` | 维度控制条件记录。可查看 `module`、`passed`、`total`、`results`。 |
| `before.json` | 执行前记录。可查看 `passed`、`total`、`checks`。 |
| `check_directory.py` | Exercise a fictional dosing controller's public menu, physical buttons and live revisions. |
| `check_live_click.py` | Capture the actual button before a catalogue revision and dispatch it after revision. |
| `code.json` | 代码记录。可查看 `files`、`protocol`。 |
| `directory_workflow.py` | Resolve a click against the trusted field directory, then quote the current original. |
| `live-clicks.json` | 数据记录。 |
| `quantities-controls.json` | 数量控制条件记录。可查看 `tests`、`passed`、`total`。 |
| `replay.py` | 回放的 Python 实现。 可从 `predict`、`grade` 读取具体处理过程。 |

## 配置与使用

从仓库根目录运行 `python reproduce.py ranking` 可对已保存的排序预测复算指标，结果写在 runs/ranking-comparison.json。完整训练的环境和参数见仓库根目录的训练指南.md。
