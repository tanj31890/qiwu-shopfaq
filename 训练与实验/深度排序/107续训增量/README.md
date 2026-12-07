# 107续训增量

这里集中保存107续训增量的配套材料。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `cards-extension.json` | 证据卡扩展记录。 |
| `data-manifest.json` | 数据清单记录。可查看 `input`、`output`、`rows`。 |
| `dev-extension.jsonl` | 开发集扩展记录。可查看 `focus`、`gold`、`ids`、`market_category`。 |
| `input-manifest.txt` | 训练包输入清单，供启动脚本识别配套文件。 |
| `launch_continuation107.sh` | Shell 脚本，用于启动continuation107。 |
| `train-extension.jsonl` | 训练集扩展记录。可查看 `focus`、`gold`、`ids`、`scenario`。 |

## 配置与使用

从仓库根目录运行 `python reproduce.py ranking` 可对已保存的排序预测复算指标，结果写在 runs/ranking-comparison.json。完整训练的环境和参数见仓库根目录的训练指南.md。
