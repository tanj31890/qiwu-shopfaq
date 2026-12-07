# 资料置信度

用候选分数及词组覆盖判断首选资料能否支持回答。训练记录、拟合程序和推理参数按文件分列。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `field-support-training.json` | 拟合资料置信度的训练样本，包含问题、候选字段和正确字段。 |
| `field_support.json` | 字段置信度模型的参数与通过阈值，供推理读取。 |
| `field_support.py` | 对候选资料计算支持度，判断能否据此回答。 |
| `fit_field_support.py` | 从评分记录拟合参数与阈值，将结果写入指定 JSON。 |

## 配置与使用

训练按商品族分成五折，每一折用其余商品族拟合参数，再为该折产生分数。程序汇总各折结果选择阈值，最后用全部训练样本拟合部署参数。

拟合脚本依次接收训练 JSON、排序权重和输出 JSON。从本目录运行 `python fit_field_support.py field-support-training.json <排序权重路径> field-support-local.json`，比较输出中的 threshold 和 parameters。
