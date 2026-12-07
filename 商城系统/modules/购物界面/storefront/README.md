# 顾客端与手机模拟窗口

本目录实现顾客实际发起咨询的页面。报告把回答绑定到一件已购商品；在顾客端，这个条件由所选规格和订单行确定。购物页上的候选商品与“我的订单与售后”中的成交商品有不同的资料来源，测试时应先确认入口。

## 目录结构

| 文件或子目录 | 作用 |
| --- | --- |
| `catalogue-images/`、`catalogue-details/`、`sample-images/`、`store-thumbs/` | 商品列表图、详情图、样本图片与缩略图。 |
| `store.html`、`mobile.html`、`compare.html`、`host.py` | 桌面、手机模拟窗口和商品比较模板，以及服务入口。 |
| `collect-retail*.py`、`cache-catalogue-images.py`、`generate-sample-images.py`、`generate-scene-previews.py` | 采集各类商品、缓存目录图片、生成样图及场景预览。 |
| `store-mist-*.webp`、`store-wardrobe-*.webp`、`*.webp` | 类目场景、分层服饰素材、背景与商城角色图。 |
| `operator-catalog.css`、`operator-catalog.js`、`operator-desk.css`、`compare-shop.js`、`compare.js`、`compare-page.css` | 管理员工作台和商品比较的交互或样式。 |
| `store_order_consult.py`、`store_order_semantics.py`、`order_dialogue_model.py`、`receipt_issues.py`、`store_waybills.py` | 处理已购商品咨询、订单对话、收货问题与运单。 |
| `*.json` | 商品资料、中文文案、选项翻译与已购问答参考结果。 |
| `*.js`、`shop-brand.css`、`store-basket.css`、`store-browse.css`、`store.css` | 商城交互及样式，涵盖账号、浏览、咨询、图片、动画与规格选择。 |
| `*.py` | 商品目录、业务工作台、初始订单与物流、回放及检查程序。 |
| `README.md` | 本页，说明目录内容、使用入口与示例。 |

<details>
<summary>按用途展开具体文件名</summary>

**采集各类商品、缓存目录图片、生成样图及场景预览**

`collect-retail-accessories.py`、`collect-retail-depth.py`、`collect-retail-extra.py`、`collect-retail-home.py`、`collect-retail-living.py`、`collect-retail-pets.py`、`collect-retail-socks.py`、`collect-retail-storage.py`、`collect-retail-travel-family.py`、`collect-retail-wear.py`、`collect-retail.py`、`cache-catalogue-images.py`、`generate-sample-images.py`、`generate-scene-previews.py`。

**类目场景、分层服饰素材、背景与商城角色图**

`store-mist-aquatics.webp`、`store-mist-baby-booties.webp`、`store-mist-baby-clothing.webp`、`store-mist-baby-feeding.webp`、`store-mist-backpacks.webp`、`store-mist-bakery.webp`、`store-mist-bath-curtain.webp`、`store-mist-bath-mats.webp`、`store-mist-bath-textiles.webp`、`store-mist-black-tea.webp`、`store-mist-bookmarks.webp`、`store-mist-bracelets.webp`、`store-mist-bud-vases.webp`、`store-mist-candles.webp`、`store-mist-cat-activity.webp`、`store-mist-cat-bed.webp`、`store-mist-chai.webp`、`store-mist-charging-desk.webp`、`store-mist-cold-brew.webp`、`store-mist-cold-drinks.webp`、`store-mist-concentrate.webp`、`store-mist-condiments.webp`、`store-mist-cooking.webp`、`store-mist-cycling.webp`、`store-mist-daily.webp`、`store-mist-desk.webp`、`store-mist-discovery.webp`、`store-mist-drink-powder.webp`、`store-mist-drinkware.webp`、`store-mist-entry-mat.webp`、`store-mist-family.webp`、`store-mist-footwear.webp`、`store-mist-frozen-food.webp`、`store-mist-garden.webp`、`store-mist-green-tea.webp`、`store-mist-grooming.webp`、`store-mist-handcraft.webp`、`store-mist-hardware.webp`、`store-mist-hats.webp`、`store-mist-herbal.webp`、`store-mist-jewelry.webp`、`store-mist-kitchen-storage.webp`、`store-mist-labels.webp`、`store-mist-lighting.webp`、`store-mist-linen.webp`、`store-mist-luggage.webp`、`store-mist-matcha.webp`、`store-mist-oolong.webp`、`store-mist-outdoor.webp`、`store-mist-pantry.webp`、`store-mist-pendants.webp`、`store-mist-peppercorns.webp`、`store-mist-peripherals.webp`、`store-mist-pet-feeding.webp`、`store-mist-pet-toys.webp`、`store-mist-pet-wear.webp`、`store-mist-pets.webp`、`store-mist-plates.webp`、`store-mist-puer.webp`、`store-mist-puzzle.webp`、`store-mist-rain-boots.webp`、`store-mist-reusable-straws.webp`、`store-mist-shelf.webp`、`store-mist-socks.webp`、`store-mist-splash-sandals.webp`、`store-mist-stationery-desk.webp`、`store-mist-studio.webp`、`store-mist-tea.webp`、`store-mist-tech.webp`、`store-mist-teething.webp`、`store-mist-travel-organizers.webp`、`store-mist-travel-rest.webp`、`store-mist-wall-light.webp`、`store-mist-wardrobe.webp`、`store-mist-white-tea.webp`、`store-mist-writing.webp`、`store-wardrobe-cardigan.webp`、`store-wardrobe-curtain.webp`、`store-wardrobe-dress.webp`、`store-wardrobe-linen.webp`、`store-wardrobe-shirt.webp`、`store-wardrobe-skirt.webp`、`store-wardrobe-voile.webp`、`store-wardrobe-window.webp`、`shopfaq-mascot.webp`、`store-autumn.webp`、`store-bluebells.webp`、`store-daybook.webp`、`store-sprig.webp`。

