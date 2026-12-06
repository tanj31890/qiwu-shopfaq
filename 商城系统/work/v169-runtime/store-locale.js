import {infantMonthRange,keyboardLayoutLabel,nominalInchSize} from "/store-taxonomy.js";

const brands = {"Primary":"普莱马里","Allbirds":"欧布斯","Partake Foods":"帕泰克",
  "Stash Tea":"斯塔什茶","Super7":"超级七号","Yamazaki Home":"山崎实业","Our Place":"我们的厨房","UGREEN":"绿联"};
const shades = {black:"黑",white:"白",navy:"藏蓝",forest:"森林绿",grey:"灰",gray:"灰",blue:"蓝",
  sunny:"明黄",gold:"金",natural:"本色",storm:"深灰",cobalt:"钴蓝",heather:"混色",hearts:"爱心",
  lollipop:"糖果红",multi:"多色",plaid:"格纹",stripe:"条纹",clementine:"蜜柑橙",grape:"葡萄紫",
  mist:"雾色",teal:"蓝绿",peony:"牡丹粉",fair:"费尔",isle:"岛纹",oat:"燕麦色",ivory:"象牙白",
  cherry:"樱桃红",grass:"草绿",pumpkin:"南瓜橙",sunflower:"向日葵黄",violet:"紫罗兰",iris:"鸢尾紫",
  spruce:"云杉绿",cloud:"云朵白",tulip:"郁金香红",banana:"香蕉黄",tomato:"番茄红",pomegranate:"石榴红",
  boysenberry:"莓果紫",raspberry:"覆盆子红",strawberry:"草莓红",blueberry:"蓝莓色",blossom:"花粉色",
  vintage:"复古",sand:"沙色",moonlight:"月光白",snowmen:"雪人",bright:"亮",azalea:"杜鹃粉",
  pear:"梨绿",cantaloupe:"甜瓜橙",raisin:"葡萄干紫",sunwashed:"水洗色",slate:"石板灰",
  slateblue:"石板蓝",spring:"春色",rosec:"玫瑰粉",rose:"玫瑰粉",pink:"粉",green:"绿",apple:"苹果",
  lemonade:"柠檬饮",fuchsia:"紫红",taffy:"太妃糖",penguin:"企鹅",
  cornflower:"矢车菊蓝",evergreen:"常青绿",ivy:"常春藤绿",asphalt:"沥青灰",jelly:"果冻色",
  hibiscus:"木槿红",mix:"混色",knit:"针织",candy:"糖果",canes:"手杖",rainbow:"彩虹"};
