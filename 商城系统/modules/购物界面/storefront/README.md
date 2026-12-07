# 商城前台

顾客从这里搜索、筛选、下单与咨询。store.html 和 store.js 负责桌面商城，mobile.html 将同一页面放入可调宽度的手机窗口。

## 本目录结构

### 子目录

| 文件或目录 | 用途 |
| --- | --- |
| `catalogue-details/` | 商品详情页的本地图片。进入具体商品可对照详情图及所选规格。 |
| `catalogue-images/` | 列表与商品卡使用的本地商品图片。store-local-photos.js 将来源网址映射到图像文件名。 |
| `sample-images/` | 样例图片。包含 285 个 WEBP 文件。 |
| `store-thumbs/` | 商城缩略图。包含 41 个 WEBP 文件。 |

### 程序

| 文件或目录 | 用途 |
| --- | --- |
| `cache-catalogue-images.py` | Package product covers from the official photos recorded in the catalogue. |
| `check.py` | Check visible workflow routing, citations and existing customer isolation. |
| `collect-retail-accessories.py` | Extend sparse jewellery and bicycle accessory categories from brand feeds. |
| `collect-retail-depth.py` | Append in-stock products selected from public US storefront listings. |
| `collect-retail-extra.py` | Append curated physical products from six official storefronts to the checked-in snapshots. |
| `collect-retail-home.py` | Collect Chinese bedding, tableware and lighting cards from official Shopify feeds. |
| `collect-retail-living.py` | Collect curated Chinese listings from the public Rishi and Kikkerland catalogues. |
| `collect-retail-pets.py` | Append curated pet supplies from public Shopify retail product feeds. |
| `collect-retail-socks.py` | Append Darn Tough's documented socks to the three existing storefront snapshots. |
| `collect-retail-storage.py` | Append curated organizers using the brands' public collection feeds. |
| `collect-retail-travel-family.py` | Append curated products and variant rows from four official storefronts. |
| `collect-retail-wear.py` | Append selected apparel, footwear and bags from official Shopify feeds. |
| `collect-retail.py` | Build a minimal, attributable snapshot from public product feeds. |
| `compare-shop.js` | 浏览器中的比较商城逻辑。 |
| `compare.js` | 浏览器中的比较逻辑。 |
| `demo_exchange.py` | Order-bound return and exchange processing using the operator workflow. |
| `demo_orders.py` | Persistent demo purchases for the opt-in local storefront. |
| `field-help.js` | 浏览器中的字段辅助逻辑。 |
| `generate-sample-images.py` | Render original course-fixture product illustrations from explicit catalogue recipes. |
| `generate-scene-previews.py` | Build tiny offline previews from the same editorial photographs as the banners. |
| `host.py` | Mount browser order service and the optional read-only field ranking lane. |
| `initial_logistics.py` | Persist demo delivery actions separately from the immutable initial order catalogue. |
| `initial_store_orders.py` | Present prepaid catalogue orders through the storefront without copying their ledgers. |
| `operator-catalog.js` | 浏览器中的管理员商品目录逻辑。 |
| `order_dialogue_model.py` | Identify requests to quote an immediately preceding consultation message. |
| `purchased_model_report.py` | Render the frozen course evaluation alongside the existing results. |
| `receipt_issues.py` | Recorded customer and operator actions on a purchased item's receipt report. |
| `store-account.js` | 浏览器中的商城账号逻辑。 |
| `store-compare-state.js` | 浏览器中的商城比较状态逻辑。 |
| `store-consult-check.js` | 浏览器中的商城咨询检查逻辑。 |
| `store-image-choices.js` | 浏览器中的商城image选项逻辑。 |
| `store-local-photos.js` | 浏览器中的商城local图片逻辑。 |
| `store-locale.js` | 浏览器中的商城locale逻辑。 |
| `store-market-scenes.js` | 浏览器中的商城集市scenes逻辑。 |
| `store-media.js` | 浏览器中的商城media逻辑。 |
| `store-motion.js` | 浏览器中的商城motion逻辑。 |
| `store-saved.js` | 浏览器中的商城saved逻辑。 |
| `store-scene-previews.js` | 浏览器中的商城场景预览逻辑。 |
| `store-source-links.js` | 浏览器中的商城来源links逻辑。 |
| `store-taxonomy.js` | 浏览器中的商城taxonomy逻辑。 |
| `store.js` | 浏览器中的商城逻辑。 |
| `store_catalogue.py` | Fictional storefront assortment with independent item and variant records. |
| `store_field_roles.py` | Describe published retail fields for the existing field-ranking model. |
| `store_order_consult.py` | Read-only advice for one received, owned storefront order line. |
| `store_order_semantics.py` | Resolve purchase and documentation questions without supplying any facts. |
| `store_waybills.py` | Look up the authoritative shopping parcels that used one carrier and waybill. |
| `store_workbench.py` | Order notifications and admin tasks projected from authoritative order records. |

### 数据与资源

| 文件或目录 | 用途 |
| --- | --- |
| `compare-page.css` | 控制比较页面的页面样式。 |
| `compare.html` | 浏览器页面，内容对应比较。 |
| `mobile.html` | 电脑端手机模拟窗口，承载可调整视口宽度的商城页面。 |
| `operator-catalog.css` | 控制管理员商品目录的页面样式。 |
| `operator-desk.css` | 控制管理员desk的页面样式。 |
| `purchased-model-results.json` | 已购商品模型结果记录。可查看 `runs`、`transfer`、`coverage`、`validation`。 |
| `purchased-package-results.json` | 已购商品包装结果记录。可查看 `previous`、`tuned`、`blind`、`scope_transfer`。 |
| `retail-copy-zh.json` | 数据记录。可查看 `RETAIL-yamazaki-7879285899351`、`RETAIL-yamazaki-7877555519575`、`RETAIL-yamazaki-7867986018391`、`RETAIL-yamazaki-7868035760215`。 |
| `retail-products.json` | 零售商品记录。 |
| `retail-zh.json` | 零售中文记录。可查看 `RETAIL-primary-7719294828603`、`RETAIL-primary-7871884001339`、`RETAIL-primary-7465054502971`、`RETAIL-primary-7465054699579`。 |
| `shop-brand.css` | 控制商城品牌的页面样式。 |
| `store-basket.css` | 控制商城购物篮的页面样式。 |
| `store-browse.css` | 控制商城browse的页面样式。 |
| `store-option-translations.json` | 商城选项译名记录。可查看 `LED 灯模块`、`传感器`、`内壁饰面`、`包装数量`。 |
| `store-product-guides.json` | 商城商品说明记录。可查看 `RETAIL-pablo-10299081425176`。 |
| `store.css` | 控制商城的页面样式。 |
| `store.html` | 顾客浏览商品、筛选和搜索的网页入口。 |
| `*.webp` | 89 张。商城陈列、类目场景及装饰素材。 |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
