# 商城业务

这里按职责组织商城业务，便于从商城操作找到实现。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `authority-runtime/` | 来源运行逻辑。包含 2 个 PY 文件。 |
| `catalogue-runtime/` | 商品目录运行逻辑。包含 2 个 PY 文件。 |
| `choice-route/` | 选择分流。包含 4 个 PY 文件、1 个 LOG 文件。 |
| `commerce-context/` | 交易上下文。包含 3 个 PY 文件。 |
| `comparison-runtime/` | 对比运行逻辑。包含 2 个 PY 文件。 |
| `delivery/` | 配送。包含 1 个 PY 文件、1 个 JSON 文件。 |
| `directory-runtime/` | 目录运行逻辑。包含 2 个 PY 文件。 |
| `inventory-corrections/` | 库存修订。包含 3 个 PY 文件。 |
| `measurement-choices/` | 测量选项。包含 1 个 LOG 文件、1 个 PY 文件。 |
| `measurement-physical/` | 测量实物。包含 3 个 PY 文件、1 个 JSON 文件。 |
| `measurement-runtime/` | 测量运行逻辑。包含 2 个 PY 文件。 |
| `option-selection/` | 选项选择。包含 5 个 JSON 文件、4 个 PY 文件。 |
| `refund/` | 退款。包含 3 个 PY 文件、1 个 JSON 文件。 |
| `refund-choice/` | 退款选择。包含 10 个 PY 文件。 |
| `refund-runtime/` | 退款运行逻辑。包含 3 个 JSON 文件、1 个 PY 文件。 |
| `scope-runtime/` | 范围运行逻辑。包含 2 个 PY 文件。 |
| `simulation-sim-runtime/` | 场景场景运行逻辑。包含 5 个 PY 文件。 |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
