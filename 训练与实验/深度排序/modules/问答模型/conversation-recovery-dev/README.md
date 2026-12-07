# 对话恢复开发集

对话恢复开发集用于定位顾客问题对应的资料、订单或对话记录。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `build.py` | 构建的 Python 实现。 可从 `add` 读取具体处理过程。 |
| `cases.json` | 用例记录。可查看 `id`、`family`、`slice`、`turns`。 |

## 配置与使用

从仓库根目录运行 `python reproduce.py ranking` 可对已保存的排序预测复算指标，结果写在 runs/ranking-comparison.json。完整训练的环境和参数见仓库根目录的训练指南.md。
