# 上下文状态接口响应

上下文状态接口响应用于定位顾客问题对应的资料、订单或对话记录。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `final-controls/` | 最终控制条件。包含 1 个 JSON 文件。 |
| `final-fresh/` | 最终独立。包含 1 个 JSON 文件。 |
| `final-historical/` | 最终对照。包含 1 个 JSON 文件。 |
| `final-independent/` | 最终独立。包含 1 个 JSON 文件。 |
| `acceptance.json` | 验收记录。可查看 `independent`、`historical`、`fresh`、`controls`。 |
| `check_dist.py` | Replay from a fresh extraction of the three exact shipped archives. |
| `controls.py` | End-to-end controls with independently chosen public and private questions. |
| `ground_state.py` | Check the meaning of copied spans against the buyer's whole request and sealed source. |
| `host.py` | 服务端的 Python 实现。 可从 `install` 读取具体处理过程。 |
| `package.py` | 包装的 Python 实现。 可从 `pack` 读取具体处理过程。 |
| `report.py` | Summarize paired ordinary HTTP results and explicit state-provider fault controls. |
| `state_wire.py` | Strict, local-only transport for an evidence-backed dialogue state proposal. |
| `verify.py` | 验证的 Python 实现。 可从 `service`、`fresh_cases` 读取具体处理过程。 |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