const knownColors = {black:"黑色",white:"白色",grey:"灰色",gray:"灰色",blue:"蓝色",green:"绿色",red:"红色",pink:"粉色",
  "blue dawn":"晨曦蓝","willow green":"柳叶绿","storm grey":"风暴灰","citrus orange":"柑橘橙",
  "blazing yellow":"亮黄色","atlantic blue":"大西洋蓝","mandarin":"橘红色","clear":"透明","navy":"藏蓝色",
  "heather oat":"混色燕麦色","heather gray":"混色灰","petal pink":"花瓣粉",cedar:"雪松棕",tradewinds:"信风蓝",
  "lollipop-multi-plaid":"糖果红格纹","navy-forest-plaid":"海军蓝绿格纹",
  "blue-jay":"蓝松鸦色","white cloud":"云白","space-dye":"段染","forest green":"森林绿",
  "chrome":"亮铬色","char":"炭黑色","brushed":"拉丝银色","cream":"奶油色","spice":"香料红",
  "steam":"蒸汽白","sage":"鼠尾草绿","blue salt":"盐蓝色","stainless steel":"不锈钢色","pistachio":"开心果绿",
  "aqua blue":"水蓝色","tangerine":"橘色","granny smith":"青苹果绿","sea spray":"海浪蓝绿",
  "geranium":"天竺葵紫","melon":"蜜瓜粉","seafoam":"海沫绿","citrus":"柑橘黄","clover":"三叶草绿",
  "barely blue":"淡蓝色","dusty orchid":"雾兰紫","brittany blue":"布列塔尼蓝",
  "acacia":"金合欢黄绿","baltic":"波罗的海青","cabbage":"甘蓝绿","cashmere rose":"柔玫瑰粉",
  "clear sky":"晴空蓝","corsair":"深海蓝","flame orange":"火焰橙","garnet":"石榴石红",
  "grenadine":"石榴糖浆红","lotus":"荷花粉","mediterranea":"地中海青","peach parfait":"蜜桃奶油粉",
  "pink lemonade":"粉柠檬色","shadow lime":"浅青柠绿","sunset":"落日金","tofu":"豆乳白",
  "vibrant green":"鲜草绿","wax yellow":"淡蜡黄","white cap gray":"暖浅灰",
  "classic dot":"经典圆标","wave dot":"海浪圆标","ring rose":"玫瑰花环","vacation dot":"假日圆标",
  "baltic classic dot":"海青经典圆标","black classic dot":"黑色经典圆标","black dot":"黑色圆标",
  "black opus dot":"黑色奥普斯圆标","black santa cruz dot":"黑色圣克鲁兹圆标",
  "black screaming hand":"黑色尖叫之手","black wave dot":"黑色海浪圆标",
  "corsair wave dot":"深海蓝海浪圆标","grenadine classic dot":"石榴红经典圆标",
  "mediterranea classic dot":"地中海青经典圆标","peach parfait wave dot":"蜜桃粉海浪圆标",
  "sea spray classic dot":"海绿经典圆标","sea spray wave dot":"海绿浪纹圆标",
  "sunset screaming hand":"落日金尖叫之手","white classic dot":"白色经典圆标",
  "white rainbow dot":"白色彩虹圆标","white ring rose":"白色玫瑰花环","white screaming hand":"白色尖叫之手",
  "white vacation dot":"白色假日圆标","white wave dot":"白色海浪圆标",
  "baltic kaleidoscope":"海青万花筒拼色","cashmere rose kaleidoscope":"柔玫瑰万花筒拼色",
  "cayenne kaleidoscope":"辣椒红万花筒拼色","dazzling blue kaleidoscope":"亮蓝万花筒拼色",
  "parakeet kaleidoscope":"鹦鹉绿万花筒拼色","pink lemonade kaleidoscope":"粉柠檬万花筒拼色",
  "turquoise kaleidoscope":"绿松石万花筒拼色","wax yellow kaleidoscope":"淡蜡黄万花筒拼色",
  "shadow grass habitat":"芦苇迷彩","bottomland original":"原野树皮迷彩","country dna":"林地迷彩",
  "terra gila":"岩地迷彩","bass":"鲈鱼纹","bonefish":"北梭鱼纹","rainbow trout":"虹鳟纹","nautical":"航海纹",
  "butterflies white":"白底蝴蝶","cars":"小汽车","cool cat":"酷猫","dino skate white":"白底滑板恐龙",
  "fire trucks":"消防车","foxes":"小狐狸","happy flowers":"缤纷小花","kittens":"小猫",
  "leaping unicorns pink":"粉底跃动独角兽","leaping unicorns purple":"紫底跃动独角兽",
  "leopard print":"豹纹","milky way":"银河","race cars":"赛车","sharks in shades":"墨镜鲨鱼",
  "space case":"太空漫游","strawberries":"草莓图案","symphonic sunset":"交响落日",
  "bright azalea":"亮杜鹃粉","green apple":"青苹果绿","navy blue":"藏蓝色","classic black":"经典黑",
  "space black":"太空黑","emerald green":"翡翠绿","lava red":"熔岩红","power purple":"亮紫色",
  "mocha brown":"摩卡棕","blush pink":"浅胭脂粉","retro blue":"复古蓝","retro pink":"复古粉",
  "retro green":"复古绿","retro white":"复古白","retro brown":"复古棕","cosmic blue":"星际蓝",
  "stardust pink":"星尘粉","piggy pink":"小猪粉","gray beige":"灰米色","mellow yellow":"柔黄色",
  "simply white":"纯白色","steel gray":"钢灰色","candy pink":"糖果粉","dusty rose":"灰玫粉",
  "burgundy red":"酒红色","blue dawn":"晨曦蓝","willow green":"柳叶绿","storm grey":"风暴灰",
  "citrus orange":"柑橘橙","harbor blue":"海港蓝","desert tan":"沙漠棕","olive green":"橄榄绿",
  "cranberry red":"蔓越莓红","atlantic blue":"大西洋蓝","graphite":"石墨灰","rose gold":"玫瑰金",
  "periwinkle":"长春花蓝","dandelion":"蒲公英黄","hot pink":"艳粉色","eggplant":"茄紫色",
  "aqua":"水蓝色","dusty pink":"烟粉色","white-natural":"白色／原木色","black-walnut":"黑色／胡桃木色",
  "espresso":"浓咖啡色","warm-gold":"暖金色","grey-pewter":"灰色／锡灰色","natural-nickel":"原木色／镍色",
  "white-white":"通体白色","driftwood-nickel":"漂流木色／镍色","white-nickel":"白色／镍色",
  "black-black":"通体黑色","black wood":"黑色木纹","slate blue":"岩蓝色","white-brass":"白色／黄铜色",
  "clear-nickel":"透明／镍色","white-grey":"白色／灰色","ash":"白蜡木色","walnut":"胡桃木色",
  "taupe":"灰褐色","brown":"棕色","midnight":"午夜蓝","standard gray":"经典灰","charcoal":"炭灰色",
  "dark olive":"深橄榄绿","cedar":"雪松棕","granite":"花岗岩灰","auburn":"赤褐色","shale":"页岩灰",
  "coffee":"咖啡棕","moose":"驼棕色","duck brown":"鸭绒棕","campfire plaid":"篝火格纹",
  "wallace plaid":"华莱士格纹","indigo plaid":"靛蓝格纹","bobcat ombre plaid":"暖棕渐变格纹",
  "denim":"牛仔蓝","glacier blue":"冰川蓝","black coffee":"黑咖啡色","moonlight blue":"月光蓝",
  "military green":"军绿色","goldrush":"淘金黄","sagebrush":"蒿草绿","dark green":"深绿色",
  "burgundy":"酒红色","dark grey":"深灰色","light grey":"浅灰色","dark khaki":"深卡其","lemon":"柠檬黄",
  "lilac":"丁香紫","mint":"薄荷绿","huckleberry":"越橘色",
  "basalt gray":"玄武岩灰","obsidian black":"黑曜石黑","river rock green":"河石绿",
  "polar blue":"极地蓝","blaze orange":"炽焰橙","red currant":"红醋栗色","deep teal":"深蓝绿色",
  "lichen green":"地衣绿","cedar green":"雪松绿","blue pool":"澄池蓝","red sumac":"漆树红",
  "red canyon":"峡谷红","midnight blue":"午夜蓝","biolumin blue":"生物荧光蓝","galaxy":"星河色",
  "berry lava":"莓果熔岩色","fireweed pink":"柳兰粉","rose violet":"玫瑰紫","sage green":"鼠尾草绿",
  "alpenglow pink":"霞光粉","brown bear":"棕熊色","purple umber":"紫褐色","moss green":"苔藓绿",
  "tangelo orange":"橘柚橙","sunrise yellow":"日出黄",
  "abyss":"深渊色","eclipse":"日蚀色","pebble":"卵石色","fresh moss":"新苔绿",
  "aegean":"爱琴海色","tandem stripe in pebble":"卵石色并行条纹",
  "tandem stripe in storm":"深灰并行条纹","tandem stripe in fresh moss":"新苔绿并行条纹",
  "tandem stripe in frost":"霜色并行条纹","calm waters in frost":"霜色静水纹",
  "tandem stripe in night sky":"夜空色并行条纹","night sky":"夜空色","warm terracotta":"暖陶土色",
  "bitter chocolate":"黑巧克力色","oak":"橡木色","frost":"霜色","stone":"岩石色",
  "panna cotta":"意式奶冻色","longleaf":"长叶松色","morel":"羊肚菌色","amaro":"阿玛罗色",
  "eggshell":"蛋壳色","black mountain":"黑山色","blue ridge":"蓝岭色","heron":"鹭羽色",
  "bittersweet":"苦甜色","nocturne":"夜曲色","malt":"麦芽色","earthen":"陶土色",
  "riverbank":"河岸色","understory":"林下色","mothlight":"蛾光色","lagoon":"潟湖色",
  "bubblegum":"泡泡糖色","moss":"苔藓色","game day blue":"赛场蓝","champion silver":"冠军银",
  "all-star pink":"全明星粉","neon pink":"霓虹粉","neon yellow":"霓虹黄","lavender purple":"薰衣草紫",
  "moondust silver":"月尘银","agave green":"龙舌兰绿","powder pink":"淡胭脂粉","night black":"夜黑",
  "pink seersucker":"粉色泡泡纱","yellow":"黄色","orange":"橙色","retro":"复古色",
  "blue seersucker":"蓝色泡泡纱","chestnut brown":"栗棕色","metallic gray":"金属灰","medium gray":"中灰色",
  "lavender":"薰衣草色","nautical navy":"航海藏蓝","soft white":"柔白色","daisy yellow":"雏菊黄",
  "bright orange":"亮橙色","aqua mint":"水薄荷色","dino green":"恐龙绿","rye":"黑麦色",
  "cocoa":"可可色","moonstone":"月光石色","blackberry":"黑莓色","gravel":"砂砾色",
  "coral":"珊瑚色","dark teal":"暗蓝绿色","limeade reflective":"青柠色反光款","umber":"赭褐色",
  "jade":"玉色","smoke":"烟色","mahogany":"桃花心木色","algae":"藻色","iceberg":"冰山色",
  "olive":"橄榄色","champagne gold":"香槟金","maple brown":"枫木棕","ocean blue":"海洋蓝","lunar":"月色",
  "sprinkles":"彩糖粒色","black-space-dye":"黑色段染","bronze check":"青铜色格纹",
  "striped night sky":"夜空色条纹","striped silver sage":"银鼠尾草色条纹",
  "tandem stripe in maple":"枫木色并行条纹","reversible tandem stripe in maple":"枫木色双面并行条纹",
  "oat chambray":"燕麦色青年布","mist chambray":"雾色青年布","oak chambray":"橡木色青年布",
  "sea spray chambray":"海浪蓝绿青年布","bitter chocolate chambray":"黑巧克力色青年布",
  "oxford stripe in oat chambray":"燕麦色青年布牛津条纹","oxford stripe in storm chambray":"深灰青年布牛津条纹",
  "oxford stripe in fresh moss chambray":"新苔绿青年布牛津条纹","desert stripe in avocado":"牛油果色沙漠条纹",
  "bridge check in frost":"霜色桥纹格","bridge check in maple":"枫木色桥纹格",
  "astoria stripe in frost":"霜色阿斯托里亚条纹","astoria stripe in saffron":"藏红花色阿斯托里亚条纹",
  "pressed poppies in saffron":"藏红花色罂粟花纹","speckled midnight":"午夜色点纹",
  "speckled moss":"苔藓色点纹","speckled oat":"燕麦色点纹",
  "spring mountains":"春山色","coastal mountains":"海岸山色","deep jungle":"深丛林色","sweeping sage":"鼠尾草色",
  "black ballistic":"黑色 Ballistic","deep blue ballistic":"深蓝 Ballistic","northwest sky 200 halcyon":"西北天空色 200 Halcyon",
  "honeydew 200 halcyon":"蜜瓜色 200 Halcyon","wisteria 200 halcyon":"紫藤色 200 Halcyon",
  "cerise 200 halcyon":"樱桃红 200 Halcyon","ultraviolet 200 halcyon":"极紫色 200 Halcyon",
  "navy-rainbow-stacked-candy-canes":"藏蓝彩虹叠放拐杖糖图案","oat-heart-fair-isle":"燕麦色爱心费尔岛纹",
  "oat-hot-cocoa":"燕麦色热可可纹","navy-rainbow-snowflake-fair-isle":"藏蓝彩虹雪花费尔岛纹",
  "lollipop-snowflake-fair-isle":"糖果红雪花费尔岛纹",
  "navy-candy-cane-fair-isle":"藏蓝拐杖糖费尔岛纹",
  "navy-rainbow-confetti-menorahs":"藏蓝彩纸节庆烛台纹",
  "forest-multi-trees":"森林绿多彩树木纹","ivory-reindeer-fair-isle":"象牙白驯鹿费尔岛纹",
  "forest-festive-sesame-street":"森林绿节庆芝麻街纹"};
