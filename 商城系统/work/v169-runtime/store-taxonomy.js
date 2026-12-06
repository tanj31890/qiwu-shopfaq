export const departments = [
  {id:"wear", label:"服饰鞋包", pattern:/服装|服饰|女装|男装|童装|鞋靴|鞋包|箱包|衣帽|内衣|日常袜|工作袜/},
  {id:"pantry", label:"食品饮品", pattern:/食品|零食|饮品|茶饮|咖啡|烘焙|点心|主食|调味|红茶|绿茶|乌龙茶|白茶|普洱茶|花草茶|香料茶|抹茶|冷泡茶|冲调粉|气泡饮/},
  {id:"home", label:"家居厨具", pattern:/家居|餐桌|餐具|厨具|厨房|厨卫|置物|家具|床上|家纺|收纳|软装|灯具|杯壶|茶具|香薰蜡烛|花瓶|地垫|门垫|桌面摆件/},
  {id:"daily", label:"个护家清", pattern:/家清|清洁|个护|美妆|护肤|护理|沐浴|香氛|个人整理|家用耗材|梳具|发梳|美发/},
  {id:"tech", label:"数码家电", pattern:/数码|电子|影音|摄影|家电|小家电|设备配件|耳机|电脑|手机|充电|智能|移动电源|扩展坞|硬盘盒|麦克风/},
  {id:"family", label:"玩具母婴", pattern:/玩具|母婴|婴童|婴儿|拼图|积木|收藏展示|桌游/},
  {id:"studio", label:"文具与爱好", pattern:/文具|办公|书写|手作|手工|美术|文教|乐器|书籍|便签|书签|可擦笔|理线夹|针毡|戳绣|十字绣|贴纸|笔记本|阅读/},
  {id:"outdoor", label:"运动户外", pattern:/户外|运动|健身|骑行|露营|旅行|车内|徒步袜|滑雪袜|跑步袜|高尔夫/},
  {id:"jewelry", label:"珠宝配饰", pattern:/饰品|珠宝|首饰|耳饰|穿戴配饰/},
  {id:"pets", label:"宠物用品", pattern:/宠物|水族/},
  {id:"hardware", label:"家装五金", pattern:/家装|五金|工具|园艺|水路|维修|花盆/},
  {id:"labels", label:"健康标签", pattern:/药品|健康标签/},
  {id:"other", label:"其他商品", pattern:/.*/},
];

const specific = new Map(Object.entries({
  studio:["办公家具","办公辅件"],
  outdoor:["户外收纳","运动收纳","旅行收纳","旅行收纳箱","旅行收纳包","旅行电子配件包","沙滩巾"],
  pets:["宠物食物收纳","猫用餐具","猫玩具","猫窝","猫胸背带","猫项圈"],
  family:["户外儿童玩具","儿童装饰画"],
  hardware:["厨房五金","家用工具"],
  daily:["清洁工具","清洁用品"],
  tech:["旅行电子","摄影附件","电脑内胆包"],
  wear:[
    "旅行箱包","行李配件","旅行装备袋","带轮装备袋","旅行背包","旅行水壶包","旅行证件包","拉杆箱","行李牌",
    "儿童运动鞋","儿童玛丽珍鞋","儿童短靴","儿童凉鞋","儿童雪地靴","儿童雨靴","儿童学步鞋","儿童书包","儿童鞋垫","浴袍"
  ],
  home:[
    "面包储物盒","鞋架","抽屉分隔盒","水槽海绵架","调味料收纳架","首饰收纳盒",
    "烹饪刮刀套装","烹饪工具套装","面条勺","碎肉铲","保鲜盖","锅铲","烤箱手套","随行吸管","食物夹","打蛋器",
    "硅胶刮刀","汤勺","烹饪勺","烘焙垫","烘焙刷",
    "便携灯","台灯","吊灯","吸顶灯","壁灯","落地灯","厨具收纳罐","厨房储物罐","烹饪勺托",
    "家居盖毯","床单","床单套装","床笠","床罩","床罩套装","枕套","睡眠枕","薄被","薄被套装",
    "被套","被套套装","被芯","装饰抱枕套","装饰枕套","装饰枕芯","擦手巾","洗脸巾","浴室地垫","浴巾","浴帘",
    "餐具套装","餐桌摆盘","餐桌水壶","餐盘","餐碗","饮水杯","马克杯"
  ]
}).flatMap(([section,categories]) => categories.map(category => [category,section])));

export function departmentFor(category) {
  if (specific.has(category)) return specific.get(category);
  if (/宠物|水族|狗狗玩具|猫咪玩具|猫爬架/.test(category)) return "pets";
  if (/婴幼儿|婴童|婴儿|母婴/.test(category)) return "family";
  if (/包内收纳|托特包|斜挎包|双肩背包|旅行包|背包配件|钱包卡包|公文包/.test(category)) return "wear";
  if (/项链|手链|脚链|吊饰|戒指|耳饰/.test(category)) return "jewelry";
  return departments.find(item => item.pattern.test(category)).id;
}

export function categoryLabel(value) {
  return departments.find(group => group.id === value)?.label || "全部商品";
}

export function displayCategory(category) {
  return category === "宠物用品" ? "其他宠物用品" : category;
}

export function normal(text) {
  return String(text ?? "").normalize("NFKC").trim().toLowerCase();
}

