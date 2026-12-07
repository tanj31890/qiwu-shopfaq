# 上下文分流

上下文分流用于定位顾客问题对应的资料、订单或对话记录。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `expanded/` | 扩展。包含 1 个 JSON 文件。 |
| `off/` | 关闭。包含 1 个 JSON 文件。 |
| `old-guidance/` | 对照引导。包含 1 个 JSON 文件。 |
| `open-routing/` | 开放分流。按接口响应等内容分目录查看。 |
| `probe/` | 探查。包含 1 个 JSON 文件。 |
| `business.log` | 程序运行时保存的日志。 |
| `context_route.py` | Public product context, source-constrained field resolution and explicit manufacturer choices. |
| `field_state.py` | Closed, bilingual property and qualifier vocabulary backed by installed source contracts. |
| `guided_regression.py` | Enumerate actual visible source choices on an opened panel. Counts represent reachable options. |
| `host.py` | Run the ordinary local commerce host with an optional source-constrained public selector. |
| `regression.py` | 回归的 Python 实现。 |
| `run_controls.py` | Run ordinary HTTP with original customer turns; score first replies separately from clicks. |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
