# 流程验收

流程验收用于复查同一批题目在给定条件下的输出。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `catalog.py` | Scoped evidence choice for two fictional catalogue renderers, using visible inputs. |
| `evaluate_sim.py` | 评估场景的 Python 实现。 可从 `single`、`resolve` 读取具体处理过程。 |
| `replay.py` | 回放的 Python 实现。 可从 `historical` 读取具体处理过程。 |
| `simulation-field-aliases.json` | 数据记录。可查看 `主机供电上限`、`供电输入功率`、`内长`、`前掌宽`。 |

## 配置与使用

从仓库根目录运行 `python reproduce.py ranking` 可对已保存的排序预测复算指标，结果写在 runs/ranking-comparison.json。完整训练的环境和参数见仓库根目录的训练指南.md。