const categoryAliases = new Map([
  ["宠物用品",[displayCategory("宠物用品")]],
  ["宠物服饰",["宠物衣服","狗狗衣服","小狗衣服","狗衣服","猫咪衣服","猫衣服"]],
  ["宠物窝垫",["宠物床","狗窝","狗垫"]],
  ["猫用餐具",["猫咪餐具","猫碗"]],
  ["宠物牵引绳",["狗绳","遛狗绳","遛狗牵引绳"]],
  ["斜挎包",["斜肩包","斜背包"]],
  ["双肩背包",["双肩包"]],
  ["拉杆箱",["行李箱","旅行箱"]],
  ["被套",["被罩"]],
  ["被套套装",["被罩套装"]],
  ["笔记本",["记事本"]],
  ["移动电源",["充电宝"]],
  ["洗脸巾",["擦脸巾"]],
  ["门垫",["门口地垫","门口脚垫","入户地垫","入户脚垫","进门垫","玄关垫"]],
  ["浴室地垫",["浴室垫","浴室脚垫","浴室踏垫","卫生间地垫","卫生间脚垫"]],
  ["婴儿服装",["婴儿衣服","婴儿衣物","婴儿套装","宝宝衣服","宝宝衣物","宝宝服装","婴幼儿衣服","婴幼儿服装"]],
  ["婴儿软底鞋",["婴儿鞋","宝宝鞋","宝宝软鞋","宝宝软底鞋","婴幼儿软底鞋","婴儿布鞋","宝宝布鞋"]],
  ["药品标签",["药盒说明","药品说明书"]]
]);

const petGarment = /背心|夹克|外套|雨衣|连体衣|抓绒衣|shirt|vest|jacket|coat|coverall|rain suit/i;
const narrowerProductAliases = new Map([
  ...categoryAliases.get("宠物服饰").map(name => [name,petGarment]),
  ["猫碗",/碗|\bbowl\b/i]
]);

export function categorySearchNames(name,productTitle) {
  if (!productTitle) return [name,...(categoryAliases.get(name) || [])];
  const department = departmentFor(name);
  const namedCategories = [...categoryAliases.keys()].filter(label =>
    label !== name && productTitle.includes(label) && departmentFor(label) === department);
  const aliases = [name,...namedCategories].flatMap(label => categoryAliases.get(label) || [])
    .filter(alias => narrowerProductAliases.get(alias)?.test(productTitle) ?? true);
  return [name,...new Set(aliases)];
}

export function categoryQueryKey(text) {
  return normal(text).replace(/\s+/g,"");
}

export function variantSearchOptions(attributes, displayAttribute, pack = "") {
  const choices = new Set();
  if (pack) {
    const label = normal(pack).replace(/\s+/g,"");
    choices.add(label);
    choices.add(label.replace(/(?:装|单罐)$/u,""));
    const tea=/^(\d+)个茶包/.exec(label);
    if (tea) for (const suffix of ["包","茶包","个茶包"]) choices.add(tea[1]+suffix);
  }
  for (const [axis, raw] of Object.entries(attributes)) {
    const localized = normal(displayAttribute(axis,raw));
    const original = normal(raw);
    const labels = [original,localized];
    if (axis === "颜色") labels.push(...localized.split(/[/\s]+/),localized.replace(/\s*\(\d{2,5}\)$/,""));
    for (const label of labels) {
      const compact = label.replace(/[\s/]+/g,"");
      if (compact.length >= 2 && !/^\d+$/.test(compact)) choices.add(compact);
    }
    if ((axis === "尺寸" || axis.includes("尺码")) && /^[sml]$/.test(localized)) choices.add(localized);
    if (axis.includes("尺码") && /^(?:[xslm]{1,4}|\d{1,3}(?:[.-]\d+)?)$/.test(localized)) {
      choices.add(localized + "码");
      choices.add(localized + "号");
    }
  }
  return [...choices];
}

function compactMatch(term, choices, matchesProduct) {
  if (!choices?.length) return false;
  const hits = choices.filter(choice => term.includes(choice));
  if (!hits.length) return false;

  // A joined query can contain exact options on either side of one product phrase.
  const left = new Set([0]);
  const right = new Set([term.length]);
  for (const offset of left) {
    for (const option of hits) if (term.startsWith(option,offset)) left.add(offset + option.length);
  }
  if (left.has(term.length)) return true;
  for (const offset of right) {
    for (const option of hits) {
      if (offset >= option.length && term.endsWith(option,offset)) right.add(offset - option.length);
    }
  }
  for (const start of left) {
    for (const end of right) {
      if (start === 0 && end === term.length) continue;
      if (end - start >= 2 && matchesProduct(term.slice(start,end))) return true;
    }
  }
  return false;
}

export const priceRanges = {
  under100:[0,10000],
  "100to299":[10000,30000],
  from300:[30000,Infinity]
};
const cny = new Intl.NumberFormat("zh-CN",{style:"currency",currency:"CNY",maximumFractionDigits:2});
export function yuan(cents) {
  return Number.isInteger(cents) && cents >= 0 ? cny.format(cents / 100) : "";
}

export function variantForAttribute(variants,current,axis,value) {
  if (current.attributes[axis] === value) return current;
  const matches = variants.filter(candidate => {
    if (candidate.attributes[axis] !== value) return false;
    const keys = new Set([...Object.keys(candidate.attributes),...Object.keys(current.attributes)]);
    return [...keys].every(key => key === axis || candidate.attributes[key] === current.attributes[key]);
  });
  return matches.find(candidate => candidate.stock > 0) || matches[0];
}

