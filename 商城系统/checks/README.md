# 测试

按购物操作组织的测试。浏览器测试覆盖实际点击过程，接口题组核对具体订单行和资料字段。

## 验证电脑上的手机窗口

从仓库根目录安装商城依赖并运行 `python prepare_models.py`。启动独立订单库后，保持服务窗口打开。

```sh
python 商城系统/start.py --demo-login --port 18849 --state-dir runs/browser-store
```

在另一个终端使用同一 Python 环境运行：

```sh
python -m pip install playwright==1.57.0
python -m playwright install chromium firefox webkit
python 商城系统/checks/mobile-preview.py http://127.0.0.1:18849
```

用例会输入商品名，依次切换三档宽度，登录顾客一并打开订单，再返回桌面查看同一笔订单。每种浏览器通过后各输出一行结果。

## 本目录结构

### 子目录

| 文件或目录 | 用途 |
| --- | --- |
| `consult-release/` | 咨询交付。包含 1 个 JSON 文件、1 个 PY 文件。 |
| `package-blind/` | 包装盲测。包含 3 个 PY 文件、1 个 TSV 文件。 |
| `scope-audit/` | 范围核对。包含 1 个 TSV 文件、1 个 PY 文件。 |
| `scope-transfer/` | 范围迁移。包含 1 个 PY 文件、1 个 TSV 文件。 |

### 程序

