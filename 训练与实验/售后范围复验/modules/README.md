# 功能模块

这里按职责组织程序与数据，便于从商城操作找到实现。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `问答模型/` | 咨询分流、证据排序、对话回看和按成交规格读取答案。 |

## 配置与使用

先从仓库根目录运行 `python prepare_models.py`，再进入“训练与实验/售后范围复验”，按 environment.json 配置 CPU 环境。执行 `python after_scope_reproduce.py run --encoder ../../商城系统/models/bge-small-zh-dialogue`，在 reproduction-result.json 中查看盲测指标。
