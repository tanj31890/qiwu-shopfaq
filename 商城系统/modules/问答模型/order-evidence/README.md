# 订单证据

将所选商品、成交规格和当前订单行关联起来。核对数量时，订单购买件数与每包内含件数分别取自订单和包装资料。

## 本目录结构

### 子目录

| 文件或目录 | 用途 |
| --- | --- |
| `order-line-service/` | 订单商品行服务。包含 1 个 PY 文件。 |

### 数据与资源

| 文件或目录 | 用途 |
| --- | --- |
| `after-evidence-blind.jsonl` | 售后证据盲测记录。可查看 `text`、`label`。 |
| `after-evidence-report.json` | 售后证据报告记录。可查看 `eligible_for_read_only_trial`、`integrated`、`gate`、`count`。 |
| `after-evidence-train.jsonl` | 售后证据训练集记录。可查看 `text`、`label`。 |
| `after-intent-blind.jsonl` | 售后意图盲测记录。可查看 `text`、`label`。 |
| `after-intent-report.json` | 售后意图报告记录。可查看 `integrated`、`eligible_for_read_only_trial`、`baseline`、`model`。 |
| `after-intent-train.jsonl` | 售后意图训练集记录。可查看 `text`、`label`。 |
| `after-scope-blind.jsonl` | 售后范围盲测记录。可查看 `text`、`label`。 |
| `after-scope-train.jsonl` | 售后范围训练集记录。可查看 `text`、`label`。 |
| `anchor-report.json` | 锚点报告记录。可查看 `training`、`accepted`、`summary`、`cases`。 |
| `anchor-review-report.json` | 锚点复核报告记录。可查看 `training`、`cases`、`arms`、`accepted`。 |
| `art-supply-specs.json` | 美术供应规格记录。 |
| `assortment-catalogue.txt` | 商品组合商品目录的文本资料。 |
| `bottle-care.json` | 数据记录。可查看 `care_source`、`caps`、`products`、`faq_source`。 |
| `bottle-specs.json` | 水瓶规格记录。 |
| `boundary-report.json` | 边界报告记录。可查看 `acceptance`、`enable_semantic_model`、`sections`、`training`。 |
| `claim-current-report.json` | 售后申请当前报告记录。可查看 `adopted`、`count`、`prior`、`candidate`。 |
| `claim-issue-report.json` | 售后申请问题报告记录。可查看 `adopted`、`training`、`threshold`、`count`。 |
| `claim-language-release-report.json` | 售后申请语言交付报告记录。可查看 `adopted`、`training`、`threshold`、`count`。 |
| `claim-normal-report.json` | 数据记录。可查看 `adopted`、`candidate`、`prior`、`count`。 |
| `claim-observed-report.json` | 数据记录。可查看 `adopted`、`calibration`、`count`、`prior`。 |
| `claim-semantic-confirmation-report.json` | 售后申请语义确认报告记录。可查看 `adopted`、`gate`、`count`、`correct`。 |
| `claim-semantic-final-report.json` | 售后申请语义最终报告记录。可查看 `adopted`、`gate`、`count`、`correct`。 |
| `claim-semantic-report.json` | 售后申请语义报告记录。可查看 `adopted`、`gate`、`count`、`correct`。 |
| `compat-intent-calibrated-weights.json` | 数据记录。 |
| `compat-intent-confirmation-report.json` | 兼容意图确认报告记录。可查看 `training`、`threshold`、`adopted`、`summary`。 |
| `cross-order-before.json` | 交叉订单执行前记录。可查看 `cases`、`positives`、`complete`、`wrong`。 |
| `cross-order-fragment-eval.jsonl` | 交叉订单片段评测记录。可查看 `buyer`、`order`、`line`、`q`。 |
| `cross-order-holdout.jsonl` | 交叉订单留出集记录。可查看 `buyer`、`order`、`line`、`q`。 |
| `cross-order-intent-weights.json` | 交叉订单意图权重记录。可查看 `format`、`labels`、`embeddings`、`hidden_bias`。 |
| `cross-order-training.json` | 交叉订单训练记录。可查看 `train`、`dev`。 |
| `envelope-catalogue.txt` | envelope商品目录的文本资料。 |
| `everyday-catalogue.txt` | 日常商品目录的文本资料。 |
| `fit-route-confirmation-report.json` | 拟合分流确认报告记录。可查看 `training`、`adopted`、`safe_thresholds`、`threshold`。 |
| `fit-route-report.json` | 拟合分流报告记录。可查看 `training`、`adopted`、`threshold`、`summary`。 |
| `fit-route-scoped-weights.json` | 拟合分流指定范围权重记录。 |
| `installation-catalogue.txt` | installation商品目录的文本资料。 |
| `pack-intent-confirmation-report.json` | 包装意图确认报告记录。可查看 `training`、`threshold`、`summary`、`cases`。 |
| `pack-intent-release-report.json` | 包装意图交付报告记录。可查看 `training`、`threshold`、`summary`、`cases`。 |
| `pack-intent-report.json` | 包装意图报告记录。可查看 `training`、`threshold`、`summary`、`cases`。 |
| `pack-intent-weights.json` | 包装意图权重记录。 |
| `package_understanding.pt` | PyTorch 保存的模型参数。 |
| `peripheral-specs.json` | 外设规格记录。可查看 `RETAIL-keychron-8134588235865`、`RETAIL-keychron-9679400239193`、`RETAIL-keychron-8175003598937`、`RETAIL-keychron-8359279394905`。 |
| `preparation-guides.json` | 准备说明记录。 |
| `product-source-status.json` | 数据记录。 |
| `purchase-scope-baseline.json` | 购买范围对照记录。可查看 `rows`、`actual_http`、`examples`。 |
| `purchase-scope-context-regression.json` | 购买范围上下文回归记录。可查看 `order_id`、`line_id`、`expected`、`text`。 |
| `purchase-scope-data.json` | 购买范围数据记录。可查看 `train`、`dev`、`dev_missing`。 |
| `purchase-scope-holdout.jsonl` | 购买范围留出集记录。可查看 `order`、`current`、`q`、`target`。 |
| `purchase-scope-weights.json` | 购买范围权重记录。可查看 `format`、`hidden`、`bias`、`output`。 |
| `quantity_intent.pt` | PyTorch 保存的模型参数。 |
| `service-coordination-acceptance.jsonl` | 服务协同验收记录。可查看 `text`、`labels`。 |
| `service-coordination-data.json` | 服务协同数据记录。可查看 `train`、`dev`。 |
| `service-ellipsis-baseline.json` | 服务省略问法对照记录。可查看 `rows`、`positives`、`correct`、`wrong`。 |
| `service-ellipsis-data.json` | 服务省略问法数据记录。可查看 `train`、`dev`。 |
| `service-ellipsis-holdout.jsonl` | 服务省略问法留出集记录。可查看 `text`、`labels`。 |
| `service-guide-composition.jsonl` | 数据记录。可查看 `text`、`label`。 |
| `service-guide-confirmation.jsonl` | 服务指南确认记录。可查看 `text`、`label`。 |
| `service-guide-release-panel.jsonl` | 服务指南交付题组记录。可查看 `text`、`label`。 |
| `service-intent-coordination.json` | 服务意图协同记录。可查看 `format`、`labels`、`bias`、`weights`。 |
| `service-intent-ellipsis.json` | 服务意图省略问法记录。可查看 `format`、`labels`、`embeddings`、`hidden_bias`。 |
| `service-intent-model.json` | 服务意图模型记录。可查看 `format`、`labels`、`bias`、`weights`。 |
| `service-intent-revision.json` | 数据记录。可查看 `format`、`labels`、`bias`、`weights`。 |
| `service-plan-baseline.json` | 服务方案对照记录。可查看 `rows`、`positives`、`complete`、`wrong`。 |
| `service-plan-context-challenge.json` | 服务方案上下文挑战记录。可查看 `id`、`question`、`expected`。 |
| `service-plan-data.json` | 服务方案数据记录。可查看 `train`、`dev`。 |
| `service-plan-fragment-eval.jsonl` | 服务方案片段评测记录。可查看 `order`、`line`、`q`、`jobs`。 |
| `service-plan-holdout.jsonl` | 服务方案留出集记录。可查看 `order`、`line`、`q`、`jobs`。 |
| `service-plan-weights.json` | 服务方案权重记录。可查看 `format`、`labels`、`output`、`output_bias`。 |
| `service-revision-acceptance.json` | 数据记录。可查看 `eligibility`、`claim`、`settlement`、`parcel`。 |
| `service-revision-data.json` | 数据记录。可查看 `train`、`dev`。 |
| `source-act-report.json` | 数据记录。可查看 `examples`、`accepted`、`training`、`metrics`。 |
| `travel-bundle-contents.json` | 出行组合内容记录。 |
| `travel-organizer-specs.json` | 出行收纳规格记录。 |
| `variant-routing-data.json` | 规格分流数据记录。可查看 `train`、`pairs`、`development`、`holdout`。 |
| `variant-routing-model.json` | 规格分流模型记录。可查看 `format`、`labels`、`bias`、`weights`。 |
| `wall-light-specs.json` | 墙面灯具规格记录。 |
| `writing-supply-specs.json` | 书写供应规格记录。 |

