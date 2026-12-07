# 购物界面

这里按职责组织购物界面，便于从商城操作找到实现。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `product-comparison/` | 商品对比。包含 2 个 PY 文件。 |
| `product-dimensions/` | 商品尺寸。包含 2 个 PY 文件。 |

## 配置与使用

从仓库根目录运行 `python reproduce.py ranking` 可对已保存的排序预测复算指标，结果写在 runs/ranking-comparison.json。完整训练的环境和参数见仓库根目录的训练指南.md。
