# 同一问题下的证据排序

报告中“正确字段排在首位”指的是在一道题给定的候选集合内比较。以配料问题为例，配料表、口味和包装规格可能都来自同一商品。训练要求模型区分这些相近字段；只认出商品名称还不足以答题。

一次训练样本包含一个问题及一组候选。训练规模按问题组统计，计算量还取决于各组候选数。比较排序表现时，在每组中找出第一个正确候选，再对各组汇总。

## 读一条训练样本

实际训练数据位于 `modules/问答模型/order-evidence/conversation-fit/`。`train.jsonl` 和 `dev.jsonl` 每行一组，分别有 56,628 和 1,506 组。`turns` 给出对话，`focus` 是本轮要回答的问题，`ids` 列出候选编号，`gold` 指向支持回答的证据。用 `cards.json` 查候选正文，用 `descriptions.json` 查字段说明。统计样本组数时一行算一组；统计问句与证据配对数时应累加每行的候选数。报告的语料结构图同时呈现这两个量。

### 顺着一条真实样本找到字段

在仓库根目录用 Python 标准库运行下面的代码。它读取训练文件首行，再用正确候选的编号取回证据卡和字段说明，整个过程无需下载模型。

```python
import json
from pathlib import Path

data = Path("训练与实验/深度排序/modules/问答模型/order-evidence/conversation-fit")
with (data / "train.jsonl").open(encoding="utf-8") as rows:
    sample = json.loads(next(rows))
cards = json.loads((data / "cards.json").read_bytes())
descriptions = json.loads((data / "descriptions.json").read_bytes())
target = sample["gold"]
print(sample["turns"], len(sample["ids"]))
print(cards[target], descriptions[target], sep="\n")
```

这条样本先给出打印机型号 Brother HL-L2405W，再问“外纸箱长宽高？”，共有 16 个候选。正确证据卡的字段名是 `Carton Dimensions`，字段说明是“用于包裹货品的运输外箱的各边尺寸”。候选中也有同一型号的机身尺寸。模型需要同时理解“尺寸”这个属性和“外纸箱”这个对象，才能区分两张卡。

## 从训练到报告

`modules/训练语料与学习/` 保存样本构建和训练程序，`modules/实验评估/` 保存按任务组织的评估材料，其余对照目录保留相应输入与评分脚本。统一训练入口为仓库根目录的 `reproduce.py`。在 Linux 上安装 `requirements-training.txt`，准备公开模型后，执行 `python reproduce.py train --out runs/ranker`。参考配置为单张 A100 80 GB、BF16、有效批量 24、学习率 0.00001。

训练程序从开发集选择 `selected.pt`。报告中的 461 道同题比较另用固定候选与标注评估这项能力：课程模型首位命中 406 道，冻结交叉编码器命中 370 道。若只想核对这两个数字，可直接在“课程报告复现”目录复算已有预测。

## 选择初始化方式

仓库根目录的训练入口默认使用 `训练与实验/排序训练/起始权重.pt`。若已有与基座配套的起始适配器，可以运行 `python reproduce.py train --initial-adapter <适配器路径> --out runs/custom-ranker`；从公开基座新建 LoRA 则使用 `--from-base` 和另一个输出目录。首次初始化的选择会影响复现结果。

继续中断的同一次训练时，使用原来的输出目录、初始化方式和 `--resume`。本实验每 25 次更新保存断点，每 2,360 次更新评估，评估微批量为 4；最终用于商城推理的参数为 `selected.pt`。若只想先验证环境能恢复参数，可在准备好 CPU 模型依赖后执行 `python reproduce.py resume-demo`，它会在小样本上比较恢复训练与连续训练的参数。

默认有效批量为 24 组、微批量为 12 组，处理两个微批量后更新一次参数。两轮训练共更新 4,720 次，在第 2,360 和 4,720 次更新后评估。要复现课程配置，请沿用起始适配器；改变初始化时，为新的实验单独指定输出目录。

## 选用哪一项输出继续实验

看学习过程可读训练目录里的 `training.json`；用同一模型比较两种问句输入，需要选出的 `selected.pt` 和相配的基座；恢复中断的训练则沿用整个输出目录。三种用途分别需要训练指标、推理参数、可恢复的训练状态。

## 区分训练输入、候选预测与选模结果

要复算训练规模，在样本文件按行计问题、按候选计配对；要比较算法，读固定题面上各模型给出的字段名次；要把模型用于商城，读训练输出中的推理参数。三者的单位分别是问题组、一道题里候选的名次和一组可加载的参数。

上一级：[如何从训练材料读到报告结论](../README.md)。
