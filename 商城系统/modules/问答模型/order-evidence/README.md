# 读取已购商品的证据

报告方法图最后一步是从选中的订单行读取资料。本目录衔接字段选择与实际回复：知道顾客问的是颜色之后，还要找到成交规格的颜色；回看上一轮时，则要从当前商品的对话中区分顾客原话与客服答复。

## 目录结构

| 文件或子目录 | 作用 |
| --- | --- |
| `order-line-service/`、`purchased_answers.py`、`purchase_quantity.py`、`quantity_language.py` | 订单行服务、已购商品回复及数量表达的读取入口。 |
| `after-*`、`claim-*`、`receipt_observation.py`、`receipt_progress.py` | 售后取证与意图题组、申请记录评估和收货处理。 |
| `service*`、`fit_service*`、`verify_service*` | 售后服务意图、计划、修订及省略问法的训练与评估。 |
| `cross*`、`fit_cross_order.py`、`verify_cross_order.py`、`purchase-scope*`、`purchase_scope.py`、`fit_purchase_scope.py` | 跨订单与当前购买范围的识别、训练和验证。 |
| `pack*`、`quantity_intent.pt`、`retail_box_count.py`、`quote_pack_scope.py` | 包装关系、数量分类参数、箱盒件数和按包装报价。 |
| `field_policy.py`、`field_proof.py`、`field_ranking_cache.py`、`anchor-report.json`、`anchor-review-report.json`、`anchor_ranker.py`、`boundary-report.json`、`boundary_intent.py`、`boundary_model.py`、`compat-intent-calibrated-weights.json`、`compat-intent-confirmation-report.json`、`compat_intent.py`、`source_intent.py`、`fit_variant_routing.py`、`variant-routing-data.json`、`variant-routing-model.json` | 字段证据、排序锚点、边界意图和业务路由的模型、参数与结果。 |
| `assortment-catalogue.txt`、`envelope-catalogue.txt`、`everyday-catalogue.txt`、`installation-catalogue.txt`、`*specs.json`、`preparation-guides.json`、`bottle-care.json`、`travel-bundle-contents.json` | 各商品资料、规格、使用说明与随附物品清单。 |
| `*.py` | 按业务或类目组织的咨询实现、拟合和评估程序。 |
| `*.json` | 其余商品资料、参数、实验题面及参考输出。 |
| `README.md` | 本目录说明：读取已购商品的证据。 |

<details>
<summary>按用途展开具体文件名</summary>

**售后取证与意图题组、申请记录评估和收货处理**

`after-evidence-blind.jsonl`、`after-evidence-report.json`、`after-evidence-train.jsonl`、`after-intent-blind.jsonl`、`after-intent-report.json`、`after-intent-train.jsonl`、`after-scope-blind.jsonl`、`after-scope-train.jsonl`、`claim-current-report.json`、`claim-issue-report.json`、`claim-language-release-report.json`、`claim-normal-report.json`、`claim-observed-report.json`、`claim-semantic-confirmation-report.json`、`claim-semantic-final-report.json`、`claim-semantic-report.json`、`receipt_observation.py`、`receipt_progress.py`。

**售后服务意图、计划、修订及省略问法的训练与评估**

`service-coordination-acceptance.jsonl`、`service-coordination-data.json`、`service-ellipsis-baseline.json`、`service-ellipsis-data.json`、`service-ellipsis-holdout.jsonl`、`service-guide-composition.jsonl`、`service-guide-confirmation.jsonl`、`service-guide-release-panel.jsonl`、`service-intent-coordination.json`、`service-intent-ellipsis.json`、`service-intent-model.json`、`service-intent-revision.json`、`service-plan-baseline.json`、`service-plan-context-challenge.json`、`service-plan-data.json`、`service-plan-fragment-eval.jsonl`、`service-plan-holdout.jsonl`、`service-plan-weights.json`、`service-revision-acceptance.json`、`service-revision-data.json`、`service_coordination.py`、`service_ellipsis.py`、`service_guide.py`、`service_help.py`、`service_intent.py`、`service_intent_model.py`、`service_plan.py`、`service_revision.py`、`fit_service_coordination.py`、`fit_service_ellipsis.py`、`fit_service_intent_model.py`、`fit_service_plan.py`、`fit_service_revision.py`、`verify_service_coordination.py`、`verify_service_ellipsis.py`、`verify_service_guide.py`、`verify_service_plan.py`、`verify_service_revision.py`。

**跨订单与当前购买范围的识别、训练和验证**

