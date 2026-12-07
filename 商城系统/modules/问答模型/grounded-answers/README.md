# 有据答复

有据答复用于定位顾客问题对应的资料、订单或对话记录。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `vendor/` | 第三方组件。按cn2an、proces等内容分目录查看。 |
| `check.py` | Replay public requests, read back all citations, and compare every no-proof result. |
| `scope.py` | Read a single public specification request from a confirmed owner's original turns. |
| `serve.py` | Load the scoped verifier into the public HTTP server with a fall-through to its ordinary reply. |
| `source_guard.py` | Check the cited fact against explicit output units and photographed instances. |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
