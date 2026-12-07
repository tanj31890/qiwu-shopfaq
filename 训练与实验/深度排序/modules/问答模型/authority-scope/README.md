# 来源范围

来源范围用于定位顾客问题对应的资料、订单或对话记录。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `authority-expanded-before.json` | 来源扩展执行前记录。可查看 `passed`、`total`、`rows`。 |
| `authority-round1.json` | 数据记录。可查看 `passed`、`total`、`rows`。 |
| `candidate.json` | 候选记录。可查看 `passed`、`total`、`rows`。 |
| `check_questions.py` | 检查问题的 Python 实现。 可从 `original`、`directory` 读取具体处理过程。 |
| `check_regressions.py` | Replay existing handcrafted development controls with the uncertainty gate. |
| `question_scope.py` | Require affirmative catalogue scope before a directory click can quote a value. |
| `regression.json` | 回归记录。可查看 `checks`、`totals`。 |
| `scope-expanded-before.json` | 范围扩展执行前记录。可查看 `passed`、`total`、`rows`。 |
| `scope-round1.json` | 数据记录。可查看 `passed`、`total`、`rows`。 |

## 配置与使用

从仓库根目录运行 `python reproduce.py ranking` 可对已保存的排序预测复算指标，结果写在 runs/ranking-comparison.json。完整训练的环境和参数见仓库根目录的训练指南.md。
