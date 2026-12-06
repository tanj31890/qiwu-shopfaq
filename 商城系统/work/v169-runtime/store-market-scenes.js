const scenePicture = name => "/store-mist-" + name + ".webp";
const subcategoryScenes = new Map([
  ["猫窝","cat-bed"],["猫爬架与抓板","cat-activity"],["宠物玩具","pet-toys"],
  ["宠物餐具","pet-feeding"],["猫用餐具","pet-feeding"],["宠物食物收纳","pet-feeding"],
  ["水族附件","aquatics"],["婴幼儿餐具","baby-feeding"],["婴儿牙胶","teething"],
  ["婴儿软底鞋","baby-booties"],["婴儿服装","baby-clothing"],
  ["儿童凉鞋","splash-sandals"],["儿童雨靴","rain-boots"],
  ["花瓶","bud-vases"],["门垫","entry-mat"],["浴室地垫","bath-mats"],["随行吸管","reusable-straws"],
  ["随行杯壶","drinkware"],
  ["双肩背包","backpacks"],["旅行背包","backpacks"],
  ["花盆","garden"],["园艺工具","garden"],["园艺灌溉","garden"],
  ["吊灯","pendants"],["壁灯","wall-light"],["浴帘","bath-curtain"],
  ["厨房收纳","kitchen-storage"],["厨具收纳","kitchen-storage"],["厨具收纳罐","kitchen-storage"],
  ["抽屉分隔盒","kitchen-storage"],["厨房储物罐","kitchen-storage"],
  ["旅行收纳","travel-organizers"],["旅行收纳包","travel-organizers"],
  ["旅行衣物袋","travel-organizers"],["旅行零件包","travel-organizers"],
  ["旅行洗漱包","travel-organizers"],["旅行鞋袋","travel-organizers"],
  ["旅行电子配件包","travel-organizers"],
  ["旅行枕","travel-rest"],["旅行颈枕","travel-rest"],["旅行眼罩","travel-rest"],
  ["浴巾","bath-textiles"],["擦手巾","bath-textiles"],["洗脸巾","bath-textiles"],
  ["餐盘","plates"],["餐具套装","plates"],["拼图","puzzle"],
  ["调味酱","condiments"],["调味料","peppercorns"],
  ["香薰蜡烛","candles"],["书写文具","writing"],
  ["笔记本","stationery-desk"],["便签","stationery-desk"],["书签","bookmarks"],
  ["手链","bracelets"],
  ["个护梳具","grooming"],["电脑外设","peripherals"],
  ["充电器","charging-desk"],["移动电源","charging-desk"],["充电线","charging-desk"],
  ["骑行装备","cycling"],["骑行附件","cycling"],
  ["抹茶","matcha"],["红茶","black-tea"],["乌龙茶","oolong"],
  ["绿茶","green-tea"],["花草茶","herbal"],["白茶","white-tea"],["普洱茶","puer"],
  ["香料茶","chai"],["冷泡茶","cold-brew"],["茶饮浓缩液","concentrate"],["冲调粉","drink-powder"],
  ["饮品","cold-drinks"],["冷藏饮品","cold-drinks"],["气泡饮","cold-drinks"],
  ["常温烘焙","bakery"],["预包装点心","bakery"],["冷冻主食","frozen-food"],
  ["拉杆箱","luggage"],["旅行箱包","luggage"],["行李配件","luggage"],
  ["行李牌","luggage"],["旅行证件包","luggage"],["带轮装备袋","luggage"],
  ["服饰帽子","hats"]
]);
const departmentScenes = {
  wear:"wardrobe",pantry:"pantry",home:"shelf",daily:"daily",tech:"tech",family:"family",
  studio:"studio",outdoor:"outdoor",jewelry:"jewelry",pets:"pets",hardware:"hardware",
  labels:"labels",other:"discovery"
};
const categoryScene = name => ({name:"subcategory",source:scenePicture(name)});

