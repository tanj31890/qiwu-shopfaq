# 最终拟合

物流排名用于定位顾客问题对应的资料、订单或对话记录。本层保存最终拟合材料。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `full/` | 完整。包含 1 个 JSONL 文件、1 个 JSON 文件。 |
| `receipt.json` | 数据处理回执。可查看 `cpu_resume_equal`、`paused_step`、`final_step`、`fitted`。 |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
