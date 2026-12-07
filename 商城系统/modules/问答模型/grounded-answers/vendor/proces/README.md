# proces

有据答复用于定位顾客问题对应的资料、订单或对话记录。本层保存proces材料。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `data/` | 数据。包含 2 个 PY 文件。 |
| `util/` | 工具。包含 2 个 PY 文件。 |
| `__init__.py` | 初始化的 Python 实现。 |
| `conf.py` | 实现本文件所述功能的 Python 模块。 |
| `masking.py` | 实现本文件所述功能的 Python 模块。 可从 `mask_phone`、`mask_address` 读取具体处理过程。 |
| `preprocess.py` | 实现本文件所述功能的 Python 模块。 可从 `get_all_pipelines`、`filter_unusual_characters` 读取具体处理过程。 |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
