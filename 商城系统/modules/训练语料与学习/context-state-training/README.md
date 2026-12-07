# 上下文状态训练

上下文状态训练用于组织训练输入并学习问法与证据的对应关系。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `model-http-check/` | 模型接口响应检查。包含 1 个 JSON 文件。 |
| `operation-r1/` | 操作r1。包含 1 个 JSONL 文件、1 个 JSON 文件。 |
| `paired-http-check/` | 配对接口响应检查。包含 1 个 JSON 文件。 |
| `product-base/` | 商品基座。包含 1 个 JSON 文件、1 个 JSONL 文件。 |
| `product-paired/` | 商品配对。包含 1 个 JSON 文件、1 个 JSONL 文件。 |
| `product-transfer/` | 商品迁移。包含 1 个 JSONL 文件、1 个 JSON 文件。 |
| `rbt3/` | rbt3。包含 1 个 JSON 文件。 |
| `bge-contrast.json` | BGE对照记录。可查看 `parameters`、`paired`、`support_above_conflict`、`ties`。 |
| `bge_contrast.py` | Measure the official larger BGE cross-encoder on the exact same dev contrasts. |
| `business.log` | 程序运行时保存的日志。 |
| `business_host.py` | Force the verified catalogue bridge during the existing business HTTP replay. |
| `check_model.py` | Test the fitted checkpoint through the real product API with frozen thresholds. |
| `check_release.py` | 检查交付的 Python 实现。 |
| `contrast-probe.json` | 对照探查记录。可查看 `product-base`、`product-transfer`。 |
| `contrast_probe.py` | Measure ranked support on the existing two-candidate development controls. |
| `examples.py` | 实现本文件所述功能的 Python 模块。 可从 `text`、`find_span` 读取具体处理过程。 |
| `fit.py` | Train state operations or public product evidence and pointers. |
| `package.py` | 包装的 Python 实现。 可从 `files`、`zip_verified` 读取具体处理过程。 |
| `paired-contrast.json` | 配对对照记录。可查看 `product-paired`。 |
| `product-augmentation.jsonl` | 数据记录。可查看 `arm`、`candidates`、`families`、`focus`。 |
| `product-dev.jsonl` | 商品开发集记录。可查看 `candidates`、`families`、`focus`、`group`。 |
| `serve.py` | Serve learned product state proposals on loopback; the ShopFAQ bridge verifies them. |
| `stage.py` | Stage fixed official Chinese RBT3 weights using bounded, resumable HTTP ranges. |
| `state_net.py` | Shared Chinese encoder with operation, evidence and raw-text span heads. |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
