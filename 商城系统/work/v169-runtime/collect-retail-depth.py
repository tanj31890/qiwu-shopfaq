"""Append in-stock products selected from public US storefront listings."""

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import runpy
import subprocess
from urllib.parse import urlparse


BASE = Path(__file__).resolve().parent
PRODUCT_RECORD = runpy.run_path(str(BASE / "collect-retail-extra.py"))["product_record"]
FILES = ("retail-products.json", "retail-zh.json", "retail-copy-zh.json")
OPTION_LABELS = {
    "Bowl Color": "颜色", "Quantity": "包装数量", "Make your selection": "套装",
    "Scent": "香型", "Finish": "饰面", "Style": "款式", "Pack Size ": "包装数量",
}
SOURCES = (
    ("taylorstitch", "www.taylorstitch.com", "Taylor Stitch", """
jack-in-wheat-glenn-check-twill-2611|男装衬衫|Jack 麦色格纹斜纹衬衫|纽扣领与圆形胸袋，后身无褶，便于熨烫。|面料=100% 有机棉斜纹布；护理=冷水洗、低温烘干
jack-in-merlot-plaid-flannel-2611|男装衬衫|Jack 梅洛酒红格纹法兰绒衬衫|预洗法兰绒带柔软手感，纽扣领配单个圆形胸袋。|面料=100% 有机棉法兰绒；护理=冷水洗、低温烘干
jack-in-crescent-plaid-oxford-2610|男装衬衫|Jack Crescent 格纹牛津纺衬衫|牛津纺长袖款，配纽扣领与胸袋。布料在制衣后经过预洗。|面料=100% 再生农业种植棉；护理=冷水洗、低温烘干
jack-in-heather-moss-pincord-2610|男装衬衫|Jack 苔绿细灯芯绒衬衫|细灯芯绒表面有轻微纵向纹路，配纽扣领与单个胸袋。|面料=100% 有机棉细灯芯绒；护理=冷水洗、低温烘干
jack-in-fern-twist-waffle-2610|男装衬衫|Jack 蕨绿华夫格衬衫|采用预洗华夫格面料，衣背未做褶裥，便于日常熨烫。|面料=100% 有机棉；护理=冷水洗、低温烘干
short-sleeve-jack-in-burgundy-linen-2606|男装衬衫|Jack 酒红亚麻短袖衬衫|酒红色亚麻短袖，配纽扣领与圆形胸袋。|面料=100% 欧洲亚麻；护理=冷水洗、低温烘干
haven-sweater-hoodie-in-heather-grey-wool-2611|男装卫衣|Haven 混灰羊毛针织连帽卫衣|双面针织连帽款，帽身内侧为棉与细美利奴羊毛混纺。袖口和下摆为罗纹。|面料外侧=100% RWS 羊毛；面料内侧=70% 有机棉、30% RWS 超细美利奴羊毛；护理=冷水手洗平晾或干洗
ojai-jacket-in-topsoil-donegal-moon-wool-2610|男装外套|Ojai 深棕 Donegal 羊毛工装夹克|胸袋内设插笔位，下方两个贴袋既能从顶部放物，也可从侧面插手。|外层=100% 羊毛；袖里=100% 再生尼龙；护理=仅干洗
ojai-jacket-in-soil-corduroy-2609|男装外套|Ojai 土棕灯芯绒工装夹克|三贴袋款，胸口袋带笔槽，下方两个能从顶部或侧面伸手。|面料=100% 有机棉灯芯绒；护理=冷水洗、低温烘干
long-haul-jacket-in-mid-wash-organic-selvedge-2607|男装外套|Long Haul 中度水洗赤耳牛仔夹克|保留靛蓝色泽的赤耳牛仔，配两只胸袋、侧插袋和腰间内袋。|面料=100% 有机棉赤耳牛仔布；护理=冷水洗、低温烘干
long-haul-jacket-in-faded-black-washed-moleskin-2610|男装外套|Long Haul 水洗褪黑厚棉夹克|石洗厚棉面料，前部有两只盖袋和两只插手袋，后腰扣袢可调。|面料=100% 有机棉；主面料重量=14.5 盎司（官网标示）
mercer-cap-in-coal-herringbone-wool-2611|服饰帽子|Mercer 炭灰人字纹羊毛五片帽|五片式帽体配刺绣透气孔，后部皮革调节带带金属扣。|面料=80% 羊毛、20% 再生聚酯纤维；护理=局部清洁
mercer-cap-in-bud-green-twill-2606|服饰帽子|Mercer 芽绿色棉斜纹五片帽|棉斜纹帽体带刺绣，后部金属滑扣可调节松紧。|面料=100% 有机棉；护理=局部清洁
seafarer-beanie-in-ember-donegal-2611|服饰帽子|Seafarer 余烬色罗纹毛线帽|羊毛混纺罗纹帽，顶部带立体针脚细节。|面料=65% 超细美利奴羊毛、30% 再生尼龙、5% 羊驼毛；护理=冷水手洗、平放晾干
"""),
    ("everlane", "www.everlane.com", "Everlane", """
women-day-ballet-flat2-black|女士鞋靴|Day 黑色方头芭蕾平底鞋|高鞋口和偏方形鞋头，配缓冲鞋垫和再生皮革外底。|鞋面=皮革；外底=再生皮革
mens-rewool-flight-jacket-heather-beech|男装外套|ReWool 山毛榉混色飞行夹克|再生羊毛混料外层与 PrimaLoft 再生聚酯填充，前袋双向开口。|外层=含再生羊毛；填充=PrimaLoft 再生聚酯纤维
mens-twill-terry-jacquard-hoodie-dark-mahogany|男装卫衣|深桃花心木色斜纹提花连帽卫衣|棉斜纹提花面料，配双层帽、落肩袖与侧袋。|面料=有机棉斜纹；帽子=双层
f-otwr-rwb-ct-coc-char|女装外套|ReWool 炭灰茧形大衣|弧形裁片形成茧形轮廓，正面配暗藏拉链和按扣，衣身带内衬。|面料=含再生羊毛的混纺面料；门襟=隐藏式拉链和按扣
"""),
    ("flybyjing", "flybyjing.com", "Fly By Jing", """
original-chili-crisp-noodles|食品|四川香脆辣油刀削面|日晒宽刀削面，随附带麻辣和酸香的辣油调味包。|面条工艺=日晒、非油炸；官网烹调时间=6 分钟
classic-soy-noodles|食品|酱油葱香刀削面|日晒宽刀削面配不辣的酱油葱香料包。|面条工艺=日晒、非油炸；官网烹调时间=6 分钟
sweet-spicy-noodles|食品|甜辣味刀削面|甜辣调味包搭配有波纹的日晒刀削面。|面条工艺=日晒、非油炸；官网烹调时间=6 分钟
mild-sichuan-chili-crisp|调味酱|不辣蒜香脆油|成都制作，突出蒜香与脆粒口感，用来拌饭或作面食浇头。|单罐标示重量=6 盎司；产地=中国成都；风味=蒜香鲜浓，带脆粒，品牌标示不辣
xtra-spicy-chili-crisp|调味酱|特辣四川香脆辣油|在原味香脆辣油的基础上加重麻辣，适合少量拌面或拌饭。|单罐标示重量=6 盎司；产地=中国成都；风味=特辣，麻感强于原味
chengdu-crunch|调味酱|四川加脆辣油|以脆粒口感为主的四川辣油，可加在凉拌菜、面食或饭上。|单罐标示重量=6 盎司；产地=中国成都；风味=咸鲜带辣，脆粒口感突出
zhong-dumpling-sauce|调味酱|钟水饺风味甜辣酱|风味取自成都钟水饺，以复合酱油、红糖、蘑菇和香料等调味。|风味=甜辣带鲜；常规单罐标示重量=6 盎司
sichuan-chili-crisp|调味酱|四川原味香脆辣油|成都制作的麻辣脆粒调味油，可用于拌面、拌菜或配饭。|产地=中国成都；常规单罐标示重量=6 盎司；风味=咸鲜麻辣，带脆粒
hot-pot-base|调味料|四川麻辣火锅底料|底料带姜、八角和丁香的香气，另加四川花椒提取物。|风味=麻辣；用途=火锅底料
tribute-pepper|调味料|清溪贡椒|可整粒用于炖煮，也可焙香磨碎后调味，带花椒的麻感和柑橘气味。|产地=四川清溪；形态=整粒
erjingtiao-chili|调味料|四川二荆条辣椒|偏重香气，适合炒香、磨碎或搭配香料做调味油。|品种=二荆条；用途=炒制或调味
"""),
    ("wilderdog", "www.wilderdog.com", "Wilderdog", """
dog-raincoat|宠物雨衣|可收纳连帽狗狗雨衣|带可拆帽、反光饰条和牵引绳开孔，可折入衣背口袋。|外层防水标示=2000 毫米；内层=透气网布
booties|宠物鞋靴|橡胶底狗狗短靴|鞋底带抓地纹路，搭扣可按腿围收紧，可选四只装或单只替换。|鞋面=棉聚混纺；鞋底=橡胶；闭合方式=钩环搭扣
backpacking-bowl|宠物餐具|束口折叠宠物水食碗|旅行时可卷起收纳，抽绳可临时围住剩下的干粮。外侧配小登山扣。|尺寸=5 × 8 × 8 英寸；标示容量=64 液量盎司；内衬=防水聚酯纤维
"""),
    ("zeedog", "www.zeedog.com", "Zee.Dog", """
cocoa-cat-collar|猫项圈|Cocoa 亚麻混纺快脱猫项圈|天然系列项圈，遇到卡挂时快脱扣会打开。|材质=亚麻与聚酯纤维混纺；闭合方式=快脱扣
marine-cat-harness-with-leash|猫胸背带|Marine 可调猫胸背带与牵引绳|亚麻混纺织带带四点锁扣，可调节松紧，随附轻钩牵引绳。|材质=亚麻与聚酯纤维混纺；随附=牵引绳
hibiscus-cat-harness-with-leash|猫胸背带|Hibiscus 可调猫胸背带与牵引绳|天然系列的可调胸背带，附带有轻量挂钩的牵引绳。|材质=亚麻与聚酯纤维混纺；闭合方式=四点锁扣
astro-cat-harness-with-leash|猫胸背带|Astro 可调猫胸背带与牵引绳|柔软可调的胸背织带配锁扣，另有轻量钩牵引绳。|随附=牵引绳；闭合方式=锁扣
mayo-star-clay-tuff-bowl|宠物餐具|Tuff Bowl 陶土色星纹双层宠物碗|双层钢碗底部带硅胶防滑垫，可放洗碗机上层清洗。|容量=1.2 升；碗体=双层不锈钢；底座=硅胶
"""),
    ("tuftandpaw", "www.tuftandpaw.com", "Tuft & Paw", """
dock-bowl-and-stand|猫用餐具|Dock 陶瓷猫碗与增高架|陶瓷猫碗配宽底金属架，硅胶脚有助于碗架保持稳定。|碗体=陶瓷；支架=金属；护理=陶瓷碗可用洗碗机
dock-bowl|猫用餐具|Dock 独立陶瓷猫碗|三种配色的独立陶瓷猫碗，日常可盛湿粮或水。|碗体=陶瓷；护理=可用洗碗机
cloud-nine-window-hammock|猫窝|Cloud Nine 吸盘窗边猫吊床|窗边吊床以吸盘固定，钢质拱架托住灰色毡垫，可选带毯款。|材质=钢架与毡垫；标示承重=30 磅；安装=吸盘
kip-cushion|猫窝|Kip 仿羊羔绒弧形猫窝|带弧面的塑形泡棉托住猫咪，外覆仿羊羔绒。可选小号、宽版或双件装。|内芯=泡棉；外套=仿羊羔绒
tab-scratching-board|猫爬架与抓板|Tab 平放与壁装猫抓板|带防滑脚垫和耐磨抓挠表面，可平放或倾斜摆放，另可选带壁装件套装。|摆放=平放、倾斜或壁挂；壁装件=依所选规格
"""),
    ("twelvesouth", "www.twelvesouth.com", "Twelve South", """
cablestay|理线夹|CableStay 沙丘色配重理线座与线|配重座用自重留住桌面充电线，套装附配色编织线。|线长=5 英尺；接口=USB-C；额定最高功率=60 瓦
cablestay-slate|理线夹|CableStay 岩灰色配重理线座与线|带软触饰面的配重座可固定充电线的位置，配同色编织线。|线长=5 英尺；接口=USB-C；额定最高功率=60 瓦
cablestay-mint|理线夹|CableStay 薄荷色配重理线座与线|配重底座可放在桌面或床头，充电线拿起后可再放回原位。|线长=5 英尺；接口=USB-C；额定最高功率=60 瓦
cablesnap-65w|充电器|CableSnap 岩灰色 65 瓦卷线旅行充电器|内置可收回的 USB-C 线，另设 USB-C 和 USB-A 口，附英规和欧规转换头。|最高标示功率=65 瓦；内置线长=75 厘米；随附=Type G、Type C 转接头
powercord-10ft-slate|充电器|PowerCord 岩灰色 10 英尺线墙充|墙插端集成 PD 3.0 充电器，长扁线适合插座离桌面较远时使用。|额定功率=30 瓦；线长=10 英尺；设备端=USB-C
powercapsule-5k|移动电源|PowerCapsule 岩灰色 5000 毫安时磁吸移动电源|可通过 Qi2 磁吸无线充电或走 USB-C，包装含编织充电线。|容量=5000 毫安时；无线标示=最高 15 瓦；随附线长=1.5 米
powercapsule-10k|移动电源|PowerCapsule 岩灰色 10000 毫安时磁吸移动电源|较大容量款，同时支持磁吸无线与 USB-C 输出。|容量=10000 毫安时；无线标示=最高 15 瓦；随附线长=1.5 米
curve-mini|电脑外设|Curve Mini 岩灰色折叠平板支架|轻质铝支架可折平，承托处带硅胶衬垫。|材质=铝、硅胶垫；最高抬升=6 英寸
curve-nano-dune|手机支架|Curve Nano 沙丘色便携磁吸手机支架|可折平收纳，支撑兼容手机横屏或竖屏使用。|兼容=支持 Qi2 或 MagSafe 磁吸的手机；结构=可折叠
suitcase-for-macbook|电脑内胆包|SuitCase 带提手 MacBook 硬壳内胆包|绗缝外层包住热成型硬壳，提手可收到包体轮廓内。|外层=防泼水斜纹布；支撑层=热成型硬壳；兼容机型=依所选规格
airfly|影音配件|AirFly SE 白色单耳机蓝牙音频发射器|插入 3.5 毫米耳机口，连接一套蓝牙耳机收听有线设备的音频。|输入=3.5 毫米耳机插孔；同时连接=1 套蓝牙耳机；标示电池续航=20 小时以上
airfly-pro-2-deluxe|影音配件|AirFly Pro 2 Deluxe 白色双耳机蓝牙音频发射器|可将飞机娱乐系统的音频共享给两套耳机，豪华版附飞机转接头和收纳袋。|同时连接=2 套蓝牙耳机；标示电池续航=25 小时以上；充电=USB-C
"""),
    ("mudpuppy", "www.mudpuppy.com", "Mudpuppy", """
jolly-8s-card-game|纸牌桌游|Jolly 8s 节日主题百搭八纸牌|按数字或花色出牌，数字 8 可以更改当前花色。|人数=2–6 人；牌数=40 张
go-hatch-card-game|纸牌桌游|Go Hatch 找同伴纸牌|带孵化主题插图的 Go Fish 玩法，参与者向对手找牌配对。|人数=2–6 人；牌数=40 张
hoot-am-i-charades-card-game|纸牌桌游|Hoot Am I 猫头鹰主题动作猜词牌|玩家用动作表现牌上的角色，其他玩家猜测表演的角色。|人数=2–4 人；品牌适用年龄=4 岁及以上
go-camp-card-game|纸牌桌游|Go Camp 露营主题配对纸牌|各人从五张手牌开始，向对手询问缺少的牌，配对最多者获胜。|玩法=Go Fish 配对
giant-dino-dig-excavation-kit|手工套件|Giant Dino Dig 石膏恐龙挖掘套件|用随附工具逐步凿开石膏，寻找埋在里面的恐龙模型。|内容=12 只恐龙、2 把挖掘工具、1 把刷子
dino-dig-excavation-kit|手工套件|Dino Dig 单颗恐龙蛋挖掘套件|用随附工具凿开一颗蛋。内含十二种设计中的一只恐龙，具体款式随机。|包装=1 颗蛋与 1 把工具；品牌适用年龄=6 岁及以上
rainforest-friends-color-magic-water-reveal-kit|手工套件|雨林朋友清水显色绘画套件|用附带画笔蘸清水涂在白色区域，雨林动物图案会逐渐显色。|显色方式=清水；随附=画笔
dinosaur-park-painting-kit|手工套件|恐龙公园便携水彩涂画套件|每张涂画卡顶部自带水彩颜料区，可用随附画笔上色。|卡片=10 张；画笔=1 支；品牌适用年龄=5–8 岁
rainforest-sticker-play-reusable-activity-set|贴纸|热带雨林可重复贴纸活动套装|可揭下重贴动物贴纸，使用雨林场景自由摆放或找图配对。|主题=热带雨林；贴纸=可移动及重复粘贴
dinosaur-park-sticker-play-reusable-activity-set|贴纸|恐龙公园可重复贴纸活动套装|霸王龙和三角龙等恐龙贴纸可以揭下，换到画面里的其他位置。|主题=恐龙公园；贴纸=可重复粘贴
rainforest-life-sticker-sparkle-poster-activity-kit|贴纸|雨林生活全息贴纸展开画|用闪光贴纸装饰六幅可展开的雨林画面。|贴纸=200 张以上；画册=6 折页；品牌适用年龄=4 岁及以上
book-hog-bookmark|书签|Book Hog 小猪主题书签|把小猪插画书签夹入书页即可标记阅读位置。|本体长宽=2.9 × 8.7 英寸
hot-dog-bookmark|书签|Hot Dog 热狗造型书签|热狗插画造型夹在书页间，用来记下读到的一页。|本体长宽=2.9 × 8.7 英寸
"""),
    ("threebythree", "www.threebythree.com", "Three by Three Seattle", """
stacking-bin-sets-of-5-tall|抽屉分隔盒|2 英寸高五件装金属抽屉整理盒|五个独立盒能重新排列以适配抽屉，底面设保护垫。|数量=5 只；盒高=2 英寸；材质=金属
stacking-bin-sets-of-3-small-short|抽屉分隔盒|1 英寸高三件装浅型金属抽屉整理盒|包含三只不同长度的小盒，可并排放在较浅的抽屉里。|数量=3 只；盒高=1 英寸；材质=金属
jotblock-stacked-task-to-do-pad-refill|便签|jOTBLOCK 双本待办事项便签|按页面格填写待办事项。可独立使用，也可补入同系列桌面规划套装。|数量=2 本；栏目=任务与待办
jotblock-stacked-shopping-list-pad-set-of-2|便签|jOTBLOCK 双本购物清单纸|专用购物清单布局，可在出门前写下需要补充的用品。|数量=2 本；版式=购物清单
jotblock-stacked-planner-pads|便签|jOTBLOCK 双本每周计划纸|可将约会、任务和提醒集中记在一张周计划纸上。|数量=2 本；每本页数=60 张
jotblock-stacked-monthly-planner-pad-set-of-2|便签|jOTBLOCK 双本每月计划纸|带月历式布局，可记下项目进度、预约与重复日期。|数量=2 本；纸幅=8 × 7.25 英寸
jotblock-small-chunky-sketchpad|绘画文具|jOTBLOCK 小号厚本速写纸和彩铅|速写纸边角设有收纳孔，六支随附彩铅可以直接插回。|页数=550 张；随附彩铅=6 支；尺寸=4.25 × 4.75 × 3.25 英寸
strings-attached-cat-yarn|书签|Strings Attached 猫与毛线可调绳书签|两端是猫和毛线团金属挂饰，通过滑珠调整夹在书里的长度。|挂件=镀铬饰面金属；绳长=可调至 11 英寸
strings-attached-astronaut-capsule|书签|Strings Attached 宇航员与太空舱可调绳书签|扁绳连接两端金属挂饰，通过金属滑珠调整绳长。|挂件=镀铬饰面金属；绳长=可调至 11 英寸
"""),
    ("fullcircle", "www.fullcirclehome.com", "Full Circle Home", """
loofa-sponge|清洁用品|植物丝瓜络擦洗海绵|植物丝瓜络制成的擦洗海绵，用来擦洗厨房台面或餐具。|材料=丝瓜络；用途=日常擦洗
agave-sponge|清洁用品|龙舌兰纤维擦洗海绵|龙舌兰叶纤维擦洗面可搭配海绵面使用，包装数按规格选择。|主要擦洗纤维=龙舌兰叶；用途=厨房擦洗
clean-ocean-squeegee|清洁工具|Clean Ocean 玻璃刮水器|用刮条将淋浴玻璃或其他平滑表面的水珠集中刮下。|工具类型=刮水器
clean-ocean-grout-brush|清洁工具|Clean Ocean 瓷砖接缝刷|窄刷头用来清理瓷砖缝隙和边沿。|工具类型=接缝刷
mini-mighty-clean-team|清洁工具|Mini Mighty 小扫刷与簸箕套装|小型手扫和簸箕可以一起收起，用于收拢桌边或台面碎屑。|组成=手扫刷与簸箕
the-upstanding-bottle-brush|清洁工具|Upstanding 可替换头水瓶刷|用于刷洗随行瓶等较深的容器，刷头耗损后可更换。|工具类型=水瓶刷；刷头=可更换
bubble-up|清洁工具|Bubble Up 掌刷与陶瓷皂液碟|将掌刷放在皂液碟上按压起泡，再拿起刷洗餐具。|组成=掌刷、陶瓷皂液碟
sinksational|厨房水槽配件|Catch & Close 灰色水槽过滤塞|可在过滤残渣和封住排水口之间切换。|配色=灰色；用途=水槽过滤与封水
"""),
    ("barebones", "www.barebonesliving.com", "Barebones", """
pruner|园艺工具|Barebones 钢制园艺修枝剪|带铜色饰件的钢制园艺剪，可选带套、裸剪或单购剪套。|剪体=钢；剪套（选购）=900D 聚酯纤维
harvesting-and-gathering-bag|园艺工具|Barebones 蜡帆布采摘包|肩带可转换为胸前携带或背负，采好的果实可从开口底部倒出。|包体=石蜡处理帆布；内衬=可拆卸防水内衬；结构=可开底
"""),
    ("wiha", "www.wihatools.com", "Wiha", """
36229|手动工具|SoftFinish IP9 梅花加型螺丝刀|配适合 IP9 紧固件的梅花加型刀头和多边缓冲手柄。|头型=TorxPlus；规格=IP9
pentalobe-precision-picofinish-driver-pl3|手动工具|PicoFinish PL3 五角精密螺丝刀|尾帽可旋转，便于用单手稳定握持并转动小型电子设备螺丝。|头型=Pentalobe 五角；规格=PL3 × 40 毫米
14-piece-softfinish-screwdriver-set|手动工具|SoftFinish 14 件螺丝刀工具组|多件软柄螺丝刀，便于从设定组合里选取匹配的头型。|数量=14 件；刀杆=工具钢
11-piece-esd-safe-picofinishr-precision-screwdrivers-and-pliers-set-with-heavy-duty-velcro-pouch|手动工具|PicoFinish 11 件防静电精密螺丝刀及钳组|配精密螺丝刀与钳具，用随附收纳袋集中存放。|数量=11 件；系列=ESD Safe PicoFinish；包装=收纳袋
"""),
    ("simplehuman", "www.simplehuman.com", "simplehuman", """
paper-towel-holder-tension-arm|厨房纸巾架|压臂式厨房卷纸架|压臂控制卷纸张力。加重底座可在单手扯纸时保持纸架稳定，并配提挂环。|结构=压臂、加重底座；用途=厨房卷纸
soapwell-sponge|清洁用品|Soapwell 带皂液槽植物纤维海绵|海绵表面有皂液槽和刷洗环，用于洗涤厨具。|擦洗层=蓝色龙舌兰纤维；海绵=植物纤维素
fragrance-free-foam-hand-soap-refill-bottle|个护清洁|无香型泡沫洗手液补充装|供泡沫型分配器补装，可按商品规格选择单瓶或三瓶。|香型=无香；剂型=泡沫型
lavender-mint-liquid-dish-soap-refill-bottle|清洁用品|薰衣草薄荷餐具洗涤剂补充装|带薰衣草与薄荷香气的凝胶型餐具洗涤剂，可补入液体型分配器。|香型=薰衣草薄荷；剂型=液体凝胶
citrus-grapefruit-multi-surface-cleaner-refill-bottle|清洁用品|柑橘葡萄柚多用途清洁剂补充装|带柑橘与葡萄柚香气的表面清洁剂，可倒入能补充液体的喷瓶。|香型=柑橘葡萄柚；单瓶标示容量=30 液量盎司
"""),
    ("fellow", "www.fellowproducts.com", "Dona", """
the-tea-trio|茶饮浓缩液|Dona 三口味茶饮浓缩液套装|布鲁克林品牌的小批熬制茶饮浓缩液，套装提供三种不同风味，可与奶搭配。|数量=3 瓶；销售来源=Fellow
"""),
)