export function marketScene(category, department) {
  if (subcategoryScenes.has(category))
    return categoryScene(subcategoryScenes.get(category));
  if (/^(wear|outdoor)$/.test(department) && /袜(?:子)?$/.test(category)) return categoryScene("socks");
  if (department === "wear" && (!category || /^(服饰$|服装穿戴$|男装|女装|裙|连衣裙|浴袍$)/.test(category)))
    return {name:"wardrobe",source:"/store-wardrobe-window.webp"};
  if (department === "family" && (!category || category === "玩具"))
    return {name:"family",source:scenePicture("family")};
  if (department === "pets" && (!category || category === "宠物用品"))
    return {name:"pets",source:scenePicture("pets")};
  if (department === "pets" && category === "宠物服饰")
    return {name:"editorial",source:scenePicture("pet-wear")};
  if (!category && Object.hasOwn(departmentScenes,department) && department !== "home")
    return {name:"editorial",source:scenePicture(departmentScenes[department])};
  if (/灯具|(?:落地|吊|台|吸顶|壁|便携|阅读)灯$/.test(category)) return categoryScene("lighting");
  if (department === "home") {
    if (!category || /收纳|鞋架|储物箱|整理盒|置物架|抽屉分隔|门后挂钩/.test(category))
      return {name:"shelf",source:scenePicture("shelf")};
    if (/床上|床单|床笠|床罩|床品|被套|被芯|枕套|枕芯|睡眠枕|家居盖毯|薄被|家纺|浴巾|擦手巾|洗脸巾|浴帘/.test(category))
      return {name:"linen",source:scenePicture("linen")};
    if (/^(厨具|厨具防护|锅铲|汤勺|烤箱手套|面条勺|碎肉铲|食物夹|硅胶刮刀|打蛋器|厨房滤篮|厨房隔热垫|保鲜盖)$|^(烹饪|烘焙)/.test(category))
      return categoryScene("cooking");
    if (/餐具|茶具|马克杯|水杯|杯壶|笼屉/.test(category))
      return {name:"tea",source:scenePicture("tea")};
    if (/餐桌|餐碗|烹饪|厨房|烤箱|烘焙|锅铲|汤勺|打蛋器|保鲜/.test(category))
      return categoryScene("plates");
  }
  if (/斜挎包|托特包|电脑内胆包|公文包/.test(category))
    return {name:"desk",source:scenePicture("desk")};
  if (department === "wear") {
    if (/包|行李|装备袋/.test(category)) return categoryScene("desk");
    if (/鞋|靴/.test(category)) return categoryScene("footwear");
  }
  if (department === "pantry" && /茶|冲泡|冲调/.test(category)) return categoryScene("tea");
  if (department === "studio" && /手作|手工|针毡|十字绣|戳绣/.test(category)) return categoryScene("handcraft");
  if (department === "family") {
    if (/拼图|桌游/.test(category)) return categoryScene("puzzle");
    if (/餐具/.test(category)) return categoryScene("baby-feeding");
    if (/婴儿服装|婴童纺织品|婴童洗浴/.test(category)) return categoryScene("linen");
  }
  if (department === "pets") {
    if (/猫爬架|抓板/.test(category)) return categoryScene("cat-activity");
    if (/玩具/.test(category)) return categoryScene("pet-toys");
    if (/窝|垫/.test(category)) return categoryScene("cat-bed");
    if (/餐具|食物收纳/.test(category)) return categoryScene("pet-feeding");
    if (/外出|胸背|牵引|项圈|鞋靴|雨衣|救生衣|背包/.test(category)) return categoryScene("pet-wear");
  }
  if (category || department) return categoryScene(departmentScenes[department] || "discovery");
  return null;
}

