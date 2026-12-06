# ShopFAQ v169 绮物集

本地中文课程商城以芋雾紫为主色，浅紫用于页面和表单，深紫用于操作及导航选中态。商城选购、商品对比与售后共用页眉布局。服饰、收纳、餐厨、床品和部分通勤类目的照片融入页眉背景。桌面将频道、商品和场景分区，手机提供紧凑入口。目录有 2,523 款商品、314 个类目、50 个品牌和 13,858 个规格。类目、品牌、规格和价位显示当前交集，共用统一的选项外观、选中和禁用样式。网格与列表切换保留所用筛选条件，可分享筛选网址并直接打开命中的规格。

## 本地启动

在本目录（含 `start.py`）打开终端。以下步骤在 Windows 的 Python 3.14 环境验收。首次安装依赖需要联网，可先创建并激活虚拟环境。

```powershell
python -m pip install -r requirements-model.txt
python -B start.py --demo-login
```

打开终端显示的本机地址。商城自动使用包内 `models/bge-reranker-v2-m3` 和已训练的 v169 适配器，在 CPU 上离线推理。首次咨询会等待模型加载。仅需浏览、下单和查资料时，可安装 `work/v167-runtime/requirements.txt` 并加上 `--catalogue-only`。换用已有基座时可显式传入 `--model-base` 和匹配版本的本地目录。

