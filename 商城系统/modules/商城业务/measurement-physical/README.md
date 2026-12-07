# 测量实物

测量实物用于处理商品选择、交易状态与顾客操作。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `final/` | 最终。按接口响应等内容分目录查看。 |
| `locked-replay/` | 固定题集回放。按接口响应等内容分目录查看。 |
| `boundary-check.json` | 边界检查记录。可查看 `route`、`case`、`triggered`。 |
| `business.log` | 程序运行时保存的日志。 |
| `check.py` | 检查的 Python 实现。 可从 `Commerce` 读取具体处理过程。 |
| `host.py` | Run the no-model course host with an anonymous visual observation guide. |
| `physical.py` | Guide local observation for a clearly identified physical marking. |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
