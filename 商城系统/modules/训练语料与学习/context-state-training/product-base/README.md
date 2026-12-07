# 商品基座

上下文状态训练用于组织训练输入并学习问法与证据的对应关系。本层保存商品基座材料。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `metrics.jsonl` | 指标记录。可查看 `split`、`epoch`、`step`、`rows`。 |
| `settings.json` | 设置记录。可查看 `init_from`、`train_limit`、`dev_limit`、`test_limit`。 |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
