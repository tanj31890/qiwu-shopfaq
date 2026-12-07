# 包装问法

从商品描述识别每包装多少、包含什么，并与订单购买件数区分。题目面板和训练材料放在 checks 中，商城读取答案的逻辑在 modules 中。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `checks/` | 测试。包含 3 个 PY 文件、2 个 JSON 文件。 |
| `modules/` | 功能模块。按问答模型等内容分目录查看。 |

## 配置与使用

用安装了商城依赖的解释器，从仓库根目录启动 `python 商城系统/start.py --demo-login`；另开终端运行 `python 训练与实验/包装问法/checks/purchased-package-eval.py http://127.0.0.1:8761 --output packaging-local.json`。逐题核对所选商品、单位和回答。
