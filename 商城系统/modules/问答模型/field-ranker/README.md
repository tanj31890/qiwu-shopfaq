# 字段排序器

把顾客的问句分别与候选字段配对、评分，再选择用于回答的字段。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `bge.json` | BGE记录。可查看 `repo`、`files`、`bytes`。 |
| `field-support-training.json` | 拟合资料置信度的训练样本，包含问题、候选字段和正确字段。 |
| `field_suggestions.py` | Rank field names in a buyer-selected comparison scope. Never fetch fact values. |
| `field_support.json` | 字段置信度模型的参数与通过阈值，供推理读取。 |
| `field_support.py` | 对候选资料计算支持度，判断能否据此回答。 |
| `fit_field_support.py` | 从评分记录拟合参数与阈值，将结果写入指定 JSON。 |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
