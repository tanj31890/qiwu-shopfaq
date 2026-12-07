# 流程场景流程

流程场景流程用于定位顾客问题对应的资料、订单或对话记录。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `candidate-final/` | 候选最终。包含 1 个 JSON 文件。 |
| `replay/` | 回放。包含 1 个 JSON 文件。 |
| `check.py` | Replay the independent scenario panel against a local temporary shop. |
| `host.py` | Run the simulated shop with authenticated compound order reads. |
| `panel.json` | 题组记录。可查看 `order_reads`、`public_scenarios`、`claim`。 |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