基座由北京智源人工智能研究院发布，采用 Apache 2.0 许可。原始模型说明及许可位于 `models/BGE-MODEL-CARD.md` 和 `models/BGE-LICENSE.txt`，六个原始基座文件的版本和校验值见 `work/v169-model/bge.json`。[固定版本模型卡](https://huggingface.co/BAAI/bge-reranker-v2-m3/blob/953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e/README.md)

选购页右上角可登录顾客一或顾客二；「我的订单与售后」和「商品对比」沿用已登录的顾客。点击右上角顾客名可切换顾客或退出。`--demo-login` 启用课程商城账号及本机管理员入口。课程知识与评测位于 `/index.html#knowledge`，原客服台位于 `/index.html#desk`。

## 已购商品的模型评测

打开商城地址下的 `/index.html#results` 查看逐题回执。顾客在「商城订单与售后」中对具体成交商品提问，模型在订单记录和该规格的资料项中选择依据。通过相关性检查后，页面显示匹配项和取值来源。需要补充线索时，顾客可以从当前商品行的成交规格中手动选项核对。金额和包裹状态来自订单记录，退换试算读取办理规则。

首次启动时，售后咨询会等待商品模型就绪后自动核对原问题。超出等待时间时可保留问题再试。选购、订单查询和售后办理在此期间可照常使用。

同一标签页中返回订单详情时，可继续近期已购商品的咨询。页面按订单和商品保留所选规格、问题草稿及最近的回复，并将返回时看到的答案标为「上次回复」。退出或切换顾客后会清理本次咨询记录。

报告首项为「售后咨询 · 独立首答验收」，保留候选版首次答 18 道封存题的原始结果。相邻的「同题修复复测」列出交付版在这些题上的回归结果。另有两套跨场景回归题，分别为 22 题和 30 题，覆盖包装清单、未列明的物品、容纳量、使用所需数量和订单售后。上版与候选版使用相同的成交快照。评分要求首次答复识别所问物品和数量关系，给出有依据的取值，或指出哪项资料尚未列明。18 道早期盲测和 31 道诊断题作为历史回归单列。各组逐题回执见 `work/v169-runtime/purchased-package-results.json`。

系统用本地 BGE 和已训练的规格排序、意图分类与物品抽取层理解问题，也解析常见量词、否定和句子中的数量关系。包装内数量、购买件数、可容纳数量与使用所需数量分别查证。答复使用所选订单行保存的成交规格、清单和订单记录。自动识别遇到困难时，顾客可以保留原问题，点选核对类型并补充物品。页面单独标明手动核对，评测只计自动首答。若无法确认所问资料，系统列出当前订单行可查的规格和值，并提供直接核对入口。结果区保留未答对的题目。

包装抽取层使用固定的 BGE 前六层特征训练。原版训练材料见 `checks/package-training-materials.json`，数量关系分类器的训练材料见 `checks/quantity-intent-supervision.json`。以下命令可复验独立验收和跨场景回归。

```shell
python -B -X utf8 checks/consult-release/eval.py http://127.0.0.1:8769 --output final-current.json
python -B -X utf8 checks/consult-release/eval.py --compare checks/consult-release/baseline.json final-current.json --output final-comparison.json
python -B -X utf8 checks/scope-audit/eval.py http://127.0.0.1:8769 --output audit-current.json
python -B -X utf8 checks/scope-audit/eval.py --compare checks/scope-audit/baseline.json audit-current.json --output audit-comparison.json
python -B -X utf8 checks/scope-transfer/eval.py http://127.0.0.1:8769 --output scope-current.json
python -B -X utf8 checks/scope-transfer/eval.py --compare checks/scope-transfer/baseline.json scope-current.json --output scope-comparison.json
```

安装模型依赖后可以在 CPU 上复训，单独指定输出路径以保留随包权重。证据校验脚本只检查不同物品、包装单位及取值的绑定。

```powershell
python -B checks/train-package-understanding.py --output package.rebuilt.pt
python -B checks/package-evidence-properties.py
```

复验包装盲测时，用 `--demo-login` 和独立状态目录启动模型版商城。等待模型就绪，把下例端口改为该实例的端口。附件自带已发布上版的基线。冻结候选版本后再打开逐题回执。

```shell
python -B -X utf8 checks/package-blind/evaluate.py http://127.0.0.1:8769 --output package-blind-candidate.json
python -B -X utf8 checks/package-blind/evaluate.py --compare checks/package-blind/baseline.json package-blind-candidate.json --output package-blind-comparison.json
```

31 道诊断回归题可用以下命令复验。分别启动上版和本版，将端口改为相应实例的端口。

```shell
python -B -X utf8 checks/purchased-package-eval.py http://127.0.0.1:8769 --output purchased-package-before.json
python -B -X utf8 checks/purchased-package-eval.py http://127.0.0.1:8769 --output purchased-package-after.json
python -B -X utf8 checks/purchased-package-eval.py --compare purchased-package-before.json purchased-package-after.json --output purchased-package-comparison.json
```

「查看历史规格评测」保留上一轮运行包的留出商品迁移和回归回执。留出评测使用 10 款真实品牌商品，包含 20 道可回答题和 10 道资料不足题。目录规格放入受控测试商品行后直接调用问答组件。网页上的售后咨询另用示例订单复验。

在「查看回归评测」中可查看 48 题同商品跨问法、64 题规格覆盖、24 题跨顾客问法和 40 题问题诊断。48 题跨问法包含同一批示例商品的 36 道可回答题和 12 道资料不足题，已用于版本复查。同商品跨问法与规格覆盖比较上版和本版，跨顾客与问题诊断还比较目录查询与原始 BGE 基座。训练权重的实验记录见 `work/v169-targeted-panel/result.json`，逐题回执见 `work/v169-runtime/purchased-model-results.json`。

安装模型依赖后，在本目录执行以下命令可采集当前运行包在历史题组上的结果。示例订单部分依次启动三个独立店铺，等待模型就绪并核对订单快照和题目摘要。上版记录默认取自随包附带的评测结果。原始基座组移除 LoRA 和训练后的排序头，保留同一套相关性校验。目录组关闭字段排序模型。评测结束后会关闭这些店铺。复核历史原始结果需要对应的历史运行包。

```shell
python -B checks/purchased-model-comparison.py --output model-comparison.json
```

可单独复验留出商品迁移。该脚本直接读取运行包内的商品资料与模型。

```shell
python -B -X utf8 checks/purchased-model-generalization.py --release . --model-base models/bge-reranker-v2-m3 --output model-generalization.json
```

单独复验同商品跨问法或规格覆盖时，用 `--demo-login` 和独立状态目录启动模型版商城，再将下例端口改为该实例的端口。评测只读取示例订单。要复测上版，需启动当时的运行包并对它运行同一脚本。

```shell
python -B -X utf8 checks/purchased-model-validation.py http://127.0.0.1:8769 --output model-validation.json
python -B -X utf8 checks/purchased-model-coverage.py http://127.0.0.1:8769 --output model-coverage.json
```

## 商品对比

可从不同列表加入 2 至 3 个具体规格到同一个对比清单。对比页支持从目录中的同类在售商品开始，也支持自由添加、更换、移除。并排展示参数、单价、价差、可选数量和资料来源。选购清单和商品详情也可以直接进入对比页。旧 `product/condition` 参数仍可定位。窄屏或三列时仅对照表横向滚动。

默认视图先展示购物对比。摆放空间、包装换算、适用配件及自然语言规格核对在「高级规格核验」展开后加载。若资料冲突，原值分别显示。

使用已安装的 Playwright 运行商品对比的浏览器回归。

```powershell
node checks/compare-browser-suite.cjs http://127.0.0.1:8767 compare-review.json
```

## 模拟购物流程

1. 在详情翻看品牌图集及规格要点。打开大图后用「放大细节」查看商品原图，可拖动照片或按方向键平移。用 Escape 关闭大图后回到原按钮。单独切换颜色、尺码等条件时，保留其他已选条件。通过「选择其他组合」可直接切到目录实际提供的规格。缺货规格仍可查看资料。选定规格后可咨询、下单或加入清单。手机端购买按钮固定在底部，持续对应当前选择与库存。
2. 选购清单显示商品图、所选规格和合计。打开清单及发起结算前会重新核对库存。核对期间改动勾选或数量时，页面请用户按当前清单重新确认。登录顾客一或二后，选择该账号的收货点并核对件数、单价、小计和总额。提交不会扣款。未下单的规格保留在清单。
3. 在本人订单中按状态或商品名查找订单。待发货时可更改收货点或取消。收货点校验账号和当前订单状态，过期页面会刷新订单后重新核对。详情记录运单和发货、派送、收货节点。
4. 确认收货后，在「商城订单与售后」找到这笔订单，点「售后与咨询」，选择本次购买的规格。可以先咨询这件商品，再申请退货或换货、登记收货问题，或查看已提交记录。平台预置的已付款订单和新下的订单出现在同一列表。每条申请标明订单规格、件数和申请编号。
5. 遇到缺件、破损或发错商品，在对应商品行登记收货问题。以后在商品咨询里问“上次登记的缺件处理到哪了”，点「查看已登记的问题」并登录原购物账号，即可查看这件商品的工单、处理时间和商家回复。提供完整的 `MI-` 工单号可直接筛到该记录。如果找回了配件或登记有误，在已登记或核实中的工单上点「撤回登记」并确认。撤回时间和此前的核实说明会保留在原订单中。

商家从「管理员入口」进入本机 `/operator`。使用启动时提示的本机管理员密钥文件登录。打开「物流管理」可登记承运商、运单号，并更新发货或派送状态。顾客在配送进度中查看同一条记录，收到商品后可确认收货。预置订单保留原有物流记录，可在同一页面查阅。

管理员的「待办与通知」可直达待发货订单、退换申请和收货工单。顾客的「待办」可直达待确认收货的订单，「最新通知」可查看物流与售后变更。订单详情打开时收到新记录，页面会提示刷新，方便保留正在填写的内容。重新启动时请使用原订单所在的状态目录。

订单保存于课程预览状态目录的 `store-orders.sqlite3`。服务端计算人民币金额，保留原订单单价、原收货点及后续修改的收货点。旧单自动迁移。订单和库存变化在同一事务提交，重复下单、配送和退货请求复用已记录结果。

## 品牌资料与动效

全部商品均有中文介绍和随项目提供的封面图。品牌资料覆盖 2,238 款及 12,799 个规格，由 1,832 条有出处的中文简介及 406 条依据品牌规格生成的选购说明组成。285 款课程样例使用按商品绘制的原创示意图，虚构药品用于包装标签核对。此次新增 121 款和 342 个规格，扩充 44 个细类。男装衬衫从 1 款增至 7 款，纸牌桌游从 2 款增至 6 款，骑行附件从 1 款增至 11 款。 [Tuft & Paw 猫家具](https://www.tuftandpaw.com/pages/cat-furniture) · [gorjana 首饰目录](https://www.gorjana.com/collections/jewelry)

快照 `retail-products.json`、中文名称与说明 `retail-zh.json` 和 `retail-copy-zh.json` 位于 `work/v169-runtime/`。可运行对应的 `collect-retail-*.py --verify` 核对官方商品源。本轮采集使用 `collect-retail-depth.py` 和 `collect-retail-accessories.py`。本地品牌图库由 `cache-catalogue-images.py --wear-details` 生成，图片目录的 `sources.json` 记录对应的品牌原图。服饰的 268 张角度和选项照片随项目提供。其他品牌图集和原尺寸大图可从品牌图源载入。

商品频道、搜索入口和结果筛选参考[淘宝网页改版说明](https://www.alibabagroup.com/en-US/document-1725672530825445376)和[宜家的分类与筛选](https://www.ikea.cn/cn/zh/cat/sha-fa-fu003/)。订单详情与发货前取消参考 [Apple 订单帮助](https://www.apple.com.cn/shop/help/viewing_changing_orders)。

每个频道和细分类目都有对应的动态页眉，使用专题场景或目录里的商品图。商品图和页眉背景会先解码再切换。衣橱的挂杆和五个挂点共用同一比例，衣物绕各自的挂点摆动。侧挂连衣裙与百褶裙的下摆随风起伏，两层窗纱分别弯曲并掠过靠窗的衣物。服饰页及窄屏类目页的筛选和视图控件位于场景下方。页面两侧的花枝缓慢摆动。后台标签页自动暂停动效，系统启用「减少动态效果」时保持静态。可从类目目录进入男装衬衫等细分类目。大图放大后，图片随拖动平移。

类目、品牌、价格、排序以及两组规格筛选可在带图面板里选择，选项较多时可搜索和分批浏览。商品详情的颜色、尺码、款式及完整规格会显示相应照片。个别规格缺少单独照片时使用同款封面。商品、导航和选项缩略图随背景设置缓慢移动，大图仍可拖动查看。

`work/v169-runtime/store-wardrobe-window.webp` 是原创衣橱背景。`store-wardrobe-curtain.webp` 和 `store-wardrobe-voile.webp` 是两层窗纱。`store-wardrobe-shirt.webp`、`store-wardrobe-cardigan.webp`、`store-wardrobe-linen.webp`、`store-wardrobe-dress.webp` 和 `store-wardrobe-skirt.webp` 是五个独立衣物图层。`store-market-scenes.js` 用分段仿射变换持续绘制窗纱和裙摆，离开可视区域时暂停绘制。`store-mist-desk.webp`、`store-mist-tea.webp`、`store-mist-shelf.webp` 和 `store-mist-linen.webp` 依次表现通勤用品、茶席、日常收纳和床品。专题场景由内置 ImageGen 生成。`store-sprig.webp` 和 `store-bluebells.webp` 是全页背景花枝。

使用隔离的测试目录启动后，可运行购物与退货浏览器回归。回归会创建与取消测试订单。

```powershell
py -3 -B start.py --port 8769 --state-dir ../shopfaq-test-state --demo-login
```

在另一个终端中获取测试实例的管理员密钥文件路径。需要实际模拟发货的回归用它调用管理员接口。

```powershell
$env:SHOPFAQ_TEST_OPERATOR_KEY_FILE = py -3 -B start.py --state-dir ../shopfaq-test-state --demo-login --operator-key-path
node checks/store-browser-suite.cjs http://127.0.0.1:8769 ../shopfaq-screenshots --expanded --boutique --assortment --catalogue-audit
```

# ShopFAQ v169 多品类长对话课程成品

按上方「本地启动」安装依赖，打开终端显示的本地地址。
商品对比内先选商品和工况，再输入规格咨询并点选字段。可在同一商品下继续追问。
在明确核对过一次后，短追问可沿用上次点选字段。提出新问题后，系统依据新的描述推荐字段。
可点「从历史问题选」恢复当前商品、工况和资料范围内的原问题。
更换商品或工况会清除该页面的对话。新增商品、厂家标签和订单数据均为模拟。
可输入按《资料名称》核对，后续追问沿用该来源。可输入取消指定来源，恢复核对全部适用资料。
同一页面内，即使最早的来源声明已超出历史窗口，当前来源仍有效。来源或工况待确认时，系统会先要求确认。
转述或提到某份资料不会修改当前来源。问法涉及多个候选或排除某份资料时，可以在页面选择现行资料。
规格核对同时展示原件的原始数值和单位。指定的资料与其他现行资料冲突时，页面会列出冲突记录。
同一条问题可依次点选多个字段并一起查看核对结果。
空间核对可逐个朝向查看三轴原始尺寸和净余量。结果适用于静置空间，门口、搬运和安装另行确认。
购买数量核对可按确认的包装层级和同单位需求返回最少购买单位、实际供应量和余量。
配件兼容核对需要明确选择双方版本。页面同时展示接口参数与原件中列明的适用组合。
模拟售后会在确认前展示商品名称、SKU、订单与商品行。提交响应丢失时，可在同一浏览器标签页重载并用原顾客令牌找回申请。
售后页面有少发缺件、损坏、发错、退货与多问题的办理指引。实际申请类型和订单商品行由顾客选择。
缺件、损坏和发错可在选定商品行后提交人工工单。顾客可在同页查看待处理或值班答复，也可撤销待处理工单。
同一商品行遇到多个问题时，可在一张工单内勾选并分别说明。问题类别暂不确定时，可以提交实际观察给值班人员核对。
选择商品行可查看该行的发货、退回和换发记录。整包未收到或妥投有争议时，可以提交物流核对工单。
跨品类模拟订单 CO-1101 至 CO-1106 保存成交版本、售卖单位、每单位实付和与原件的关联。按成交单位试算退换，食品订单由值班人员核对。
值班员可对食品订单行工单记录不退款或无需退回的模拟退款决定。退款按已妥投余量和成交实付计算，工单显示人工决定和账本链接。
售后页选中订单后可查看原实付、模拟账本、处理进度及电子发票资格，并从概况打开本订单的申请。
如果答复后问题仍未解决，可从对应工单提交补充说明。系统保留原答复，并将后续工单关联到同一商品行。
授权聊天可查询本人订单和商品行工单，也可按完整工单编号查进度与答复。
选定本人订单及商品行后，可用「按问题查找售后入口」选择查退换条件、申请进度、模拟退款或包裹记录。确认入口后才读取对应记录，试算和提交仍走原办理流程。
核对后可在同一商品行用「那现在呢」继续查同一事项。包裹记录显示该行运单和登记节点，顾客交寄说明与仓库实收各自显示。
同一商品行的多个独立查询可按提问顺序打开对应入口，即使共用一个“查”字。每项结果单独核对。描述另一个已购商品时，可确认当前订单内建议的成交商品行。确认后再打开对应查询。混问多个商品也可在列表选择后分别查询，查记录和办理操作请分开提出。
同一订单内明确提出多个商品及各自事项时，买家可逐项打开。列表显示成交商品、商品行与查询事项。不同商品的同类查询各自保留结果。退换条件可在所在商品的查询卡内试算。跨订单、指代重叠或带条件的查询会提示确认。
本人跨订单查询需写清订单编号与各自商品，或明确指向当前选中的商品。查询卡按订单、商品行及事项显示，点开后才核对。对无法唯一定位、跨账户或指定历史时点的查询会提示确认。
质量换货按仓库实收件数登记模拟换发，值班员核实新件签收后结案并记换发账。旧结案缺少交付凭据时显示待核实。
换发运单填错时，值班员核实为同一包裹后可更正。原单作废且货物始终未交寄时，可核实后恢复待换发。原登记可在时间线查询。
同一笔订单内分别问多个商品行的已记账退款时，每个答案展示自己的商品行和金额。退货资格与物流可以一起询问，缺少资格条件时先补充成交件数和拆封情况。
管理页登录后默认打开「退换申请」。在顶部切换「收货问题」「客服工单」「商品目录」或「顾客账号」，各个队列内可按状态筛选。商品目录支持按商品名、品牌或货号查找。处理申请时可核对关联商品的成交规格、购买数量与原实付；有对应商城规格时，可在新标签打开商品详情，原页保留处理现场。
管理员在「顾客账号」中选定顾客，生成一次性领取码，单独交给对应顾客。顾客在订单与售后页输入领取码即可登录该账号；已有有效顾客令牌也可在这里登录。管理员可撤销已签发的顾客会话。
忘记管理员密钥文件的位置时，在相同的启动目录运行 `python -B start.py --demo-login --operator-key-path`。使用了 `--state-dir` 时也要带上原状态目录。该命令只显示路径。
在命令行签发顾客令牌时，使用 `python -B work/v133-astra-compiled-source-runtime/shopfaq/commerce_cli.py --db local-run/public-demo-store/access.sqlite3 issue CUST001`。使用自定义 `--state-dir` 时请替换 `local-run`；未启用 `--demo-login` 时省略 `public-demo-store/`。单独启用值班端可设置 `SHOPFAQ_OPERATOR_KEY` 并运行 `python -B start.py --operator-ui`。
从公开客服询问本人订单时，可点击答复中的「进入模拟订单与售后」，使用顾客令牌后选择本人订单。
值班台可按状态筛选退换申请，审批后记录仓库收货，必要时转质检复核，最后记录模拟结算。顾客在原申请中查看进度和模拟退款或换发记录。
顾客还未交寄或交回商品时，可撤销待审核或已批准的申请。撤销会释放申请件数，且无需模拟退款。
交接登记有误时，顾客可提交同一订单商品行的工单并注明申请编号。值班人员核实商品未退回且仓库未收货后，可关闭申请并保留原登记及处理说明。
多件退换可分批登记实际收货。确认余件不会在本申请中退回后可结束收货，结算只按实收件数，完成后释放未退回件数。
仓库收货后拒绝退换的，系统保留待核对原商品的件数。值班员核实已交还顾客或并非本行原商品后，按件恢复可申请数量。核对过程不产生模拟退款。
可运行 `python -B work/v169-after-sales/check.py` 复验分包签收、申请数量、撤销及并发保护。
可运行 `python -B work/v169-recovery/order-line-service/verify_chat.py --release .` 复验授权工单查询。
可运行 `python -B work/v169-recovery/verify_market_purchases.py` 复验跨品类成交、分包、资格与工单。
可运行 `python -B work/v169-recovery/verify_manual_reviews.py` 复验人工决定、结算、并发、重启和备份恢复。
可运行 `python -B work/v169-recovery/verify_scoped_claim_reads.py` 复验分行退款与混合问题。
可运行 `python -B work/v169-recovery/verify_service_guide.py --release . --out guide-verification.json` 复验售后识别及授权入口。
可运行 `python -B work/v169-recovery/verify_service_revision.py --release . --out revision-verification.json` 复验改口识别、续问及分段物流。续训从交付模型开始，使用 `python -B work/v169-recovery/fit_service_revision.py --output revision-model.rebuilt.json` 重建权重。
可运行 `python -B work/v169-after-sales/verify_exchange_delivery.py` 复验换发、签收、入账与备份恢复。
可运行 `python -B work/v169-after-sales/verify_replacement_correction.py --release .` 验证换发异常恢复。双问题续训可用 `python -B work/v169-recovery/fit_service_coordination.py --output coordination.rebuilt.json` 重建，用 `python -B work/v169-recovery/verify_service_coordination.py --release . --out coordination-verification.json` 核验。
共享查询动词的意图模型在上一版已验收权重的输出上继续训练神经残差。使用 PyTorch 的 CPU 环境运行 `python -B work/v169-recovery/fit_service_ellipsis.py --output ellipsis.rebuilt.json --linear-output linear.rebuilt.json`。以 `python -B work/v169-recovery/verify_service_ellipsis.py --release . --out ellipsis-verification.json --linear linear.rebuilt.json` 检验分离留出集、权限、正式接口及消融结果。复验时将本包 `work/v169-recovery` 加入 PYTHONPATH。
成交商品匹配模型复用售后已训文本编码，采用按商品族分离的训练与校准。使用同一 PyTorch CPU 环境运行 `python -B work/v169-recovery/fit_purchase_scope.py --output purchase-scope.rebuilt.json` 重建，再运行 `python -B work/v169-recovery/verify_purchase_scope.py --release . --out purchase-scope-verification.json` 核验实际接口、确认步骤、消融模型和留出案例。
多商品逐项查询的继续训练可用 PyTorch CPU 环境运行 `python -B work/v169-recovery/fit_service_plan.py --output plan.rebuilt.json`。解包后运行 `python -B work/v169-recovery/verify_service_plan.py --release . --out service-plan-verification.json` 可验证正式接口、分组对照和权限。训练、校准和验收语料随包提供。
跨订单意图续训可运行 `python -B work/v169-recovery/fit_cross_order.py --output cross-order.rebuilt.json`，使用 `python -B work/v169-recovery/verify_cross_order.py --release . --out cross-order-verification.json` 复验已授权订单、同商品同行号的两笔订单、试算、排除项及权重对照。
售后入口排序模型可用 `python -B work/v169-recovery/fit_service_intent_model.py --output guide-model.rebuilt.json` 重建。训练和校准使用本项目标注及随包附带的 CrossWOZ 训练和开发抽样，来源见 https://github.com/thu-coai/crosswoz 。
可运行 `python -B work/v169-after-sales/verify_inspection_custody.py` 复验仓库拒绝后的商品去向核对。
批准后，顾客可在原申请登记快递交寄或线下交回。值班台核对后单独确认仓库实收；交寄登记本身不产生收货、退款或换发记录。
问题与当前商品资料同时满足条件时会提示使用空间或配件核对，尺寸与接口由用户填写或点选。

固定 BGE 是可选字段排序组件，离线字段目录和原件核对可直接使用。
本包已内置固定版本的模型基座和通过验收的训练权重。装好模型依赖后，运行 `python -B start.py --demo-login` 即可同时使用训练模型和购物账号。
权重与 work/v169-targeted-panel/result.json 的摘要绑定，基座文件会在模型加载时核对。
验收通过的权重位于 107 的 ~/shopfaq107/runs/v169-conversation-fit/selected.pt。

# ShopFAQ v169 课程运行版

顶部「模拟售后」连接本地模拟顾客，支持试算、提交、查询和撤销售后。商品对比可用描述找字段，点选再核对原件。
运行与模拟顾客说明见 [v169 使用说明](work/v169-runtime/README.md)。

# ShopFAQ v168 课程运行版

在「商品对比」中可以核对三维外廓、每侧预留及水平方向旋转。
模拟商品、订单与售后使用本地资料。

# ShopFAQ v167 课程运行版

启动后点击顶部「商品对比」，可按工况和资料核对尺寸、包装及配件。
课程运行版使用本地模拟商品与订单。首次运行可安装 `work/v167-runtime/requirements.txt`。

# ShopFAQ v166 课程整合运行候选

解压后在根目录运行 `python start.py`，打开终端显示的本地地址。可用 `--state-dir <目录>` 指定本地状态目录。依赖沿用 v149 运行版。公开查询使用本地已装厂商原件，账户与售后流程使用模拟店铺数据。

本版增加公开库存的多轮尺码续问。操作和回放见 [库存续问候选说明](work/v161-runtime/README.md)。

本版按提问顺序返回库存、物流与售后记录的各项结果。访客获得公开库存及私有记录的登录提示。操作和回放见 [物流混合查询说明](work/v165-runtime/README.md)。

同一轮可分别查厂商规格与店铺库存，各自显示原有引文。见 [型号规格与库存查询](work/v166-runtime/README.md)。

## 已整合的用户流程

- 选定商品或型号，补齐频段、配色、称重条件等信息后，按选定资料来源核对原件。两项规格可分别选证，保留已完成项。
- 登录买家明确指定本人订单号时，可同一轮读取订单状态和整单实付。商品行、跨订单、日期和身份边界沿用独立核对。
- 匿名买家可获得退款入口指引。本人和他人订单不同权限，模拟售后可提交、审批、撤销，重试和版本冲突按原业务规则处理。

原冻结的 23 条 HTTP 流程与新增 24 条流程分别保留评分回执。流程入口与模型训练材料可以独立复现。公开问答保持主动选择和原件回读。排序候选 v150 和 v151 用于实验，生产式展示使用已验证的本地选证流程。

## 在本目录复验

在本目录使用现有 Python 环境（含 `pdfplumber`），每次指定尚不存在的输出目录。

```powershell
python -B work/v152-sim-runtime/replay.py checks/original work/v166-runtime
python -B work/v153-sim-flow/check.py checks/extended --host work/v166-runtime
```
