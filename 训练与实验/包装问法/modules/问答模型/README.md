# 问答模型

这里按职责组织问答模型，便于从商城操作找到实现。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `order-evidence/` | 订单证据。包含 3 个 PY 文件。 |

## 配置与使用

用安装了商城依赖的解释器，从仓库根目录启动 `python 商城系统/start.py --demo-login`；另开终端运行 `python 训练与实验/包装问法/checks/purchased-package-eval.py http://127.0.0.1:8761 --output packaging-local.json`。逐题核对所选商品、单位和回答。
