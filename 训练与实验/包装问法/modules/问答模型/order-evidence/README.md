# 订单证据

订单证据用于定位顾客问题对应的资料、订单或对话记录。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `package_understanding.py` | Experimental package parser from frozen local BGE embeddings and encoder layers. |
| `purchase_quantity.py` | Compute whole sales units from an explicitly published packaging chain. |
| `quantity_language.py` | Read the object and scope of a Chinese quantity or accessory question. |

## 配置与使用

用安装了商城依赖的解释器，从仓库根目录启动 `python 商城系统/start.py --demo-login`；另开终端运行 `python 训练与实验/包装问法/checks/purchased-package-eval.py http://127.0.0.1:8761 --output packaging-local.json`。逐题核对所选商品、单位和回答。
