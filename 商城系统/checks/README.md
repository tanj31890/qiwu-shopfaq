# 从模型预测到顾客操作

报告中的商城接口实验按顾客实际收到的回答计分。这里的用例还检查界面是否把正确的商品、规格和账号交给接口。读者可以沿着一笔订单依次检查三件事。

## 目录结构

| 文件或子目录 | 作用 |
| --- | --- |
| [package-blind/](package-blind/README.md)、`consult-release/`、`scope-audit/`、`scope-transfer/` | 分别保存包装盲测、咨询回放、范围检查和跨场景范围测试材料。 |
| `after-sales-answer-recall.py`、`after-sales-dialogue.py`、`after-sales-draft-recovery.py`、`after-sales-history-reading.py`、`receipt-*`、`order-*`、`order_fixtures.py`、`operator-*`、`store-order-*`、`delivery-advance-recovery.py`、`delivery-dispatch-race.py`、`shipment-timeline-history.py` | 订单与售后、收货问题、物流推进、管理员操作和顾客状态同步。 |
| `purchased-*`、`package-evidence-properties.py`、`package-training-materials.json`、`train-package-understanding.py`、`train-quantity-intent.py`、`quantity-intent-supervision.json` | 已购商品模型对照、包装与数量理解的题面、训练和评测。 |
| `compare-browser-suite.cjs`、`compare-consult-prices.py`、`compare-slot-replacement.py`、`compare-unit-prices.py`、`stock-*`、`budget-*`、`cross-category-quotes.py`、`quote-mobile.py`、`quote-pack-scope.py`、`shopper-quote.py`、`basket-pricing.py`、`variant-document-browser.py`、`variant-document-cases.json`、`variant-document.py`、`variant-picker.py` | 价格与预算、库存、规格选择、报价及商品比较。 |
| `retail-*`、`catalogue-*`、`compound-*` | 目录资料、跨商品范围与复合问句的测试和配套题面。 |
| `mobile-preview.py`、`line-service-browser.py`、`store-browser-suite.cjs`、`*.cjs`、`store-approval-sync.py`、`store-conversation-resume.py`、`store-journey.py`、`store-surface-hierarchy.py` | 手机模拟窗口、浏览器操作以及商城交互回放。 |
| `*.py` | 按商品或购物任务组织的专项用例、测试输入及参考材料。 |
| `README.md` | 本目录说明：从模型预测到顾客操作。 |

<details>
<summary>按用途展开具体文件名</summary>

**订单与售后、收货问题、物流推进、管理员操作和顾客状态同步**

`after-sales-answer-recall.py`、`after-sales-dialogue.py`、`after-sales-draft-recovery.py`、`after-sales-history-reading.py`、`receipt-issue-draft.py`、`receipt-issue-shopping.py`、`receipt-language.py`、`receipt-operator-state.py`、`receipt-packing-list.py`、`receipt-progress-language.py`、`receipt-progress-shopping.py`、`receipt-scope-followup.py`、`receipt-withdraw-language.py`、`receipt-withdraw-shopping.py`、`receipt-withdraw-state.py`、`order-colour-stock.py`、`order-fixtures.cjs`、`order-lookup-recovery.py`、`order-product-search.py`、`order-service-conflicts.py`、`order-service-retry.py`、`order-transaction-reload.py`、`order_fixtures.py`、`operator-catalog.py`、`operator-product-details.py`、`operator-receipt-shopping.py`、`operator-shipping-recovery.py`、`operator-transition-retry.py`、`operator-workflow-queue.py`、`store-order-brand-evidence.py`、`store-order-claim-details.py`、`store-order-claim-history.py`、`store-order-consultation.py`、`store-order-dialogue-history.py`、`store-order-issue-evidence.py`、`store-order-line-references.py`、`store-order-measurements.py`、`store-order-offered-fields.py`、`store-order-parcel-evidence.py`、`store-order-service.py`、`delivery-advance-recovery.py`、`delivery-dispatch-race.py`、`shipment-timeline-history.py`。

**已购商品模型对照、包装与数量理解的题面、训练和评测**

