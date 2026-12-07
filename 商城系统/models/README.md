# 模型文件

字段排序模型负责找资料，对话编码器负责区分追问意图。两套模型在 CPU 上即可推理。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `bge-reranker-v2-m3/` | 排序器把问题与一条候选资料拼成一对，逐对评分；商城再按分数选出能够支持回答的字段。 |
| `bge-small-zh-dialogue/` | 顾客说“我刚问什么”和“你刚怎么答的”时，系统用同一中文编码器提取句子表示，再由分类头确定要读取哪一方的发言。 |
| `BGE-LICENSE.txt` | 上游材料的许可条款与署名要求。 |
| `BGE-MODEL-CARD.md` | 排序基座的项目用途、权重准备方式及上游引用入口。 |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
