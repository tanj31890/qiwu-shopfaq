# 整理后来源

商品目录服务用于把商品来源、规格与可查询的资料关联起来。本层保存整理后来源材料。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `datum.json` | 数据记录。可查看 `schema`、`rows`。 |
| `language.json` | 语言记录。可查看 `schema`、`rows`。 |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
