# 同一商品下，怎样选出顾客所问的字段

“这把椅子正面有多宽”可能指整椅，也可能指座面。程序将候选字段的名称和含义交给排序模型。例如“整椅外宽”的边界是两侧最外缘，“座面前宽”的边界是坐垫前沿。模型比较问题与每种解释的匹配程度；成交规格上的具体数值由后续证据读取程序取得。

## 目录结构

| 文件或子目录 | 作用 |
| --- | --- |
| `bge.json`、`field_suggestions.py` | 基座配置和候选字段评分实现。 |
| `field_support.py`、`field_support.json` | 计算证据支持度的程序及已拟合参数。 |
| `field-support-training.json`、`fit_field_support.py` | 支持度训练样本及重新拟合参数的程序。 |
| `README.md` | 本目录说明：同一商品下，怎样选出顾客所问的字段。 |

## 配置、排序与证据判断

| 文件 | 在一次推理中的作用 |
| --- | --- |
| `bge.json`、`field_suggestions.py` | 前者记录基座配置，后者组织候选含义、加载模型并计算字段顺序。 |
| `field_support.py`、`field_support.json` | 根据最高分、领先分差和文本覆盖判断首选字段是否得到充分支持。 |
| `field-support-training.json`、`fit_field_support.py` | 保存用于学习上述判断的样本和拟合程序。每条样本可以对照正确字段在场和缺失时的候选分数。 |

## 在相同候选上改变问句

在仓库根目录安装商城 CPU 依赖、运行 `python prepare_models.py` 后，执行以下命令。输出文件使用新文件名，线程数可按电脑的 CPU 配置调整。

```sh
python 训练与实验/课程报告复现/rescore_context.py --threads 6 --out context-fields-local.json
```

输出中每道题都有两个字段列表。`current` 使用最后一句提问，`full` 加入此前对话，`gold` 是标注的正确字段。比较两个列表的第一项，就能看出前文是否改变了模型对同一商品的判断。

## 阅读模型加载与预测代码

在 `field_suggestions.py` 中，`verify_base` 对应基座文件，`attach_adapter` 对应课程适配器，`suggest` 是阅读字段建议的入口。再转到 `field_support.py` 查看首位候选如何经过支持度判断，可以把一次推理拆成排序和采纳两个决定。

上一级：[从提问到可核对的回答](../README.md)。