const commonSizes = {
  "Medium":"中号","Large":"大号","5-Hook":"五钩款","8-Hook":"八钩款","Set of Two":"两件装",
  "Twin":"美式单人","Twin XL":"美式加长单人","Twin/Twin XL":"美式单人／加长单人",
  "Full":"美式标准双人","Queen":"美式大号双人","Full/Queen":"美式标准双人／大号双人",
  "King":"美式特大号","Cali King":"加州特大号","King/Cali King":"美式特大号／加州特大号",
  "Standard":"标准号","Oversized":"加大款","Throw":"随身盖毯","Square":"方形","Lumbar":"腰枕","Euro":"欧式方枕"
};
const finishLabels = {
  black:"黑色",white:"白色",grey:"灰色",silver:"银色",bronze:"青铜色",brass:"黄铜色",chrome:"铬色",
  terracotta:"陶土色",forest:"森林绿",espresso:"浓咖啡色",clay:"黏土色",moss:"苔藓绿",sand:"砂色",
  taupe:"灰褐色",graphite:"石墨灰",clear:"透明",smoke:"烟灰色",oak:"橡木色",walnut:"胡桃木色",
  gunmetal:"枪灰色",ivory:"象牙白",olive:"橄榄色",azure:"蔚蓝色",mustard:"芥末黄",
  "matte black":"哑光黑","matte white":"哑光白","gloss white":"亮面白","rose gold":"玫瑰金",
  "brushed black":"拉丝黑","brushed silver":"拉丝银","brushed brass":"拉丝黄铜色","slate blue":"岩蓝色",
  "white oak":"白橡木色",roest:"锈红色","carrara marble":"卡拉拉大理石饰面","marquina marble":"马奎纳大理石饰面"
};
const retailOptions = {
  "型号":{"Pin-up":"插电壁挂版","Hard-wired":"硬接线版"},
  "壁挂配件":{"None":"不含插电套件","Black":"黑色插电套件","White":"白色插电套件"},
  "镀层与材质":{"18K Gold Plated":"18K 镀金","18K Gold & Silver Plated":"18K 镀金与镀银","Silver Plated":"镀银"},
  "厚暖程度":{"Lightweight":"轻薄款","All-Season":"四季款","Heavyweight":"厚暖款"},
  "支撑度":{"Soft":"柔软","Medium":"中等支撑","Firm":"偏硬支撑"},
  "诞生石":{
    "Garnet - January":"一月 石榴石","Amethyst - February":"二月 紫水晶",
    "Aquamarine - March":"三月 海蓝宝石","White Topaz - April":"四月 白托帕石",
    "Green Agate - May":"五月 绿玛瑙","Pearl - June":"六月 珍珠",
    "Ruby - July":"七月 红宝石","Peridot - August":"八月 橄榄石",
    "Blue Sapphire - September":"九月 蓝宝石","Pink Tourmaline - October":"十月 粉碧玺",
    "Citrine - November":"十一月 黄水晶","Turquoise - December":"十二月 绿松石"
  },
  "饰面":{"Brass":"黄铜色","Brushed":"拉丝色","Matte Black":"哑光黑","White":"白色"},
  "香型":{"Citrus Grapefruit":"柑橘西柚","Fragrance Free":"无香型","Lavender Mint":"薰衣草薄荷"},
  "款式":{"With Floof Blanket":"含 Floof 毯","Without Floof Blanket":"无 Floof 毯","With Mount":"含固定座","Without Mount":"无固定座"},
  "套装":{"Pruner Only (w/o Sheath)":"单把剪刀（无护套）","Pruner Sheath Only":"单独护套","Pruner with Sheath":"剪刀与护套"},
  "工具组合":{"Pro Tubeless Kit":"Pro 补胎套件","Pro Tubeless Kit Loaded":"Pro Loaded 补胎套件"},
  "包装数量":{"1 Bottle":"单瓶","3 Bottles":"三瓶装","1 Sponge":"单块海绵","Replacement Bootie":"替换用单只宠物鞋","Set of Four":"四件装"}
};
const hardwareOptions = new Map(Object.entries({
  "Fully Assembled Knob":"带旋钮成品版","Fully Assembled":"成品版","Fully Assembled ISO":"ISO 键位成品版",
  "Fully Assembled (Shine-Through)":"透光键帽成品版","Special Edition":"特别版",
  "RGB Backlight (Hot-Swappable)":"RGB 背光（支持热插拔）","RGB Backlight":"RGB 背光",
  "Swappable Battery Version":"可更换电池版","Built-in Battery Version":"内置电池版",
  "French-ISO":"法语 ISO 键位","Spanish-ISO":"西班牙语 ISO 键位","ISO-DE":"德语 ISO 键位",
  "Silent Red":"静音红轴","Silent Banana":"静音香蕉轴","Red":"红轴","Brown":"茶轴","Banana":"香蕉轴","Lime":"青柠轴"
}));
const switchName = new Map([["Red","红轴"],["Brown","茶轴"],["Banana","香蕉轴"]]);
export function displayBrand(value) { return brands[value] || value; }

