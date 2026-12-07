# 商品对比

商品对比用于把商品选择、咨询和订单操作呈现在浏览器中。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `catalogue.py` | Versioned fixture sheets for the local simulated comparison counter. |
| `comparison.py` | Answer independent, explicitly scoped questions from simulated product documents. |

## 配置与使用

从仓库根目录运行 `python reproduce.py ranking` 可对已保存的排序预测复算指标，结果写在 runs/ranking-comparison.json。完整训练的环境和参数见仓库根目录的训练指南.md。
