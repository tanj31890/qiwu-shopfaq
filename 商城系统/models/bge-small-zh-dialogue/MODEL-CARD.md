# 中文对话编码器

本项目使用北京智源人工智能研究院（BAAI）发布的 BGE 中文小型编码器。它把顾客的一句话转换为向量，商城的分类头据此区分顾客原话、客服原答、较早提问、重新核对和业务咨询。

分词器文件、编码器配置和课程训练得到的 intent.json 位于本目录。首次运行项目根目录的 `python prepare_models.py` 会下载编码器权重。复现实验时使用同一套分词器与编码器，运行 `python reproduce.py dialogue` 可重新拟合意图分类头。上游模型使用 MIT 许可。

[BAAI 原始模型卡、使用示例与引用方式](https://huggingface.co/BAAI/bge-small-zh-v1.5)