export function groupDimensionLines(element) {
  const lines = element.textContent.split(/(?<=[，。])(?=(?:XS|S|M|L)\s*号|[大中小]号|折衣夹|品牌标注|压缩状态|扩容后)/u);
  if (lines.length < 2) return;
  element.replaceChildren(...lines.map(line=>{
    const part = document.createElement("span");
    part.className = "dimension-part";
    part.textContent = line.replace(/[，。]$/u,"");
    return part;
  }));
}
const swatches = new Map(Object.entries({
  periwinkle:"#8aa2d2", dandelion:"#e8b635", tangerine:"#db7d3b", "hot pink":"#d6508d",
  "aqua blue":"#73bacf", aqua:"#72bbbd", "granny smith":"#9ab949", slate:"#64717d",
  black:"#302e33", white:"#fffdf8", cream:"#eee5cf", "navy blue":"#374561", graphite:"#4f5155",
  "sky blue":"#8ab5d0", "forest green":"#3f654c", "sage green":"#8b9d7d", "olive green":"#738053",
  "blush pink":"#d991a0", "emerald green":"#388272", "steel gray":"#82909d", "mocha brown":"#856856",
  burgundy:"#713b4a",lilac:"#ab98c5",mint:"#aed0be",lemon:"#e9d575","dark grey":"#4d4a52","light grey":"#c7c4c9"
}));
export function colourSwatch(value) { return swatches.get(value.toLowerCase().trim()); }
function displayColour(part) {
  const text = part.trim();
  const layout=/^(.+?)\s*\((ISO-[A-Za-z]+)\)$/i.exec(text);
  if (layout && keyboardLayoutLabel(layout[2])) return displayColour(layout[1])+"（"+keyboardLayoutLabel(layout[2])+"）";
  const coded = /^(.*?)\s*\((\d{2,5})\)$/.exec(text);
  const label = (coded?.[1] || text).toLowerCase();
  const translated = knownColors[label] || knownColors[label.replace(/-/g," ")] ||
    label.split(/[ -]+/).map(word => shades[word] || word).join(" ");
  return coded ? translated + "（" + coded[2] + "）" : translated;
}
function jarOptionLabel(item) {
  const count = item?.details?.["每份罐数"]?.[0]?.value;
  const weight = item?.details?.["单罐标示重量"]?.[0]?.value;
  if (!count || !weight || !item.attributes?.["尺寸"]) return "";
  return count === "1 罐" ? weight + "单罐" : count + "装";
}