const garmentTypes = new Map([
  ["连衣裙",/连衣裙/],["半身裙",/半身裙/],["裙子",/裙/],["裙",/裙/],
  ["衬衣",/衬衫|衬衣/],["衬衫",/衬衫|衬衣/],["卫衣",/卫衣/],["外套",/外套/],
  ["t恤",/t恤/i],["短裤",/短裤/],["长裤",/长裤/]
]);
const garmentModifiers = [
  [/^(?:小孩子|小朋友|小孩|孩子|童装|儿童)/,/儿童|童装|男童|女童|幼童/],
  [/^(?:格子|格纹|格仔)/,/格纹|格子|格仔/],
  [/^(?:条纹|条子)/,/条纹/],
  [/^长袖/,/长袖/],[/^短袖/,/短袖/],[/^无袖/,/无袖/],
  [/^法兰绒/,/法兰绒/],[/^连帽/,/连帽/]
];

function garmentTitleMatch(term) {
  const type = [...garmentTypes.keys()].find(key => term.endsWith(key));
  if (!type) return null;
  let prefix = term.slice(0,-type.length);
  const patterns = [garmentTypes.get(type)];
  while (prefix) {
    const modifier = garmentModifiers.find(([word]) => word.test(prefix));
    if (!modifier) return null;
    patterns.push(modifier[1]);
    prefix = prefix.replace(modifier[0],"").replace(/^(?:穿的|款的|款|的)/,"");
  }
  return item => (item.department === "wear" || item.category === "婴儿服装") &&
    patterns.every(pattern => pattern.test(item.name));
}

const infantCategories = new Set(["婴儿服装","婴儿软底鞋"]);
const monthSize = /^(\d+)\s*[-–—]\s*(\d+)\s*(?:个月|months?)$/i;

export function infantMonthRange(axis,value) {
  if (axis !== "尺寸" && !axis.includes("尺码")) return null;
  const bounds = monthSize.exec(value);
  return bounds && Number(bounds[1]) <= Number(bounds[2]) ? [Number(bounds[1]),Number(bounds[2])] : null;
}

const ageNumber = "(?:\\d+(?:\\.\\d+)?|[零〇一二两三四五六七八九十]{1,3}|半)";
const ageUnit = "(个?月龄|个月|个半月|months?(?![a-z])|周岁|岁半|岁)";
const ageStart = "(?<![.\\d零〇一二两三四五六七八九十半–—-])";
const ageExpression = new RegExp(`${ageStart}(${ageNumber})\\s*${ageUnit}?\\s*(?:到|至|[-–—~～])\\s*(${ageNumber})\\s*${ageUnit}|${ageStart}(?:刚满|满)?(${ageNumber})\\s*${ageUnit}|新生儿|刚出生`,"gu");
const chineseDigits = {零:0,〇:0,一:1,二:2,两:2,三:3,四:4,五:5,六:6,七:7,八:8,九:9};

function ageInMonths(number,unit) {
  let months = number === "半" ? 0.5 : Number(number);
  if (Number.isNaN(months)) {
    const tens = /^([一二两三四五六七八九])?十([一二三四五六七八九])?$/.exec(number);
    months = tens ? 10 * (chineseDigits[tens[1]] ?? 1) + (chineseDigits[tens[2]] ?? 0) : chineseDigits[number];
  }
  if (unit.includes("岁")) return months * 12 + (unit === "岁半" ? 6 : 0);
  return months + (unit === "个半月" ? 0.5 : 0);
}

function infantQuery(query) {
  const ages = [];
  const text = query.replace(ageExpression,(_,first,firstUnit,last,lastUnit,point,unit) => {
    if (first) ages.push([ageInMonths(first,firstUnit || lastUnit),ageInMonths(last,lastUnit)]);
    else {
      const age = point ? ageInMonths(point,unit) : 0;
      ages.push([age,age]);
    }
    return " ";
  });
  return {ages,text:text.trim().replace(/(?:^|\s)(?:适合|给|的)(?=\s|\p{Script=Han})\s*/gu," ")
    .replace(/(?:宝宝|婴儿)(?:穿的|穿|的)(?=\p{Script=Han})/gu,"").trim()};
}

function infantMatchesAge(variant,ages) {
  const span = Object.entries(variant.attributes).map(([axis,value]) => infantMonthRange(axis,value)).find(Boolean);
  if (!span) return false;
  // Both published options remain discoverable at a shared endpoint. This is only a search filter.
  return ages.every(([first,last]) => span[0] <= first && first <= last && last <= span[1]);
}

const bottleCategory = "随行杯壶";
const millilitersPerFluidOunce = 29.5735295625;
let drinkwareSpecifications = {};

export async function loadDrinkwareSpecs() {
  try {
    const response = await fetch("/store-bottle-specs.json",{signal:AbortSignal.timeout(1500)});
    if (response.ok) drinkwareSpecifications = await response.json() || {};
  } catch {}
}

function drinkwareFact(variant,field) {
  const values = variant.details?.[field];
  return values?.length === 1 ? values[0].value : "";
}

export function drinkwareFacts(item,variant) {
  if (item.category !== bottleCategory) return null;
  const capacity = drinkwareFact(variant,"容量");
  const size = /^(\d+(?:\.\d+)?)\s*液量盎司$/.exec(capacity);
  if (!size) return null;
  const ounces = Number(size[1]);
  const specifications = drinkwareSpecifications[item.source_url];
  const lid = drinkwareFact(variant,"盖型") || specifications?.lid || "";
  const structure = drinkwareFact(variant,"杯壶结构") || specifications?.insulation || "";
  const markedMilliliters = specifications?.ml;
  const milliliters = markedMilliliters ?? Math.round(ounces * millilitersPerFluidOunce);
  const capacityLabel = `${markedMilliliters == null ? "约 " : ""}${milliliters} 毫升（${capacity}）`;
  return {ounces,milliliters,lid,structure,capacityLabel};
}

export function drinkwareSummary(item,variant) {
  const facts = drinkwareFacts(item,variant);
  return facts ? [facts.capacityLabel,facts.lid,facts.structure].filter(Boolean).join(" · ") : "";
}

