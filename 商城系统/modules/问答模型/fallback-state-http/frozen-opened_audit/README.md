# 冻结已打开核对

回退状态接口响应用于定位顾客问题对应的资料、订单或对话记录。本层保存冻结已打开核对材料。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `adjudicated.json` | 裁定记录。可查看 `routes`。 |
| `summary.json` | 汇总记录。可查看 `release`、`provider`、`code_before`、`code_after`。 |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