// Only these verified GIR Kids' Straw SKUs use the Size option for straw counts.
const kidsStrawSkus = new Set([
  "RETAIL-gir-31226427768921", "RETAIL-gir-31226427801689", "RETAIL-gir-31226427834457",
  "RETAIL-gir-31226427867225", "RETAIL-gir-31226427932761"
]);
export function strawPack(item) {
  if (!kidsStrawSkus.has(item?.id || item?.sku)) return null;
  const match = /^(2|5|10)-Pack$/.exec(item.attributes?.["尺寸"]);
  return match ? {count:Number(match[1]),label:match[1]+" 根装"} : null;
}

export function teaPack(item) {
  const raw=item?.attributes?.["包装规格"] || "";
  if (!raw) return null;
  const recorded=item.details?.["包装规格"];
  if (recorded && (recorded.length!==1 || recorded[0].value!==raw)) return null;
  const explicit=/^([1-9]\d*) ct tea bags?$/i.exec(raw);
  if (explicit) return {count:Number(explicit[1]),label:explicit[1]+" 个茶包"};
  const forms=item?.details?.["产品形态"];
  if (forms?.length !== 1 || !["袋泡","冷泡茶包"].includes(forms[0].value)) return null;
  const spec=/^([1-9]\d*) Count( Unwrapped)?$/i.exec(raw);
  if (!spec) return null;
  return {count:Number(spec[1]),label:spec[1]+" 个茶包"+(spec[2] ? "（无独立外袋）" : "")};
}

