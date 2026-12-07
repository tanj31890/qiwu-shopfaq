# 商品目录语料

商品目录服务用于把商品来源、规格与可查询的资料关联起来。本层保存商品目录语料材料。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `cold/` | 冷启动。包含 2 个 JSONL 文件。 |
| `dev/` | 开发集。包含 4 个 JSONL 文件。 |
| `train/` | 训练集。包含 4 个 JSONL 文件。 |
| `audit.py` | 核对的 Python 实现。 可从 `jsonl`、`normalized` 读取具体处理过程。 |
| `build.py` | Rebuild fictional catalogs, supervised examples, groups and blinded-family manifests. |
| `catalog.py` | Authored fictional specifications. Each family stays in exactly one split. |
| `dev_bge.json` | 开发集BGE记录。可查看 `device`、`snapshot`、`corpus`、`ranks_only`。 |
| `dev_rank.py` | Rank real development candidate sets using an offline local cross-encoder on CPU. |
| `dialogues.py` | Individually written shopping situations, beyond the crossed specification probes. |
| `manifest.json` | 清单记录。可查看 `provenance`、`splits`。 |
| `qa.json` | 数据记录。可查看 `checks`、`train`、`dev`、`family_count`。 |
| `review_http.py` | Independent, deliberately adversarial public catalog probes on the real HTTP endpoint. |
| `review_http_first.json` | 复核接口响应首次记录。可查看 `scope`、`arms`。 |
| `review_probes.json` | 数据记录。可查看 `id`、`query`、`want`、`target`。 |
| `tiny_smoke.json` | 数据记录。可查看 `role`、`fingerprint`、`config`、`observed_initial`。 |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
