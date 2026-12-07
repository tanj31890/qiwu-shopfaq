# 商品目录复核

商品目录复核用于复查同一批题目在给定条件下的输出。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `catalogue-after.json` | 商品目录售后记录。可查看 `total`、`passed`、`checks`。 |
| `check_regressions.py` | 检查回归的 Python 实现。 |
| `check_scope.py` | Fresh public dialogue and live clicks for two fictional optical-stage catalogues. |
| `directory-before.json` | 目录执行前记录。可查看 `total`、`passed`、`checks`。 |
| `directory-expanded.json` | 目录扩展记录。可查看 `total`、`passed`、`checks`。 |
| `exact_scope.py` | Bind explicit catalogue scope declarations to whole identities before field selection. |
| `first-pass.json` | 数据记录。可查看 `total`、`passed`、`checks`。 |
| `regression.json` | 回归记录。可查看 `tests`、`totals`。 |

## 配置与使用

从仓库根目录运行 `python reproduce.py ranking` 可对已保存的排序预测复算指标，结果写在 runs/ranking-comparison.json。完整训练的环境和参数见仓库根目录的训练指南.md。