### 程序

| 文件或目录 | 用途 |
| --- | --- |
| `anchor_ranker.py` | Rank candidate customer turns for an explicit reference to a prior request. |
| `art_consult.py` | Source-bound quantities and package contents for art supplies. |
| `bind_checkpoint.py` | Use the privately validated adapter without changing default service configuration. |
| `bottle_guidance.py` | Selected Klean Kanteen product-page specifications and existing catalogue proofs. |
| `boundary_intent.py` | Track a single natural-language measurement request across bounded dialogue. |
| `boundary_model.py` | Portable inference for a calibrated model of measurement meaning. |
| `bundle_consult.py` | Calculate order contents from the same component list as the storefront. |
| `catalogue_measure_answer.py` | Answer a single scoped dimension from the selected product's catalogue. |
| `compat_intent.py` | Suggest opening compatibility verification only for an explicit pairing question. |
| `consultation_semantics.py` | Use the course ranker to link indirect catalogue questions to a source to check. |
| `consultation_topics.py` | Narrow the requested evidence to a purchase, payment, or documentation source. |
| `cross_order.py` | Plan explicitly scoped reads across the authenticated buyer's orders. |
| `customer_portal_web.py` | Link protected parts of the public workbench reply to the customer portal. |
| `drink_preparation.py` | Product-specific preparation directions and conversions from verified brand pages. |
| `field_policy.py` | Use explicit quantity cues before a ranker suggests a catalogue field. |
| `field_proof.py` | Return the live claim and its published fields from one catalogue snapshot. |
| `field_ranking_cache.py` | 字段排序缓存的 Python 实现。 可从 `FieldRankingCache` 读取具体处理过程。 |
| `fit_cross_order.py` | Warm-start the trained service encoder and head on terse order-neutral fragments. |
| `fit_purchase_scope.py` | Train a calibrated order-line matcher from the approved text encoder and listing evidence. |
| `fit_route.py` | Advisory product-check routing. Any suggested operation still requires buyer inputs. |
| `fit_service_coordination.py` | Warm-start the approved intent head on independent Chinese request clauses. |
| `fit_service_ellipsis.py` | Continue the frozen service classifier with a small neural residual for elided requests. |
| `fit_service_intent_model.py` | Fit the portable service router on the existing training partitions. |
| `fit_service_plan.py` | Continue the approved neural output head on merchandise-neutral task fragments. |
| `fit_service_revision.py` | Continue the accepted service head on revised requests with original training replay. |
| `fit_variant_routing.py` | 拟合规格分流的 Python 实现。 |
| `garment_guidance.py` | Storefront guidance for garment dimensions and independently verified brand details. |
| `home_guidance.py` | Verified brand-page and packaging details for selected home products. |
| `infant_fit.py` | Brand size information scoped to the selected infant garment or shoe. |
| `interface_catalogue.py` | Typed interface examples for the simulated compatibility counter. |
| `interface_compat.py` | Check an explicitly chosen component pair against published interface profiles. |
| `mat_guidance.py` | Door clearance from the selected mat's published product dimensions. |
| `net_measure_price.py` | Reference prices based on documented contents of one selected retail offer. |
| `pack_intent.py` | Recognize explicit minimum-purchase questions for a bounded tool suggestion. |
| `package_evidence.py` | Resolve a learned package frame against explicit, scoped receipt metadata. |
| `package_understanding.py` | Experimental package parser from frozen local BGE embeddings and encoder layers. |
| `parcel_context.py` | Use the purchased line and its recorded parcel events to explain delivery context. |
| `pendant_guidance.py` | Explain the actual specification selected in a pendant's catalogue. |
| `peripheral_guidance.py` | Selected-SKU keyboard and mouse facts with product-specific brand evidence. |
| `preparation_ranking.py` | Rank a verified brand recipe alongside the current SKU's ordinary evidence. |
| `product_console.py` | 实现本文件所述功能的 Python 模块。 可从 `line_service_count`、`catalogue_context` 读取具体处理过程。 |
| `purchase_catalogue.py` | Declared sales packaging for the simulated quantity calculator. |
| `purchase_quantity.py` | Compute whole sales units from an explicitly published packaging chain. |
| `purchase_scope.py` | Suggest a line from the authorized purchase snapshot. A suggestion is never a selection. |
| `purchased_answers.py` | Read-only product answers for the selected example-order line. |
| `quantity_language.py` | Read the object and scope of a Chinese quantity or accessory question. |
| `quote_pack_scope.py` | Keep a quote in the sale unit of the selected SKU. |
| `receipt_observation.py` | Identify a buyer's packing-list or ordered-versus-received observation. |
| `receipt_progress.py` | Recognise a read of an existing receipt-issue record; actual records are order-scoped. |
| `request_safety.py` | Classify safety-sensitive product dialogue before looking up public facts. |
| `retail_box_count.py` | Answer box-count questions from the exact selected retail packaging option. |
| `retail_document_scope.py` | Keep a request for a measured quantity separate from a neighbouring catalogue label. |
| `retail_fixture_facts.py` | Bind storefront questions to a single documented label on the selected retail variant. |
| `retail_restatement.py` | Keep an evidence check or an equivalent rephrasing with its original question. |
| `semantic_scope.py` | Resolve the scope of an uncertain question without giving the model fact values. |
| `service_coordination.py` | Find two explicit read-only requests within one confirmed purchase scope. |
| `service_ellipsis.py` | Recover one shared read verb within one already authorized purchase line. |
| `service_guide.py` | Expose only read-only assistance for the active customer's purchased line. |
| `service_help.py` | Read-only help for common questions about the selected order line. |
| `service_intent.py` | Read-only navigation after the caller has authorized an order and selected one line. |
| `service_intent_model.py` | Character n-gram classifier for a read-only service routing proposal. |
| `service_plan.py` | Plan strictly read-only tasks for independently identified rows of one purchased order. |
| `service_revision.py` | Use a continued classifier only once a withdrawn read has a clear replacement. |
| `shopper_budget.py` | Read a shopper's budget and evaluate whole units of the selected SKU at catalogue price. |
| `shopper_quote.py` | Read quantities expressed as purchases of the selected offer, in integer units. |
| `source_intent.py` | Interpret a buyer's explicit instruction about the source of public evidence. |
| `stationery_followup.py` | Carry one verified count across an explicit change of purchase quantity. |
| `stock_options.py` | Answer single-axis availability questions inside the selected product family. |
| `travel_consult.py` | Attach source-specific travel evidence after the public catalogue has been built. |
| `variant_document_scope.py` | Keep explicitly named variant references separate from selected-variant documents. |
| `variant_features.py` | Supplement routing text with reusable speech-act and comparison features. |
| `variant_frames.py` | Normalize shopping-specific evidence sources before character n-gram scoring. |
| `verify_cross_order.py` | Verify cross-order navigation, record reads and ownership in the packaged service. |
| `verify_manual_reviews.py` | Exercise the packaged manual review, order ledger, and backup boundaries. |
| `verify_market_purchases.py` | Replay cross-category checkout, parcel and support records over the packaged HTTP service. |
| `verify_purchase_scope.py` | Exercise the frozen product references against the real authorized flow. |
| `verify_scoped_claim_reads.py` | Reconcile independent customer refund and eligibility reads over live HTTP. |
| `verify_service_coordination.py` | Measure two-request recognition and verify each live read stays scoped and nonmutating. |
| `verify_service_ellipsis.py` | Compare coordination on a sealed panel, with a loopback HTTP release check. |
| `verify_service_guide.py` | Evaluate frozen intents and exercise the authenticated read-only service guide. |
| `verify_service_plan.py` | Compare plan coverage and verify authorized line reads on the packaged service. |
| `verify_service_revision.py` | Compare the released and continued readers and exercise scoped follow-ups and parcels. |
| `wall_light_guidance.py` | Answer selection and installation questions using the selected wall light's published facts. |
| `writing_consult.py` | Resolve writing-supply questions against the selected product's brand sheet. |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