| 文件或目录 | 用途 |
| --- | --- |
| `account-admin-workflow.py` | Verify private customer sign-in and shopping return approval on a disposable local store. |
| `after-sales-answer-recall.py` | Verify local answer replay via a disposable storefront. |
| `after-sales-dialogue.py` | Check a long dialogue and its order-line boundaries on an isolated demo store. |
| `after-sales-draft-recovery.py` | Verify return and exchange drafts on a disposable ShopFAQ store. |
| `after-sales-history-reading.py` | Keep consultation context, reading position and cited link focus. |
| `apparel-colour-photos.cjs` | Node.js 中的服饰颜色图片脚本。 |
| `art-consult-acceptance.py` | Check shopper-visible answers against independently specified art-supply quantities. |
| `art-gallery.py` | Verify local photos and variant galleries for products with a stationery brand sheet. |
| `art-method-consult.py` | 美术方法咨询的 Python 实现。 可从 `live`、`compare` 读取具体处理过程。 |
| `art-shopping.py` | Check source-backed art specifications through mobile shopping and comparison. |
| `art-water-consult.py` | Check the frozen wet-brush cases against the real selected SKU and original brand text. |
| `basket-pricing.py` | Regression for basket selection, quantity math, and subtotal announcements. |
| `bottle-consult.py` | Exercise selected size, cap and temperature claims through the public store endpoint. |
| `budget-catalogue.py` | Cross-check customer budgets against listed prices and current stock across categories. |
| `budget-consult.py` | Verify what a budget pays for using current SKU prices, stock and chosen quantities. |
| `budget-followup.py` | Verify immediate budget and quantity changes without inheriting a different conversation. |
| `budget-shopping.py` | Exercise budget answers and explicit adoption of a quantity in the storefront. |
| `budget-thread-shopping.py` | Verify adjacent budget follow-ups and topic/SKU boundaries in the real shopping UI. |
| `bundle-purchase-acceptance.py` | Live public-API acceptance for quantity-aware selected-product consultation. |
| `bundle-purchase-consult.py` | Verify current basket quantities and explicitly hypothetical bundle counts over the public API. |
| `bundle-shopping-consult.py` | Exercise quantity-aware shopping and source lookup in the mobile storefront. |
| `bundled-launch.py` | Check offline launch modes without opening ports or using an existing account. |
| `catalogue-filter-recovery.py` | Exercise catalogue recovery when only a category or specification blocks a match. |
| `catalogue-history.py` | Check filtered catalogue history, detail selection and product-specific drafts. |
| `catalogue-measure-answer.py` | Exercise direct catalogue measurements, exact comparisons, and missing evidence. |
| `catalogue-price-coverage.py` | Exercise the same public quantity quote on an actual SKU from each priced category. |
| `catalogue-revalidation.py` | Verify that repeat visits reuse the catalogue and real inventory changes invalidate it. |
| `catalogue-source-followup.py` | Check conversational source attribution against live brand records and model recommendations. |
| `charging-field-scopes.py` | Verify source-backed charging specifications and nearby unlisted quantities. |
| `checkout-navigation.py` | Exercise the checkout return link, missing drafts, and partial checkout. |
| `compare-browser-suite.cjs` | Node.js 中的比较浏览器测试组脚本。 |
| `compare-consult-prices.py` | Check real mobile journeys from a comparison to a selected SKU and back. |
| `compare-slot-replacement.py` | Verify an exact SKU chosen on a product page can replace a full compare slot. |
| `compare-unit-prices.py` | Check price comparisons against independently specified SKU pack contents. |
| `compound-followup-browser.py` | Exercise clarification buttons and quantity continuity in the real storefront. |
| `compound-followup.py` | Replay independent acknowledgement, ambiguity and SKU scope after a mixed shopping turn. |
| `compound-shopper-browser.py` | Verify independent quantity, inventory, source and variant actions in both browsers. |
| `compound-shopper.py` | Compare independent requests inside one shopper turn through the live consult contract. |
| `consult-continuity.py` | Exercise same-topic follow-ups and protect a new draft from a stale retry. |
| `consult-model-startup.py` | Check startup recovery and separate drafts for purchased product consultations. |
| `consult-warm-resume.py` | Exercise warm-up and user interruption without submitting the shopper's question twice. |
| `cross-category-quotes.py` | Compare shopper-facing quantity quotes with the current catalogue price in cents. |
| `cross-day-unreturned-claim.py` | Check a stale handoff, partial warehouse receipt and new claim on a disposable shop. |
| `customer-account-navigation.py` | 顾客账号导航的 Python 实现。 |
| `customer-shopping-consultation.py` | Exercise cross-page identity and the customer's first visible answer in the running shop. |
| `delivery-advance-recovery.py` | Verify recovery when the delivery progress or delivery destination response is lost. |
| `delivery-dispatch-race.py` | Verify merchant dispatch uses the buyer's latest confirmed collection point. |
| `detail-selection-stock.py` | Exercise stock confirmation from the public product detail to the selection. |
| `drink-ingredients.py` | Verify brand ingredient lookups without leaking recipe history or asserting unlisted quantities. |
| `drink-pack-consult.py` | Check changes of topic, brand-declared sale packs and non-count drink questions. |
| `drink-pack-shopping.py` | Verify Rishi sparkling can packs through selection, consultation, proof and checkout handoff. |
| `drink-preparation-shopping.py` | Check the brand-backed brewing shortcut, including drafts, exact selection and citation URL. |
| `drink-preparation.py` | Exercise the preparation guide on selected SKUs through the storefront API. |
| `drinkware-search.cjs` | Node.js 中的饮具搜索脚本。 |
| `example-after-sales-answers.py` | Check direct answers and quotes against a warmed, model-enabled example-order server. |
| `field-ranking-cache.py` | Verify model generation, input isolation and response parity at the field-ranker boundary. |
| `food-drink-field-scopes.py` | Check published food and drink properties against the selected SKU's evidence. |
| `garment-scope.py` | Check garment consultation against the selected SKU and documented part. |
| `home-product-consult.py` | Verify the public product consultation and visible brand references. |
| `infant-shopping.cjs` | Node.js 中的婴童购物脚本。 |
| `initial-order-logistics.py` | Exercise the two original in-transit catalogue orders in a fresh demo shop. |
| `label-comparison.py` | Check label arithmetic and keep unrelated customer questions in their normal lanes. |
| `legacy-product-consult.py` | Smoke-test public consultation for catalogue variants filed under 更多商品. |
| `lighting-field-scopes.py` | Check which part of the selected lamp a shopper is asking about. |
| `line-service-browser.py` | Test scoped drafts and confirmed partial changes on a disposable demo store. |
| `line-service.py` | Exercise partial return and cancellation intent against real catalogue item scopes. |
| `listed-price-confirmation.py` | Check shoppers' quoted prices against the currently selected offer. |
| `manufacturer-code-scope.py` | Verify that every retail variant exposes only its brand's documented part number. |
| `mat-clearance-shopping.py` | Exercise the editable clearance question from the storefront directory. |
| `mobile-preview.py` | 在三种浏览器内切换手机宽度、搜索商品、登录并核对订单。 |
| `multipart-proof.py` | Follow two questions to the same original SKU record without losing either answer. |
| `net-measure-price.py` | Exercise per-100 prices on the live catalogue, consult and comparison endpoints. |
| `operator-catalog.py` | 管理员商品目录的 Python 实现。 |
| `operator-product-details.py` | Check operator order-line evidence against a disposable local ShopFAQ service. |
| `operator-receipt-shopping.py` | Exercise real operator transitions on a disposable, operator-enabled local shop. |
| `operator-shipping-recovery.py` | Check committed-but-unconfirmed shipping writes and concurrent edits in a disposable shop. |
| `operator-transition-retry.py` | Exercise operator retries after the server commits but the browser loses the reply. |
| `operator-workflow-queue.py` | Verify that older open work remains actionable beyond the former queue caps. |
| `order-colour-stock.py` | Keep an ordered item, an explicitly named colour and the current selection distinct. |
| `order-fixtures.cjs` | Node.js 中的订单预设样本脚本。 |
| `order-lookup-recovery.py` | Check order lookup across reload and browser Back on a disposable store. |
| `order-product-search.py` | Verify search and status filtering on a disposable ShopFAQ store. |
| `order-service-conflicts.py` | Exercise stale return capacity and an interrupted whole-order cancellation. |
| `order-service-retry.py` | Verify that interrupted customer service submissions resume with their original request. |
| `order-transaction-reload.py` | Exercise exact retry and real recovery of item cancellation and parcel handoff. |
| `order_fixtures.py` | Prepare orders through the merchant and buyer APIs on a disposable store. |
| `package-evidence-properties.py` | Check counts against exchangeable catalogues, including unseen labels and units. |
| `parallel-service-workbench.py` | Verify that the merchant can distinguish and process parallel claims from one order. |
| `part-number-shopping.py` | Shop by a quoted manufacturer part number in both catalogue and comparison. |
| `partial-cancel-suite.cjs` | Node.js 中的部分取消测试组脚本。 |
| `partial-service-workbench.py` | Verify that partial warehouse receipts keep the right task and customer notice. |
| `pendant-shopping.cjs` | Node.js 中的吊坠购物脚本。 |
| `peripheral-shopping.cjs` | Node.js 中的外设购物脚本。 |
| `preparation-model.py` | Exercise semantic evidence selection, source scoping and the following turn. |
| `product-guide-shopping.py` | Check that the product guide shortcut uses the current item, evidence and draft. |
| `purchased-deadline-view.py` | Check selected example-order deadlines and conditions in mobile and desktop browsers. |
| `purchased-model-comparison.py` | Run the purchased-item panel with three ranking modes against isolated local stores. |
| `purchased-model-coverage.py` | Score new purchased-item questions across both example customers over loopback HTTP. |
| `purchased-model-generalization.py` | Score held-out storefront products through the purchased-item answer component. |
| `purchased-model-impact.py` | Measure first-answer quality on the frozen purchased-item panel over loopback HTTP. |
| `purchased-model-transfer.py` | Run an independent purchased-item transfer panel as the second example customer. |
| `purchased-model-validation.py` | Run the sealed purchased-item validation panel with the shared coverage rubric. |
| `purchased-package-eval.py` | Evaluate packaging questions in the authenticated purchased-item HTTP flow. |
| `purchased-report-view.py` | Validate the browser's comparison against the matching model and saved panel. |
| `purchased-response-coverage.py` | 已购商品回复覆盖的 Python 实现。 可从 `delivery` 读取具体处理过程。 |
| `purchased-semantic-scope.py` | Exercise the local semantic reader using prepaid items and their order fields. |
| `purchased-service-routing.py` | Verify purchased-line reference boundaries through the consultation endpoint. |
| `quote-mobile.py` | Check that an in-conversation price quote can safely become a purchasing selection. |
| `quote-pack-scope.py` | Exercise whole-pack, component and variant-specific price statements over HTTP. |
| `receipt-issue-draft.py` | Verify that unsubmitted issue reports survive order updates in the correct product scope. |
| `receipt-issue-shopping.py` | Exercise a two-line received order and its product-consult handoff on an isolated store. |
| `receipt-language.py` | Check customer-reported receipt issues without creating an order or filing a claim. |
| `receipt-operator-state.py` | Exercise the lifecycle of a shop receipt report in an isolated, persistent order database. |
| `receipt-packing-list.py` | Verify a complaint links to the selected product's published packing list. |
| `receipt-progress-language.py` | Check that public product consultation directs record reads to authenticated orders. |
| `receipt-progress-shopping.py` | Read real per-item receipt reports through the storefront, using a disposable operator-enabled store. |
| `receipt-scope-followup.py` | 收货范围追问的 Python 实现。 可从 `ask` 读取具体处理过程。 |
| `receipt-withdraw-language.py` | Use the public shop to distinguish a requested withdrawal from an ordinary progress check. |
| `receipt-withdraw-shopping.py` | Verify customer withdrawal and operator visibility on an isolated receipt queue. |
| `receipt-withdraw-state.py` | Verify owner withdrawal, operator conflicts and upgrades from the deployed receipt event schema. |
| `received-order-issues.py` | Verify received-item reports in a disposable database, including concurrent retries. |
| `reserved-budget-shopping.py` | Verify the money a shopper sets aside stays outside the available product balance. |
| `reserved-budget.py` | Exercise reserved sums, already available money and dialogue boundaries through the store API. |
| `retail-box-count.py` | Check printed box counts against SKU options and the normal read-only storefront consultation. |
| `retail-field-categories.py` | Verify that retail label answers use this SKU's published field and the correct measurement. |
| `retail-measurement-labels.py` | A qualitative catalogue label cannot supply a missing physical measurement. |
| `retail-restatement-browser.py` | Verify one consistent consult answer and real compound answers on both screen widths. |
| `retail-restatement.py` | Replay one-turn restatements and genuine multiple requests against the storefront. |
| `retail-scope-browser.py` | Verify a retail-panel subset through the actual consultation and evidence controls. |
| `retail-scope-panel.py` | 零售范围题组的 Python 实现。 可从 `ask`、`grade` 读取具体处理过程。 |
| `retail-scoped-guard.py` | Verify corroborated model suggestions and keep explicit scope boundaries. |
| `retail-source-question.py` | Exercise a shopper asking where a product detail is stated, through the public shop. |
| `retired-source-shopping.py` | Verify current brand links and exact archived product records through shopping and comparison. |
| `return-queue-navigation.py` | Verify item links in a two-line return on a disposable ShopFAQ store. |
| `scoped-consultation-facts.py` | Exercise the separate purchase snapshot, order ledger and public catalogue paths over HTTP. |
| `selected-catalogue-reference.py` | Probe first-person product questions alongside receipt and unsupported-evidence controls. |
| `selection-compare-return.py` | Verify shopping-list comparison stays connected to exact saved specifications. |
| `selection-remove-undo.py` | Exercise removing and restoring saved selections without submitting an order. |
| `shipment-timeline-history.py` | Verify that logistics history preserves the waybill in effect at each step. |
| `shop-detail-keyboard.py` | Check by keyboard that comparison removal and enlarged photos retain context. |
| `shop-exchange-progress.cjs` | Node.js 中的商城换货进度脚本。 |
| `shopper-quote.py` | Verify live per-SKU prices, subtotals, stock and shopping-topic isolation. |
| `shopping-exchange-correction.py` | Verify correction and confirmation of an in-flight shopping exchange parcel. |
| `shopping-inspection-custody.py` | Exercise live shopping inspection refusal, physical custody and released claim quantities. |
| `shopping-journey-final.py` | Verify search recovery, stock follow-ups and repair through the checkout draft. |
| `shopping-waybill-ownership.py` | Exercise waybill ownership across new-order dispatch, returns and exchanges. |
| `stationery-followup.py` | Exercise quantity-only chat turns with the same history and context as the store. |
| `stationery-mobile.py` | Verify a quantity follow-up and a product change through the mobile storefront. |
| `stock-budget-comparison.py` | Verify same-product price comparisons against current SKU inventory and catalogue prices. |
| `stock-budget-followup.py` | Check follow-ups against the most recent live same-SKU budget comparison. |
| `stock-combined-quote.py` | Verify same-turn stock and per-variant quotes against current catalogue and inventory. |
| `stock-option-prices.py` | Check that a stock alternatives follow-up quotes the qualifying SKUs. |
| `stock-options.py` | Exercise selected-product inventory, reserved units and distinct attributes. |
| `stock-quote-comparison.py` | Check multi-option quote selection without creating an order. |
| `storage-load-scopes.py` | Verify that the shop distinguishes the weight of an item, its parts and their load limits. |
| `store-approval-sync.py` | Verify live return and exchange approvals without interrupting buyer drafts. |
| `store-browser-suite.cjs` | Node.js 中的商城浏览器测试组脚本。 |
| `store-conversation-resume.py` | Verify purchase consultation across navigation and account changes. |
| `store-journey.py` | Run a real two-line shopping journey on a disposable local storefront. |
| `store-option-translations.cjs` | Node.js 中的商城选项译名脚本。 |
| `store-order-brand-evidence.py` | Join exact order lines to independent brand passages, manuals and purchase snapshots. |
| `store-order-claim-details.py` | Check which party supplied each detail of a real return or exchange. |
| `store-order-claim-history.py` | Exercise multiple return and exchange applications for the same purchased SKU. |
| `store-order-consultation.py` | Verify scoped purchase queries, brand instructions, and follow-ups on a disposable store. |
| `store-order-dialogue-history.py` | Verify bounded multi-turn order recall and live re-reading of source records. |
| `store-order-issue-evidence.py` | Check reports, operator notes and independent purchase evidence on real owned orders. |
| `store-order-line-references.py` | Fixed holdout for deictic references across similar purchased variants and products. |
| `store-order-measurements.py` | Verify scoped quantitative evidence, missing measurements and follow-ups across purchased products. |
| `store-order-offered-fields.py` | Replay the reported sand-sieve dialogue, field choices and verbatim questions. |
| `store-order-parcel-evidence.py` | Check purchase prices, freight, waybills and per-line packing information on a trained isolated store. |
| `store-order-service.py` | Verify received shopping orders, scoped consultation and actual refunds in an isolated store. |
| `store-surface-hierarchy.py` | Check storefront section hierarchy, contrast and controls on the local browser. |
| `straw-pack-shopping.cjs` | Node.js 中的straw包装购物脚本。 |
| `synchronized-shop-service.py` | Verify the shared shipping, notices and after-sales workflow on a disposable store. |
| `tabletop-field-scopes.py` | Verify retail puzzle and card-game recommendations against the selected SKU. |
| `train-package-understanding.py` | Train a small package extraction head without altering the local BGE weights. |
| `train-quantity-intent.py` | Train a six-way quantity frame head on frozen local BGE features. |
| `travel-basket.py` | Exercise bundle quantities and prices from product selection through the checkout quote. |
| `travel-organizer-consult.py` | Independent public API acceptance cases for travel organizers and a model control. |
| `travel-scene-questions.py` | Black-box paired-question tests using only live shopper-visible answers and public API results. |
| `travel-shopping.cjs` | Node.js 中的出行购物脚本。 |
| `travel-sku-evidence.py` | Verify that every travel variant cites its own product evidence on the public API. |
| `travel-tensile-scope.py` | A travel bag's dimensions and carrying capacity cannot prove tensile strength. |
| `unified-store-orders.py` | Exercise prepaid and checkout orders through the same customer workflows. |
| `unit-price-compare.py` | Verify comparable package prices and preserve the active columns across navigation. |
| `usage-and-shopping.py` | Verify that one selected product can answer both how-to and buying questions. |
| `variant-document-browser.py` | Check variant consultation handoffs, evidence and comparison on both viewports. |
| `variant-document.py` | Evaluate explicit variant references against the selected offer's facts. |
| `variant-picker.py` | Verify detail combination lookup, stock filtering and focus in the shared picker. |
| `wall-light-consult.py` | Exercise independent conversational queries against the selected wall-light SKU. |
| `wall-light-shopping.cjs` | Node.js 中的墙面灯具购物脚本。 |
| `writing-consult.py` | Exercise writing-supply customer questions and verify evidence against the selected SKU. |
| `writing-field-scopes.py` | Verify source-backed writing diameters, graphite grades and unlisted measurements. |
| `writing-shopping.py` | Exercise source-backed writing supplies through search, detail, proof and comparison. |