export function sparklingCanPack(item) {
  const details = item?.details;
  const unique = field => details?.[field]?.length === 1 ? details[field][0].value : "";
  if (unique("品牌") !== "Rishi Tea & Botanicals" || unique("产品形态") !== "气泡饮") return null;
  const label = unique("包装规格");
  if (label !== item.attributes?.["包装规格"]) return null;
  const match = /^([1-9]\d*)[ -]pack$/i.exec(label);
  return match ? {count:Number(match[1]),label:match[1] + " 罐装"} : null;
}

export function packLabel(item,axis) {
  if (axis==="尺寸") return jarOptionLabel(item) || strawPack(item)?.label || "";
  if (axis==="包装规格") return teaPack(item)?.label || sparklingCanPack(item)?.label || "";
  if (axis===undefined) return packLabel(item,"尺寸") || packLabel(item,"包装规格");
  return "";
}

export function variantLabel(item) {
  return Object.entries(item.attributes).map(([axis,value]) =>
    packLabel(item,axis) || displayAttribute(axis,value)).join(" / ") || "标准款";
}

export function purchaseQuantityLabel(variant, quantity) {
  const tea=teaPack(variant);
  if (tea) return quantity + " 份 · 共 " + quantity * tea.count + " 包";
  const straws=strawPack(variant);
  if (straws) return quantity + " 份 · 共 " + quantity * straws.count + " 根";
  const cans=sparklingCanPack(variant);
  if (cans) return quantity + " 份 · 共 " + quantity * cans.count + " 罐";
  if (!jarOptionLabel(variant)) return quantity + " 件";
  const jars = Number.parseInt(variant.details["每份罐数"][0].value,10);
  return quantity + " 份 · 共 " + quantity * jars + " 罐";
}

