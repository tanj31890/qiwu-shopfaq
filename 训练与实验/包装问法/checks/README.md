# 测试

这里集中保存测试的配套材料。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `package-training-materials.json` | 包装训练材料记录。可查看 `train`、`short_dev`、`long_dev`。 |
| `purchased-package-eval.py` | Evaluate packaging questions in the authenticated purchased-item HTTP flow. |
| `purchased-package-panel.tsv` | 按制表符分列。 |
| `quantity-intent-supervision.json` | 数量意图监督信号记录。可查看 `train`。 |
| `train-package-understanding.py` | Train a small package extraction head without altering the local BGE weights. |
| `train-quantity-intent.py` | Train a six-way quantity frame head on frozen local BGE features. |

## 配置与使用

用安装了商城依赖的解释器，从仓库根目录启动 `python 商城系统/start.py --demo-login`；另开终端运行 `python 训练与实验/包装问法/checks/purchased-package-eval.py http://127.0.0.1:8761 --output packaging-local.json`。逐题核对所选商品、单位和回答。
