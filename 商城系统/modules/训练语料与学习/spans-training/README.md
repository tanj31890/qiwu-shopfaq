# 文本片段训练

文本片段训练用于组织训练输入并学习问法与证据的对应关系。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `final-bge-cpu/` | 最终BGECPU。包含 1 个 JSON 文件。 |
| `check_lora.py` | 实现本文件所述功能的 Python 模块。 |
| `check_release.py` | 检查交付的 Python 实现。 |
| `model.py` | Shared Transformers model loader for frozen-head and LoRA comparisons. |
| `package.py` | Verify training inputs against the exact deployed catalogue and package the preflight handoff. |
| `preflight-receipt.json` | 运行准备检查收货记录。 |
| `probe.py` | Measure actual candidate throughput and peak memory on one isolated A100. |
| `protocol.py` | Shared, answer-free model input and supervised data handling. |
| `rank-only-receipt.json` | 排名单项收货记录。可查看 `evaluation_only`、`oracle_selects`、`counts`、`comparison`。 |
| `requirements.txt` | 依赖的文本资料。 |
| `serve.py` | Score locally proposed public evidence candidates using a saved classifier. |
| `smoke-receipt.json` | 基本功能收货记录。可查看 `backbone`、`optimizer_steps`、`equal_resume`、`ranked`。 |
| `smoke.py` | Check both backbone code paths, resume equivalence and the real rank HTTP response. |
| `stage_qwen.py` | Stage the official 4B model on disk before the GPU allocation starts. |
| `train.py` | Fit the same four-way applicability objective on a local BGE or Qwen backbone. |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
