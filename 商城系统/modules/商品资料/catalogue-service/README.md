# 商品目录服务

商品目录服务用于把商品来源、规格与可查询的资料关联起来。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `shopfaq/` | 商城问答。包含 191 个 PY 文件、1 个 JSON 文件。 |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
