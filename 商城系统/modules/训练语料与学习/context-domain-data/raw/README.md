# 原始资料

上下文领域数据用于组织训练输入并学习问法与证据的对应关系。本层保存原始资料材料。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `LICENSE.CrossWOZ.txt` | 上游材料的许可条款与署名要求。 |
| `test.json.zip` | 打包的资料，可先查看包内目录。 |
| `train.json.zip` | 打包的资料，可先查看包内目录。 |
| `val.json.zip` | 打包的资料，可先查看包内目录。 |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