### 数据与资源

| 文件或目录 | 用途 |
| --- | --- |
| `compound-followup-cases.json` | 复合追问用例记录。可查看 `id`、`sku`、`turns`。 |
| `compound-shopper-cases.json` | 复合顾客用例记录。可查看 `id`、`sku`、`question`、`price_quantity`。 |
| `package-training-materials.json` | 包装训练材料记录。可查看 `train`、`short_dev`、`long_dev`。 |
| `purchased-model-coverage-panel.tsv` | 按制表符分列。 |
| `purchased-model-generalization-panel.tsv` | 按制表符分列。 |
| `purchased-model-impact-panel.tsv` | 按制表符分列。 |
| `purchased-model-transfer-panel.tsv` | 按制表符分列。 |
| `purchased-model-validation-panel.tsv` | 按制表符分列。 |
| `purchased-package-panel.tsv` | 按制表符分列。 |
| `quantity-intent-supervision.json` | 数量意图监督信号记录。可查看 `train`。 |
| `retail-peripheral-scope-transfer.json` | 零售外设范围迁移记录。 |
| `retail-restatement-cases.json` | 零售复述用例记录。可查看 `id`、`sku`、`question`、`first`。 |
| `retail-restatement-transfer.json` | 零售复述迁移记录。可查看 `id`、`sku`、`question`、`first`。 |
| `retail-scope-panel.json` | 零售范围题组记录。 |
| `retail-scope-transfer.json` | 零售范围迁移记录。 |
| `retail-scoped-language-cases.json` | 零售指定范围语言用例记录。 |
| `variant-document-cases.json` | 规格文档用例记录。 |