export function drinkwareDisplayDetails(item,variant,details = variant.details) {
  const facts = drinkwareFacts(item,variant);
  if (!facts) return details;
  const values = {...details,"容量":[{value:facts.capacityLabel,unit:"code"}]};
  if (facts.lid && !values["盖型"]) values["盖型"] = [{value:facts.lid,unit:"code"}];
  if (facts.structure && !values["杯壶结构"]) values["杯壶结构"] = [{value:facts.structure,unit:"code"}];
  return values;
}

const capacityNumber = "(\\d+(?:\\.\\d+)?|半|一|二|两)";
const capacityUnit = "(?:(毫升|公升|升|液量盎司|盎司|fl\\.?\\s*oz\\.?|oz\\.?|ml|l)(?![a-z]))";
const capacityRange = new RegExp(`(?<![.\\d-])${capacityNumber}\\s*${capacityUnit}?\\s*(?:到|至|[-–—~～])\\s*${capacityNumber}\\s*${capacityUnit}`,"gu");
const capacitySingle = new RegExp(`(?<![.\\d-])(不低于|不超过|至少|最多|大于|小于|超过|约|大约|大概|[<>]=?)?\\s*${capacityNumber}\\s*${capacityUnit}\\s*(以上|以下|以内|左右)?`,"gu");

function volumeAmount(amount,unit) {
  const value = ({半:0.5,一:1,二:2,两:2})[amount] ?? Number(amount);
  if (/盎司|oz/.test(unit)) return {field:"ounces",value};
  return {field:"milliliters",value:Number((value * (/^(?:l|升|公升)$/.test(unit) ? 1000 : 1)).toFixed(9))};
}

function drinkwareQuery(query) {
  const conditions = [];
  const text = query.replace(capacityRange,(_,start,firstUnit,end,lastUnit) => {
    const first = volumeAmount(start,firstUnit || lastUnit);
    const last = volumeAmount(end,lastUnit);
    conditions.push(facts => facts[first.field] >= first.value && facts[last.field] <= last.value);
    return " ";
  }).replace(capacitySingle,(_,prefix,amount,unit,suffix) => {
    const {field,value} = volumeAmount(amount,unit);
    const relation = prefix || suffix;
    if (relation) {
      const compare = {
        不低于:n => n >= value,至少:n => n >= value,以上:n => n >= value,">=":n => n >= value,
        不超过:n => n <= value,最多:n => n <= value,以下:n => n <= value,以内:n => n <= value,"<=":n => n <= value,
        大于:n => n > value,超过:n => n > value,">":n => n > value,小于:n => n < value,"<":n => n < value
      }[relation] || (n => Math.abs(n - value) <= value * 0.1);
      conditions.push(facts => compare(facts[field]));
    } else conditions.push(facts => facts[field] === value);
    return " ";
  });
  return {text:text.replace(/(?:^|\s)容量(?=\s|$)/g," ").replace(/(?:^|\s)的(?=\p{Script=Han})/gu," ").trim(),conditions};
}

function drinkwareSearchOptions(item,facts) {
  const options = [facts.lid,facts.structure];
  if (/水壶|儿童水杯|学饮壶/.test(item.name)) options.push("水瓶","随行水壶","便携水壶");
  if (/隔热|保温/.test(facts.structure)) options.push("保温","保温杯","保温水壶","保温水瓶");
  if (/单层/.test(facts.structure)) options.push("单层","不保温");
  if (facts.lid.includes("吸管")) options.push("带吸管","带吸管盖","吸管杯","吸管水壶","吸管水瓶");
  if (facts.lid === "咖啡盖") options.push("带咖啡盖","咖啡杯","咖啡随行杯");
  if (facts.lid.includes("提环")) options.push("带提环","带提环盖");
  if (facts.lid.includes("运动")) options.push("运动水瓶","运动水壶");
  if (/儿童/.test(item.name)) options.push("儿童","小孩");
  return options.filter(Boolean);
}

const inchAxis=/^(灯罩|圆盘|圆环|灯球)?尺寸（英寸）$/;

let peripheralSpecs = {};

export async function loadPeripheralSpecs() {
  try {
    const response=await fetch("/store-peripheral-specs.json",{signal:AbortSignal.timeout(1500)});
    if (response.ok) peripheralSpecs=await response.json();
  } catch { /* SKU-based layout and switch filtering does not need the supplemental facts. */ }
}

const keyboardLayouts = [
  ["DE",/(?:iso[-\s]?(?:de|ger(?:man|many))\b|德(?:国|语|文|规)(?:键位|布局|键盘|iso)?)/i,"德语 ISO"],
  ["FR",/(?:french[-\s]?iso\b|iso[-\s]?(?:fr|french)\b|法(?:国|语|文|规)(?:键位|布局|键盘|iso)?)/i,"法语 ISO"],
  ["ES",/(?:spanish[-\s]?iso\b|iso[-\s]?(?:es|spanish)\b|西班牙(?:语|文|版|规)(?:键位|布局|键盘|iso)?)/i,"西班牙语 ISO"],
  ["CH",/(?:iso[-\s]?swiss\b|瑞士(?:语|版|规|键位|布局)(?:iso)?)/i,"瑞士 ISO"],
  ["UK",/(?:iso[-\s]?uk\b|英(?:国|式|规)(?:键位|布局|键盘|iso)?)/i,"英式 ISO"],
  ["NO",/(?:iso[-\s]?nordic\b|北欧(?:版|规|iso|键位|布局)?)/i,"北欧 ISO"],
  ["JIS",/(?:\bjis\b|日规|日式键位|日语(?:键位|布局|键盘)?|日本(?:键位|布局|版))/i,"日规 JIS"],
  ["ANSI",/(?:\bansi\b|美规|美式键位|美国键位)/i,"美式 ANSI"],
  ["ISO",/\biso\b/i,"ISO"]
];
const isoLocales = new Set(["DE","FR","ES","CH","UK","NO"]);

