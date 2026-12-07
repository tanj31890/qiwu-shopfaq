# 判断首选资料能否支持回答

候选资料总能排出第一名，但首位字段未必包含顾客要核实的信息。报告方法图在字段排序之后设置了证据核对环节。本目录为该环节拟合参数：输入包括首位分、领先分差以及文本覆盖特征，输出用于判断能否采用该字段。

## 目录结构

| 文件或子目录 | 作用 |
| --- | --- |
| `field-support-training.json` | 同一问句在正确字段可用和缺失时的候选分数与标注。 |
| `fit_field_support.py` | 根据训练记录拟合特征权重和判定阈值。 |
| `field_support.json`、`field_support.py` | 拟合完成的参数及推理时的特征计算和支持度判定。 |
| `README.md` | 本页，说明目录内容、使用入口与示例。 |

### 如何阅读负的阈值

`threshold` 与 `confidence` 返回的线性组合分数使用同一尺度，分数来自标准化特征和加权求和。读取约 −0.675 的阈值时，应把它和同一模型算出的支持度比较；原始候选排名、首位得分和百分比命中率各自使用不同尺度。

## 训练记录与字段分数

候选排第一后还要判断该字段能否支持回答。阅读 `field-support-training.json` 对应的训练材料时可关注两个相邻候选都很相似的情况；随后对照 `field_support.py` 看首位分差和文本覆盖怎样影响回答。

`field-support-training.json` 保存训练问题及候选资料；`fit_field_support.py` 按商品族分为五折，在留出的一折产生预测，用汇总分数选择阈值，最后用全部训练样本拟合参数。`field_support.json` 保存部署参数，`field_support.py` 提供推理逻辑。

## 用自己的输出文件拟合阈值

在本目录执行 `python fit_field_support.py field-support-training.json <排序权重路径> field-support-local.json`。最后一个参数指定本机输出。与随附参数比较时，可分别读取 `threshold` 和 `parameters`，从而区分通过门槛与各项特征的作用。

### 从仓库根目录复现课程参数

拟合使用标准库。从仓库根目录运行下面的命令，输入与报告相同的训练材料和排序权重；最后一个路径接收本次输出。

```sh
python 训练与实验/资料置信度/fit_field_support.py 训练与实验/资料置信度/field-support-training.json 商城系统/modules/实验评估/field-selection/selected.pt field-support-local.json
```

训练输入的 `train` 含 118 条记录。用相同输入拟合时，输出 `threshold` 约为 −0.674501，`parameters` 可与随附文件逐项比较。这个数值是对模型评分和覆盖特征进行组合之后的判定阈值；正确字段是否排在第一位由另一项排序指标衡量。

用 `field_support.py` 阅读一次判断时，可顺着三个函数看。`overlaps` 计算问题中连续两个或四个字符能在字段描述中找到的比例，`features` 把首位分、领先分差和文本覆盖组合起来，`confidence` 用训练得到的均值、尺度和权重计算最后的分数。

## 同一件雨衣，缺少正确字段时会发生什么

训练材料中有一道问题“后领那条线到下缘隔多少”。完整候选里，“衣身后中长”对应从后领中点量到下摆；移除该项后还剩胸围和穿戴方式。对照这条记录的 `full` 与 `missing`，可以看到其余字段仍然有模型分数。置信度判断决定此时能否据此回答。

## 从训练例到参数文件

先在 `field-support-training.json` 找一条含 `full` 和 `missing` 的问法，观察移除正确字段后哪些候选还在。再读 `fit_field_support.py` 的 `views`、`fit`、`select`，分别追踪样本组织、拟合和参数选择。部署侧在 `field_support.py` 读取拟合产物。

## 正确字段缺失时，第一名还代表什么？

在仓库根目录运行下例。它从训练材料中取出一条问衣长的记录，将两个候选集合的第一名并排显示。

```python
import json
from pathlib import Path

path = Path("训练与实验/资料置信度/field-support-training.json")
rows = json.loads(path.read_bytes())["train"]
item = next(row for row in rows if row["question"] == "校服外面罩起来，后领那条线到下缘隔多少？")
for key in ("full", "missing"):
    scores = item[key]
    first = max(scores, key=scores.get)
    print(key, first, round(scores[first], 2))
```

完整候选中的首位是“衣身后中长”（4.75）。移除该字段后，“穿戴方式”（−5.94）排到首位，但它无法提供从后领到下摆的长度。这组配对说明了为什么排序之后还要结合分差和文本覆盖决定是否采用该项资料。

上一级：[如何从训练材料读到报告结论](../README.md)。
