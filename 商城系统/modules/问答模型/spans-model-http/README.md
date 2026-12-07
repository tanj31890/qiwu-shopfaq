# 文本片段模型接口响应

文本片段模型接口响应用于定位顾客问题对应的资料、订单或对话记录。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `actual-bge-http/` | 实测BGE接口响应。包含 1 个 JSON 文件。 |
| `evaluation-only/` | 评估单项。按对照、独立等内容分目录查看。 |
| `final-lora-http/` | 最终LoRA接口响应。包含 1 个 JSON 文件。 |
| `upper-all-historical/` | 上界全量对照。包含 1 个 JSON 文件。 |
| `upper-all-independent/` | 上界全量独立。包含 1 个 JSON 文件。 |
| `candidate_text.py` | The same six public, non-answer metadata fields for training and live ranking. |
| `compare.py` | Join an off-mode receipt to a model-mode replay of precisely the same raw turns. |
| `host.py` | 服务端的 Python 实现。 可从 `install` 读取具体处理过程。 |
| `rank_client.py` | Loopback-only client for the offline evidence-applicability classifier. |
| `replay.py` | Run the ordinary application in one model mode and score its public HTTP responses. |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