def apply_jar_sizes(record):
    """Resolve the brand's standard-jar description against each listed package."""
    if record["brand"] != "Fly By Jing" or record["category"] != "调味酱":
        return
    facts = record["facts"]
    default_field = next((name for name in ("单罐标示重量", "常规单罐标示重量") if name in facts), None)
    if not default_field:
        return
    for variant in record["variants"]:
        size = variant["attributes"]["尺寸"]
        sku = re.search(r"_(\d+)OZ_(\d+)$", variant["sku"], re.I)
        if not sku:
            raise ValueError(f"Unknown jar size for {variant['id']}")
        ounces, count = sku.groups()
        weight = ounces + " 盎司"
        pack = re.fullmatch(r"(\d+)-Pack", size, re.I)
        if pack:
            valid = count == pack[1] and weight == facts[default_field]
        else:
            valid = count == "1" and re.fullmatch(ounces + r"\s*oz\.?", size, re.I)
        if not valid:
            raise ValueError(f"Package and jar label disagree for {variant['id']}")
        variant.setdefault("facts", {}).update({"单罐标示重量": weight, "每份罐数": count + " 罐"})
    del facts[default_field]


def collect(output_dir, feed_dir, verify):
    paths = [output_dir / name for name in FILES]
    products, names, copy = [json.loads(path.read_bytes()) for path in paths]
    existing = {p["id"]: p for p in products}
    product_urls = {p["url"] for p in products}
    ids = existing.keys() | {v["id"] for p in products for v in p["variants"]}
    prior = Counter(p["category"] for p in products)
    counts = Counter()
    for prefix, host, brand, cards in SOURCES:
        raw = (feed_dir / host).read_bytes() if feed_dir else subprocess.check_output(
            ["curl.exe", "-fsSL", "--max-time", "30", f"https://{host}/products.json?limit=250"])
        feed = {p["handle"]: p for p in json.loads(raw)["products"]}
        brand_count = sku_count = available_count = 0
        for line in cards.strip().splitlines():
            handle, category, name, summary, details = line.split("|")
            source = feed[handle]
            if not source["body_html"] or not any(v["available"] for v in source["variants"]):
                raise ValueError(f"Incomplete or sold-out listing {host}/{handle}")
            source = {**source, "options": [{**o, "name": OPTION_LABELS.get(o["name"], o["name"])}
                                            for o in source["options"]]}
            facts = dict(field.split("=", 1) for field in details.split("；"))
            record = PRODUCT_RECORD(source, prefix, brand, host, category, facts)
            if not record or urlparse(record["image"]).hostname != "cdn.shopify.com":
                raise ValueError(f"Missing Shopify image for {host}/{handle}")
            apply_jar_sizes(record)
            key = record["id"]
            variants = record["variants"]
            combos = {tuple(v["attributes"].items()) for v in variants}
            sku_ids = {v["id"] for v in variants}
            if len(variants) != len(combos) or len(variants) != len(sku_ids) or len(variants) != len(source["variants"]):
                raise ValueError(f"Duplicate variant in {key}")
            for candidate, option in zip(variants, source["variants"]):
                if (candidate["id"], candidate["sku"], candidate["available"]) != (
                    f"RETAIL-{prefix}-{option['id']}", option.get("sku"), option["available"]
                ):
                    raise ValueError(f"Source variant mismatch in {key}")
            if key in existing:
                if (record, name, summary) != (existing[key], names[key], copy[key]):
                    raise ValueError(f"Snapshot differs for {key}")
            elif verify:
                raise ValueError(f"Missing product {key}")
            else:
                if key in sku_ids or key in ids or ids & sku_ids or record["url"] in product_urls:
                    raise ValueError(f"ID or URL conflict for {key}")
                products.append(record)
                names[key] = name
                copy[key] = summary
                ids.update({key, *sku_ids})
                product_urls.add(record["url"])
            counts[category] += 1
            brand_count += 1
            sku_count += len(variants)
            available_count += sum(v["available"] for v in variants)
        print(f"{brand}: {brand_count} products, {sku_count} variants, {available_count} available")
    if not verify:
        for path, data in zip(paths, (products, names, copy)):
            newline = "\r\n" if b"\r\n" in path.read_bytes() else "\n"
            with path.open("w", encoding="utf8", newline=newline) as output:
                output.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    for category, count in sorted(counts.items()):
        print(f"{category}: {prior[category] - count if verify else prior[category]} → "
              f"{prior[category] if verify else prior[category] + count}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=BASE)
    parser.add_argument("--feed-dir", type=Path)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    collect(args.output_dir, args.feed_dir, args.verify)
