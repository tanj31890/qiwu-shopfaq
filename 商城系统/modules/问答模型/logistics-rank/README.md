# 物流排名

物流排名用于定位顾客问题对应的资料、订单或对话记录。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `final-fit/` | 最终拟合。包含 1 个 JSON 文件。 |
| `http-final/` | 接口响应最终。包含 2 个 JSON 文件。 |
| `strict-context-baseline/` | 严格上下文对照。包含 1 个 JSON 文件。 |
| `business-frozen.log` | 程序运行时保存的日志。 |
| `business.log` | 程序运行时保存的日志。 |
| `calibrate.py` | Freeze a development-only confidence cutoff and report support coverage. |
| `calibration-receipt.json` | 校准收货记录。可查看 `checkpoint`、`dev`、`dev_only`、`cutoff`。 |
| `check_http.py` | Use the fitted rank model in the real two-route shadow replay. |
| `check_resume.py` | Fit a full reference and a stopped/resumed run and verify tensor equality. |
| `features.pt` | PyTorch 保存的模型参数。 |
| `features.py` | Cache the exact official BGE cross-encoder logits and classifier embeddings. |
| `fit.py` | Fit a bounded listwise residual on the published BGE relevance scores. |
| `run.py` | 运行的 Python 实现。 |
| `serve.py` | 服务的 Python 实现。 可从 `scorer` 读取具体处理过程。 |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