`purchased-deadline-view.py`、`purchased-model-comparison.py`、`purchased-model-coverage-panel.tsv`、`purchased-model-coverage.py`、`purchased-model-generalization-panel.tsv`、`purchased-model-generalization.py`、`purchased-model-impact-panel.tsv`、`purchased-model-impact.py`、`purchased-model-transfer-panel.tsv`、`purchased-model-transfer.py`、`purchased-model-validation-panel.tsv`、`purchased-model-validation.py`、`purchased-package-eval.py`、`purchased-package-panel.tsv`、`purchased-report-view.py`、`purchased-response-coverage.py`、`purchased-semantic-scope.py`、`purchased-service-routing.py`、`package-evidence-properties.py`、`package-training-materials.json`、`train-package-understanding.py`、`train-quantity-intent.py`、`quantity-intent-supervision.json`。

**价格与预算、库存、规格选择、报价及商品比较**

`compare-browser-suite.cjs`、`compare-consult-prices.py`、`compare-slot-replacement.py`、`compare-unit-prices.py`、`stock-budget-comparison.py`、`stock-budget-followup.py`、`stock-combined-quote.py`、`stock-option-prices.py`、`stock-options.py`、`stock-quote-comparison.py`、`budget-catalogue.py`、`budget-consult.py`、`budget-followup.py`、`budget-shopping.py`、`budget-thread-shopping.py`、`cross-category-quotes.py`、`quote-mobile.py`、`quote-pack-scope.py`、`shopper-quote.py`、`basket-pricing.py`、`variant-document-browser.py`、`variant-document-cases.json`、`variant-document.py`、`variant-picker.py`。

**目录资料、跨商品范围与复合问句的测试和配套题面**

`retail-box-count.py`、`retail-field-categories.py`、`retail-measurement-labels.py`、`retail-peripheral-scope-transfer.json`、`retail-restatement-browser.py`、`retail-restatement-cases.json`、`retail-restatement-transfer.json`、`retail-restatement.py`、`retail-scope-browser.py`、`retail-scope-panel.json`、`retail-scope-panel.py`、`retail-scope-transfer.json`、`retail-scoped-guard.py`、`retail-scoped-language-cases.json`、`retail-source-question.py`、`catalogue-filter-recovery.py`、`catalogue-history.py`、`catalogue-measure-answer.py`、`catalogue-price-coverage.py`、`catalogue-revalidation.py`、`catalogue-source-followup.py`、`compound-followup-browser.py`、`compound-followup-cases.json`、`compound-followup.py`、`compound-shopper-browser.py`、`compound-shopper-cases.json`、`compound-shopper.py`。

**手机模拟窗口、浏览器操作以及商城交互回放**

`mobile-preview.py`、`line-service-browser.py`、`store-browser-suite.cjs`、`apparel-colour-photos.cjs`、`drinkware-search.cjs`、`infant-shopping.cjs`、`partial-cancel-suite.cjs`、`pendant-shopping.cjs`、`peripheral-shopping.cjs`、`shop-exchange-progress.cjs`、`store-option-translations.cjs`、`straw-pack-shopping.cjs`、`travel-shopping.cjs`、`wall-light-shopping.cjs`、`store-approval-sync.py`、`store-conversation-resume.py`、`store-journey.py`、`store-surface-hierarchy.py`。

**按商品或购物任务组织的专项用例、测试输入及参考材料**