export function comparisonFacts(variant) {
  const packageLabel=packLabel(variant,"包装规格");
  if (packageLabel && variant.details["包装规格"]?.length===1) return {...variant.details,"包装规格":[{value:packageLabel,unit:"code"}]};
  const pack = packLabel(variant,"尺寸");
  if (!pack || Object.hasOwn(variant.details,"包装规格")) return variant.details;
  return Object.fromEntries(Object.entries(variant.details).map(([key,values]) =>
    key === "尺寸" ? ["包装规格",[{value:pack,unit:"code"}]] : [key,values]));
}

export function displayAttribute(axis, value) {
  const age = infantMonthRange(axis,value);
  if (age) return age.join("–") + " 个月";
  const size=nominalInchSize(axis,value);
  if (size) return size.inches+" 英寸（约 "+Math.round(size.cm)+" 厘米）";
  if (axis==="灯球组合") {
    const group=/^(\d+)\s*\(((?:\d+")+)\)(?:x(\d+))?$/.exec(value);
    if (group) {
      const inches=group[2].match(/\d+/g).join("／");
      return group[1]+" 球 · "+inches+" 英寸"+(group[3] ? "各 "+group[3]+" 个" : "");
    }
  }
  if (axis === "品牌") return displayBrand(value);
  if (axis === "品牌标示容量") return value.replace(/^(\d+(?:\.\d+)?)\s*L$/i,"$1 升");
  const labels = retailOptions[axis];
  if (labels && Object.hasOwn(labels,value)) return labels[value];
  if (axis === "木质灯柱") return ({Oak:"橡木",Walnut:"胡桃木"})[value] || value;
  if (axis === "灯罩样式") return ({Narrow:"窄款",Medium:"中号",Wide:"宽款"})[value] || value;
  if (/饰面|表面处理|灯罩颜色|壁挂配件|LED 灯模块|吊杆与顶盖/.test(axis)) {
    const normalized = value.trim().toLowerCase();
    const exact = finishLabels[normalized] || knownColors[normalized];
    if (exact) return exact;
    if (axis === "LED 灯模块") {
      const parts = normalized.split(/\s*\/\s*|\s+/);
      if (parts.length === 2 && parts.every(part => finishLabels[part])) {
        return parts.map(part => finishLabels[part]).join("／");
      }
    }
  }
  if (axis === "缓冲结构") {
    const cushioning = {"No Cushion":"无缓冲","Cushion":"有缓冲","Full Cushion":"全幅缓冲"};
    return Object.hasOwn(cushioning,value) ? cushioning[value] : value;
  }
  if (axis === "颜色") return value.split("/").map(displayColour).join(" / ");
  if (axis === "套装数量" || axis === "包装数量") return value.replace(/^set of (\d+)$/i,"$1 件装")
    .replace(/^(\d+)[ -]pack$/i,"$1 件装");
  if (axis === "面料") return value.replace("Ripstop Nylon","防撕裂尼龙").replace("Washed Nylon","水洗尼龙");
  if (axis === "尺寸") return Object.hasOwn(commonSizes,value) ? commonSizes[value] : value.replace(/(\d+)\s*oz\.?$/i,"$1 盎司")
    .replace(/(\d+)\s*ml$/i,"$1 毫升").replace(/^(\d+)\s*mm$/i,"$1 毫米").replace(/^(\d+)[ -]pack$/i,"$1 件装");
  if (/轴体|背光|版本|类型|配置|传感器/.test(axis)) {
    const branded = /^(Keychron (?:Super|Milk POM|Silk POM|Apex))(?: Switch -)? (Red|Brown|Banana)$/.exec(value);
    return hardwareOptions.get(value) || (branded ? branded[1] + " " + switchName.get(branded[2]) :
      value.replace(/\b(\d+K) Polling Rate\b/i,"$1 回报率")
        .replace(/\bLow-Profile Magnetic Switch\b/i,"矮磁轴").replace(/\bMagnetic Switch\b/i,"磁轴"));
  }
  if (axis === "包装规格") return value.replace(/^Teaser$/i,"试饮装")
    .replace(/(\d+)\s+count\s+unwrapped$/i,"$1 份（无独立包装）")
    .replace(/(\d+)\s+count$/i,"$1 份装").replace(/(\d+)[ -]pack$/i,"$1 件装")
    .replace(/\bgrams?\b/i,"克").replace(/\bpounds?\b/i,"磅")
    .replace(/\bct\s+tea bags?\b/i,"袋茶包")
    .replace(/\bloose\b/i,"散装茶").replace(/\boz\b/i,"盎司").replace(/\bboxes?\b/i,"盒")
    .replace(/\bpouch(?:es)?\b/i,"袋").replace(/\bcarton\b/i,"纸盒").replace(/\bg\b/i,"克");
  if (axis.includes("尺码")) return value.replace(/^(xs|s|m|l|x{1,3}l)_(adult|kids)$/i,
    (_,size,group) => (group.toLowerCase() === "adult" ? "成人 " : "儿童 ") + size.toUpperCase())
    .replace(/^OS$/,"均码").replace(/\bSM\b/g,"S").replace(/\bMD\b/g,"M")
    .replace(/\bLG\b/g,"L").replace(/\bmonths?\b/i,"个月");
  return value;
}
