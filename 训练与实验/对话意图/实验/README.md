# 实验

这里集中保存实验的配套材料。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `accepted-candidate.json` | 数据记录。可查看 `verified_manifest_entries`、`changed`。 |
| `calibration-results.json` | 校准结果记录。可查看 `question`、`label`、`prediction`、`scores`。 |
| `conversation-memory-live.json` | 对话记忆在线记录。可查看 `question`、`reply`。 |
| `direct-candidate.json` | 数据记录。 |
| `fixed-independent-live.json` | 数据记录。可查看 `order`、`sku`、`question`、`expected`。 |
| `held-out.json` | 数据记录。可查看 `classification`、`examples`、`held_out`。 |
| `previous-question-model-live.json` | 对照问题模型在线记录。可查看 `retained_raw`、`answers`、`business_answer`。 |
| `semantic-candidates.json` | 数据记录。可查看 `recent`、`older`、`assistant`、`recheck`。 |
| `structured-dialogue-live.json` | 数据记录。可查看 `screenshot`、`long_recall`。 |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，运行 `python prepare_models.py`，再运行 `python reproduce.py dialogue --out dialogue-local.json`。脚本重新拟合分类头，可与商城使用的 intent.json 对照。
