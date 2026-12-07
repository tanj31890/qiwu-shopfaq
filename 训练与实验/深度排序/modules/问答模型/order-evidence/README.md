# 订单证据

订单证据用于定位顾客问题对应的资料、订单或对话记录。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `combined-fit/` | 联合拟合。包含 3 个 JSON 文件、2 个 JSONL 文件。 |
| `conversation-fit/` | 对话拟合。包含 3 个 JSON 文件、2 个 JSONL 文件。 |
| `everyday-fit/` | 日常拟合。包含 3 个 JSON 文件、2 个 JSONL 文件。 |
| `memory-fit/` | 记忆拟合。包含 3 个 JSON 文件、2 个 JSONL 文件。 |
| `assortment-catalogue.txt` | 商品组合商品目录的文本资料。 |
| `authority.py` | Select evidence after a buyer clicks a field in a simulated public catalogue. |
| `boundary-holdout.jsonl` | 边界留出集记录。可查看 `family`、`condition`、`fields`、`turns`。 |
| `boundary-regression-descriptions.json` | 边界回归说明记录。可查看 `XZQ983`、`XZQ984`、`XZQ985`、`XZQ986`。 |
| `build_alias107.py` | Keep the prior replay recipe and vary the catalogue aliases across training families. |
| `build_click_fit.py` | 构建点击拟合的 Python 实现。 可从 `build` 读取具体处理过程。 |
| `build_everyday_fit.py` | Build a family-isolated, authored role and evidence continuation set. |
| `build_memory_panel.py` | Create a novel paired direct-question and long-follow-up grading panel. |
| `build_posttrain_panel.py` | Create the post-training commerce comparison from new product families. |
| `build_targeted.py` | Materialize contrastive spatial rehearsal and a sealed family-held-out panel. |
| `build_unseen.py` | Freeze a new simulated-commerce panel before comparing model predictions. |
| `click-fit.jsonl` | 点击拟合记录。可查看 `focus`、`gold`、`ids`、`scenario`。 |
| `collect_cpu.py` | Encode CPU comparison decisions without moving model weights or scores. |
| `compare_models.py` | Compare preserved rankers and the scoped candidate on one public scenario panel. |
| `everyday-catalogue.txt` | 日常商品目录的文本资料。 |
| `field_policy.py` | Use explicit quantity cues before a ranker suggests a catalogue field. |
| `grade_alias.py` | Apply the same-adapter promotion gate to the frozen catalogue-alias experiment. |
| `grade_memory.py` | Compare prior and memory adapters on held-out direct and callback dialogues. |
| `grade_posttrain.py` | Score the original and continued weights under identical routing. |
| `grade_targeted.py` | Grade the targeted run with frozen labels kept off the training host. |
| `materialize_fit.py` | 实现本文件所述功能的 Python 模块。 可从 `materialize` 读取具体处理过程。 |
| `request_safety.py` | Classify safety-sensitive product dialogue before looking up public facts. |
| `score_models.py` | Record logits from the pinned model arms using public evaluation inputs only. |

## 配置与使用

从仓库根目录运行 `python reproduce.py ranking` 可对已保存的排序预测复算指标，结果写在 runs/ranking-comparison.json。完整训练的环境和参数见仓库根目录的训练指南.md。
