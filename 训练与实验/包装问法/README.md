# 每包装多少与订单买了多少

“这单几件”和“每盒几件”可能都含有数量词。前者查订单；后者必须找到包装内的对象、单位及其相互关系。报告的包装解析实验在短问和长问上分别测试，将类型、对象和单位同时正确计为严格匹配。

`checks/package-training-materials.json` 按训练、短问开发和长问开发保存材料；`train-package-understanding.py` 与 `train-quantity-intent.py` 位于同一目录，分别训练包装理解和数量意图。`modules/问答模型/order-evidence/` 保存应用这些信息的解析程序。报告图表目录的 `包装语义全开发集.json` 保存开发问法的结果，共 553 条短问和 560 条长问。

复查顾客最终收到的回答时，在仓库根目录启动商城，再执行 `python 训练与实验/包装问法/checks/purchased-package-eval.py http://127.0.0.1:8761 --output packaging-local.json`。这项回放使用已购商品和当前账号，阅读回执时要同时核对成交商品与包装单位。