export function keyboardLayoutLabel(value) {
  return keyboardLayouts.find(([,pattern])=>pattern.test(value))?.[2] || "";
}

function peripheralFacts(item, variant) {
  const attrs=variant.attributes;
  const recorded=peripheralSpecs[item.id];
  const docs=recorded?.source===item.source_url ? recorded : {};
  const layout=[attrs["键位版本"],attrs["颜色"],attrs["类型"],item.name].filter(Boolean)
    .map(label=>keyboardLayouts.find(([,pattern])=>pattern.test(label))?.[0]).find(Boolean) || docs.layout;
  const assembled=docs.assembled || /fully assembled/i.test(attrs["类型"] || "");
  const bare=/barebon[e]?|裸套件/i.test(attrs["类型"] || "");
  const hot=docs.hot_swap || Object.values(attrs).some(value=>/hot-swappable/i.test(value));
  return {layout,assembled,bare,hot,connections:docs.connections || []};
}

export function peripheralDisplayDetails(item,variant,details=variant.details) {
  if (item.category!=="电脑外设" || item.brand!=="Keychron") return details;
  const facts=peripheralFacts(item,variant);
  const layout=keyboardLayouts.find(([code])=>code===facts.layout)?.[2];
  const connection={wired:"有线",bluetooth:"蓝牙",receiver:"2.4 GHz 接收器"};
  return {
    ...(layout && !details["键位版本"] ? {"实体键位":[{value:layout,unit:"code"}]} : {}),
    ...(facts.connections.length ? {"连接方式":[{value:facts.connections.map(type=>connection[type]).join(" / "),unit:"code"}]} : {}),
    ...details
  };
}

function peripheralQuery(query) {
  const conditions=[];
  let text=query;
  for (const [layout,pattern] of keyboardLayouts) {
    text=text.replace(pattern,()=>{
      conditions.push(facts=>facts.layout===layout || (layout==="ISO" && isoLocales.has(facts.layout)));
      return " ";
    });
  }
  for (const [pattern,condition] of [
    [/裸套件|裸板套件|barebones?/i,facts=>facts.bare],
    [/全组装|组装成品|整机版|成品(?:版)?|fully assembled/i,facts=>facts.assembled],
    [/热插拔|hot[- ]?swappable/i,facts=>facts.hot],
    [/蓝牙|\bbluetooth\b/i,facts=>facts.connections.includes("bluetooth")],
    [/2\.4\s*(?:g(?:hz)?)(?:无线|接收器)?/i,facts=>facts.connections.includes("receiver")]
  ]) text=text.replace(pattern,()=>{ conditions.push(condition); return " "; });
  return {text:text.replace(/(?:^|\s)的(?=\s|\p{Script=Han})/gu," "),conditions};
}

let wallLightSpecs = {};
let travelOrganizerSpecs = {};
let artSupplySpecs = {};
let writingSupplySpecs = {};
let preparationGuides = {};
let bottleCare = {};
let travelBundleContents = {};

export async function loadTravelBundleContents() {
  try {
    const response = await fetch("/store-travel-bundle-contents.json",{signal:AbortSignal.timeout(1500)});
    if (response.ok) travelBundleContents = await response.json();
  } catch { /* The per-pack fact sheet is available independently. */ }
}

export function hasTravelBundle(item) {
  return Boolean(item && travelBundleContents[item.source_url]);
}

export function travelPurchaseContents(item,quantity) {
  const parts = travelBundleContents[item.source_url];
  if (!parts || !Number.isSafeInteger(quantity) || quantity < 2) return "";
  return parts.map(({count,unit,name,sizes})=>{
    const total = (quantity * count) + " " + unit + (/^[A-Za-z]/.test(name) ? " " : "") + name;
    return sizes ? total + "（" + sizes.join("、") + "各 " + quantity + " " + unit + "）" : total;
  }).join("、");
}

export function travelOrderQuantity(item,quantity) {
  if (!hasTravelBundle(item)) return "";
  const contents = quantity === 1 ? travelOrganizerFacts(item)?.["内含物品"] : travelPurchaseContents(item,quantity);
  return quantity + " 份" + (contents ? " · " + (quantity === 1 ? "内含 " : "共 ") + contents : "");
}

export async function loadTravelOrganizerSpecs() {
  try {
    const response = await fetch("/store-travel-organizer-specs.json",{signal:AbortSignal.timeout(1500)});
    if (response.ok) travelOrganizerSpecs = await response.json();
  } catch { /* Original catalogue details remain available. */ }
}

export function travelOrganizerFacts(item) {
  return travelOrganizerSpecs[item.source_url];
}

async function readBrandData(path) {
  try {
    const response = await fetch(path,{signal:AbortSignal.timeout(1500)});
    if (response.ok) return await response.json();
  } catch { /* The original catalogue remains available. */ }
  return {};
}

export async function loadSupplySpecs() {
  [artSupplySpecs,writingSupplySpecs] = await Promise.all([
    readBrandData("/store-art-supply-specs.json"),readBrandData("/store-writing-supply-specs.json")
  ]);
}

export async function loadProductGuides() {
  [preparationGuides,bottleCare] = await Promise.all([
    readBrandData("/store-preparation-guides.json"),readBrandData("/store-bottle-care.json")
  ]);
}

