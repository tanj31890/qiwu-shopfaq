# 订单证据

订单证据用于定位顾客问题对应的资料、订单或对话记录。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `after-evidence-blind.jsonl` | 售后证据盲测记录。可查看 `text`、`label`。 |
| `after-evidence-train.jsonl` | 售后证据训练集记录。可查看 `text`、`label`。 |
| `after-intent-blind.jsonl` | 售后意图盲测记录。可查看 `text`、`label`。 |
| `after-intent-head.json` | 售后意图分类头记录。可查看 `parameters`、`thresholds`、`training`。 |
| `after-intent-train.jsonl` | 售后意图训练集记录。可查看 `text`、`label`。 |
| `after-scope-blind.jsonl` | 售后范围盲测记录。可查看 `text`、`label`。 |
| `after-scope-train.jsonl` | 售后范围训练集记录。可查看 `text`、`label`。 |
| `boundary_intent.py` | Track a single natural-language measurement request across bounded dialogue. |
| `boundary_model.py` | Portable inference for a calibrated model of measurement meaning. |
| `claim_current.py` | Classify the current request, with explicit abstention on ambiguous order issues. |
| `claim_issue.py` | Release gate for optional issue suggestions on the authenticated order page. |
| `claim_language.py` | Conservative issue hints for the simulated buyer form. |
| `claim_semantic.py` | Private, opt-in after-sales hints backed by a local Chinese sentence encoder. |
| `fit_route.py` | Advisory product-check routing. Any suggested operation still requires buyer inputs. |
| `train_after_evidence.py` | Fit an order evidence classifier and check its scope against paired snapshots. |
| `train_after_intent.py` | Continue the evidence classifier on requested acts and explanatory clauses. |
| `train_after_scope.py` | Train an explicit after-sales scope gate, then test it on fresh customer language. |
| `train_claim_issue.py` | Continue the issue classifier with hard negatives and evaluate a fresh blind panel. |
| `train_claim_language.py` | 训练集售后申请语言的 Python 实现。 可从 `fit`、`assess` 读取具体处理过程。 |
| `train_claim_semantic.py` | Fit a supervised issue head and gate it on independently written conversations. |

## 配置与使用

先从仓库根目录运行 `python prepare_models.py`，再进入“训练与实验/售后范围复验”，按 environment.json 配置 CPU 环境。执行 `python after_scope_reproduce.py run --encoder ../../商城系统/models/bge-small-zh-dialogue`，在 reproduction-result.json 中查看盲测指标。
