# 对话状态

对话状态用于定位顾客问题对应的资料、订单或对话记录。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `condition_state.py` | ShopFAQ adaptation of ConvLab-3 CrossWOZ RuleDST.update (Apache-2.0). |
| `host.py` | Apply the condition event only to owner resolution. Full source proof uses the original dialogue. |
| `verify.py` | 验证的 Python 实现。 可从 `server` 读取具体处理过程。 |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