**商品资料、中文文案、选项翻译与已购问答参考结果**

`purchased-model-results.json`、`purchased-package-results.json`、`retail-copy-zh.json`、`retail-products.json`、`retail-zh.json`、`store-option-translations.json`、`store-product-guides.json`。

**商城交互及样式**

`field-help.js`、`store-account.js`、`store-compare-state.js`、`store-consult-check.js`、`store-image-choices.js`、`store-local-photos.js`、`store-locale.js`、`store-market-scenes.js`、`store-media.js`、`store-motion.js`、`store-saved.js`、`store-scene-previews.js`、`store-source-links.js`、`store-taxonomy.js`、`store.js`、`shop-brand.css`、`store-basket.css`、`store-browse.css`、`store.css`。

**商品目录、业务工作台、初始订单与物流、回放及检查程序**

`check.py`、`demo_exchange.py`、`demo_orders.py`、`initial_logistics.py`、`initial_store_orders.py`、`purchased_model_report.py`、`store_catalogue.py`、`store_field_roles.py`、`store_workbench.py`。

</details>

### 从目录条目找到可选规格

`retail-products.json` 的一条记录含 `id`、`category`、`brand`、`variants`、`facts` 和图片字段。看类目与品牌筛选时先读 `category` 和 `brand`，看详情页可选项时读该商品自己的 `variants`。追到下单后的咨询时，再以成交订单行上保存的规格为准。

## 页面、商品图片和咨询处理

在电脑模拟手机窗口中，依次打开商品详情、选择规格、返回商品列表，再进入订单咨询。窄屏下应能辨认当前商品、已选规格和咨询入口；对照桌面布局时沿用同一账号和订单行。

| 阅读位置 | 用途 |
| --- | --- |
| `store.html`、`store.js`、`store.css` | 桌面商城的页面、交互与样式。浏览、搜索和选购都从这里开始。 |
| `mobile.html` | 在电脑上以指定宽度打开同一商城，可返回桌面继续操作。 |
| `compare.html`、`compare.js` | 并列查看已选商品，便于核对选择的是哪款商品。 |
| `retail-products.json`、`catalogue-images/`、`catalogue-details/` | 商品条目、列表图片与详情图片。图片映射由页面读取。 |
| `store_order_consult.py`、`store_order_semantics.py` | 已购商品的咨询处理，可与问答模型目录的证据读取逻辑对照。 |

商城启动后打开 `/mobile`，在搜索框输入“台灯”，切换宽度并进入订单页。这里观察的是顾客能否完成操作；报告中的字段首位命中数则由同一问题的候选排名计算。

调整页面后，可保留终端里的商城服务，在另一个终端从仓库根目录运行 `python 商城系统/checks/mobile-preview.py http://127.0.0.1:8761`。先按商城操作测试说明安装 Playwright 及浏览器。使用自定义端口时，把命令中的地址换成当前服务地址。

## 从顾客点击追到问答实现

先在 `mobile.html` 或桌面页面找到操作入口，再读 `store_order_consult.py`。同一订单上，退款进度可从 `progress_reply` 追踪，说明书内容可从 `document_reply` 追踪，回看此前发言可从 `recall_turn` 追踪。按问题选函数，比沿整个页面脚本逐行查找更直接。

## 列表图、规格图和库存来自哪里

在 `retail-products.json` 中，商品级的 `image` 与 `images` 描述整款商品。`variants` 给出各规格自己的 `sku`、`attributes`、`image`、`stock` 和 `available`。读者可以先按商品 `id` 定位目录条目，再沿同一个规格对象读取颜色、尺码、配图与可选状态。这样能解释同一商品名下，为什么某个颜色有图片却无法按所选尺码购买。

上一级：[购物界面与咨询入口](../README.md)。
