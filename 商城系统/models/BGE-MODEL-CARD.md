# 商品字段排序使用的 BGE 基座

北京智源人工智能研究院（BAAI）发布的 BGE 多语种重排序器接收一对文本并输出相关性分数。商城将顾客问题与同一成交规格下的每个候选字段分别配对。字段排序实验比较同一基座冻结时和加载课程 LoRA 参数后的首位命中数。

`bge-reranker-v2-m3/` 保存基座配置与分词器。首次在仓库根目录运行 `python prepare_models.py` 准备权重；重新计算报告中的多轮问题时，运行 `python 训练与实验/课程报告复现/rescore_context.py --out context-local.json`。输出文件给出每道题在完整前文与仅用当前问句时的候选字段顺序。

公开基座采用 Apache License 2.0，许可文本见同目录 BGE-LICENSE.txt。[BAAI 原始模型卡、加载示例与引用方式](https://huggingface.co/BAAI/bge-reranker-v2-m3)