`account-admin-workflow.py`、`art-consult-acceptance.py`、`art-gallery.py`、`art-method-consult.py`、`art-shopping.py`、`art-water-consult.py`、`bottle-consult.py`、`bundle-purchase-acceptance.py`、`bundle-purchase-consult.py`、`bundle-shopping-consult.py`、`bundled-launch.py`、`charging-field-scopes.py`、`checkout-navigation.py`、`consult-continuity.py`、`consult-model-startup.py`、`consult-warm-resume.py`、`cross-day-unreturned-claim.py`、`customer-account-navigation.py`、`customer-shopping-consultation.py`、`detail-selection-stock.py`、`drink-ingredients.py`、`drink-pack-consult.py`、`drink-pack-shopping.py`、`drink-preparation-shopping.py`、`drink-preparation.py`、`example-after-sales-answers.py`、`field-ranking-cache.py`、`food-drink-field-scopes.py`、`garment-scope.py`、`home-product-consult.py`、`initial-order-logistics.py`、`label-comparison.py`、`legacy-product-consult.py`、`lighting-field-scopes.py`、`line-service.py`、`listed-price-confirmation.py`、`manufacturer-code-scope.py`、`mat-clearance-shopping.py`、`multipart-proof.py`、`net-measure-price.py`、`parallel-service-workbench.py`、`part-number-shopping.py`、`partial-service-workbench.py`、`preparation-model.py`、`product-guide-shopping.py`、`received-order-issues.py`、`reserved-budget-shopping.py`、`reserved-budget.py`、`retired-source-shopping.py`、`return-queue-navigation.py`、`scoped-consultation-facts.py`、`selected-catalogue-reference.py`、`selection-compare-return.py`、`selection-remove-undo.py`、`shop-detail-keyboard.py`、`shopping-exchange-correction.py`、`shopping-inspection-custody.py`、`shopping-journey-final.py`、`shopping-waybill-ownership.py`、`stationery-followup.py`、`stationery-mobile.py`、`storage-load-scopes.py`、`synchronized-shop-service.py`、`tabletop-field-scopes.py`、`travel-basket.py`、`travel-organizer-consult.py`、`travel-scene-questions.py`、`travel-sku-evidence.py`、`travel-tensile-scope.py`、`unified-store-orders.py`、`unit-price-compare.py`、`usage-and-shopping.py`、`wall-light-consult.py`、`writing-consult.py`、`writing-field-scopes.py`、`writing-shopping.py`。

</details>

### 选好用例后怎样读结果

浏览器用例适合回答“切换页面后还选着同一件商品吗”；接口用例适合回答“回复是否来自这件商品”。对订单咨询，先从界面确认当前行，再看接口回执中的 `response.scope.order_id` 与 `line_id`。二者对齐后才有必要比较回答文字。

## 按操作选用例

检查一次顾客操作时，可按场景选脚本。账号与管理员操作从 `account-admin-workflow.py` 开始，取回客服先前的答复看 `after-sales-answer-recall.py`，恢复未提交的售后申请看 `after-sales-draft-recovery.py`。操作回放可以单独定位咨询记录、草稿或账号状态。

| 要复查的问题 | 程序与资料 | 观察点 |
| --- | --- | --- |
| 从手机窗口返回桌面后，是否仍是同一笔订单？ | `mobile-preview.py` | 切换三档宽度，保留搜索内容，登录后在两种布局中查看同一订单。 |
| 包装里的数量与顾客购买件数能否区分？ | `package-blind/` 的题面、参考回执和评测程序 | 对照所选商品、字段、数量和单位，单独检查资料缺项。 |
| 管理员处理后顾客看到了什么？ | `account-admin-workflow.py` | 用同一服务的管理员密钥操作，在顾客侧检查结果。 |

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

## 如何保存可比较的结果

浏览器用例从正在运行的商城读取状态。两次运行若要从相同初始订单开始，应分别指定新的状态目录；同一次回放中，启动服务、获取管理员密钥和执行用例则沿用相同目录和端口。手机窗口测试在三种浏览器中依次输入“台灯”、切换宽度、打开顾客一的订单，然后返回桌面。

要检查客服是否区分“买了几件”和“每盒几件”，可在同一成交规格上先收集实际回复，再将回复与参考结果逐题配对。命令、题面和回执字段见[包装问答独立盲测](package-blind/README.md)。

例如比较桌面和手机窗口中的同一笔退货，应在一个终端保持服务运行，在另一个终端向相同端口发起回放。用例创建的订单会写入该实例的状态目录；要重看处理结果，可沿用这个目录启动服务并切回顾客账号。

## 选择接口用例还是浏览器用例

要查一条答复读的是哪个字段，可以直接看接口回执中的订单行、字段与文本。要查页面切换后账号或规格是否延续，则运行浏览器用例，让它实际点击入口。浏览器场景的端口由服务终端决定，收集结果前先在同一地址打开订单页。

上一级：[从一笔订单读懂商城问答](../README.md)。
