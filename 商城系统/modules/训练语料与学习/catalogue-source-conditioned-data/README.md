# 商品目录来源条件下的数据

商品目录来源条件下的数据用于组织训练输入并学习问法与证据的对应关系。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `groups.json` | 数据记录。可查看 `group`、`anchor_publisher`、`split`、`changed_turn`。 |
| `inputs.jsonl` | 输入记录。可查看 `id`、`turns`。 |
| `labels.jsonl` | 标注记录。可查看 `id`、`index`、`group`、`judgment`。 |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
