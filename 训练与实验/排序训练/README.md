# 排序训练

排序实验的起始适配器。在相同初始化下训练，才能与报告中的训练设置对应。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `起始权重.pt` | PyTorch 保存的模型参数。 |

## 配置与使用

阅读样本可直接打开数据文件。完整排序训练使用 Linux 和单张 A100 80 GB。在仓库根目录安装 requirements-training.txt 中的依赖，运行 `python prepare_models.py`，再用 `python reproduce.py train --out runs/ranker` 训练；开发集选出的参数保存为 selected.pt。