function trustedBottleSource(url) {
  return typeof url === "string" && /^https:\/\/www\.kleankanteen\.com\/(?:products|pages)\/[a-z0-9-]+$/.test(url);
}

function selectedBottleCare(product, offer) {
  const url = product?.source_url;
  if (!trustedBottleSource(url)) return null;
  const care = bottleCare.products?.[url];
  return care?.verified_skus?.includes(offer?.id) ? care : null;
}

export function productGuideQuestion(product, offer) {
  const url = product?.source_url;
  const kind = preparationGuides[url]?.kind;
  if (kind === "concentrate") return "这款怎么冲调？";
  if (kind === "loose") return "这款茶怎么冲泡？";
  if (artSupplySpecs[url]?.["使用方式"]) return "这款画材怎么用？";
  const care = selectedBottleCare(product,offer);
  if (care?.body) return care.vessel + (care.cap_status === "verified" && care.cap ? "和杯盖怎么洗？" : "怎么清洗？");
  return "";
}

export function bottleCareSources(product, offer, answer) {
  const care = selectedBottleCare(product,offer);
  if (!care) return null;
  const cap = answer.bottle_care_cap;
  const source = cap && care.cap_status === "verified" && care.cap === cap ? bottleCare.caps?.[cap]?.source_url : null;
  const capUrl = trustedBottleSource(source) ? source : null;
  const faqUrl = answer.bottle_care_faq === true && trustedBottleSource(bottleCare.faq_source) ? bottleCare.faq_source : null;
  return capUrl || faqUrl ? {vessel:care.vessel,capUrl,faqUrl} : null;
}

export function brandSheetFacts(item) {
  return travelOrganizerFacts(item) || artSupplySpecs[item.source_url] || writingSupplySpecs[item.source_url];
}

export function brandSheetDisplayDetails(item,details) {
  const facts = brandSheetFacts(item);
  if (!facts) return details;
  const records = Object.entries(facts).map(([field,value])=>[field,[{value,unit:"code"}]]);
  return {...Object.fromEntries(records),...details};
}

function travelOrganizerQuery(query) {
  const conditions = [];
  const counts = {一:1,二:2,两:2,三:3,四:4,五:5};
  let text = query.replace(/(\d+|[一二两三四五])\s*件(?:套|组|装)/gu,(_,amount)=>{
    const count = counts[amount] || Number(amount);
    conditions.push(facts=>{
      const contents = /^(\d+)\s*(?:个|件)/u.exec(facts["内含物品"]);
      return Boolean(contents) && Number(contents[1]) === count;
    });
    return " ";
  });
  const methods = [
    [/压缩拉链|拉链压缩/gu,facts=>/^使用压缩拉链/u.test(facts["收纳方式"])],
    [/扩容拉链|拉链扩容/gu,facts=>/扩容拉链/u.test(facts["收纳方式"])],
    [/卷压(?:式|袋)?/gu,facts=>/卷动袋身/u.test(facts["收纳方式"])],
    [/压缩(?:收纳)?包/gu,facts=>/压缩整理包|压缩收纳包/u.test(facts["内含物品"])],
    [/单向排气阀|排气阀/gu,facts=>/通过单向排气阀/u.test(facts["收纳方式"])]
  ];
  for (const [pattern,condition] of methods) text = text.replace(pattern,()=>{
    conditions.push(condition);
    return " ";
  });
  return {text:text.replace(/(?:^|\s)的\s*/gu," "),conditions};
}

function artCountQuery(query) {
  const byUnit = {支:["每份笔支数","每份画棒数量"],色:["颜色数量"],幅:["图案数量"],张:["纸张数量"],页:["页数"]};
  const counts = [];
  const text = query.replace(/(?<![\d.])(\d+)\s*(种颜色|支|色|幅|张|页)/gu,(_,amount,unit)=>{
    counts.push({amount:Number(amount),fields:byUnit[unit === "种颜色" ? "色" : unit]});
    return " ";
  });
  return {text,counts};
}

export async function loadWallLightSpecs() {
  try {
    const response=await fetch("/store-wall-light-specs.json",{signal:AbortSignal.timeout(1500)});
    if (response.ok) wallLightSpecs=await response.json();
  } catch { /* The catalogue and its original options can still be browsed. */ }
}

function wallLightFacts(item,variant) {
  const spec = item.category === "壁灯" && wallLightSpecs[item.source_url];
  if (!spec) return null;
  const attrs = variant.attributes;
  const mount = spec.mount === "model" ? {"Pin-up":"corded","Hard-wired":"hardwired"}[attrs["型号"]] :
    spec.mount === "kit" ? {"None":"hardwired","Black":"corded","White":"corded"}[attrs["壁挂配件"]] : spec.mount;
  return {mount, diameter:spec.diameter_cm?.[attrs["尺寸"]], cord:mount === "corded" ? spec.cord_cm : null};
}

export function wallLightDisplayDetails(item,variant,details=variant.details) {
  const facts = wallLightFacts(item,variant);
  if (!facts) return details;
  return {
    ...(facts.mount ? {"安装方式":[{value:facts.mount === "corded" ? "插电壁挂" : "硬接线",unit:"code"}]} : {}),
    ...(facts.diameter ? {"灯罩直径":[{value:facts.diameter,unit:"cm"}]} : {}),
    ...(facts.cord ? {"电源线长度":[{value:facts.cord,unit:"cm"}]} : {}),
    ...details
  };
}

export function wallLightEvidence(item) {
  return item.category === "壁灯" ? wallLightSpecs[item.source_url]?.evidence : null;
}