const styles = {
  dress: {anchor:.75, amount:.068, lift:.016, phase:1.2, ripple:.011, waist:.31},
  skirt: {anchor:.75, amount:.16, lift:.04, phase:.75, ripple:.026, waist:.28},
  lining: {anchor:1, amount:.35, lift:.055, phase:.0, ripple:.045, waist:.05},
  voile: {anchor:1, amount:.58, lift:.088, phase:.60, ripple:.065, waist:.03}
};
function paintFabric(layer, elapsed) {
  const {host, canvas, image, context, style} = layer;
  const width = canvas.width, height = canvas.height;
  if (width < 2 || height < 2 || !image.complete || !image.naturalWidth) return;
  const sourceWidth = image.naturalWidth, sourceHeight = image.naturalHeight;
  const drawWidth = Math.min(height * sourceWidth / sourceHeight, width * .91);
  const drawHeight = drawWidth * sourceHeight / sourceWidth;
  const slices = Math.max(12,Math.min(36,Math.ceil(drawHeight / 11)));
  const rest = (width - drawWidth) * style.anchor;
  const wind = elapsed * .52 + style.phase;
  const gust = ((1 + Math.sin(wind)) * .5) ** 2.1;
  const lifted = depth => Math.round(drawHeight * (depth - style.lift * gust * depth ** 2));
  const drift = position => {
    const depth = Math.max(0,position - style.waist) / (1 - style.waist);
    const wave = Math.sin(wind * 2.3 - depth * 4.6);
    return rest - height * depth ** 1.6 * (style.amount * gust + style.ripple * wave);
  };
  context.resetTransform();
  context.clearRect(0,0,width,height);
  let left = drift(0);
  for (let index = 0; index < slices; index++) {
    const top = index / slices, bottom = (index + 1) / slices;
    const sourceTop = Math.round(top * sourceHeight), sourceBottom = Math.round(bottom * sourceHeight);
    const lowerLeft = drift(bottom), y = lifted(top), stripHeight = lifted(bottom) - y;
    if (stripHeight > 0) {
      context.setTransform(1,0,(lowerLeft-left)/stripHeight,1,left,y);
      context.drawImage(image,0,sourceTop,sourceWidth,sourceBottom-sourceTop,0,0,drawWidth,stripHeight);
    }
    left = lowerLeft;
  }
  host.classList.add("fabric-moving");
}

export function setupWardrobeFabric(wardrobe, reduced) {
  if (!window.IntersectionObserver || !window.ResizeObserver) return;
  const layers = [...wardrobe.querySelectorAll("[data-fabric]")].map(host => {
    const image = host.querySelector("img");
    const canvas = host.querySelector("canvas");
    return {host,image,canvas,context:canvas.getContext("2d"),style:styles[host.dataset.fabric]};
  }).filter(layer => layer.context);
  if (!layers.length) return;
  let visible = false, request = 0, previous = null, elapsed = 0;
  const available = () => visible && !document.hidden && !reduced.matches;
  const narrow = matchMedia("(max-width:680px)");
  const size = new ResizeObserver(entries => {
    const scale = Math.min(devicePixelRatio,narrow.matches ? 1 : 1.5);
    for (const {target,contentRect} of entries) {
      target.width = Math.round(contentRect.width * scale);
      target.height = Math.round(contentRect.height * scale);
    }
    syncVisibility();
  });
  for (const {canvas} of layers) size.observe(canvas);

  function frame(time) {
    request = 0;
    if (!available()) {
      sync();
      return;
    }
    const delta = time - (previous ?? time);
    if (previous === null || delta >= 29) {
      elapsed += Math.min(65,delta) / 1000;
      previous = time;
      for (const layer of layers) paintFabric(layer,elapsed);
    }
    request = requestAnimationFrame(frame);
  }
  function sync() {
    if (available()) {
      if (!request) request = requestAnimationFrame(frame);
      return;
    }
    cancelAnimationFrame(request);
    request = 0;
    previous = null;
    if (reduced.matches) for (const {host} of layers) host.classList.remove("fabric-moving");
  }
  function syncVisibility() {
    const bounds = wardrobe.getBoundingClientRect();
    visible = bounds.width > 0 && bounds.height > 0 && bounds.bottom > 0 && bounds.top < innerHeight &&
      bounds.right > 0 && bounds.left < innerWidth;
    sync();
  }
  // Several visibility transitions may be delivered together during a catalogue layout change.
  new IntersectionObserver(syncVisibility).observe(wardrobe);
  reduced.addEventListener("change",sync);
  document.addEventListener("visibilitychange",syncVisibility);
}
