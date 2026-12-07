# 有据泛化

有据泛化用于定位顾客问题对应的资料、订单或对话记录。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `first-verified/` | 首次已核实。按原始r1等内容分目录查看。 |
| `grounded.py` | Confirm an explicitly identified original publication row from the buyer's words. |
| `guided.py` | Send all offered questions before opening any answer labels for analysis. |
| `host.py` | Integrate source-backed decisions and clarification into the ordinary public adjudicator. |
| `verify.py` | Run reproducible tests through the ordinary loopback application. |
| `workspace-pins.json` | 数据记录。 |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
