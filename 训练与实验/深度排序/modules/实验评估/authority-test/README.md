# 来源测试

来源测试用于复查同一批题目在给定条件下的输出。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `benchmark.py` | Export, bind and grade the synthetic retail reasoning panel. |
| `scenarios.py` | Independent synthetic retail scenarios and their adjudication records. |
| `self_check.py` | Verify scoring, evidence provenance, and tamper rejection with synthetic responses. |

## 配置与使用

从仓库根目录运行 `python reproduce.py ranking` 可对已保存的排序预测复算指标，结果写在 runs/ranking-comparison.json。完整训练的环境和参数见仓库根目录的训练指南.md。
