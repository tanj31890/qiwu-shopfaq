# 每包装多少与订单买了多少

“这单几件”和“每盒几件”可能都含有数量词。前者查订单；后者必须找到包装内的对象、单位及其相互关系。报告的包装解析实验在短问和长问上分别测试，将类型、对象和单位同时正确计为严格匹配。

`checks/package-training-materials.json` 按训练、短问开发和长问开发保存材料；`train-package-understanding.py` 与 `train-quantity-intent.py` 位于同一目录，分别训练包装理解和数量意图。`modules/问答模型/order-evidence/` 保存应用这些信息的解析程序。报告图表目录的 `包装语义全开发集.json` 保存开发问法的结果，共 553 条短问和 560 条长问。

复查顾客最终收到的回答时，在仓库根目录启动商城，再执行 `python 训练与实验/包装问法/checks/purchased-package-eval.py http://127.0.0.1:8761 --output packaging-local.json`。这项回放使用已购商品和当前账号，阅读回执时要同时核对成交商品与包装单位。

## 分开复现“解析问句”和“查询商品”

要重新计算报告中 1,113 条开发问法的解析结果，先准备商城权重，再从仓库根目录运行 `python 训练与实验/报告图表/复跑包装语义全开发集.py`。程序读取相同题目分别运行两种解析设置，将结果写回图表目录的 `包装语义全开发集.json`。短问与长问应分别计数；报告的严格匹配要求类型、对象和单位同时正确。

若要单独拟合包装解析头，`checks/train-package-understanding.py` 的 `--dataset` 接受含训练、短问开发与长问开发划分的 JSON，`--base` 指向本地排序基座目录。先在仓库根目录执行 `python prepare_models.py`，再运行：

```sh
python 训练与实验/包装问法/checks/train-package-understanding.py --base 商城系统/models/bge-reranker-v2-m3 --output package-head-local.pt
```

输出使用独立文件名，保留商城默认使用的参数。实际顾客回复还依赖该商品是否有随附信息，因此接口回放另外核对商品行和资料字段。

### 为什么短问有两个样本数

`package-training-materials.json` 收录训练材料 2,848 条，短问和长问开发材料各 560 条。报告评测先统一字符形式和大小写，只保留字母及数字类字符，再排除与训练问法或前面已计入的问法相同的记录。短问留下 553 条，长问留下 560 条，因此报告的分母为 1,113。

独立拟合脚本的默认配置为 8 个训练轮次、3 个 CPU 线程，AdamW 学习率为 0.003。每轮分别评估短问和长问，保存综合评分最高的解析头；输出检查点的 `short` 与 `long` 记录该轮两组表现。