function wallLightQuery(query) {
  const groups = [
    ["corded",/无需预留(?:电源)?线|不用(?:预留|走)(?:电源)?线|插电(?:式|版)?|带(?:插头|电源线)|\bpin[ -]?up\b/gi],
    ["hardwired",/直接接墙线|(?:硬接线|直连)(?:式|版)?|\bhard[ -]?wired?\b/gi]
  ];
  const methods = new Set();
  let text = query;
  for (const [kind, pattern] of groups) {
    text = text.replace(pattern,()=> { methods.add(kind); return " "; });
  }
  return {text:text.replace(/^\s*的\s*/u,""), method:methods.size === 1 ? [...methods][0] : null};
}

export function nominalInchSize(axis,value) {
  const part=inchAxis.exec(axis);
  if (!part || !/^\d+(?:\.\d+)?$/.test(value)) return null;
  return {part:part[1] || "",inches:Number(value),cm:Number(value)*2.54};
}

function pendantQuery(query) {
  const conditions=[];
  const pattern=/(?<![\d.])(?:(灯罩|圆盘|圆环|灯球)(?:的)?(?:直径|尺寸|宽)?\s*)?(不超过|不小于|至少|至多|小于|大于|大约|约)?\s*(\d+(?:\.\d+)?)(?:\s*[-–—~～到至]\s*(\d+(?:\.\d+)?))?\s*(英寸|厘米|公分|毫米|cm\b|mm\b|in\b|")\s*(左右|以内|以上|以下)?/gu;
  const text=query.replace(pattern,(value,part,operator,amount,last,unit,suffix,offset,original)=>{
    if (/(?:吊线|吊杆|吊绳|电线|层高|安装高度|下垂)[^，,;；]{0,6}$/.test(original.slice(0,offset))) return value;
    const number=Number(amount);
    const imperial=/^(?:英寸|in|")$/.test(unit);
    const millimetres=/^(?:毫米|mm)$/.test(unit);
    conditions.push(size=>{
      if (part && size.part!==part) return false;
      const actual=imperial ? size.inches : size.cm*(millimetres ? 10 : 1);
      if (last) return number<=actual && actual<=Number(last);
      if (operator==="不超过" || operator==="至多" || suffix==="以内" || suffix==="以下") return actual<=number;
      if (operator==="不小于" || operator==="至少" || suffix==="以上") return actual>=number;
      if (operator==="小于") return actual<number;
      if (operator==="大于") return actual>number;
      if (operator || suffix==="左右") return Math.abs(actual-number)<=number*.05;
      return Math.abs(actual-number)<.0001 || (!imperial && Number.isInteger(number) && Math.round(actual)===number);
    });
    return " ";
  });
  return {text:text.replace(/(?:^|\s)的(?=\s|\p{Script=Han})/gu," "),conditions};
}

const codeIndexes = new WeakMap();
function partNumberSearch(products, query) {
  if (!query) return {text:query};
  const explicit = /^(?:(?:品牌|厂家|厂商|原厂)?货号)\s*[:：]?\s*/u.exec(query);
  const text = (explicit ? query.slice(explicit[0].length) : query).replace(/\s+/gu," ").trim();
  let index = codeIndexes.get(products);
  if (!index) {
    index = {codes:new Map(),maxWords:1};
    for (const item of products) for (const variant of item.variants) {
      for (const fact of variant.details?.["品牌货号"] || []) {
        const code = normal(fact.value).replace(/\s+/gu," ");
        if (!code) continue;
        if (!index.codes.has(code)) {
          index.codes.set(code,new Set());
          index.maxWords = Math.max(index.maxWords,code.split(" ").length);
        }
        index.codes.get(code).add(variant.id);
      }
    }
    codeIndexes.set(products,index);
  }
  if (explicit) return {text:"",ids:index.codes.get(text) || new Set()};
  const direct = index.codes.get(text);
  if (direct) return {text:"",ids:direct};
  // A pasted part number often travels with a brand or colour. Only an
  // entire code can select variants; partial codes must not switch sizes.
  const words = text.split(" ");
  for (let length=Math.min(words.length-1,index.maxWords);length>0;length--) {
    for (let i=0;i+length<=words.length;i++) {
      const fragment = words.slice(i,i+length).join(" ");
      if (fragment.length>=4 && /\d/u.test(fragment) && index.codes.has(fragment)) {
        return {text:[...words.slice(0,i),...words.slice(i+length)].join(" "),ids:index.codes.get(fragment)};
      }
    }
  }
  return {text:query};
}

export function searchEntries(products, filters, except = "") {
  const range = Object.hasOwn(priceRanges,filters.price) ? priceRanges[filters.price] : null;
  const fits = (variant,axis,option) => !axis ||
    (Object.hasOwn(variant.attributes,axis) && (!option || variant.attributes[axis] === option));
  const garmentPhrases = new Map();
  const garmentMatcher = text => {
    if (!garmentPhrases.has(text)) garmentPhrases.set(text,garmentTitleMatch(text));
    return garmentPhrases.get(text);
  };
  const parseTerms = query => query.split(/\s+/).filter(Boolean).map(term => {
    const numeric = /^\d+(?:\.\d+)?$/.test(term) ? new RegExp("(?<![\\d.])" + term.replace(".","\\.") + "(?![\\d.])") : null;
    const literal = (id,text) => id === term || (numeric ? numeric.test(text) : text.includes(term));
    const joined = term.length >= 4 && /\p{Script=Han}/u.test(term) ? term : "";
    return {literal,joined,term,garment:garmentMatcher(term)};
  });
  const part = partNumberSearch(products,normal(filters.query));
  if (part.ids?.size === 0) return [];
  const query = part.text;
  const terms = parseTerms(query);
  const bottle = drinkwareQuery(query);
  const bottleTerms = bottle.conditions.length ? parseTerms(bottle.text) : terms;
  const infant = infantQuery(query);
  const infantTerms = infant.ages.length ? parseTerms(infant.text) : terms;
  const pendant = pendantQuery(query);
  const pendantTerms = pendant.conditions.length ? parseTerms(pendant.text) : terms;
  const peripherals=peripheralQuery(query);
  const peripheralTerms=peripherals.conditions.length ? parseTerms(peripherals.text) : terms;
  const wallLight = wallLightQuery(query);
  const wallLightTerms = wallLight.method ? parseTerms(wallLight.text) : terms;
  const travel = travelOrganizerQuery(query);
  const travelTerms = travel.conditions.length ? parseTerms(travel.text) : terms;
  const art = artCountQuery(query);
  const artTerms = art.counts.length ? parseTerms(art.text) : terms;
  const entries = [];
  for (const item of products) {
    if ((filters.department && filters.department !== item.department) ||
        (filters.category && filters.category !== item.category) ||
        (except !== "brand" && filters.brand && filters.brand !== item.brand) ||
        (filters.sourced && !item.source_url)) continue;
    const isDrinkware = item.category === bottleCategory;
    const isInfantAgeSearch = infant.ages.length && infantCategories.has(item.category);
    const isPendantSearch = pendant.conditions.length && item.category==="吊灯";
    const isPeripheralSearch=peripherals.conditions.length && item.category==="电脑外设";
    const isWallLightSearch=wallLight.method && item.category==="壁灯";
    const travelFacts = travel.conditions.length && travelOrganizerFacts(item);
    if (travelFacts && !travel.conditions.every(condition=>condition(travelFacts))) continue;
    const artFacts = art.counts.length && artSupplySpecs[item.source_url];
    if (artFacts && !art.counts.every(({amount,fields})=>fields.some(field=>{
      const count = /^(\d+)\s*(?:支|根|色|种|幅|张|页)/u.exec(artFacts[field] || "");
      return count && Number(count[1]) === amount;
    }))) continue;
    const writing = writingSupplySpecs[item.source_url];
    const writingOptions = writing ? ["原装替芯型号","适配替芯型号","适配范围"].map(field=>normal(writing[field])) : [];
    const writingSize = writing && /^(\d+(?:\.\d+)?)\s*mm/u.exec(writing["笔尖规格"] || writing["铅芯直径"] || "");
    const writingMatch = term => {
      const size = /^(\d+(?:\.\d+)?)(?:mm|毫米)$/u.exec(term);
      return size ? writingSize && Number(size[1]) === Number(writingSize[1]) : writingOptions.some(value=>value.includes(term));
    };
    if (writingSize && terms.some(({term}) => /^\d+(?:\.\d+)?(?:mm|毫米)$/u.test(term) && !writingMatch(term))) continue;
    const localTerms = (artFacts ? artTerms : travelFacts ? travelTerms : isInfantAgeSearch ? infantTerms : isDrinkware ? bottleTerms : isPendantSearch ? pendantTerms :
      isPeripheralSearch ? peripheralTerms : isWallLightSearch ? wallLightTerms : terms)
      .filter(({term,literal,garment}) => !literal(item.searchId,item.searchText) && !writingMatch(term) && !garment?.(item));
    const matchesProduct = phrase => item.searchText.includes(phrase) || garmentMatcher(phrase)?.(item);
    const variants = item.variants.filter(variant => {
      if (part.ids && !part.ids.has(variant.id)) return false;
      if ((filters.inStock && variant.stock <= 0) ||
          (range && (!Number.isInteger(variant.price_cents) || variant.price_cents < range[0] || variant.price_cents >= range[1])) ||
          (except !== "option" && !fits(variant,filters.axis,filters.option)) ||
          (except !== "option2" && !fits(variant,filters.axis2,filters.option2))) return false;
      if (isInfantAgeSearch && !infantMatchesAge(variant,infant.ages)) return false;
      if (isWallLightSearch && wallLightFacts(item,variant)?.mount !== wallLight.method) return false;
      if (isPeripheralSearch) {
        const facts=peripheralFacts(item,variant);
        if (!peripherals.conditions.every(condition=>condition(facts))) return false;
      }
      if (isPendantSearch && !Object.entries(variant.attributes).some(([axis,value])=>{
        const size=nominalInchSize(axis,value);
        return size && pendant.conditions.every(condition=>condition(size));
      })) return false;
      const facts = isDrinkware && query ? drinkwareFacts(item,variant) : null;
      if (isDrinkware && bottle.conditions.length && (!facts || !bottle.conditions.every(condition => condition(facts)))) return false;
      const choices = facts ? [...(variant.searchOptions || []),...drinkwareSearchOptions(item,facts)] : variant.searchOptions;
      return localTerms.every(({literal,joined,term}) => literal(variant.searchId,variant.searchText) || choices?.includes(term) ||
        Boolean(joined && (compactMatch(joined,choices,matchesProduct) ||
          (facts && joined.includes("的") && compactMatch(joined.replace(/的/g,""),choices,matchesProduct)))));
    });
    if (variants.length) entries.push({item,variants});
  }
  return entries;
}

export function variantFacets(entries) {
  const counts = new Map();
  for (const {variants} of entries) {
    for (const variant of variants) {
      for (const [axis,value] of Object.entries(variant.attributes)) {
        if (!value || value === "标准款") continue;
        if (!counts.has(axis)) counts.set(axis,new Map());
        const options = counts.get(axis);
        options.set(value,(options.get(value) || 0) + 1);
      }
    }
  }
  return counts;
}