`cross-order-before.json`、`cross-order-fragment-eval.jsonl`、`cross-order-holdout.jsonl`、`cross-order-intent-weights.json`、`cross-order-training.json`、`cross_order.py`、`fit_cross_order.py`、`verify_cross_order.py`、`purchase-scope-baseline.json`、`purchase-scope-context-regression.json`、`purchase-scope-data.json`、`purchase-scope-holdout.jsonl`、`purchase-scope-weights.json`、`purchase_scope.py`、`fit_purchase_scope.py`。

**包装关系、数量分类参数、箱盒件数和按包装报价**

`pack-intent-confirmation-report.json`、`pack-intent-release-report.json`、`pack-intent-report.json`、`pack-intent-weights.json`、`pack_intent.py`、`package_evidence.py`、`package_understanding.pt`、`package_understanding.py`、`quantity_intent.pt`、`retail_box_count.py`、`quote_pack_scope.py`。

**各商品资料、规格、使用说明与随附物品清单**

`assortment-catalogue.txt`、`envelope-catalogue.txt`、`everyday-catalogue.txt`、`installation-catalogue.txt`、`art-supply-specs.json`、`bottle-specs.json`、`peripheral-specs.json`、`travel-organizer-specs.json`、`wall-light-specs.json`、`writing-supply-specs.json`、`preparation-guides.json`、`bottle-care.json`、`travel-bundle-contents.json`。

**按业务或类目组织的咨询实现、拟合和评估程序**

`art_consult.py`、`bind_checkpoint.py`、`bottle_guidance.py`、`bundle_consult.py`、`catalogue_measure_answer.py`、`consultation_semantics.py`、`consultation_topics.py`、`customer_portal_web.py`、`drink_preparation.py`、`fit_route.py`、`garment_guidance.py`、`home_guidance.py`、`infant_fit.py`、`interface_catalogue.py`、`interface_compat.py`、`mat_guidance.py`、`net_measure_price.py`、`parcel_context.py`、`pendant_guidance.py`、`peripheral_guidance.py`、`preparation_ranking.py`、`product_console.py`、`purchase_catalogue.py`、`request_safety.py`、`retail_document_scope.py`、`retail_fixture_facts.py`、`retail_restatement.py`、`semantic_scope.py`、`shopper_budget.py`、`shopper_quote.py`、`stationery_followup.py`、`stock_options.py`、`travel_consult.py`、`variant_document_scope.py`、`variant_features.py`、`variant_frames.py`、`verify_manual_reviews.py`、`verify_market_purchases.py`、`verify_purchase_scope.py`、`verify_scoped_claim_reads.py`、`wall_light_guidance.py`、`writing_consult.py`。

**其余商品资料、参数、实验题面及参考输出**

`fit-route-confirmation-report.json`、`fit-route-report.json`、`fit-route-scoped-weights.json`、`product-source-status.json`、`source-act-report.json`。

</details>

### 从返回字段核对一笔订单

已购回执中，`response.scope` 给出订单号与商品行，`product_answer.field` 给出采用的字段，`product_answer.text` 是顾客收到的答复，`product_answer.evidence` 指明资料出处。后三项在有商品答案的回执中读取；资料不足的记录应结合答复类型查看。

## 按商品行读取资料

先确定顾客选中的订单行，再核对问句需要的是商品属性、包装还是成交数量。相同商品可以有多个成交规格，复核回复时应把字段名、字段值与所选规格放在一起读。

从 `purchased_answers.py` 阅读已购商品回答的实现。包装问题可继续看 `package_understanding.py`、`purchase_quantity.py` 和 `quantity_language.py`，分别关注包装关系与数量表达。目录中的题组与配套参数支撑这些处理过程；评估最后的顾客答复时，使用上层商城的订单状态和商品资料。

可在顾客一的饼干订单里先问配料，再问“我上一句问的是什么”。第一条回复应能追到商品标签，第二条应能追到刚才发出的问句。报告中的字段分数解释第一条回复如何选中资料，对话意图实验考查第二条应从哪里读取。

可以用同一笔订单做一组连续提问。先问买了几件，记下成交数量；再问每套有几件，查看回复是否引用包装资料。若当前规格缺少包装信息，记录答复指出的缺项。三种结果分别对应成交记录、规格说明和资料缺失。

## 用成交规格核对答案

同一笔饼干订单可以问两件事：“拿什么做的”对应标签配料，“盒里有几袋”对应每盒独立袋数。查看一条已购回复时，先对齐账号下的订单号与商品行，再对齐字段名和取值；这也是从接口结果追到实际商品的顺序。

## 从一个字段名读到回复

`purchased_answers.py` 中，读一般字段时可从 `field_reply` 开始；涉及包装或成交数量时看 `resolve_quantity`；涉及尺寸时看 `measurement_axes`。阅读时保留同一个商品行，分别追踪所选字段、数量指代或测量方向。

上一级：[从提问到可核对的回答](../README.md)。
