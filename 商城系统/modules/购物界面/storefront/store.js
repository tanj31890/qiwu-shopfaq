import {productSource,descriptionUrl} from "/store-source-links.js";
import {displayBrand,displayAttribute,colourSwatch,groupDimensionLines,packLabel,sparklingCanPack,strawPack,teaPack,purchaseQuantityLabel,variantLabel as attributeText} from "/store-locale.js";

import {beginCheckout,setupSaved,stockActionFocus} from "/store-saved.js";
import {playMotion,reducedMotion,setupAmbientMotion} from "/store-motion.js";
import {previewImage,galleryImage,variantPicture,withBrandCataloguePhotos} from "/store-media.js";
import {distinctOptionPictures,optionPicture,setupImageChoices} from "/store-image-choices.js";
import {attachProductCheck} from "/store-consult-check.js";
import {marketScene,setupWardrobeFabric} from "/store-market-scenes.js";
import {scenePreviews} from "/store-scene-previews.js";
import {comparisonLink,compareRoute,normalLinkClick,readCompareReturn,readComparison,relativeRoute,saveCompareReturn,saveComparison,shopRoute} from "/store-compare-state.js";
import {categoryLabel,categoryQueryKey,categorySearchNames,departmentFor,departments,displayCategory,drinkwareDisplayDetails,drinkwareFacts,drinkwareSummary,loadDrinkwareSpecs,loadPeripheralSpecs,peripheralDisplayDetails,loadTravelBundleContents,hasTravelBundle,travelPurchaseContents,loadTravelOrganizerSpecs,loadSupplySpecs,loadProductGuides,productGuideQuestion,bottleCareSources,brandSheetFacts,brandSheetDisplayDetails,travelOrganizerFacts,loadWallLightSpecs,wallLightDisplayDetails,wallLightEvidence,normal,priceRanges,searchEntries,variantFacets,variantForAttribute,variantSearchOptions,yuan} from "/store-taxonomy.js";
const get = id => document.getElementById(id);
const initialStoreUrl = new URL(location.href);
const returnToSelectionCompare = initialStoreUrl.searchParams.get("selection") === "compare" ||
  window.history.state?.restoreSelectionComparison === true;
const reopenSelection = initialStoreUrl.searchParams.get("selection") === "1" || returnToSelectionCompare;
const reopenFavorites = initialStoreUrl.searchParams.get("favorites") === "1";
const reopenDirectory = initialStoreUrl.searchParams.get("directory") === "1";
setupWardrobeFabric(get("market-wardrobe"),reducedMotion);
const showChoicePictures = setupImageChoices();
const category = get("store-category");
const list = get("store-list");
const observeCataloguePhotos = setupAmbientMotion(list);
const query = get("store-query");
const initialDraft = query.value;
if (!initialDraft) query.value = (initialStoreUrl.searchParams.get("q") || "").slice(0,120);
let catalogueState = "waiting";
let catalogueDraft = Boolean(initialDraft);
const fields = get("product-fields");
const options = get("variant-options");
const quantity = get("product-quantity");
const answer = get("product-answer");
const status = get("product-status");
const sourceFilter = get("sourced-only");
const stockFilter = get("stock-only");
const sort = get("store-sort");
const brand = get("store-brand");
const axis = get("store-axis");
const option = get("store-option");
const axis2 = get("store-axis-two");
const option2 = get("store-option-two");
const price = get("store-price");
const measuredOption = /尺寸|尺码|美码|欧码|戒号|数量|容量|容积|含量|重量|净重|长度|宽度|外宽|高度|厚度|直径|包装规格|面额/;
const exactVariant = get("exact-variant");
let openVariantChoices;
const photoDialog = get("product-photo-dialog");
const openPhoto = get("open-product-photo");
const purchaseBar = get("purchase-actions");
const variantIndex = new Map();
const stockSequence = new Map();
let stockRequest = 0;
let saved;
let allowOrder = false;
let galleryRequest = 0;
let pendingPurchase = null;
const pendingSaves = new Map();
const pageSize = 24;
const shelfOrder = new Map([
  "RETAIL-rishi-7998067474682","RETAIL-yamazaki-7879285899351","RETAIL-westpaw-8457246441670",
  "RETAIL-ourplace-8498947227842","RETAIL-blackwing-15524720542068","RETAIL-eaglecreek-7706591625353",
  "RETAIL-yamazaki-7763158171735","RETAIL-kikkerland-8204131172409"
].map((id,index) => [id,index]));
const storageOrder = new Map([
  "RETAIL-yamazaki-7879285899351","RETAIL-umbra-7206379749512",
  "RETAIL-yamazaki-7763158171735","RETAIL-umbra-4361820536968"
].map((id,index) => [id,index]));
const wearOrder = new Map([
  "RETAIL-duckworth-4330296279100","RETAIL-nisolo-7998796628149",
  "RETAIL-alpaka-10391279567010","RETAIL-primary-7719294828603",
  "RETAIL-duckworth-10196102250816","RETAIL-nisolo-10206903468213"
].map((id,index) => [id,index]));
const familyOrder = new Map([
  "RETAIL-mushie-8082166218994","RETAIL-eeboo-8526216233158",
  "RETAIL-mudpuppy-8218174259288","RETAIL-super7-7392420692101",
  "RETAIL-mushie-14956507201901","RETAIL-kikkerland-10345327788089",
  "RETAIL-mushie-14818207105389","RETAIL-mushie-14930671239533"
].map((id,index) => [id,index]));

let products = [];
let selected;
let variant;
let chosenQuantity = 1;
let pageIndex = 0;
let catalogueView = "grid";
let sceneRequest = 0;
let failedScene = null;
let sceneRetryTimer;
let catalogueSearch = null;
let renderedHash;
let department = "";
let catalogueOrigin;
const consultDrafts = new Map();
let consultDraftSequence = 0;
let searchRequest;
let modelWait;
let retryQuestion;
const proofRequests = new Map();
let lastRead = 0;
let history = [];
let historyTruncated = false;
let removeProductCheck;
let confirmation = null;
let catalogueContext = null;
let consultSource = null;
let consultProof = null;
let consultMarker;
let consultRevision;
const storefrontConsultationKey = "shopfaq:storefront-consultations:v1";
const channelGroups = new Map();
const categoryPictures = new Map();
const brandNames = new Set();
const channelPictures = new Map();
let compareLines = [];
let lastCompareCard;

function node(tag, text = "", className = "") {
  const element = document.createElement(tag);
  element.textContent = text;
  element.className = className;
  return element;
}
function button(text, action, className = "") {
  const control = node("button", text, className);
  control.type = "button";
  control.onclick = action;
  return control;
}
function paintBench() {
  const bench = get("compare-bench");
  const details = bench.querySelector("details");
  const items = get("bench-items");
  const focused = items.contains(document.activeElement) ? document.activeElement.dataset.sku : "";
  bench.hidden = !compareLines.length;
  if (bench.hidden) details.open = false;
  get("bench-slots").textContent = `${compareLines.length} / 3`;
  get("bench-count").setAttribute("aria-label",`对比清单，已选 ${compareLines.length} 个规格`);
  const pictured = new Set();
  items.replaceChildren(...compareLines.map(({product,sku},index) => {
    const row = node("li");
    const label = product.name + " / " + attributeText(sku);
    const remove = button("移除",() => {
      toggleCompare(product,sku);
      const remaining = items.children;
      if (remaining.length) remaining[Math.min(index,remaining.length - 1)].querySelector("button").focus();
      else focusAfterBench();
    });
    remove.dataset.sku = sku.id;
    remove.setAttribute("aria-label","移除 " + label);
    const caption = node("span","","bench-item-copy");
    const name = node("strong",product.name);
    name.title = product.name;
    caption.append(name,node("span",attributeText(sku)));
    const picture = variantPicture(product,sku);
    const cover = typeof picture === "string" ? picture : picture?.cover;
    const source = picture?.url || cover;
    if (source && !pictured.has(source)) {
      const fallback = pictured.has(cover) ? "" : cover;
      row.append(optionPicture({url:source,cover:fallback}));
      pictured.add(source);
      if (fallback) pictured.add(fallback);
    }
    row.append(caption,remove);
    return row;
  }));
  if (focused) items.querySelector(`[data-sku="${CSS.escape(focused)}"]`)?.focus({preventScroll:true});
  get("open-bench-compare").hidden = compareLines.length < 2;
  refreshComparisonLinks();
  for (const control of list.querySelectorAll(".quick-compare")) {
    const pressed = compareLines.some(line => line.sku.id === control.dataset.sku);
    control.setAttribute("aria-pressed",String(pressed));
    control.textContent = pressed ? "已选对比" : "加入对比";
  }
  saveComparison(compareLines.map(row => row.sku.id));
}
function refreshComparisonLinks() {
  const ids = compareLines.map(line => line.sku.id);
  const href = comparisonLink(ids);
  get("open-bench-compare").href = href;
  get("shop-compare-link").href = href;
  if (!selected || !variant) return;
  const previous = compareRoute(new URL(location.href).searchParams.get("comparison"));
  const back = get("return-to-compare");
  back.hidden = !previous;
  if (previous) back.href = relativeRoute(previous);
  const from = new URL(location.href);
  from.hash = variantFragment();
  const available = ids.includes(variant.id) || ids.length < 3;
  get("compare-selected").href = comparisonLink(available ? [...ids,variant.id] : ids,from.href,available ? "" : variant.id);
}
function toggleCompare(product,sku) {
  const index = compareLines.findIndex(line => line.sku.id === sku.id);
  if (index < 0 && compareLines.length >= 3) {
    const message = get("bench-limit");
    message.hidden = false;
    get("bench-feedback").textContent = message.textContent;
    get("compare-bench").querySelector("details").open = true;
    get("bench-count").focus({preventScroll:true});
    return;
  }
  if (index >= 0) compareLines.splice(index,1);
  else compareLines.push({product,sku});
  get("bench-limit").hidden = true;
  paintBench();
  get("bench-feedback").textContent = index >= 0 ? "已移出对比清单。" : "已加入对比清单。";
  playMotion(get("bench-count"),"confirm");
}

function focusAfterBench() {
  const previous = lastCompareCard?.scope === catalogueScope() &&
    list.querySelector(`.quick-compare[data-sku="${CSS.escape(lastCompareCard.compareSku)}"]`);
  (selected ? get("selected-title") : previous || get("store-count")).focus();
}
function restoreBench() {
  compareLines = readComparison().flatMap(id => {
    const entry = variantIndex.get(id);
    return entry ? [{product:entry.product,sku:entry.variant}] : [];
  });
}
async function request(path, body, signal) {
  const response = await fetch(path, body ? {
    method: "POST", headers: {"Content-Type":"application/json"}, body: JSON.stringify(body), signal
  } : {signal});
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "资料暂时读取失败。");
  return data;
}
function photo(url, width, eager = false, cover) {
  const fallback = node("span", url ? (width > 800 ? "正在载入商品图" : "") : "暂无商品图", "photo-fallback");
  if (!url) return [fallback];
  const image = node("img");
  const source = new URL(url,location.origin);
  if (source.origin !== location.origin) source.searchParams.set("width", width);
  const paths = [...new Set([source.href,new URL(url,location.origin).href,
    cover && new URL(cover,location.origin).href].filter(Boolean))];
  let next = 1;
  image.alt = "";
  image.decoding = "async";
  if (width <= 480 && !eager) image.loading = "lazy";
  image.addEventListener("load", () => { fallback.hidden = true; }, {once:true});
  image.addEventListener("error", () => {
    if (next < paths.length) { image.src = paths[next++]; return; }
    image.hidden = true;
    fallback.textContent = "商品图暂不可用";
  });
  image.src = source.href;
  return [fallback, image];
}
const searchTranslations = {
  wear:[
    [/\bflannel\b/,"法兰绒"], [/\bplaid\b/,"格纹"], [/\b(?:button[- ]down|blouses?)\b|(?<!\bt[ -])\bshirts?\b/,"衬衫"],
    [/\b(?:t[- ]?shirts?|tees?)\b/,"T恤"], [/\bplaid\b.*\b(?:shirts?|button[- ]down)\b|\b(?:shirts?|button[- ]down)\b.*\bplaid\b/,"格纹衬衫"],
    [/\bpuffers?\b/,"外套"], [/\b(?:joggers?|pants?)\b/,"长裤"], [/\b(?:sweaters?|cardigans?)\b/,"毛衣 针织"],
    [/\b(?:sneakers?|runners?|cruisers?)\b/,"运动鞋 休闲鞋"]
  ],
  pantry:[
    [/\bcookies?\b/,"饼干 曲奇"], [/\b(?:crackers?|grahams?)\b/,"饼干"], [/\b(?:oats?|oatmeal)\b/,"燕麦"],
    [/\bchocolate\b/,"巧克力"], [/\b(?:teas?|chai)\b/,"茶 茶饮"], [/\blattes?\b/,"拿铁"]
  ],
  family:[[ /\b(?:figures?|reaction)\b/,"手办 模型"], [/\btoys?\b/,"玩具"], [/\bbundles?\b/,"套装"]]
};
function valueText(record, axis) {
  const unit = {mm:" 毫米", cm:" 厘米", m:" 米", count:" " + (record.display_unit || "件")}[record.unit] || "";
  const value = String(record.value)
    .replace(/^模拟(?:标签|洗标)：/,"")
    .replace(/^模拟标签列明：/,"标签列明：")
    .replace(/^这份模拟标签未列过敏原/,"商品标签未列出过敏原")
    .replaceAll("模拟样品","商品样例")
    .replace(/^模拟品未提供/,"该商品样例未提供")
    .replace(/^模拟练习[；;]/,"标签样例，");
  return displayAttribute(axis,value) + unit;
}
const sourceLabel = title => title.replace(/模拟厂家资料$/,"商城规格资料")
  .replace(/模拟商品标签$/,"商品标签样例");
function proofSource(product,title,source = null) {
  if (!source && (!product.source_url || title !== product.brand + " 商品页")) return node("span",sourceLabel(title));
  const record = productSource(product,variant);
  if ((!source || source === product.source_url) && record.archived) {
    const local = node("a","商城留存资料");
    local.href = descriptionUrl(variantFragment());
    local.onclick = event => {
      if (!normalLinkClick(event)) return;
      event.preventDefault();
      get("description-title").focus();
    };
    return local;
  }
  const original = node("a",title);
  original.href = source && source !== product.source_url ? source : record.url;
  original.target = "_blank";
  original.rel = "noreferrer noopener";
  return original;
}
function appendBrandSources(container, product, offer, result) {
  const sources = node("span","","consult-care-sources");
  const care = bottleCareSources(product,offer,result);
  if (care) {
    sources.append(proofSource(product,care.vessel + "商品页",product.source_url));
    if (care.capUrl) sources.append(proofSource(product,"杯盖护理说明",care.capUrl));
    if (care.faqUrl) sources.append(proofSource(product,"品牌护理问答",care.faqUrl));
  } else {
    const evidence = wallLightEvidence(product);
    sources.append(proofSource(product,product.brand + (evidence ? " 规格资料" : " 商品页"),evidence));
  }
  container.append(sources);
}
const filters = () => ({
  department, category:category.value, brand:brand.value, axis:axis.value, option:option.value,
  axis2:axis2.value, option2:option2.value, price:price.value,
  sourced:sourceFilter.checked, inStock:stockFilter.checked,
  query:selected ? new URLSearchParams(location.search).get("q") || "" : query.value
});
const chinese = new Intl.Collator("zh-CN",{numeric:true}).compare;
function choices(control, title, items, value) {
  control.replaceChildren(new Option(title,""),...items.map(([key,label,disabled]) => {
    const choice = new Option(label,key);
    choice.disabled = Boolean(disabled);
    return choice;
  }));
  control.value = items.some(([key]) => key === value) ? value : "";
}
function counted(items, key) {
  const counts = new Map();
  for (const item of items) {
    const value = item[key];
    if (value) counts.set(value,(counts.get(value) || 0) + 1);
  }
  return counts;
}
function scopedPictures(entries,field,defaults) {
  const pictures = new Map(defaults);
  const seen = new Set();
  for (const {item} of entries) {
    const key = item[field];
    if (!key || seen.has(key)) continue;
    seen.add(key);
    pictures.set(key,previewImage(item));
  }
  return pictures;
}
let knownCategories, knownBrands, knownSpecs;
const brandLabel = value => displayBrand(value) === value ? value : displayBrand(value) + " · " + value;
const optionAxisLabel = (item,axis) => axis === "尺寸" && packLabel(item,axis) ? "包装规格" : axis;
function paintSpec(which, entries, chosenAxis, chosenOption, omittedAxis) {
  const axisChoice = which ? axis2 : axis;
  const valueChoice = which ? option2 : option;
  const label = which ? "second-option-label" : "option-label";
  const panel = which ? "second-option-filter" : "option-filter";
  const values = variantFacets(entries);
  values.delete(omittedAxis);
  if (chosenAxis && !values.has(chosenAxis)) values.set(chosenAxis,new Map());
  const packAxis = values.has("尺寸") && entries.length > 0 &&
    entries.every(({variants})=>variants.every(offer=>packLabel(offer,"尺寸")));
  choices(axisChoice,which ? "不限制" : "全部类型",[...values.keys()].sort(chinese)
    .map(value => [value,value === "尺寸" && packAxis ? "包装规格" : value,!values.get(value).size]),chosenAxis);
  const counts = values.get(axisChoice.value) || new Map();
  const packLabels = new Map();
  const field = axisChoice.value;
  if (field==="尺寸" || field==="包装规格") {
    for (const {variants} of entries) for (const offer of variants) {
      const raw=offer.attributes[field];
      if (!raw) continue;
      const label=packLabel(offer,field);
      packLabels.set(raw,!packLabels.has(raw) || packLabels.get(raw)===label ? label : "");
    }
  }
  const optionLabel = value => packLabels.get(value) || displayAttribute(axisChoice.value,value);
  if (chosenOption && !counts.has(chosenOption)) counts.set(chosenOption,0);
  choices(valueChoice,"全部规格",[...counts].sort(([a],[b]) => chinese(optionLabel(a),optionLabel(b)))
    .map(([value,count]) => [value,`${optionLabel(value)}（${count} 个规格）`,count === 0]),chosenOption);
  valueChoice.dataset.selectedLabel = chosenOption ? optionLabel(chosenOption) : "";
  const valuePictures = new Map();
  if (axisChoice.value && !measuredOption.test(axisChoice.value)) {
    for (const {item,variants} of entries) for (const sku of variants) {
      const value = sku.attributes[axisChoice.value];
      if (value && sku.image && !valuePictures.has(value)) valuePictures.set(value,galleryImage(item,sku.image));
    }
  }
  showChoicePictures(axisChoice,which ? "选择第二个规格类型" : "选择规格类型");
  const axisLabel = axisChoice.value && axisChoice.selectedOptions[0]?.textContent;
  showChoicePictures(valueChoice,"选择" + (axisLabel || "规格"),valuePictures);
  get(panel).hidden = !axisChoice.value;
  get(label).textContent = axisLabel || "规格值";
  return values.size;
}
function paintPrices(browse) {
  if (!allowOrder) return;
  const pool = searchEntries(products,{...browse,price:""});
  let hasPrice = false;
  for (const choice of price.options) {
    if (!Object.hasOwn(priceRanges,choice.value)) continue;
    const [min,max] = priceRanges[choice.value];
    const matches = pool.filter(({variants}) => variants.some(sku =>
      Number.isInteger(sku.price_cents) && sku.price_cents >= min && sku.price_cents < max));
    const total = matches.length;
    choice.dataset.label ||= choice.textContent;
    choice.textContent = `${choice.dataset.label}（${total} 款）`;
    choice.disabled = total === 0;
    hasPrice ||= total > 0;
  }
  price.disabled = !hasPrice && !price.value;
  showChoicePictures(price,"选择价格范围");
}
function updateFacets(wanted = filters()) {
  if (!products.length) return;
  knownCategories ??= counted(products,"category");
  knownBrands ??= counted(products,"brand");
  knownSpecs ??= variantFacets(products);
  const leaf = knownCategories.has(wanted.category) ? wanted.category : "";
  const wantedBrand = knownBrands.has(wanted.brand) ? wanted.brand : "";
  const resolveAxis = (key,value) => {
    if (key === "尺码" && knownSpecs.get("面额")?.has(value) && !knownSpecs.get(key)?.has(value)) return "面额";
    return knownSpecs.has(key) ? key : "";
  };
  const currentAxis = resolveAxis(wanted.axis,wanted.option);
  const currentOption = currentAxis && knownSpecs.get(currentAxis).has(wanted.option) ? wanted.option : "";
  const secondary = currentAxis && resolveAxis(wanted.axis2,wanted.option2);
  const nextAxis = secondary !== currentAxis ? secondary : "";
  const nextOption = nextAxis && knownSpecs.get(nextAxis).has(wanted.option2) ? wanted.option2 : "";
  const browse = {...wanted,department,category:leaf,brand:wantedBrand,axis:currentAxis,option:currentOption,axis2:nextAxis,option2:nextOption};
  paintPrices(browse);
  const categoryRows = searchEntries(products,{...browse,category:""});
  const categories = counted(categoryRows.map(entry => entry.item),"category");
  if (leaf && !categories.has(leaf)) categories.set(leaf,0);
  choices(category,"全部类目",[...categories].sort(([a],[b]) => chinese(a,b))
    .map(([value,count]) => [value,`${displayCategory(value)}（${count} 款）`,count === 0]),leaf);
  const categoryArt = scopedPictures(categoryRows,"category",categoryPictures);
  categoryArt.delete("宠物用品");
  showChoicePictures(category,"选择商品类目",categoryArt);
  const brandRows = searchEntries(products,browse,"brand");
  const brandCounts = counted(brandRows.map(entry => entry.item),"brand");
  if (wantedBrand && !brandCounts.has(wantedBrand)) brandCounts.set(wantedBrand,0);
  choices(brand,brandCounts.size ? "全部品牌" : "本范围暂无品牌",[...brandCounts].sort(([a],[b]) => chinese(displayBrand(a),displayBrand(b)))
    .map(([value,count]) => [value,`${brandLabel(value)}（${count} 款）`,count === 0]),wantedBrand);
  brand.disabled = !brandCounts.size;
  showChoicePictures(brand,"选择品牌");
  const brandBar = get("scoped-brands");
  const scoped = [...brandCounts].filter(([,count]) => count > 0)
    .sort(([a,ac],[b,bc]) => bc-ac || chinese(displayBrand(a),displayBrand(b))).slice(0,7);
  if (wantedBrand && !scoped.some(([key]) => key === wantedBrand)) scoped.push([wantedBrand,brandCounts.get(wantedBrand)]);
  brandBar.hidden = !(department || leaf || wanted.query || wantedBrand) || !scoped.length;
  if (!brandBar.hidden) {
    const rail = get("brand-rail");
    rail.replaceChildren(...[["","不限",null],...scoped.map(([key,count]) => [key,displayBrand(key),count])]
      .map(([key,label,count]) => {
        const item = button(count == null ? label : `${label} ${count}`,() => {
          refreshSearch({brand:key});
          rail.querySelector('[aria-pressed="true"]')?.focus({preventScroll:true});
        },"scoped-brand");
        item.setAttribute("aria-pressed",String(key === wantedBrand));
        item.disabled = count === 0;
        if (count != null) item.setAttribute("aria-label",label + "，" + count + " 款");
        return item;
      }));
  }
  get("spec-filters").hidden = !paintSpec(false,searchEntries(products,browse,"option"),currentAxis,currentOption,nextAxis);
  const secondSize = paintSpec(true,currentAxis ? searchEntries(products,browse,"option2") : [],nextAxis,nextOption,currentAxis);
  get("second-axis-filter").hidden = !secondSize;
  showChoicePictures(sort,"选择排序");
}
function restoreFilters(draft) {
  if (location.search === catalogueSearch && draft === undefined) return false;
  catalogueSearch = location.search;
  const params = new URLSearchParams(location.search);
  const leaf = params.get("category");
  const section = params.get("dept");
  department = departments.some(item => item.id === section) ? section : "";
  sort.value = [...sort.options].some(item => !item.hidden && item.value === params.get("sort")) ? params.get("sort") : "";
  query.value = (draft ?? params.get("q") ?? "").slice(0,120);
  sourceFilter.checked = params.get("source") === "1";
  stockFilter.checked = params.get("stock") === "1";
  price.value = allowOrder && Object.hasOwn(priceRanges,params.get("price")) ? params.get("price") : "";
  pageIndex = draft === undefined ? Math.max(0,(Number.parseInt(params.get("page"),10) || 1) - 1) : 0;
  catalogueView = params.get("view") === "list" ? "list" : "grid";
  updateFacets({...filters(),category:leaf,brand:params.get("brand"),axis:params.get("axis"),option:params.get("option"),
    axis2:params.get("axis2"),option2:params.get("option2")});
  if (axis.value) get("spec-filters").open = true;
  return true;
}
function saveFilters(historyEntry = false) {
  const url = new URL(location.href);
  for (const [param, value] of [["dept",department],["category",category.value],["brand",brand.value],["sort",sort.value],
    ["axis",axis.value],["option",option.value],["axis2",axis2.value],["option2",option2.value],["price",price.value],
    ["q",query.value.trim()],["source",sourceFilter.checked ? "1" : ""],["stock",stockFilter.checked ? "1" : ""],
    ["page",pageIndex > 0 ? String(pageIndex + 1) : ""],["view",catalogueView === "list" ? "list" : ""]]) {
    if (value) url.searchParams.set(param,value);
    else url.searchParams.delete(param);
  }
  if (url.href !== location.href) {
    if (historyEntry) window.history.pushState(null,"",url);
    else window.history.replaceState(null,"",url);
  }
  catalogueSearch = url.search;
  refreshComparisonLinks();
}
function clearFilters(keepQuery = false) {
  department = "";
  if (!keepQuery) query.value = "";
  sort.value = price.value = "";
  sourceFilter.checked = stockFilter.checked = false;
  refreshSearch({category:"",brand:"",axis:"",option:"",axis2:"",option2:""},keepQuery);
  query.focus();
}
function clearRefinements() {
  price.value = "";
  sourceFilter.checked = stockFilter.checked = false;
  refreshSearch({brand:"",axis:"",option:"",axis2:"",option2:""});
  get("store-count").focus();
}
function withoutSpec(active, secondary = false) {
  return secondary ? {axis2:"",option2:""} :
    {axis:active.axis2,option:active.option2,axis2:"",option2:""};
}
function recoverEmptyResults(active) {
  const channel = browsingDepartment();
  const specLabel = control => control.selectedOptions[0]?.textContent || control.value;
  const alternatives = [
    [active.inStock,{inStock:false},"查看缺货规格",() => {stockFilter.checked = false;}],
    [active.price,{price:""},"取消价格限制",() => {price.value = "";}],
    [active.sourced,{sourced:false},"查看全部资料范围",() => {sourceFilter.checked = false;}],
    [active.brand,{brand:""},"查看其他品牌"],
    [active.axis,withoutSpec(active),"取消" + specLabel(axis) + "限制"],
    [active.axis2,withoutSpec(active,true),"取消" + specLabel(axis2) + "限制"],
    [active.category && channel,{department:channel,category:""},
      active.query.trim() ? "在当前频道中搜索" : "查看当前频道商品",() => {department = channel;}],
  ];
  const found = alternatives.find(([enabled,change]) => enabled && searchEntries(products,{...active,...change}).length);
  if (!found) return null;
  const [,change,label,clear] = found;
  return button(label,() => {
    clear?.();
    refreshSearch(change,true);
    get("store-count").focus();
  },"primary");
}
function restrictCatalogue(active) {
  return Boolean(active.department || active.category || active.brand || active.axis || active.price || active.sourced || active.inStock);
}
function chooseDepartment(id, leaf = "", historyEntry = true, selectedBrand = "") {
  department = id;
  query.value = "";
  price.value = "";
  sort.value = "";
  sourceFilter.checked = stockFilter.checked = false;
  refreshSearch({category:leaf,brand:selectedBrand,axis:"",option:"",axis2:"",option2:""},historyEntry);
}
function browsingDepartment() {
  return department || (category.value && departmentFor(category.value));
}
function browseCategory(id, leaf = "") {
  if (!id || id !== browsingDepartment()) {
    chooseDepartment(id,leaf);
    return;
  }
  const active = filters();
  if (leaf === active.category) return;
  department = id;
  const destination = products.filter(item => item.department === id && (!leaf || item.category === leaf));
  const brand = destination.some(item => item.brand === active.brand) ? active.brand : "";
  let offers = destination.filter(item => !brand || item.brand === brand).flatMap(item => item.variants);
  const retained = [];
  for (const [axis,value] of [[active.axis,active.option],[active.axis2,active.option2]]) {
    if (!axis) continue;
    const matching = offers.filter(offer => Object.hasOwn(offer.attributes,axis) &&
      (!value || offer.attributes[axis] === value));
    if (matching.length) {
      retained.push([axis,value]);
      offers = matching;
    }
  }
  const [primary = [],secondary = []] = retained;
  const [axis = "",option = ""] = primary;
  const [axis2 = "",option2 = ""] = secondary;
  refreshSearch({category:leaf,brand,axis,option,axis2,option2},true);
}
function paintLeaves(scene,group) {
  const nav = get("leaf-navigation");
  const entries = channelGroups.get(group);
  nav.hidden = !entries?.length;
  if (nav.hidden) return;
  const prominent = entries.slice(0,8);
  const selectedLeaf = entries.find(([key]) => key === category.value);
  if (selectedLeaf && !prominent.includes(selectedLeaf)) prominent.push(selectedLeaf);
  const pictured = new Set([scene?.source]);
  nav.replaceChildren(...[["",0],...prominent].map(([leaf]) => {
    const control = button(leaf ? displayCategory(leaf) : "全部" + categoryLabel(group),() => {
      browseCategory(group,leaf);
      get("store-heading").focus();
    });
    control.setAttribute("aria-pressed",String(category.value === leaf));
    const cover = categoryPictures.get(leaf);
    if (cover && leaf !== "宠物用品" && !pictured.has(cover)) {
      control.prepend(optionPicture(cover));
      pictured.add(cover);
    }
    return control;
  }));
  if (entries.length > prominent.length) {
    const all = button("查看全部类目",showDirectory,"leaf-all");
    nav.append(all);
  }
}
function renderFilterSummary(channel) {
  const tray = get("current-filters");
  const list = get("filter-chips");
  const selected = filters();
  const chips = [
    [displayCategory(selected.category),() => refreshSearch({category:""})],
    [selected.query.trim(),() => {query.value = ""; refreshSearch();}],
    [selected.brand && displayBrand(selected.brand),() => refreshSearch({brand:""})],
    [selected.axis && (option.dataset.selectedLabel || axis.selectedOptions[0]?.textContent),
      () => refreshSearch(withoutSpec(selected))],
    [selected.axis2 && (option2.dataset.selectedLabel || axis2.selectedOptions[0]?.textContent),
      () => refreshSearch(withoutSpec(selected,true))],
    [selected.price && price.selectedOptions[0].dataset.label,() => {price.value = ""; refreshSearch();}],
    [selected.sourced && "有品牌资料",() => {sourceFilter.checked = false; refreshSearch();}],
    [selected.inStock && "有货",() => {stockFilter.checked = false; refreshSearch();}]
  ].filter(([label]) => label);
  list.replaceChildren(...chips.map(([label,clear]) => {
    const chip = button(label + " ×",() => {clear(); get("store-heading").focus({preventScroll:true});},"filter-chip");
    chip.setAttribute("aria-label","移除：" + label);
    return chip;
  }));
  const trail = get("store-trail");
  const root = button("全部商品",() => {chooseDepartment(""); get("store-heading").focus({preventScroll:true});});
  const group = button(categoryLabel(channel),() => {
    browseCategory(channel); get("store-heading").focus({preventScroll:true});
  });
  trail.replaceChildren(root);
  if (channel && category.value) trail.append(group);
  trail.hidden = !channel;
  tray.hidden = !chips.length && !department && !category.value && !sort.value;
  get("clear-store-filters").hidden = tray.hidden;
  get("store-heading").textContent = displayCategory(category.value) || (department && categoryLabel(department)) ||
    (selected.query.trim() ? "搜索结果" : "全部商品");
}
function entryPrice(variants) {
  const available = variants.filter(item => item.stock > 0);
  const prices = (available.length ? available : variants).map(item => item.price_cents).filter(Number.isInteger);
  return {min:prices.length ? Math.min(...prices) : null, variable:new Set(prices).size > 1};
}
function appendListingPrice(container,variants) {
  if (!allowOrder) return;
  const amount = entryPrice(variants);
  if (amount.min === null) return;
  const mark = node("span","","item-price");
  mark.append(node("strong",yuan(amount.min)));
  if (amount.variable) mark.append(node("span","起"));
  mark.dataset.cents = amount.min;
  container.append(mark);
}
function revealRailSelection(rail, scope) {
  if (!rail.clientWidth || rail.dataset.revealedScope === scope) return;
  rail.dataset.revealedScope = scope;
  const selection = rail.querySelector('[aria-pressed="true"]');
  if (!selection) return;
  const bounds = rail.getBoundingClientRect();
  const choice = selection.getBoundingClientRect();
  if (choice.left < bounds.left) rail.scrollLeft += choice.left - bounds.left - 6;
  if (choice.right > bounds.right) rail.scrollLeft += choice.right - bounds.right + 6;
}
async function paintMarketScene(scene, retry = false) {
  const backdrop = get("market-backdrop");
  const header = backdrop.parentElement;
  if (!retry && (scene ? header.dataset.sceneSource === scene.source : !header.dataset.scene)) return;
  const version = ++sceneRequest;
  clearTimeout(sceneRetryTimer);
  failedScene = null;
  if (!scene) {
    backdrop.replaceChildren();
    delete header.dataset.scene;
    delete header.dataset.sceneSource;
    return;
  }
  header.dataset.scene = scene.name;
  header.dataset.sceneSource = scene.source;
  if (!retry) {
    const source = scenePreviews[scene.source];
    if (source) {
      const preview = new Image();
      preview.alt = "";
      preview.src = source;
      backdrop.replaceChildren(preview);
    } else backdrop.replaceChildren();
  }
  if (!scene.source) return;
  const image = new Image();
  image.alt = "";
  image.src = scene.source;
  try {
    await image.decode();
  } catch {
    if (sceneRequest === version) {
      failedScene = scene;
      if (!retry && navigator.onLine) sceneRetryTimer = setTimeout(retryMarketScene,1500);
    }
    return;
  }
  if (sceneRequest !== version) return;
  backdrop.replaceChildren(image);
  playMotion(image,"backdrop");
}
function retryMarketScene() {
  if (failedScene && navigator.onLine) void paintMarketScene(failedScene,true);
}
window.addEventListener("online",retryMarketScene);
function renderCatalogue() {
  updateSearchClear();
  const activeLink = document.activeElement;
  const focusBeforeRender = list.contains(activeLink) && (activeLink.matches(".store-item") ? catalogueAnchor(activeLink) :
    activeLink.matches(".quick-compare") ? catalogueAnchor(activeLink.previousElementSibling,activeLink.dataset.sku) : null);
  const active = filters();
  const matches = searchEntries(products,active);
  const narrowed = Boolean(active.query.trim()) || restrictCatalogue(active);
  const recommendations = active.category === "家居收纳" ? storageOrder :
    active.category ? null : {wear:wearOrder,family:familyOrder}[department];
  const recommended = !narrowed ? shelfOrder : active.query.trim() ? null : recommendations;
  if (recommended && !sort.value) matches.sort((a,b) =>
    (recommended.get(a.item.id) ?? recommended.size) - (recommended.get(b.item.id) ?? recommended.size));
  sourceFilter.disabled = !active.sourced && !matches.some(({item}) => item.source_url);
  stockFilter.disabled = !active.inStock && !matches.some(({variants}) => variants.some(sku => sku.stock > 0));
  if (sort.value === "name") matches.sort((a,b) => chinese(a.item.name,b.item.name));
  if (sort.value === "options") matches.sort((a,b) =>
    b.variants.filter(item => item.stock > 0).length - a.variants.filter(item => item.stock > 0).length);
  if (sort.value === "price-up" || sort.value === "price-down") {
    const direction = sort.value === "price-up" ? 1 : -1;
    for (const entry of matches) entry.price = entryPrice(entry.variants);
    matches.sort((a,b) => (a.price.min === null) - (b.price.min === null) || direction * (a.price.min - b.price.min));
  }
  const pages = Math.max(1, Math.ceil(matches.length / pageSize));
  pageIndex = Math.min(pageIndex, pages - 1);
  const count = matches.reduce((sum, entry) => sum + entry.variants.length, 0);
  const status = get("store-count");
  status.parentElement.toggleAttribute("data-empty",!count);
  status.textContent = count ? `${matches.length} 款商品，${count} 个规格` : "没有符合条件的商品。";
  if (!count && (activeLink === sourceFilter || activeLink === stockFilter) && activeLink.disabled)
    status.focus({preventScroll:true});
  get("view-filter-results").textContent = count ? `查看 ${matches.length} 款商品` : "查看筛选结果";
  get("store-pagination").hidden = pages === 1;
  get("store-prev").disabled = pageIndex === 0;
  get("store-next").disabled = pageIndex + 1 === pages;
  get("store-page").textContent = count ? `${pageIndex + 1} / ${pages}` : "";
  const overview = !narrowed;
  get("browse").classList.toggle("market-home",overview);
  get("shop-collections").hidden = !overview;
  get("home-story").hidden = !overview;
  get("quick-scenes").hidden = !overview;
  list.dataset.view = catalogueView;
  const viewSwitch = document.querySelector(".view-switch");
  viewSwitch.hidden = !matches.length;
  for (const control of viewSwitch.querySelectorAll("button"))
    control.setAttribute("aria-pressed",String(control.dataset.view === catalogueView));
  const channel = browsingDepartment();
  for (const link of get("home-categories").children) {
    if (link.dataset.department === channel) link.setAttribute("aria-current","true");
    else link.removeAttribute("aria-current");
  }
  const leaf = active.category;
  const group = leaf ? departmentFor(leaf) : active.department;
  const scene = marketScene(leaf,group);
  paintLeaves(scene,channel);
  renderFilterSummary(channel);
  void paintMarketScene(scene);
  for (const control of get("store-departments").children)
    control.setAttribute("aria-pressed",String(control.dataset.department === channel));
  revealRailSelection(get("store-departments"),channel);
  revealRailSelection(get("leaf-navigation"),channel + ":" + active.category);
  revealRailSelection(get("brand-rail"),JSON.stringify(active));
  const empty = get("no-results");
  empty.replaceChildren();
  empty.hidden = Boolean(count);
  if (!count) {
    const refined = Boolean(active.brand || active.axis || active.price || active.sourced || active.inStock);
    const constrained = restrictCatalogue(active);
    const recovery = constrained && recoverEmptyResults(active);
    if (recovery) empty.append(recovery);
    if (refined) empty.append(button("清除条件，保留当前范围",clearRefinements,recovery ? "" : "primary"));
    if (active.query.trim() && constrained) empty.append(button("在全部商品中搜索",() => clearFilters(true),refined ? "" : "primary"));
    if (active.query.trim()) empty.append(button("修改关键词",() => {query.focus(); query.select();},constrained ? "" : "primary"));
    empty.append(button("恢复全部商品",() => clearFilters()));
  }
  const eagerCards = !location.hash.startsWith("#product/");
  list.replaceChildren(...matches.slice(pageIndex * pageSize, (pageIndex + 1) * pageSize).map(({item:product,variants},index) => {
    const link = node("a", "", "store-item");
    const matching = variants.find(item => item.stock > 0) || variants[0];
    const specific = specificMatch(product,variants,active);
    link.href = "#product/" + encodeURIComponent(specific ? matching.id : product.id);
    link.dataset.product = product.id;
    link.addEventListener("click", event => openCatalogueProduct(event,link));
    const media = node("div", "", "media");
    const picture = specific ? variantPicture(product,matching) : previewImage(product);
    if (picture) media.append(...photo(picture.url || picture,420,eagerCards && index < 8,picture.cover));
    else media.append(node("span","所选配色暂无实拍","photo-fallback"));
    const selectable = variants.filter(item => item.stock > 0).length;
    const meta = selectable ? `${selectable} 个可选规格` : "暂无可下单规格";
    const descriptor = node("div","","item-copy");
    const name = node("span",product.name,"item-name");
    name.title = product.name;
    const brandLine = node("span",displayBrand(product.brand) || displayCategory(product.category),"item-category");
    brandLine.title = brandLine.textContent;
    descriptor.append(brandLine,name);
    const drinkware = drinkwareSummary(product,matching);
    if (drinkware) descriptor.append(node("span",drinkware,"item-match"));
    if (specific) {
      const specs = Object.entries(matching.attributes).map(([axis,value]) =>
        optionAxisLabel(matching,axis) + " " +
        (packLabel(matching,axis) || displayAttribute(axis,value)));
      descriptor.append(node("span",specs.join(" / ") || "标准款","item-match"));
    }
    if (catalogueView === "list" && product.overview) descriptor.append(node("span",product.overview,"item-overview"));
    const bottom = node("span","","item-bottom");
    appendListingPrice(bottom,variants);
    bottom.append(node("span",meta,"item-meta"));
    descriptor.append(bottom);
    link.append(media,descriptor);
    const tile = node("article","","store-card");
    const compare = button("加入对比",() => {
      lastCompareCard = catalogueAnchor(link,matching.id);
      toggleCompare(product,matching);
    },"quick-compare");
    compare.dataset.sku = matching.id;
    compare.setAttribute("aria-label","对比 " + product.name + "，" + attributeText(matching));
    tile.append(link,compare);
    return tile;
  }));
  observeCataloguePhotos();
  if (focusBeforeRender) restoreCatalogueAnchor(focusBeforeRender);
  paintBench();
  return matches;
}
function specificMatch(item,variants,active) {
  return Boolean(active.option || active.option2 || active.price || variants.length !== item.variants.length);
}
function buildCollections() {
  const nav = get("shop-collections");
  for (const [text, name, sample] of [["厨房好物","厨具","RETAIL-ourplace-15555530686658"],
    ["桌面装备","电脑外设","RETAIL-keychron-8113885184089"],
    ["居家收纳","家居收纳","RETAIL-yamazaki-7763158171735"],
    ["书写文具","书写文具","RETAIL-blackwing-15524720542068"]]) {
    const product = products.find(item => item.id === sample && item.image)
      || products.find(item => item.category === name && item.image);
    if (!product) continue;
    const link = node("a","","collection-link");
    const dept = departmentFor(name);
    link.href = "?" + new URLSearchParams({dept,category:name});
    const media = node("span","","media");
    media.append(...photo(name === "厨具" ? "/store-mist-tea.webp" : previewImage(product),240));
    const copy = node("span","","collection-copy");
    copy.append(node("span",text,"collection-name"));
    link.setAttribute("aria-label",text);
    link.append(copy,media);
    link.addEventListener("click",event => {
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      chooseDepartment(dept,name);
      get("store-heading").focus();
      playMotion(get("store-heading"),"results");
    });
    nav.append(link);
  }
}
function buildHomeCategories(channelData) {
  const menu = get("home-categories");
  for (const {id,label} of channelData) {
    const link = node("a",label);
    link.prepend(optionPicture(channelPictures.get(id)));
    link.dataset.department = id;
    link.href = "/?" + new URLSearchParams({dept:id});
    link.addEventListener("click",event => {
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      browseCategory(id);
      get("store-heading").focus();
    });
    menu.append(link);
  }
}
function showDirectory() {
  const gallery = get("directory-content");
  const group = selected?.department ?? browsingDepartment();
  const leaf = selected?.category ?? category.value;
  for (const control of gallery.querySelectorAll("[data-category],[data-directory-department]")) {
    const current = control.dataset.category ? control.dataset.category === leaf :
      control.dataset.directoryDepartment === group;
    if (current) control.setAttribute("aria-current","true");
    else control.removeAttribute("aria-current");
  }
  get("category-directory").showModal();
}
function openCategory(id,leaf) {
  get("category-directory").close();
  const fromDetail = Boolean(selected);
  if (fromDetail) {
    const url = new URL(location.href);
    url.hash = "";
    window.history.pushState(null,"",url);
    route();
  }
  if (fromDetail) chooseDepartment(id,leaf,false);
  else browseCategory(id,leaf);
  get("store-heading").focus();
}
function buildDirectory(channelData) {
  const gallery = get("directory-content");
  const search = get("directory-query");
  const status = get("directory-status");
  const clear = get("clear-directory-query");
  for (const group of channelData) {
    const totals = counted(group.items,"category");
    const keys = [...totals].sort(([a,ac],[b,bc]) => bc-ac || chinese(a,b));
    channelGroups.set(group.id,keys);
    const section = node("section","","directory-group");
    const heading = node("h3");
    const channel = button("",() => openCategory(group.id,""),"directory-channel");
    channel.dataset.directoryDepartment = group.id;
    const scene = group.id === "wear" ? {source:"/store-mist-desk.webp"} : marketScene("",group.id);
    if (scene?.source) {
      const image = node("img");
      image.alt = "";
      image.loading = "lazy";
      image.decoding = "async";
      image.src = scene.source;
      channel.append(image);
    }
    channel.append(node("span",group.label,"directory-name"));
    const arrow = node("span","›","directory-arrow");
    arrow.setAttribute("aria-hidden","true");
    channel.append(arrow);
    heading.append(channel);
    section.append(heading);
    const renderSubdivisions = groupKeys => {
      const row = node("div","","directory-links");
      for (const [leaf,count] of groupKeys) {
        const control = button("",() => openCategory(group.id,leaf));
        control.dataset.category = leaf;
        control.append(node("span",displayCategory(leaf)),node("span"," " + count,"directory-count"));
        row.append(control);
      }
      return row;
    };
    section.append(renderSubdivisions(keys.slice(0,8)));
    if (keys.length > 8) {
      const extra = node("details","","directory-more");
      extra.append(node("summary","其余 " + (keys.length - 8) + " 个类目"),renderSubdivisions(keys.slice(8)));
      section.append(extra);
    }
    gallery.append(section);
  }
  const searchGroups = [...gallery.children].map((section,index) => ({
    section,
    name:categoryQueryKey(channelData[index].label),
    extra:section.querySelector(".directory-more"),
    entries:[...section.querySelectorAll("[data-category]")].map(control => ({
      control,
      terms:categorySearchNames(control.dataset.category).map(categoryQueryKey)
    }))
  }));
  function applyDirectorySearch() {
    const term = categoryQueryKey(search.value);
    let matches = 0;
    for (const {section,name,extra,entries} of searchGroups) {
      const wholeGroup = name.includes(term);
      let groupMatches = 0;
      for (const {control,terms} of entries) {
        control.hidden = !(wholeGroup || terms.some(value => value.includes(term)));
        groupMatches += Number(!control.hidden);
      }
      section.hidden = !groupMatches;
      matches += groupMatches;
      if (extra) {
        extra.hidden = !extra.querySelector("[data-category]:not([hidden])");
        extra.open = Boolean(term) && !extra.hidden;
      }
    }
    const emptyQuery = !search.value;
    clear.hidden = emptyQuery;
    status.parentElement.hidden = emptyQuery;
    status.textContent = !term ? "" : matches ? `找到 ${matches} 个类目` : "没有相符的类目，请换个关键词。";
    gallery.scrollTop = 0;
  }
  let composing = false;
  search.oninput = event => { if (!event.isComposing && !composing) applyDirectorySearch(); };
  search.addEventListener("compositionstart",() => { composing = true; });
  search.addEventListener("compositionend",() => {
    composing = false;
    applyDirectorySearch();
  });
  search.form.addEventListener("submit",event => {
    event.preventDefault();
    if (composing || !categoryQueryKey(search.value)) return;
    applyDirectorySearch();
    const visible = gallery.querySelectorAll("[data-category]:not([hidden])");
    if (visible.length === 1) visible[0].click();
    else visible[0]?.focus();
  });
  clear.onclick = () => {
    search.value = "";
    applyDirectorySearch();
    search.focus();
  };
  get("open-directory").disabled = false;
}
const stories = [
  {title:"日常通勤",button:"浏览斜挎包",label:"通勤",photo:"/store-mist-desk.webp",dept:"wear",leaf:"斜挎包"},
  {title:"茶席与厨房",button:"浏览厨房器具",label:"餐厨",photo:"/store-mist-tea.webp",dept:"home",leaf:"厨具"},
  {title:"日常收纳",button:"浏览收纳用具",label:"收纳",photo:"/store-mist-shelf.webp",dept:"home",leaf:"家居收纳"}
];
function setSceneLink(link,story) {
  link.href = "?" + new URLSearchParams({dept:story.dept,category:story.leaf});
  link.onclick = event => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    chooseDepartment(story.dept,story.leaf);
    get("store-heading").focus();
  };
}
function buildQuickScenes() {
  const links = stories.map(story => {
    const link = node("a");
    const image = node("img");
    image.alt = "";
    image.loading = "lazy";
    image.decoding = "async";
    image.src = story.photo;
    link.append(image,node("span",story.label));
    link.setAttribute("aria-label",story.button);
    setSceneLink(link,story);
    return link;
  });
  get("quick-scenes").replaceChildren(...links);
}
function activateStory(index, animated = true) {
  const story = stories[index];
  if (!story) return;
  const link = get("shop-story");
  get("story-heading").textContent = story.title;
  link.textContent = story.button;
  setSceneLink(link,story);
  const photos = [...document.querySelectorAll(".story-photos img")];
  for (const [i,photo] of photos.entries())
    photo.hidden = i !== index;
  for (const control of document.querySelectorAll("[data-story]"))
    control.setAttribute("aria-pressed",String(Number(control.dataset.story) === index));
  if (animated) {
    const photo = photos[index];
    void photo.decode().then(() => { if (!photo.hidden) playMotion(photo,"photo"); },() => {});
  }
}
function renderRelated() {
  const list = get("related-list");
  const focused = list.contains(document.activeElement) ? document.activeElement.closest("a") : null;
  const peers = products.filter(item => item !== selected && item.category === selected.category && item.inStock);
  const preferred = peers.filter(item => selected.brand && item.brand === selected.brand);
  const related = [...new Set([...preferred,...peers])].slice(0,4);
  const links = related.map(item => {
    const li = node("li");
    const a = node("a","", "store-item");
    a.href = "#product/" + encodeURIComponent(item.id);
    const image = node("span","","media");
    image.append(...photo(previewImage(item),300));
    const copy = node("span","","related-copy");
    copy.append(node("span",item.name,"item-name"));
    appendListingPrice(copy,item.variants);
    a.append(image,copy);
    li.append(a);
    return li;
  });
  list.replaceChildren(...links);
  get("related-products").hidden = !links.length;
  get("product-sections").querySelector('[data-section="related-heading"]').hidden = !links.length;
  if (focused) (Array.from(list.querySelectorAll("a")).find(link => link.hash === focused.hash) ||
    list.querySelector("a") || get("product-category-link")).focus({preventScroll:true});
}
function resetConsultation(keepDraft = false) {
  if (!keepDraft) get("product-question-input").value = "";
  clearRequests();
  history = [];
  historyTruncated = false;
  confirmation = null;
  catalogueContext = null;
  consultSource = null;
  consultProof = null;
  consultMarker = window.ShopFAQAccount.marker();
  consultRevision = undefined;
  get("consult-question-record").hidden = true;
  get("consult-question-text").textContent = "";
}
function readConsultations() {
  try {
    const saved = JSON.parse(sessionStorage.getItem(storefrontConsultationKey));
    if (saved?.marker === consultMarker && Array.isArray(saved.entries)) return new Map(saved.entries);
  } catch {}
  return new Map();
}
function saveConsultations(entries) {
  try {
    sessionStorage.setItem(storefrontConsultationKey,JSON.stringify({marker:consultMarker,entries:[...entries].slice(-24)}));
  } catch {}
}
function consultationScopeKey() { return `${variant.id}:${chosenQuantity}`; }
function rememberConsultation() {
  if (consultMarker !== window.ShopFAQAccount.marker()) return;
  const key = consultationScopeKey();
  const entries = readConsultations();
  entries.delete(key);
  consultRevision = crypto.randomUUID();
  entries.set(key,{
    history,historyTruncated,confirmation,catalogueContext,consultProof,consultRevision
  });
  saveConsultations(entries);
}
function forgetConsultation() {
  const entries = readConsultations();
  if (entries.delete(consultationScopeKey())) saveConsultations(entries);
}
function restoreConsultation(previous = readConsultations().get(consultationScopeKey())) {
  if (selected.category === "药品标签") return;
  if (!previous) return;
  ({history,historyTruncated,confirmation,catalogueContext,consultProof,consultRevision} = previous);
  if (history.length) {
    get("consult-record-label").textContent = "上次问题";
    get("consult-question-text").textContent = history.at(-1);
    get("consult-question-record").hidden = false;
  }
  restoreConsultProof();
}
function restoreConsultProof() {
  const previous = consultProof;
  if (!previous || !consultableFields().includes(previous.field)) return;
  consultSource = previous.source;
  get("consult-record-label").textContent = "上次核对";
  const reopen = button(previous.field,event => void readField(previous.field,event.currentTarget));
  reopen.setAttribute("aria-label","查看上次核对的" + previous.field);
  get("consult-question-text").replaceChildren(reopen);
  get("consult-question-record").hidden = false;
  renderFields([previous.field]);
}
function clearProofs() {
  for (const {controller,slot} of proofRequests.values()) {
    controller.abort();
    slot.remove();
  }
  proofRequests.clear();
  answer.hidden = true;
  updateProofSelection();
}
function clearRequests() {
  cancelModelWait();
  searchRequest?.controller.abort();
  searchRequest = null;
  retryQuestion = undefined;
  syncConsultActions();
  removeProductCheck?.();
  removeProductCheck = undefined;
  clearProofs();
  status.textContent = "";
  const retry = get("retry-consult");
  retry.onclick = null;
  get("question-order-link")?.remove();
  get("variant-confirmation")?.remove();
  get("source-choices")?.remove();
  get("consult-history-choices")?.remove();
  get("consult-question-parts")?.remove();
  get("consult-full-question")?.remove();
  get("consult-recovered-question")?.remove();
  get("consult-buying-facts")?.remove();
  get("consult-stock-options")?.remove();
  get("consult-offer-switch")?.remove();
  get("consult-offer-compare")?.remove();
  get("consult-question-text").parentElement.hidden = false;
}
function catalogueScope() { return location.pathname + location.search; }

function catalogueAnchor(link, compareSku) {
  return {scope:catalogueScope(),product:link.dataset.product,top:link.getBoundingClientRect().top,scroll:window.scrollY,compareSku};
}

function openCatalogueProduct(event, link) {
  if (!normalLinkClick(event)) return;
  event.preventDefault();
  openCatalogueDetail(link.href,catalogueAnchor(link));
}

function openCatalogueDetail(href,anchor) {
  window.history.replaceState({...window.history.state,catalogueResume:anchor},"",location.href);
  window.history.pushState({catalogueOrigin:anchor,directFromCatalogue:true},"",href);
  route();
}

function leaveForComparison(event) {
  if (!normalLinkClick(event)) return;
  if (selected) {
    const source = shopRoute(new URL(event.currentTarget.href).searchParams.get("shop"));
    if (source) {
      const state = window.history.state;
      saveCompareReturn({scope:relativeRoute(source),sku:variant.id,
        catalogueOrigin:state?.catalogueOrigin || catalogueOrigin,
        fromConsult:event.currentTarget.id === "consult-offer-compare"});
    }
    return;
  }
  const scope = catalogueScope();
  const current = lastCompareCard?.scope === scope &&
    list.querySelector(`.quick-compare[data-sku="${CSS.escape(lastCompareCard.compareSku)}"]`);
  const visible = element => {
    const rect = element.getBoundingClientRect();
    return rect.bottom > 0 && rect.top < innerHeight;
  };
  const preferred = current && visible(current);
  const link = event.currentTarget.id === "shop-compare-link" ? null :
    preferred ? current.previousElementSibling : [...list.querySelectorAll(".store-item")].find(visible);
  const resume = link && catalogueAnchor(link,preferred ? current.dataset.sku : undefined);
  saveCompareReturn(resume);
  if (resume) window.history.replaceState({...window.history.state,catalogueResume:resume},"",location.href);
}

function consumeComparisonReturn(scope) {
  const anchor = readCompareReturn();
  if (!anchor?.returning || anchor.scope !== scope) return null;
  saveCompareReturn(null);
  return anchor;
}

function restoreCatalogueAnchor(anchor) {
  if (anchor.search) {
    query.focus({preventScroll:true});
    window.scrollTo(0,anchor.scroll);
    return;
  }
  const link = anchor.pagination ? get(anchor.pagination) :
    list.querySelector('[data-product="' + CSS.escape(anchor.product) + '"]');
  if (link) {
    const control = link.nextElementSibling;
    (anchor.compareSku && control?.dataset.sku === anchor.compareSku ? control : link).focus({preventScroll:true});
    window.scrollTo(0,window.scrollY + link.getBoundingClientRect().top - anchor.top);
  } else {
    get("store-heading").focus({preventScroll:true});
    window.scrollTo(0,anchor.scroll);
  }
}

function scheduleCatalogueRestore(anchor) {
  if (anchor?.scope !== catalogueScope()) return false;
  const address = location.href;
  requestAnimationFrame(() => {
    if (!selected && location.href === address) restoreCatalogueAnchor(anchor);
  });
  return true;
}

function route() {
  cancelSearchUpdate();
  renderedHash = location.hash;
  let id = "";
  let parameters = new URLSearchParams();
  if (location.hash.startsWith("#product/")) {
    try {
      const [rawId, queryString] = location.hash.slice(9).split("?",2);
      id = decodeURIComponent(rawId);
      parameters = new URLSearchParams(queryString);
    } catch {}
  }
  const previous = selected;
  selected = products.find(product => product.id === id || product.variants.some(item => item.id === id));
  get("browse").hidden = Boolean(selected);
  get("selected-product").hidden = !selected;
  get("catalogue-product-unavailable").hidden = Boolean(selected) || !location.hash.startsWith("#product/");
  saved?.detail(selected);
  if (!selected) {
    if (photoDialog.open) photoDialog.close();
    if (previous) {
      query.value = (new URLSearchParams(location.search).get("q") || "").slice(0,120);
      updateSearchClear();
      closeSuggestions();
    }
    ++galleryRequest;
    resetPurchaseFeedback();
    resetConsultation();
    refreshComparisonLinks();
    const returned = consumeComparisonReturn(catalogueScope());
    if (returned) {
      window.history.replaceState({...window.history.state,catalogueResume:returned},"",location.href);
    }
    const anchor = returned || window.history.state?.catalogueResume || (previous ? catalogueOrigin : null);
    if (scheduleCatalogueRestore(anchor)) {
      if (anchor.compareSku) lastCompareCard = anchor;
    } else if (previous) get("store-heading").focus();
    catalogueOrigin = undefined;
    return;
  }
  if (window.history.state?.catalogueOrigin) catalogueOrigin = window.history.state.catalogueOrigin;
  else if (previous && catalogueOrigin?.scope === catalogueScope()) {
    window.history.replaceState({...window.history.state,catalogueOrigin},"",location.href);
  } else catalogueOrigin = undefined;
  get("selected-title").textContent = selected.name;
  get("selected-category").textContent = [displayCategory(selected.category), displayBrand(selected.brand)].filter(Boolean).join(" / ");
  const categoryLink = get("product-category-link");
  categoryLink.textContent = displayCategory(selected.category);
  const categoryParams = new URLSearchParams({dept:selected.department,category:selected.category});
  if (catalogueView === "list") categoryParams.set("view","list");
  categoryLink.href = "/?" + categoryParams;
  get("browse-related").href = categoryLink.href;
  get("original-title").hidden = !selected.original_name;
  get("original-title").querySelector("p").textContent = selected.original_name || "";
  const medical = selected.category === "药品标签";
  get("product-question").hidden = medical;
  get("medicine-note").hidden = !medical;
  const initial = selected.variants.find(item => item.id === id) ||
    selected.variants.find(item => item.stock > 0) || selected.variants[0];
  const routeScope = relativeRoute(new URL(location.href));
  const returnVisit = consumeComparisonReturn(routeScope) || consumeOrderVisit(routeScope);
  const resumed = returnVisit?.sku === initial.id ? returnVisit : null;
  const requestedQuantity = parameters.get("quantity");
  chosenQuantity = Math.trunc(Number(requestedQuantity)) || 1;
  get("variant-combinations").open = false;
  const draftKey = window.history.state?.consultDraftKey;
  const draft = consultDrafts.get(draftKey);
  const keepDraft = !draftKey && previous === selected && questionInput.value.trim() !== searchRequest?.question;
  if (draft?.product === selected.id) questionInput.value = draft.text;
  else if (!keepDraft) questionInput.value = "";
  selectVariant(initial, true);
  if (requestedQuantity !== null && Number(requestedQuantity) !== chosenQuantity) saveVariantRoute();
  if (resumed) {
    if (resumed.consultMarker === consultMarker && typeof resumed.variantDraft === "string") {
      questionInput.value = resumed.variantDraft;
      syncConsultActions();
    }
    const state = {...window.history.state};
    if (resumed.catalogueOrigin?.scope === catalogueScope()) {
      catalogueOrigin = resumed.catalogueOrigin;
      state.catalogueOrigin = catalogueOrigin;
    }
    window.history.replaceState(state,"",location.href);
  }
  restoreConsultation();
  void refreshAvailability(selected.variants.map(line => line.id)).catch(() => {});
  renderRelated();
  const fromOrders = consumeOrderConsultReturn();
  if (parameters.get("section") === "description") get("description-title").focus();
  else if ((resumed?.fromConsult || fromOrders || parameters.get("consult") === "1") && !medical) get("consult-title").focus();
  else {
    get("selected-title").focus({preventScroll:true});
    window.scrollTo(0, 0);
  }
}
async function refreshAvailability(ids) {
  const unique = [...new Set(ids)].filter(id => variantIndex.has(id));
  if (!unique.length || !allowOrder) return false;
  const version = ++stockRequest;
  for (const id of unique) stockSequence.set(id,version);
  const batches = [];
  for (let i = 0; i < unique.length; i += 100)
    batches.push(request("/api/store/availability",{ids:unique.slice(i,i+100)}));
  const replies = await Promise.all(batches);
  const touched = applyAvailabilityUpdates(replies.flatMap(({stock}) => Object.entries(stock)),version);
  if (selected && touched.has(selected)) {
    renderOptions(true);
    changeQuantity(chosenQuantity);
  }
  return touched.size > 0;
}
function applyAvailabilityUpdates(entries,version) {
  const touched = new Set();
  for (const [id,stock] of entries) {
    if (stockSequence.get(id) !== version) continue;
    const match = variantIndex.get(id);
    if (!match || match.variant.stock === stock) continue;
    match.variant.stock = stock;
    touched.add(match.product);
  }
  for (const product of touched) product.inStock = product.variants.filter(item => item.stock > 0).length;
  if (touched.size) {
    updateFacets();
    renderCatalogue();
    if (selected && [...touched].some(product => product !== selected && product.category === selected.category)) renderRelated();
  }
  return touched;
}
function selectVariant(next, keepDraft = false) {
  resetPurchaseFeedback();
  variant = next;
  questionInput.placeholder = questionPlaceholder(selected,variant);
  saved?.detail(selected,variant);
  chosenQuantity = variant.stock ? Math.max(1, Math.min(chosenQuantity, variant.stock)) : 0;
  resetConsultation(keepDraft);
  renderOptions();
  renderQuantity();
  get("consult-change-variant").hidden = selected.variants.length < 2;
  renderFields();
  const image = variant.image || selected.image;
  renderGallery(image);
  renderDescription();
  get("product-photo").closest(".product-layout").classList.toggle("no-photo", !image);
  refreshComparisonLinks();
}
function renderGallery(image) {
  const gallery = get("photo-gallery");
  const layout = gallery.closest(".gallery-body");
  const frame = get("product-photo");
  const positionLabel = get("gallery-position");
  const product = selected;
  const chosen = variant;
  const colour = chosen.attributes["颜色"];
  const missingColourPhoto = Boolean(product.source_url && !chosen.image && colour && product.variants.some(offer =>
    offer.attributes["颜色"] && offer.attributes["颜色"] !== colour));
  const pendant = product.category === "吊灯";
  const wallLight = product.category === "壁灯";
  const artVariants = product.category === "绘画文具" && product.variants.length > 1;
  const sharedArtPhoto = artVariants && chosen.image && product.variants.some(offer =>
    offer.id !== chosen.id && offer.image === chosen.image);
  const sharedMountPhoto = wallLight && chosen.image && product.variants.some(offer => offer.image === chosen.image &&
    ["型号","壁挂配件"].some(axis => offer.attributes[axis] !== chosen.attributes[axis]));
  const missingPendantPhoto = pendant && Boolean(product.source_url) && !chosen.image;
  const currentSelection = () => selected === product && variant === chosen;
  if (photoDialog.open) photoDialog.close();
  gallery.replaceChildren();
  frame.replaceChildren();
  get("photo-caption").textContent = "";
  positionLabel.textContent = "";
  positionLabel.hidden = true;
  const paths = new Set();
  const otherVariantImages = pendant || wallLight || artVariants ? new Set(product.variants.map(offer=>offer.image).filter(url=>url && url!==image)) : null;
  // Eagle Creek puts the colour number after its six-digit product code in each alternate angle.
  const eagleColour = url => /\/EC\d{6}[_-]?(\d{3})(?:[_-]|\.)/i.exec(url || "")?.[1];
  const travelColour = product.brand === "Eagle Creek" && colour && eagleColour(chosen.image);
  const photos = product.gallery.filter(url=>!otherVariantImages?.has(url) &&
    (!travelColour || eagleColour(url) === travelColour));
  const available = image ? [image,...photos].filter(url => {
    const path = galleryImage(product,url);
    if (!path || paths.has(path)) return false;
    paths.add(path);
    return true;
  }) : [];
  let imageIndex = 0;
  const multiple = available.length > 1;
  openPhoto.hidden = true;
  gallery.hidden = true;
  get("gallery-controls").hidden = get("photo-dialog-nav").hidden = !multiple;
  frame.toggleAttribute("data-swipe-gallery",multiple);
  layout.classList.remove("has-thumbnails");
  const revealThumbnail = async (thumbnail,picture) => {
    if (!await photoReady(picture) || !currentSelection() || !thumbnail.isConnected) return;
    thumbnail.hidden = false;
    const showStrip = gallery.querySelectorAll("button:not([hidden])").length > 1;
    gallery.hidden = !showStrip;
    layout.classList.toggle("has-thumbnails",showStrip);
  };
  const move = offset => {
    if (!multiple || !currentSelection()) return;
    const next = (imageIndex + offset + available.length) % available.length;
    void display(available[next],next);
  };
  navigatePhoto = move;
  get("gallery-prev").onclick = () => move(-1);
  get("gallery-next").onclick = () => move(1);
  const display = async (url, index) => {
    if (!currentSelection()) return;
    imageIndex = index;
    const ticket = ++galleryRequest;
    const currentImage = () => currentSelection() && ticket === galleryRequest;
    const cover = previewImage(product);
    let contents = photo(galleryImage(product,url),900,true,cover);
    const requestedImage = contents[1];
    const caption = get("photo-caption");
    const loading = get("gallery-loading");
    const modalStatus = get("photo-dialog-status");
    const replacing = Boolean(frame.querySelector("img:not([hidden])")?.naturalWidth);
    if (!replacing) frame.replaceChildren(...contents);
    const pending = requestedImage && !requestedImage.naturalWidth;
    const progress = multiple ? `正在加载第 ${index + 1} 张商品图` : "正在加载商品图";
    loading.textContent = progress;
    loading.hidden = !pending;
    loading.toggleAttribute("data-initial",!replacing);
    if (pending && !replacing) contents[0].textContent = "";
    openPhoto.disabled = Boolean(pending);
    if (photoDialog.open) modalStatus.textContent = pending ? progress : "";
    let loaded = await photoReady(requestedImage,7000);
    if (!currentImage()) return;
    if (!loaded && requestedImage && !requestedImage.hidden) {
      const attempted = requestedImage.src;
      requestedImage.removeAttribute("src");
      if (cover && attempted !== new URL(cover,location.origin).href) {
        contents = photo(cover,900,true);
        loaded = await photoReady(contents[1],2500);
        if (!currentImage()) return;
      }
      if (!loaded) {
        contents[1]?.removeAttribute("src");
        contents = [node("span","商品图暂不可用","photo-fallback")];
      }
    }
    const imageElement = contents[1];
    if (!frame.contains(contents[0])) frame.replaceChildren(...contents);
    loading.hidden = true;
    openPhoto.disabled = false;
    openPhoto.hidden = !loaded;
    const fallback = loaded && product.source_url && url !== product.cover_source && url !== product.image && cover &&
      imageElement.currentSrc === new URL(cover,location.origin).href;
    caption.textContent = !loaded ? "" : fallback ? (index === 0 && chosen.image && chosen.image !== product.image ?
      "所选规格图暂不可用，显示商品主图" : "该角度暂不可用，显示同款主图") :
      product.photoCaptions?.[url] ? product.photoCaptions[url] : !product.source_url ? "商品示意图" : index > 0 ? (travelColour ? "所选配色细节图" : "品牌商品图，部分规格共用") :
        sharedMountPhoto ? "品牌商品图，安装版本共用外观图" :
        sharedArtPhoto ? "品牌共用商品图，请按所选规格核对配色" :
        missingPendantPhoto ? "品牌商品主图，所选规格暂无独立图" :
        missingColourPhoto ? "通用主图，所选配色暂无专属图" :
        (chosen.image && chosen.image !== product.image ? "所选规格商品图" : "品牌主图");
    const position = `${index+1} / ${available.length}`;
    const renderLarge = () => {
      get("photo-dialog-position").textContent = position;
      modalStatus.textContent = caption.textContent;
      showLargePicture(product,loaded ? imageElement : null,fallback ? null : galleryImage(product,url,true));
    };
    if (loaded) {
      openPhoto.onclick = () => {
        if (!currentImage()) return;
        get("photo-dialog-title").textContent = product.name;
        renderLarge();
        openPhoto.focus({preventScroll:true});
        photoDialog.showModal();
      };
      playMotion(imageElement,"photo");
    }
    if (photoDialog.open) renderLarge();
    for (const [i, thumbnail] of [...gallery.children].entries())
      thumbnail.setAttribute("aria-pressed",String(i === index));
    const current = gallery.children[index];
    if (current?.hidden && loaded && !fallback && current.querySelector("img")?.hidden) {
      const preview = imageElement.cloneNode();
      current.replaceChildren(preview);
      void revealThumbnail(current,preview);
    }
    if (current && !current.hidden) {
      const strip = gallery.getBoundingClientRect(), thumb = current.getBoundingClientRect();
      gallery.scrollBy(Math.max(0,thumb.right - strip.right) + Math.min(0,thumb.left - strip.left),
        Math.max(0,thumb.bottom - strip.bottom) + Math.min(0,thumb.top - strip.top));
    }
    positionLabel.textContent = position;
    positionLabel.hidden = !multiple;
  };
  display(image,0);
  if (available.length > 1) for (const [index,url] of available.entries()) {
    const thumbnail = button("", () => display(url,index));
    thumbnail.hidden = true;
    thumbnail.setAttribute("aria-label","查看商品图 " + (index + 1));
    const contents = photo(galleryImage(product,url),120,true);
    thumbnail.append(...contents);
    gallery.append(thumbnail);
    void revealThumbnail(thumbnail,contents[1]);
  }
}
function photoReady(image,timeout=0) {
  if (!image || image.hidden) return Promise.resolve(false);
  if (image.complete && image.naturalWidth) return Promise.resolve(true);
  return new Promise(resolve => {
    function finish(loaded) {
      window.clearTimeout(deadline);
      image.removeEventListener("load",load);
      image.removeEventListener("error",error);
      resolve(loaded);
    }
    const load = () => finish(true);
    const error = () => { if (image.hidden) finish(false); };
    const deadline = timeout ? window.setTimeout(() => finish(false),timeout) : 0;
    image.addEventListener("load",load);
    image.addEventListener("error",error);
  });
}
const largePhoto = get("product-photo-large");
const zoomPhoto = get("product-photo-zoom");
const zoomScale = 2;
let photoX = 0, photoY = 0;
let photoDrag;
let navigatePhoto;
let largePictureVersion = 0;
let modalPreview;

function positionPhoto(x,y) {
  const image = largePhoto.querySelector("img");
  if (!image?.naturalWidth) return;
  const {clientWidth:width,clientHeight:height} = largePhoto;
  const fit = Math.min(width / image.naturalWidth, height / image.naturalHeight);
  const maxX = Math.max(0, (zoomScale * image.naturalWidth * fit - width) / 2);
  const maxY = Math.max(0, (zoomScale * image.naturalHeight * fit - height) / 2);
  photoX = Math.max(-maxX, Math.min(maxX,x));
  photoY = Math.max(-maxY, Math.min(maxY,y));
  image.style.transform = `translate3d(${photoX}px,${photoY}px,0) scale(${zoomScale})`;
}
function resetPhotoZoom() {
  photoDrag = undefined;
  photoX = photoY = 0;
  for (const key of ["data-dragging","data-animate-zoom","data-zoomed","tabindex"]) largePhoto.removeAttribute(key);
  largePhoto.setAttribute("aria-label","商品大图");
  zoomPhoto.setAttribute("aria-pressed","false");
  zoomPhoto.textContent = "放大细节";
}
function restoreGalleryPicture() {
  if (!modalPreview) return;
  const {image,placeholder} = modalPreview;
  if (placeholder.isConnected) {
    image.alt = "";
    image.style.transform = "";
    placeholder.replaceWith(image);
  }
  modalPreview = undefined;
}
function showLargePicture(product,current,original) {
  const version = ++largePictureVersion;
  resetPhotoZoom();
  restoreGalleryPicture();
  zoomPhoto.hidden = !current;
  if (!current) {
    largePhoto.replaceChildren(node("span","这张商品图暂不可用","photo-fallback"));
    return;
  }
  const placeholder = current.cloneNode();
  current.replaceWith(placeholder);
  modalPreview = {image:current,placeholder};
  current.alt = product.name;
  largePhoto.replaceChildren(current);
  if (!original) return;
  const [,image] = photo(original,1600,true,current.currentSrc);
  if (image.src === current.currentSrc) return;
  image.alt = product.name;
  void photoReady(image).then(loaded => {
    if (!loaded || version !== largePictureVersion || !photoDialog.open) return;
    restoreGalleryPicture();
    largePhoto.replaceChildren(image);
    largePhoto.removeAttribute("data-animate-zoom");
    if (largePhoto.hasAttribute("data-zoomed")) positionPhoto(photoX,photoY);
  });
}
zoomPhoto.onclick = event => {
  const pressed = zoomPhoto.getAttribute("aria-pressed") !== "true";
  zoomPhoto.setAttribute("aria-pressed",String(pressed));
  zoomPhoto.textContent = pressed ? "还原大小" : "放大细节";
  largePhoto.toggleAttribute("data-animate-zoom",Boolean(event.detail));
  largePhoto.toggleAttribute("data-zoomed",pressed);
  largePhoto.setAttribute("aria-label",pressed ? "放大商品图，可拖动或按方向键移动" : "商品大图");
  largePhoto.tabIndex = pressed ? 0 : -1;
  if (pressed) {
    positionPhoto(0,0);
    if (!event.detail) largePhoto.focus({preventScroll:true});
  } else largePhoto.querySelector("img").style.transform = "";
};
largePhoto.addEventListener("pointerdown", event => {
  if (!largePhoto.hasAttribute("data-zoomed") || event.button !== 0 || photoDrag) return;
  photoDrag = {id:event.pointerId,x:event.clientX-photoX,y:event.clientY-photoY};
  largePhoto.setPointerCapture(event.pointerId);
  largePhoto.setAttribute("data-dragging","");
  largePhoto.removeAttribute("data-animate-zoom");
});
largePhoto.addEventListener("pointermove", event => {
  if (photoDrag?.id === event.pointerId) positionPhoto(event.clientX-photoDrag.x,event.clientY-photoDrag.y);
});
largePhoto.addEventListener("lostpointercapture", event => {
  if (photoDrag?.id !== event.pointerId) return;
  photoDrag = undefined;
  largePhoto.removeAttribute("data-dragging");
});
largePhoto.addEventListener("keydown", event => {
  const moves = {ArrowLeft:[34,0],ArrowRight:[-34,0],ArrowUp:[0,34],ArrowDown:[0,-34]};
  const move = moves[event.key];
  if (!move || !largePhoto.hasAttribute("data-zoomed")) return;
  event.preventDefault();
  largePhoto.removeAttribute("data-animate-zoom");
  positionPhoto(photoX+move[0],photoY+move[1]);
});
function bindGallerySwipe(element, active) {
  let start;
  element.addEventListener("pointerdown",event => {
    if (!event.isPrimary || !["touch","pen"].includes(event.pointerType) || !active()) return;
    start = {id:event.pointerId,x:event.clientX,y:event.clientY};
    element.setPointerCapture(event.pointerId);
  });
  element.addEventListener("pointerup",event => {
    if (start?.id !== event.pointerId) return;
    const x = event.clientX - start.x, y = event.clientY - start.y;
    start = undefined;
    if (active() && Math.abs(x) >= 48 && Math.abs(x) > Math.abs(y)*1.35) navigatePhoto?.(x < 0 ? 1 : -1);
  });
  element.addEventListener("lostpointercapture",() => { start = undefined; });
}
const galleryPicture = get("product-photo");
bindGallerySwipe(galleryPicture,() => galleryPicture.hasAttribute("data-swipe-gallery"));
bindGallerySwipe(largePhoto,() => !get("photo-dialog-nav").hidden && !largePhoto.hasAttribute("data-zoomed"));
get("photo-dialog-prev").onclick = () => navigatePhoto?.(-1);
get("photo-dialog-next").onclick = () => navigatePhoto?.(1);
photoDialog.addEventListener("keydown",event => {
  if (event.defaultPrevented || get("photo-dialog-nav").hidden || largePhoto.hasAttribute("data-zoomed")) return;
  if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
  event.preventDefault();
  navigatePhoto?.(event.key === "ArrowLeft" ? -1 : 1);
});
if (window.ResizeObserver) new ResizeObserver(() => {
  if (photoDialog.open && largePhoto.hasAttribute("data-zoomed")) positionPhoto(photoX,photoY);
}).observe(largePhoto);
photoDialog.addEventListener("close", () => {
  if (photoDialog.open) return;
  largePictureVersion++;
  resetPhotoZoom();
  restoreGalleryPicture();
  largePhoto.replaceChildren();
  if (selected && !openPhoto.hidden && openPhoto.disabled) get("gallery-next").focus({preventScroll:true});
});
function renderDescription() {
  const facts = get("product-specs");
  const record = productSource(selected,variant);
  const source = get("product-source");
  source.hidden = !record.url;
  if (record.url) source.href = record.url;
  else source.removeAttribute("href");
  get("archived-source-note").hidden = !record.archived;
  const keyFacts = get("product-key-facts");
  const coreDetails = wallLightDisplayDetails(selected,variant,peripheralDisplayDetails(selected,variant,drinkwareDisplayDetails(selected,variant)));
  const entries = Object.entries(brandSheetDisplayDetails(selected,coreDetails));
  get("product-overview").textContent = selected.overview || (selected.source_url ?
    "本页规格来自品牌公开商品资料。" : "本页规格来自商品样例。");
  get("product-origin").textContent = record.archived ? "商城留存资料" : record.url ? "品牌资料" : "商品样例";
  get("description-scope").textContent = "当前规格 · " + attributeText(variant);
  const preferred = /内含物品|材质|成分|版型|克重|安装方式|灯罩直径|净含量|单罐标示重量|每份罐数|风味|容量|尺寸|总长|长度|宽度|高度|电脑舱|包装|套装|件数|适用|接口|电压|功率|配置/;
  const pairs = entries.filter(([name,values]) => (preferred.test(name) || (["绘画文具","书写文具"].includes(selected.category) && Object.hasOwn(brandSheetFacts(selected) || {},name))) && name !== "外部尺寸" && !Object.hasOwn(variant.attributes,name) && values.length === 1).slice(0,3);
  const pairText = ([name,values]) => {
    const label = values.length===1 && packLabel(variant,name);
    const value = node("dd",label || (values.length > 1 ? "资料记载不同，可咨询核对" : values.length ? valueText(values[0],name) : "未提供"));
    if (name === "外部尺寸") groupDimensionLines(value);
    return [node("dt",label && name==="尺寸" ? "包装规格" : name),value];
  };
  keyFacts.replaceChildren(...pairs.map(entry => {
    const group = node("div");
    group.append(...pairText(entry));
    return group;
  }));
  keyFacts.hidden = !pairs.length;
  facts.replaceChildren(...entries.flatMap(pairText));
}
function renderOptions(preserveFocus = false) {
  const active = document.activeElement;
  const focused = preserveFocus && options.contains(active) ? active.dataset : null;
  const axes = [...new Set(selected.variants.flatMap(item => Object.keys(item.attributes)))];
  options.replaceChildren();
  if (!axes.length) {
    const standard = node("p","规格：标准款","caption standard-option");
    options.append(standard);
  }
  let hasIncompatible = false;
  axes.forEach((axis, index) => {
    const row = node("fieldset");
    row.append(node("legend",optionAxisLabel(variant,axis)));
    const values = node("div", "", "variant-values");
    const reference = new Map();
    for (const sku of selected.variants) {
      const value = sku.attributes[axis];
      if (value && (!reference.has(value) || !reference.get(value).image)) reference.set(value,sku);
    }
    const choices = [...reference].map(([value,example]) =>
      ({value,example,best:variantForAttribute(selected.variants,variant,axis,value)}));
    const pictures = measuredOption.test(axis) ? new Map() :
      distinctOptionPictures(choices.map(({value,best,example}) => [value,galleryImage(selected,(best || example).image)]));
    for (const {value,best,example} of choices) {
      const label = packLabel(best || example,axis) || displayAttribute(axis,value);
      const control = button(label + (best && !best.stock ? " · 暂缺" : ""), () => {
        chooseVariant(best);
        options.querySelectorAll("fieldset")[index]?.querySelector('[aria-pressed="true"]')?.focus();
      });
      control.dataset.axis = axis;
      control.dataset.value = value;
      const picture = pictures.get(value);
      const swatch = axis === "颜色" && colourSwatch(value);
      if (picture) control.prepend(optionPicture(picture));
      else if (swatch) {
        control.classList.add("with-swatch");
        control.style.setProperty("--variant-swatch",swatch);
      }
      control.setAttribute("aria-pressed", String(value === variant.attributes[axis]));
      control.disabled = !best;
      if (!best) {
        hasIncompatible = true;
        control.title = "与当前其他规格没有对应组合";
        control.setAttribute("aria-label",label + "，" + control.title);
      } else if (!best.stock) {
        control.classList.add("variant-unavailable");
      }
      values.append(control);
    }
    row.append(values);
    options.append(row);
  });
  const combinations = get("variant-combinations");
  combinations.hidden = selected.variants.length < 2;
  if (!combinations.hidden) {
    get("variant-combination-count").textContent = selected.variants.length + " 种";
    const labels = counted(selected.variants.map(item => ({label:attributeText(item)})),"label");
    const records = new Map();
    exactVariant.replaceChildren(...selected.variants.map(item => {
      const label = attributeText(item);
      const distinction = labels.get(label) > 1 ? "（" + item.id + "）" : "";
      const unit = (hasTravelBundle(selected) || packLabel(item)) ? "份" : "件";
      const name = label + distinction;
      const stockLabel = item.stock ? `有货 ${item.stock} ${unit}` : "暂缺";
      const productCodes = (item.details?.["品牌货号"] || []).map(fact=>fact.value);
      records.set(item.id,{name,stockLabel,inStock:item.stock > 0,
        terms:[name,...Object.values(item.attributes),...productCodes,item.id]});
      return new Option(name + " · " + stockLabel,item.id);
    }));
    exactVariant.value = variant.id;
    openVariantChoices = showChoicePictures(exactVariant,"选择完整规格",
      new Map(selected.variants.map(item => [item.id,galleryImage(selected,item.image)])),{records});
  }
  const hint = get("variant-hint");
  hint.hidden = !hasIncompatible;
  const alternatives = get("alternative-stock");
  alternatives.replaceChildren();
  if (!variant.stock && selected.category !== "药品标签") {
    const axesWithStock = new Set();
    const keys = Object.keys(variant.attributes);
    for (const item of selected.variants) {
      if (!item.stock || Object.keys(item.attributes).length !== keys.length ||
          !keys.every(key=>Object.hasOwn(item.attributes,key))) continue;
      const changed = keys.filter(key=>item.attributes[key]!==variant.attributes[key]);
      if (changed.length === 1) axesWithStock.add(changed[0]);
    }
    for (const key of keys.filter(key=>axesWithStock.has(key) && ["颜色","尺码","尺寸","容量","色号"].includes(key))) {
      alternatives.append(button("查看有货"+key,()=>{
        get("consult-title").focus();
        void askProduct("还有哪些"+key+"有货？",true);
      }));
    }
  }
  alternatives.hidden = !alternatives.childElementCount;
  if (focused?.axis) {
    const replacement = [...options.querySelectorAll("button:enabled")].find(control =>
      control.dataset.axis === focused.axis && control.dataset.value === focused.value);
    replacement?.focus({preventScroll:true});
  }
}
function chooseVariant(next) {
  if (!next || next.id === variant.id) return;
  forgetConsultation();
  selectVariant(next,questionInput.value.trim() !== searchRequest?.question);
  forgetConsultation();
  saveVariantRoute();
}
function saveVariantRoute() {
  const fragment = variantFragment();
  if (location.hash !== fragment) window.history.replaceState(window.history.state,"",fragment);
  renderedHash = location.hash;
  refreshComparisonLinks();
}
function variantFragment() {
  return "#product/" + encodeURIComponent(variant.id) + (chosenQuantity > 1 ? "?quantity=" + chosenQuantity : "");
}
function resetPurchaseFeedback() {
  pendingPurchase = null;
  get("selection-status").textContent = "";
  get("view-saved-after-add").hidden = true;
}
function renderQuantity() {
  quantity.disabled = !variant.stock;
  quantity.min = variant.stock ? 1 : 0;
  quantity.max = variant.stock;
  quantity.value = chosenQuantity;
  const bundle = get("product-bundle-total");
  const contents = travelPurchaseContents(selected,chosenQuantity);
  bundle.hidden = !contents;
  const summaryText = contents ? `本次选购 ${chosenQuantity} 份，共含${contents}` : "";
  if (bundle.textContent !== summaryText) {
    bundle.replaceChildren(...summaryText.split(/(（[^）]+）)/u).map(part =>
      part.startsWith("（") ? node("span",part,"bundle-sizes") : part));
  }
  get("quantity-minus").disabled = chosenQuantity <= 1;
  get("quantity-plus").disabled = chosenQuantity >= variant.stock;
  const stockLine = get("stock-line");
  const unit = (hasTravelBundle(selected) || packLabel(variant)) ? "份" : "件";
  get("quantity-label").textContent = "选择" + unit + "数";
  stockLine.textContent = variant.stock ? `有货 · ${variant.stock} ${unit}` : "当前规格缺货，可继续咨询";
  stockLine.dataset.available = String(Boolean(variant.stock));
  const label = attributeText(variant);
  const save = get("save-selection");
  save.disabled = !variant.stock || selected.category === "药品标签" || Boolean(pendingPurchase);
  save.textContent = pendingPurchase?.action === "save" ? "核对库存中…" : "加入选购清单";
  const buy = get("buy-selected");
  buy.hidden = !allowOrder || selected.category === "药品标签";
  buy.disabled = !variant.stock || Boolean(pendingPurchase);
  buy.textContent = pendingPurchase?.action === "buy" ? "核对库存中…" : "立即下单";
  const consultScope = get("selected-scope");
  const scopeDetails = consultScope.querySelector(".consult-scope-variant");
  if (consultScope.dataset.sku !== variant.id) {
    consultScope.dataset.sku = variant.id;
    consultScope.querySelector(".consult-scope-name").textContent = selected.name;
    consultScope.querySelector(".consult-scope-photo").replaceChildren(optionPicture(variantPicture(selected,variant)));
  }
  const countLabel = !chosenQuantity ? "缺货" : hasTravelBundle(selected) ? chosenQuantity + " 份" : purchaseQuantityLabel(variant,chosenQuantity);
  const summary = label + " · " + countLabel;
  if (scopeDetails.textContent !== summary) scopeDetails.textContent = summary;
  const displayPrice = allowOrder && yuan(variant.price_cents);
  get("purchase-spec").textContent = label;
  get("purchase-spec").title = label;
  get("purchase-count").textContent = countLabel;
  get("purchase-total").textContent = displayPrice && chosenQuantity ? "合计 " + yuan(variant.price_cents * chosenQuantity) : "";
  get("product-price").hidden = !displayPrice;
  get("product-price").querySelector("span").textContent = unit === "份" ? "每份" : "单价";
  get("product-price-value").textContent = displayPrice || "";
  const subtotal = get("product-subtotal");
  subtotal.hidden = !displayPrice || chosenQuantity < 2;
  subtotal.textContent = subtotal.hidden ? "" : `${displayPrice} × ${chosenQuantity} ${unit} = ${yuan(variant.price_cents * chosenQuantity)}`;
}
function clampQuantity(value) {
  return variant?.stock ? Math.min(variant.stock, Math.max(1, Math.trunc(value) || chosenQuantity || 1)) : 0;
}
function changeQuantity(value, customerChange = false) {
  const next = clampQuantity(value);
  if (chosenQuantity !== next) {
    forgetConsultation();
    chosenQuantity = next;
    forgetConsultation();
    if (customerChange) {
      pendingSaves.delete(variant.id);
      resetPurchaseFeedback();
    }
    saveVariantRoute();
    resetConsultation(true);
    renderFields();
  }
  renderQuantity();
}
function scope() {
  if (Number(quantity.value) !== chosenQuantity) changeQuantity(Number(quantity.value),true);
  return {sku:variant.id, quantity:chosenQuantity};
}
function proofContainer(opener) {
  return opener?.closest(".consult-question-part")?.querySelector(".consult-part-results") || answer;
}
function proofKey(field, opener) {
  const part = opener?.closest(".consult-question-part");
  const scopedControl = part && Array.from(part.querySelectorAll("button[data-proof-key]")).find(button=>button.dataset.field === field);
  return scopedControl?.dataset.proofKey || field;
}
function updateProofSelection() {
  for (const control of document.querySelectorAll("#product-fields button[data-field], #consult-question-parts button[data-field]")) {
    const slot = proofRequests.get(control.dataset.proofKey || control.dataset.field)?.slot;
    control.setAttribute("aria-pressed",String(slot?.parentElement === proofContainer(control)));
  }
}
function renderQuestionParts(questions, sourcedPart) {
  const list = node("ol","","consult-question-parts");
  list.id = "consult-question-parts";
  list.setAttribute("role","list");
  list.setAttribute("aria-label","分项核对");
  const original = get("consult-question-text");
  const details = node("details","","consult-full-question");
  details.id = "consult-full-question";
  details.append(node("summary","查看完整提问"),node("p",original.textContent));
  original.parentElement.hidden = true;
  original.parentElement.after(details);
  const labels = {model:"模型推荐",matched:"按问法找到",range:"请选择测量范围"};
  const fieldUsage = new Map();
  for (const item of questions) {
    for (const field of new Set([...item.fields,...item.measurement_choices.map(choice=>choice.field),...(item.directory_fields || [])])) {
      fieldUsage.set(field,(fieldUsage.get(field) || 0) + 1);
    }
  }
  for (const item of questions) {
    const part = node("li","","consult-question-part");
    const head = node("div","","consult-part-heading");
    head.append(node("h3",item.question));
    const directory = !item.measurement_choices.length && !item.fields.length && item.directory_fields?.length;
    const choices = item.measurement_choices.length ? item.measurement_choices : (directory ? item.directory_fields : item.fields).map(field => ({field}));
    const exact = choices.length === 1 && choices[0].field === item.question;
    if (item.basis && !exact && !(item.basis === "matched" && item.message)) {
      head.append(node("span",labels[item.basis] || "请选择资料","consult-part-basis"));
    }
    part.append(head);
    if (choices.length) {
      if (item.message) part.append(node("p",item.message,directory ? "consult-part-note" : "consult-part-reply"));
      const controls = node("div","","consult-part-options");
      for (const {field,hint} of choices) {
        const control = button(exact ? "核对资料" : field,event => void readField(field,event.currentTarget));
        control.dataset.field = field;
        if (fieldUsage.get(field) > 1) control.dataset.proofKey = JSON.stringify([list.childElementCount, field]);
        if (exact) control.setAttribute("aria-label","核对" + field);
        if (hint) {
          const description = node("span",hint,"consult-measurement-hint");
          description.id = `consult-part-hint-${list.childElementCount}-${controls.childElementCount}`;
          control.setAttribute("aria-label",field);
          control.setAttribute("aria-describedby",description.id);
          control.append(description);
        }
        controls.append(control);
      }
      const results = node("div","","consult-part-results");
      results.setAttribute("aria-live","polite");
      if (directory) {
        const more = node("details","","consult-part-directory");
        more.append(node("summary","查看这款的品牌资料"),controls);
        part.append(more,results);
      } else {
        part.append(controls,results);
      }
    } else {
      part.append(node("p",item.message || "暂未定位到资料，可从下方目录核对。",
        item.brand_reference ? "consult-part-reply" : "consult-part-note"));
    }
    if (item === sourcedPart) appendBrandSources(part,selected,variant,item);
    list.append(part);
  }
  status.after(list);
  return list;
}

function consumeOrderVisit(scope) {
  try {
    const key = "shopfaq:order-consult-visit";
    const visit = JSON.parse(sessionStorage.getItem(key));
    if (visit?.returning && visit.scope === scope) {
      sessionStorage.removeItem(key);
      return visit;
    }
  } catch { /* A direct product link still opens the selected variant. */ }
  return null;
}

function consumeOrderConsultReturn() {
  const state = window.history.state;
  if (!state?.orderConsultSku || state.orderConsultSku !== variant?.id) return false;
  const {orderConsultSku,...rest} = state;
  window.history.replaceState(rest,"",location.href);
  return true;
}

function orderConsultLink(label,sku,service,question,issueId,returnQuestion = "",serviceQuantity = null) {
  const link = node("a",label);
  if (service === "order_line") {
    link.href = "/after-sales";
    return link;
  }
  const params = new URLSearchParams({sku});
  if (chosenQuantity > 1) params.set("quantity",chosenQuantity);
  const report = ["shortage","damage","wrong_item","receipt_issue"].includes(service);
  const lineAction = service === "return" || service === "cancel_line";
  if (service === "exchange" || service === "receipt_progress" || report || lineAction) params.set("service",service);
  if (service === "receipt_progress" && /^MI-[0-9A-F]{14}$/.test(issueId || "")) params.set("issue",issueId);
  link.href = "/after-sales?" + params;
  link.addEventListener("click",event => {
    if (!normalLinkClick(event)) return;
    try {
      const ticket = crypto.randomUUID();
      const state = window.history.state;
      sessionStorage.setItem("shopfaq:order-consult-visit",JSON.stringify({
        ticket,sku,scope:location.pathname + location.search + variantFragment(),fromConsult:true,
        ...(report ? {service,question} : {}),
        ...(lineAction ? {service,serviceQuantity} : {}),
        ...(returnQuestion ? {variantDraft:questionInput.value || returnQuestion} : {}),
        consultMarker,catalogueOrigin:state?.catalogueOrigin || catalogueOrigin
      }));
      window.history.replaceState({...window.history.state,orderConsultSku:sku},"",location.href);
      location.assign(link.href + "#consult-" + ticket);
      event.preventDefault();
    } catch { /* The ordinary link also works without tab storage. */ }
  });
  return link;
}

function renderBudget(card,facts,unit,rows,announcement) {
  const budget = facts.budget;
  const requested = budget.requested_quantity;
  const available = budget.purchasable_quantity;
  const specified = Number.isSafeInteger(requested) && requested > 0;
  const hasReserve = Number.isSafeInteger(budget.reserved_cents) && Number.isSafeInteger(budget.total_budget_cents);
  const total = specified ? budget.requested_subtotal_cents : budget.budget_cents - budget.remaining_cents;
  const quantityLabel = n => `${n} ${unit}`;
  card.classList.add("consult-budget");
  const summary = node("div","","consult-quote");
  const heading = node("h3",specified ? `${quantityLabel(requested)}商品小计` : "预算内可买");
  const primary = node("strong",specified ? yuan(total) : quantityLabel(available));
  const count = specified ? requested : available;
  const detail = count
    ? `${yuan(facts.unit_price_cents)} × ${quantityLabel(count)}${specified ? "" : " = " + yuan(total)}`
    : `商品单价 ${yuan(facts.unit_price_cents)}`;
  summary.append(heading,primary,node("p",detail));
  card.append(summary);
  announcement.push(heading.textContent+" "+primary.textContent,detail);
  if (hasReserve) {
    card.classList.add("consult-reserved-budget");
    rows.push(["总预算",yuan(budget.total_budget_cents)],["已预留",yuan(budget.reserved_cents)],
      ["可用于商品",yuan(budget.budget_cents)]);
    const feasible = specified ? Math.min(requested,available) : available;
    if (feasible > 0) {
      const remaining = feasible===requested ? budget.balance_cents : budget.remaining_cents;
      rows.push([`买 ${quantityLabel(feasible)}后商品余款`,yuan(remaining)]);
    }
    if (specified && budget.balance_cents < 0) rows.push([`买 ${quantityLabel(requested)}还差`,yuan(-budget.balance_cents)]);
    else if (!available && budget.budget_cents < facts.unit_price_cents) {
      rows.push([`买 1 ${unit}还差`,yuan(facts.unit_price_cents - budget.budget_cents)]);
    }
  } else {
    rows.push(["预算",yuan(budget.budget_cents)]);
    if (specified && budget.balance_cents < 0) rows.push(["超出预算",yuan(-budget.balance_cents)]);
    else if (!specified && !available && budget.budget_cents < facts.unit_price_cents) {
      rows.push([`买 1 ${unit}还差`,yuan(facts.unit_price_cents - budget.budget_cents)]);
    } else rows.push([specified && requested > facts.stock ? "按所问数量剩余" : "预算余额",
      yuan(specified ? budget.balance_cents : budget.remaining_cents)]);
  }
  if (budget.affordable_quantity > facts.stock && !specified) {
    rows.push(["仅按预算可买",quantityLabel(budget.affordable_quantity)]);
  }
  if (!hasReserve && specified && requested > available && available > 0) rows.push(["当前可买",quantityLabel(available)]);
  return specified && requested <= available ? requested : available;
}

function renderStockOptions(result) {
  const product = selected, original = variant;
  const {axis, minimum, choices, other_only, supported} = result;
  const requested = result.requested_quantity === minimum && Number.isSafeInteger(minimum) && minimum > 0 ? minimum : 0;
  const quotedCount = result.quote_quantity;
  const wanted = Number.isSafeInteger(quotedCount) && quotedCount > 0 ? quotedCount : requested;
  const unit = (hasTravelBundle(product) || packLabel(original)) ? "份" : "件";
  const pickLabel = wanted ? "选此规格 · " + wanted + " " + unit : "查看所选规格";
  const card = node("section","","consult-buying-facts");
  card.id = "consult-stock-options";
  const fixed = Object.entries(original.attributes).filter(([name])=>name !== axis)
    .map(([name,value])=>name + " " + displayAttribute(name,value)).join("、");
  const matches = choices.map(choice=>({...choice,item:product.variants.find(item=>item.id===choice.sku)}))
    .filter(({item})=>item);
  const heading = supported ? (fixed ? "保持" + fixed : "这款商品") : "核对可选规格";
  card.append(node("h3",heading));
  if (Number.isInteger(result.selected_stock)) {
    card.append(node("p", result.selected_stock ? "当前所选规格库存 " + result.selected_stock + " " + unit : "当前所选规格暂时无货"));
  }
  let note = supported ? (matches.length ? "有货" + axis + "可选 " + matches.length + " 款" :
    "暂无符合条件的" + (other_only ? "其他" : "") + "有货" + axis) :
    "此商品没有按所问条件单列库存，可在商品规格中查看现有选项。";
  if (supported && result.price_filter) {
    note = matches.length ? "符合价格条件的" + axis + "有 " + matches.length + " 款" : "没有同时符合库存和价格条件的已标价规格";
  }
  if (supported && requested) note += "（按所问 " + requested + " " + unit + "筛选）";
  else if (supported && minimum > 1) note += "（按所选数量 " + minimum + " " + unit + "筛选）";
  card.append(node("p",note));
  if (matches.length) {
    const quote = node("p");
    quote.className = "consult-stock-quote";
    quote.setAttribute("role","status");
    function quoteLabel(choice) {
      const price = choice.unit_price_cents;
      const quoteUnit = (hasTravelBundle(product) || packLabel(choice.item)) ? "份" : "件";
      if (Number.isSafeInteger(price) && price >= 0) return `每${quoteUnit} ${yuan(price)}`;
      return result.quote_options === true ? "暂无标价" : "";
    }
    function quoteSummary(choice) {
      const price = choice.unit_price_cents;
      const count = result.quote_quantity;
      const subtotal = choice.subtotal_cents;
      const quoteUnit = (hasTravelBundle(product) || packLabel(choice.item)) ? "份" : "件";
      if (Number.isSafeInteger(price) && price >= 0 && Number.isSafeInteger(count) && count > 0 &&
          Number.isSafeInteger(subtotal) && subtotal === price * count) {
        return `${quoteLabel(choice)} · ${count} ${quoteUnit}小计 ${yuan(subtotal)}`;
      }
      return quoteLabel(choice);
    }
    function showQuote(choice) {
      quote.textContent = quoteSummary(choice);
      quote.hidden = !quote.textContent;
    }
    const other = matches.find(({item})=>item.id!==original.id);
    if (!other && (!wanted || wanted === chosenQuantity)) {
      const current = matches[0];
      card.append(node("strong",displayAttribute(axis,original.attributes[axis]) + " · 当前规格 · 库存 " + current.stock));
      showQuote(current);
      card.append(quote);
    } else {
      const preferred = other || matches[0];
      const compare = matches.length > 1 && matches.some(({unit_price_cents:price}) =>
        Number.isSafeInteger(price) && price >= 0);
      const group = compare ? node("fieldset","","consult-stock-comparison") : null;
      const select = matches.length > 1 && !compare ? node("select") : null;
      let chosen = preferred;
      if (select) {
        select.setAttribute("aria-label","有货" + axis);
        for (const choice of matches) {
          const {item,stock} = choice;
          const price = quoteLabel(choice);
          const option = node("option",[displayAttribute(axis,item.attributes[axis]),price,"库存 " + stock,
            item.id === original.id ? "当前规格" : ""].filter(Boolean).join(" · "));
          option.value = item.id;
          select.append(option);
        }
        select.value = preferred.item.id;
      }
      const open = button(pickLabel,async ()=>{
        if (selected !== product || variant !== original) return;
        const target = chosen.item;
        if (!target) return;
        open.disabled = true;
        if (select) select.disabled = true;
        if (group) group.disabled = true;
        try {
          await refreshAvailability([target.id]);
        } catch {
          if (card.isConnected) {
            status.textContent = "暂时无法核对库存，可重试。";
            open.disabled = false;
            if (select) select.disabled = false;
            if (group) group.disabled = false;
          }
          return;
        }
        if (!card.isConnected || selected !== product || variant !== original) return;
        if (target.stock < Math.max(minimum, wanted)) {
          card.remove();
          status.textContent = "刚核对过，这个规格的库存已不足。";
          renderStockOptions({...result,choices:choices.filter(choice=>choice.sku!==target.id)});
          const remaining = get("consult-stock-options");
          const focus = remaining.querySelector("input:checked,select,button") || remaining.querySelector("h3");
          if (!focus.hasAttribute("tabindex") && focus.tagName === "H3") focus.tabIndex = -1;
          focus.focus({preventScroll:true});
          return;
        }
        chooseVariant(target);
        if (wanted) {
          changeQuantity(wanted,true);
          get("selection-status").textContent = "已选 " + wanted + " " + unit + "，请核对当前规格。";
          quantity.focus();
          if (card.isConnected) {
            open.disabled = false;
            if (select) select.disabled = false;
            if (group) group.disabled = false;
          }
          return;
        }
        const control = [...options.querySelectorAll("button:enabled")].find(el =>
          el.dataset.axis === axis && el.dataset.value === target.attributes[axis]);
        (control || get("consult-change-variant")).focus();
        get("selection-status").textContent = "当前规格：" + attributeText(target);
      },"consult-apply-quote");
      function pick(choice) {
        chosen = choice;
        open.disabled = choice.item.id === original.id && (!wanted || wanted === chosenQuantity);
      }
      if (group) {
        group.append(node("legend","选择要采用的" + axis));
        const rows = node("div","","consult-stock-comparison-rows");
        for (const choice of matches) {
          const row = node("label","","consult-stock-comparison-row");
          const radio = node("input");
          radio.type = "radio";
          radio.name = "consult-stock-quote-choice";
          radio.value = choice.item.id;
          radio.checked = choice === preferred;
          radio.addEventListener("change",()=>pick(choice));
          const label = displayAttribute(axis,choice.item.attributes[axis]);
          const copy = node("span");
          copy.append(node("strong",label + (choice.item.id === original.id ? " · 当前规格" : "")),
            node("span","库存 " + choice.stock + " " + unit),
            node("span",quoteSummary(choice) || "暂无标价","consult-stock-quote"));
          row.append(radio,copy);
          rows.append(row);
        }
        group.append(rows);
        card.append(group);
      } else if (select) {
        select.addEventListener("change",()=>{
          const choice = matches.find(({item})=>item.id === select.value);
          if (choice) {
            pick(choice);
            showQuote(choice);
          }
        });
        card.append(select);
      } else {
        open.className = "consult-offer-switch stock-single";
        const {item,stock} = preferred;
        open.dataset.targetSku = item.id;
        const chosenLabel = displayAttribute(axis,item.attributes[axis]);
        open.setAttribute("aria-label",wanted ? pickLabel + "，" + chosenLabel : "查看所选规格");
        const value = node("strong",chosenLabel);
        const copy = node("span","","consult-switch-copy");
        copy.append(value,node("span","库存 " + stock + " " + unit + " · " + (wanted ? pickLabel : "查看规格")));
        open.replaceChildren(copy);
        if (item.image && item.image !== original.image)
          open.prepend(optionPicture(variantPicture(product,item),true));
      }
      if (!group) {
        showQuote(preferred);
        card.append(quote);
      }
      card.append(open);
    }
  }
  if (supported && result.price_filter) {
    const question = result.quote_quantity ? "这些备选按刚才的数量各多少钱？" : "这些备选多少钱？";
    card.append(button("查看全部有货备选", () => {
      questionInput.focus({preventScroll:true});
      void askProduct(question, true);
    }));
  }
  status.after(card);
  status.append(node("span",heading + "。" + note,"sr-only"));
}

function renderBuyingFacts(facts,anchor) {
  const card = node("section","","consult-buying-facts");
  card.id = "consult-buying-facts";
  const rows=[];
  const packaging = variant.details?.["包装形式"]?.[0]?.value;
  const unit = packaging === "零售瓶" ? "瓶" : packaging === "独立零售袋" ? "袋" :
    (hasTravelBundle(selected) || packLabel(variant)) ? "份" : "件";
  const count = facts.quote_quantity;
  const quoted = Number.isSafeInteger(count) && count > 0 && Number.isSafeInteger(facts.unit_price_cents) &&
    facts.unit_price_cents >= 0 && Number.isSafeInteger(facts.subtotal_cents) && facts.subtotal_cents === facts.unit_price_cents * count;
  const announcement=[];
  const budget = facts.budget;
  let applyCount = quoted ? count : 0;
  if (budget) {
    applyCount = renderBudget(card,facts,unit,rows,announcement);
  } else if (quoted) {
    const calculation = node("div","","consult-quote");
    const heading = node("h3","询价小计");
    const price = node("strong",yuan(facts.subtotal_cents));
    const arithmetic = node("p",`单价 ${yuan(facts.unit_price_cents)} × ${count} ${unit}`);
    calculation.append(heading,price,arithmetic);
    card.append(calculation);
    announcement.push(heading.textContent+" "+price.textContent,arithmetic.textContent);
  }
  if (Object.hasOwn(facts,"stock")) {
    let stock = facts.stock ? `可选 ${facts.stock} ${unit}` : "当前缺货";
    const requested = facts.stock_request_quantity;
    if (Number.isSafeInteger(requested) && requested > 0 && facts.stock > 0) {
      stock = requested <= facts.stock ? `可买 ${requested} ${unit}，现有 ${facts.stock} ${unit}` : `要 ${requested} ${unit}，仅剩 ${facts.stock} ${unit}`;
    } else if (facts.stock && quoted && count > facts.stock) stock = `仅剩 ${facts.stock} ${unit}，数量不足`;
    if (budget && facts.stock > 0) {
      stock = budget.requested_quantity > facts.stock || budget.affordable_quantity > facts.stock
        ? `仅剩 ${facts.stock} ${unit}` : `现有 ${facts.stock} ${unit}`;
    }
    rows.push(["库存",stock]);
  }
  if (!budget && !quoted && Object.hasOwn(facts,"unit_price_cents")) rows.push(["单价",yuan(facts.unit_price_cents) || "当前暂无标价"]);
  if (!budget && !quoted) card.append(node("h3",rows.length ? "当前所选规格" : facts.invoice || facts.promotion || facts.payment ? "结算信息" : "配送信息"));
  if (rows.length) {
    const list = node("dl");
    for (const [label,value] of rows) {
      const datum = node("div");
      datum.append(node("dt",label),node("dd",value));
      list.append(datum);
    }
    card.append(list);
  }
  announcement.push(...rows.map(([label,value])=>label+" "+value));
  if (facts.quote_needs_quantity && !quoted) {
    const prompt = "请告诉我确定的购买数量，我可以算出商品小计。";
    card.append(node("p",prompt));
    announcement.push(prompt);
  }
  if (Number.isSafeInteger(applyCount) && applyCount > 0 && applyCount !== chosenQuantity &&
      applyCount <= facts.stock && applyCount <= variant.stock) {
    const apply = button(`将选购数量改为 ${applyCount} ${unit}`,() => {
      if (variant.id !== facts.sku || applyCount > variant.stock) return;
      changeQuantity(applyCount,true);
      if (Number.isSafeInteger(budget?.reserved_cents)) {
        const remaining = budget.requested_quantity===applyCount ? budget.balance_cents : budget.remaining_cents;
        const receipt = node("span",`商品预算剩 ${yuan(remaining)}，另已预留 ${yuan(budget.reserved_cents)}。`);
        receipt.dataset.budgetAdoption = "";
        get("selection-status").replaceChildren(receipt);
      }
      quantity.focus();
    },"consult-apply-quote");
    card.append(apply);
  }
  for (const [topic,note] of [
    ["invoice","当前结算没有开票入口。"],
    ["promotion","当前结算未提供优惠券或满减。"],
    ["payment","登录后核对商品和收货点，点「提交订单」即可。此订单不会扣款。"],
    ["dispatch_origin","当前商品资料未列出发货仓或寄出城市。"]
  ]) {
    if (!facts[topic]) continue;
    card.append(node("p",note));
    announcement.push(note);
  }
  if (facts.delivery) {
    const note="当前商品资料暂无可核对的运费和预计送达时间。";
    card.append(node("p",note));
    announcement.push(note);
  }
  if (facts.delivery || facts.dispatch_origin) card.append(orderConsultLink("查看已下单商品的配送进度",facts.sku));
  anchor.after(card);
  status.append(node("span",announcement.join("。"),"sr-only"));
}

function renderOfferSwitch({sku,question}) {
  const product = selected;
  const target = product.variants.find(item => item.id === sku);
  if (!target || target.id === variant.id || !question) return;
  const label = attributeText(target);
  const confirm = button("",() => {
    if (selected !== product || variant.id === target.id) return;
    const draft = questionInput.value;
    chooseVariant(target);
    questionInput.value = draft || question;
    questionInput.focus({preventScroll:true});
    if (!draft.trim() || draft.trim() === question) void askProduct(question);
  },"consult-offer-switch");
  confirm.id = "consult-offer-switch";
  confirm.setAttribute("aria-label","切换到" + label + "并继续核对");
  const picture = optionPicture(variantPicture(product,target),true);
  const copy = node("span","","consult-switch-copy");
  copy.append(node("strong",label),node("span","切换规格并继续核对"));
  confirm.append(picture,copy);
  status.after(confirm);
}
function consultableFields() {
  return [...new Set([...variant.fields, ...Object.keys(brandSheetFacts(selected) || {})])];
}

function renderFields(recommended, recommendation, measurementChoices) {
  const available = consultableFields();
  const focused = fields.contains(document.activeElement) ? document.activeElement.dataset.field : "";
  const open = fields.querySelector("details")?.open;
  const ordered = [...new Set([...(recommendation?.fields || []), ...(recommended || []),"品牌",...available])].filter(name => available.includes(name));
  const controls = ordered.map(name => {
    const label = name==="尺寸" && strawPack(variant) ? "包装规格" : name;
    const item = button(label,event => void readField(name,event.currentTarget));
    item.dataset.field = name;
    return item;
  });
  const choices = new Map(Array.isArray(measurementChoices) ?
    measurementChoices.map(({field,hint}) => [field,hint]) : []);
  const basis = {matched:"按问法找到", model:"模型推荐核对", history:"继续核对上次资料", directory:"这款商品的品牌资料"}[recommendation?.basis] ||
    (choices.size ? "选择测量范围" : "");
  const suggestions = new Set(choices.size ? choices.keys() : recommendation?.fields || []);
  const direct = controls.slice(0,8);
  const prioritized = direct.filter(item => suggestions.has(item.dataset.field));
  fields.replaceChildren();
  if (prioritized.length) {
    const group = node("div","","consult-suggestions");
    const row = node("div","","proof-tools");
    if (choices.size) {
      row.classList.add("consult-measurements");
      for (const [index,item] of prioritized.entries()) {
        const name = item.dataset.field;
        const hint = node("span",choices.get(name),"consult-measurement-hint");
        hint.id = "consult-measurement-" + index;
        item.setAttribute("aria-label",name);
        item.setAttribute("aria-describedby",hint.id);
        item.replaceChildren(node("strong",name),hint);
      }
    }
    row.append(...prioritized);
    group.append(node("p",basis),row);
    fields.append(group);
  }
  fields.append(...direct.filter(item => !suggestions.has(item.dataset.field)));
  if (controls.length > 8) {
    const remaining = node("details","","consult-more-fields");
    const row = node("div","","proof-tools");
    row.append(...controls.slice(8));
    remaining.open = Boolean(open || ordered.indexOf(focused) >= 8);
    remaining.append(node("summary",`更多资料项目（${controls.length - 8}）`),row);
    fields.append(remaining);
  }
  updateProofSelection();
  controls.find(control => control.dataset.field === focused)?.focus({preventScroll:true});
  get("consult-fields-section").hidden = !controls.length;
  const source = get("consult-source-scope");
  source.textContent = consultSource ? "当前来源 · " + sourceLabel(consultSource) : "";
  source.hidden = !consultSource;
}
function packQuantitySummary(product,offer,count,field) {
  if (!Number.isInteger(count) || count < 1) return null;
  if (field === "内含物品") {
    const contents = travelPurchaseContents(product,count);
    return contents ? node("p",`已选 ${count} 份，共含${contents}`,"consult-pack-total") : null;
  }
  const tea=field==="包装规格" && teaPack(offer);
  const cans=field==="包装规格" && sparklingCanPack(offer);
  const straws=field==="尺寸" && strawPack(offer);
  if (tea || cans || straws) {
    const pack=tea || cans || straws;
    const [unit, contents]=tea ? ["包","个茶包"] : cans ? ["罐","罐"] : ["根","根吸管"];
    const summary=node("div","","consult-pack-total");
    const line=node("p","","consult-pack-equation");
    line.append(node("span",`已选 ${count} 份 × 每份 ${pack.count} ${unit}`),
      node("strong",`合计 ${count * pack.count} ${contents}`));
    summary.append(line);
    return summary;
  }
  if (!["单罐标示重量","每份罐数"].includes(field)) return null;
  const weight = offer.details?.["单罐标示重量"];
  const pack = offer.details?.["每份罐数"];
  if (weight?.length !== 1 || pack?.length !== 1) return null;
  const unit = /^(\d+(?:\.\d+)?)\s*盎司$/.exec(weight[0].value);
  const size = /^(\d+)\s*罐$/.exec(pack[0].value);
  if (!unit || !size) return null;
  const jars = Number(size[1]) * count;
  const ounces = Number(unit[1]) * jars;
  const grams = amount => Math.round(amount * 28.349523125).toLocaleString("zh-CN");
  const summary = node("div","","consult-pack-total");
  summary.append(node("p",`每份 ${size[1]} 罐，每罐 ${unit[1]} 盎司（约 ${grams(Number(unit[1]))} 克）`));
  if (jars > 1) summary.append(node("p",`所选 ${count} 份共 ${jars} 罐，净含量合计 ${ounces} 盎司（约 ${grams(ounces)} 克）`));
  return summary;
}

async function readField(field, opener) {
  if (syncConsultationAccount()) return;
  cancelModelWait();
  const product = selected;
  const countedPack = field==="包装规格" || (field==="尺寸" && Boolean(strawPack(variant)));
  const label = field==="尺寸" && countedPack ? "包装规格" :
    field==="内含物品" && travelOrganizerFacts(product) ? "每份内含物品" : field;
  const requestScope = scope();
  const source = consultSource;
  const key = proofKey(field,opener);
  const previous = proofRequests.get(key);
  previous?.controller.abort();
  const controller = new AbortController();
  const ticket = ++lastRead;
  const slot = node("section", "", "field-proof");
  const restoreFocus = previous?.slot.contains(document.activeElement);
  const container = proofContainer(opener);
  slot.tabIndex = -1;
  if (previous?.slot.parentElement === container) previous.slot.replaceWith(slot);
  else {
    previous?.slot.remove();
    container.append(slot);
  }
  proofRequests.set(key, {controller, slot});
  updateProofSelection();
  answer.hidden = !answer.childElementCount;
  slot.append(node("h3", label), node("p", "正在核对资料…"));
  if (restoreFocus) slot.focus({preventScroll:true});
  try {
    const data = await request("/api/store/proof", {...requestScope, field, ...(source ? {source} : {})}, controller.signal);
    if (controller.signal.aborted || syncConsultationAccount()) return;
    const {claim, evidence, comparison, other_sources_conflict: conflict} = data;
    const format = record => (countedPack && record.value===variant.attributes[field] && packLabel(variant,field)) || valueText(record,field);
    const result = claim.status === "answered" && evidence.length ? format(evidence[0]) :
      claim.status === "conflict" ? "现行资料存在冲突，请查看原始记录。" : "当前规格资料不足。";
    if (claim.status === "answered" && evidence.length && ticket === lastRead) {
      confirmation = {field,source:source || null,after:0};
      if (!searchRequest) {
        consultProof = {field,source:confirmation.source};
        rememberConsultation();
      }
    }
    slot.replaceChildren(node("h3", label), node("p", result, "proof-value"));
    if (claim.status === "answered" && !conflict && evidence.length === 1 &&
        (!countedPack || evidence[0].value===variant.attributes[field])) {
      const summary = packQuantitySummary(product,variant,requestScope.quantity,field);
      if (summary) slot.append(summary);
    }
    if (conflict) slot.append(node("p", "其他现行资料的记载不同，下面同时列出。"));
    if (evidence.length === 1 && !comparison.length) {
      const attribution = node("p","资料来源 · ","proof-attribution");
      attribution.append(proofSource(product,evidence[0].title));
      slot.append(attribution);
    } else if (evidence.length || comparison.length) {
      const sources = node("details", "", "proof-sources");
      sources.open = Boolean(conflict || claim.status === "conflict");
      sources.append(node("summary",`资料来源与原始记录（${evidence.length + comparison.length}）`));
      for (const doc of [...evidence, ...comparison]) {
        const record = node("div","","proof-record");
        record.append(proofSource(product,doc.title),node("strong",format(doc)));
        sources.append(record);
      }
      slot.append(sources);
    }
    if (ticket === lastRead && (document.activeElement === opener || document.activeElement === slot || document.activeElement === document.body)) {
      const trigger = opener || slot;
      const bounds = trigger.getBoundingClientRect();
      const result = slot.querySelector(".proof-attribution") || slot.querySelector(".proof-value");
      if (trigger.isConnected && bounds.bottom > 0 && bounds.top < innerHeight) result.scrollIntoView({block:"nearest"});
    }
  } catch (error) {
    if (!controller.signal.aborted) slot.replaceChildren(node("h3",label),node("p","暂时无法核对这项资料。"),
      button("重试核对",event => void readField(field,event.currentTarget)));
  }
}
const questionInput = get("product-question-input");
const defaultQuestionPlaceholder = questionInput.placeholder;
const questionExamples = new Map([
  ["门垫","例如：这块垫子有多厚"],["浴室地垫","例如：这块垫子有多厚"],
  ["吊灯","例如：这款的尺寸是多少厘米"],["壁灯","例如：这款能直接插电吗"]
]);
function questionPlaceholder(product, offer) {
  const sheet = brandSheetFacts(product);
  if (sheet?.["原装替芯型号"] || sheet?.["适配替芯型号"]) return "这支笔能换什么型号的替芯？";
  if (sheet?.["每份铅芯数"]) return "铅芯多粗？一份总共有几根？";
  if (sheet?.["每份橡皮数"]) return "这种橡皮适配哪个系列？";
  if (sheet?.["图案数量"]) return "这本有多少幅图可以涂？";
  if (sheet?.["每份笔支数"]) return "一份里有几支笔？";
  if (sheet?.["纸张数量"]) return "这本有多少张纸？";
  if (sparklingCanPack(offer)) return "一份有几罐？";
  if (teaPack(offer)) return "这款茶包的包装规格是多少？";
  if (offer.fields.includes("面料") && offer.details?.["面料"]?.length === 1) return "这款用的是什么面料？";
  if (travelOrganizerFacts(product)) return "这款里面有什么？外部尺寸是多少？";
  return questionExamples.get(product.category) || defaultQuestionPlaceholder;
}
const productQuestionForm = get("product-question");
const submitQuestion = productQuestionForm.querySelector('button[type="submit"]');
const clearConsult = get("clear-consult");
const matClearanceExample = get("mat-clearance-example");
const guideShortcut = get("preparation-question");
const clearanceCategories = new Set(["门垫","浴室地垫"]);
function syncConsultActions() {
  rememberConsultDraft();
  const pending = Boolean(searchRequest);
  const draft = questionInput.value.trim();
  submitQuestion.disabled = pending && searchRequest.question === draft;
  get("retry-consult").hidden = pending || !retryQuestion || Boolean(draft && draft !== retryQuestion);
  clearConsult.textContent = pending ? "取消查找" : "清空咨询";
  matClearanceExample.hidden = Boolean(draft) || !clearanceCategories.has(selected?.category);
  const question = productGuideQuestion(selected,variant);
  guideShortcut.hidden = !question;
  guideShortcut.textContent = question;
  guideShortcut.disabled = pending;
  status.toggleAttribute("data-searching",pending);
}

function rememberConsultDraft() {
  if (!selected) return;
  const state = window.history.state;
  let key = state?.consultDraftKey;
  if (!questionInput.value) {
    consultDrafts.delete(key);
    return;
  }
  if (!key) {
    key = `${performance.timeOrigin}:${++consultDraftSequence}`;
    window.history.replaceState({...state,consultDraftKey:key},"",location.href);
  }
  consultDrafts.set(key,{product:selected.id,text:questionInput.value});
}

function showConsultRetry(question,label) {
  const retry = get("retry-consult");
  retryQuestion = question;
  retry.textContent = label;
  status.after(retry);
  retry.onclick = () => {
    if (retry.hidden) return;
    questionInput.focus({preventScroll:true});
    void askProduct(question);
  };
}

const modelWaitMessage = "正在准备商品资料，就绪后会自动继续查找。你也可以先点选资料。";
function cancelModelWait() {
  if (!modelWait) return;
  window.clearTimeout(modelWait.timer);
  window.clearTimeout(modelWait.deadline);
  modelWait.controller.abort();
  modelWait = null;
  if (status.textContent === modelWaitMessage) status.textContent = "可点选资料，或提交问题继续查找。";
}

function resumeWhenModelReady(question, keepDraft) {
  const wait = {controller:new AbortController()};
  modelWait = wait;
  status.textContent = modelWaitMessage;
  wait.deadline = window.setTimeout(cancelModelWait,45000);
  async function check() {
    try {
      const state = await request("/api/commerce/field-suggestions",undefined,wait.controller.signal);
      if (modelWait !== wait) return;
      if (state.ready) {
        cancelModelWait();
        void askProduct(question,keepDraft,false);
      } else if (state.enabled && state.ready === false) {
        wait.timer = window.setTimeout(check,3000);
      } else {
        cancelModelWait();
      }
    } catch {
      if (modelWait === wait) cancelModelWait();
    }
  }
  wait.timer = window.setTimeout(check,1500);
}

async function askProduct(question, keepDraft = false, autoResume = true) {
  if (!selected || selected.category === "药品标签") return;
  if (!question || syncConsultationAccount()) return;
  const requestScope = scope();
  const submittedQuantity = requestScope.quantity;
  if (searchRequest?.question === question) return;
  get("selection-status").querySelector("[data-budget-adoption]")?.remove();
  const priorStockSequence = stockSequence.get(requestScope.sku);
  clearRequests();
  const draftAtSubmit = questionInput.value;
  const proofAtSubmit = lastRead;
  renderFields();
  get("consult-record-label").textContent = "本次问题";
  get("consult-question-text").textContent = question;
  get("consult-question-record").hidden = false;
  const controller = new AbortController();
  const pending = {controller,question};
  searchRequest = pending;
  const deadline = window.setTimeout(() => controller.abort(new DOMException("consult timeout","TimeoutError")),45000);
  status.textContent = "正在查找相关资料…";
  syncConsultActions();
  try {
    const result = await request("/api/store/consult",
      {...requestScope, question, history, confirmation, history_truncated:historyTruncated,
        catalogue_context: catalogueContext}, controller.signal);
    controller.signal.throwIfAborted();
    if (syncConsultationAccount()) return;
    if (result.buying && result.buying.sku !== requestScope.sku) throw new Error("购买资料与当前规格不符");
    if (result.buying && Object.hasOwn(result.buying,"stock")) {
      const {sku,stock} = result.buying;
      if (!Number.isInteger(stock) || stock < 0) throw new Error("库存资料格式无效");
      if (stockSequence.get(sku) === priorStockSequence) {
        const version = ++stockRequest;
        stockSequence.set(sku,version);
        const touched = applyAvailabilityUpdates([[sku,stock]],version);
        if (touched.has(selected)) {
          renderOptions(true);
          const nextQuantity = clampQuantity(chosenQuantity);
          if (nextQuantity !== chosenQuantity) {
            forgetConsultation();
            chosenQuantity = nextQuantity;
            saveVariantRoute();
          }
          requestScope.quantity = chosenQuantity;
          renderQuantity();
        }
      }
    }
    if (!result.model_preparing) {
      if (result.catalogue_context) catalogueContext = result.catalogue_context;
      if (history.length === 12) historyTruncated = true;
      history = [...history, question].slice(-12);
      if (!keepDraft && questionInput.value.trim() === question) questionInput.value = "";
      if (confirmation) {
        confirmation.after++;
        if (result.mode === "clarify" || confirmation.after > 12) confirmation = null;
      }
      if (consultProof && !result.after_sales && !result.buying?.delivery && !result.buying?.dispatch_origin &&
          (result.mode !== "history" || result.recommendation?.fields?.[0] !== consultProof.field)) {
        consultProof = null;
      }
      if (submittedQuantity === chosenQuantity) rememberConsultation();
      else {
        forgetConsultation();
        history = [];
        historyTruncated = false;
        confirmation = null;
        catalogueContext = null;
        consultProof = null;
        consultRevision = undefined;
      }
    }
    const sourcedParts = result.questions?.filter(part=>part.brand_reference) || [];
    const sourcedPart = selected.source_url && sourcedParts.length === 1 ? sourcedParts[0] : null;
    const answeredInFull = result.questions?.length && result.questions.every(part=>part.brand_reference && part.message && !part.fields.length);
    status.textContent = result.after_sales ? result.after_sales_hint || "请在订单与售后中选择对应订单。" : result.qualification || result.message ||
      (result.calculation || result.buying || result.stock_options || answeredInFull ? "" : result.questions?.length ? (result.questions.some(part=>part.fields.length && part.message) ?
        "可逐项核对下方答复的来源。" : "选择资料项，在对应问题下查看结果。") :
        result.recommendation ? "点选资料项，核对当前规格和原始来源。" : "点选想核对的资料。");
    if (result.brand_reference && selected.source_url && !sourcedPart) appendBrandSources(status,selected,variant,result);
    if (result.calculation) {
      removeProductCheck = attachProductCheck(status,result.calculation,(values,signal)=>
        request("/api/store/check",{...requestScope,...values},signal));
    }
    const nextSource = result.source || null;
    if (consultSource !== nextSource) {
      clearProofs();
      consultSource = nextSource;
    }
    if (result.source_options?.length) {
      const choices = node("div", "", "proof-tools");
      choices.id = "source-choices";
      const choose = text => {
        questionInput.focus({preventScroll:true});
        void askProduct(text);
      };
      choices.append(...result.source_options.map(value => {
        const label = sourceLabel(value);
        return button(label,() => choose("只用《" + label + "》。"));
      }),
        button("核对全部适用来源", () => choose("核对全部适用来源。")));
      status.after(choices);
    }
    if (!result.after_sales_service && ["variant_delivery_check","variant_selection_check","variant_compare_check","variant_uncertain_check"].includes(result.variant_proposal)) {
      const buyerChoice = result.variant_proposal === "variant_selection_check";
      status.textContent = buyerChoice
        ? "先看订单里选的规格。如果当时选错了，可以查看这件商品的退货选项。"
        : "请核对订单所选规格和实收标签，再选择对应的处理方式。";
      const group = node("div","","variant-confirmation");
      group.id = "variant-confirmation";
      group.setAttribute("role","group");
      group.setAttribute("aria-label","核对规格后前往对应订单");
      const mismatch = ["收到的规格和订单不同","到订单登记发错规格","wrong_item"];
      const change = ["规格一致，想改选其他规格","到订单查看退货选项",null];
      for (const [label,action,service] of (buyerChoice ? [change,mismatch] : [mismatch,change])) {
        const link = orderConsultLink(label,requestScope.sku,service,result.receipt_question || question,null,question);
        link.replaceChildren(node("strong",label),node("span",action));
        group.append(link);
      }
      const checkOrder = orderConsultLink("还没核对，先看订单规格",requestScope.sku,null,question,null,question);
      checkOrder.className = "variant-check-order";
      group.append(checkOrder);
      status.after(group);
    } else if (result.after_sales) {
      const orderAction = {wrong_item:"选订单，登记发错商品或规格",shortage:"选订单，登记缺少的物品",
        damage:"选订单，登记商品破损",receipt_issue:"选订单，核对收货问题",
        return:"选订单，查看这件商品的退货选项",cancel_line:"选订单，取消指定商品数量",
        exchange:"到订单中申请同款换货",receipt_progress:"查看已登记的问题",order_line:"查找我的订单"};
      const link = orderConsultLink(orderAction[result.after_sales_service] || "前往我的订单与售后",
        requestScope.sku,result.after_sales_service,result.receipt_question || question,result.after_sales_issue_id,question,result.after_sales_quantity);
      link.id = "question-order-link";
      link.setAttribute("aria-describedby",status.id);
      status.after(link);
    }
    if (result.history_options?.length) {
      const previous = node("div","","consult-history-choices");
      previous.id = "consult-history-choices";
      const choiceHeading = node("p",result.quantity_choices ? "按新数量核对" : "继续核对之前的问题");
      choiceHeading.id = "consult-history-choice-heading";
      previous.setAttribute("role","group");
      previous.setAttribute("aria-labelledby",choiceHeading.id);
      previous.append(choiceHeading);
      for (const text of result.history_options) {
        previous.append(button(text, () => {
          questionInput.focus({preventScroll:true});
          void askProduct(text);
        }));
      }
      status.after(previous);
    }
    if (result.revised_question || result.referenced_question) {
      const recovered = node("p","","consult-recovered-question");
      recovered.id = "consult-recovered-question";
      recovered.append(node("span",result.revised_question ? "按更正内容核对" : "继续核对"),
        node("strong",result.revised_question || result.referenced_question));
      status.before(recovered);
    }
    const parts = result.questions?.length ? renderQuestionParts(result.questions,sourcedPart) : null;
    if (result.buying) {
      const anchor = result.buying_first === false ? parts || get("consult-calculation") || status : status;
      renderBuyingFacts(result.buying,anchor);
    }
    if (result.stock_options) renderStockOptions(result.stock_options);
    if (result.offer_switch) renderOfferSwitch(result.offer_switch);
    if (result.offer_compare?.length === 2 && result.offer_compare.every(sku => selected.variants.some(item => item.id === sku))) {
      const link = node("a","对比这两个规格");
      link.id = "consult-offer-compare";
      link.href = comparisonLink(result.offer_compare);
      link.addEventListener("click",leaveForComparison);
      status.after(link);
    }
    const directoryFields = result.model_preparing ? Object.keys(brandSheetFacts(selected) || {}) : result.directory_fields;
    const sourceDirectory = directoryFields?.length ? {basis:"directory", fields:directoryFields} : null;
    renderFields(result.fields,result.recommendation || sourceDirectory,result.measurement_choices);
    if (result.model_preparing) {
      showConsultRetry(question,"继续查找");
      if (autoResume && questionInput.value === draftAtSubmit && lastRead === proofAtSubmit) {
        resumeWhenModelReady(question,keepDraft);
      }
    }
  } catch (error) {
    const timedOut = controller.signal.reason?.name === "TimeoutError";
    if (searchRequest === pending && (!controller.signal.aborted || timedOut)) {
      status.textContent = timedOut ? "查找超时。可以重试或直接核对商品资料。" :
        "暂时无法查找相关资料。你也可以直接点选资料项目。";
      showConsultRetry(question,"重试查找");
    }
  } finally {
    window.clearTimeout(deadline);
    if (searchRequest === pending) {
      searchRequest = null;
      syncConsultActions();
    }
  }
}
questionInput.addEventListener("input",() => {
  cancelModelWait();
  syncConsultActions();
});
guideShortcut.onclick = () => void askProduct(productGuideQuestion(selected,variant), true);
matClearanceExample.onclick = event => {
  const example = event.currentTarget.querySelector("span").textContent;
  questionInput.value = example;
  questionInput.focus();
  const measurementStart = example.indexOf("1");
  questionInput.setSelectionRange(measurementStart,measurementStart + 1);
  syncConsultActions();
};
productQuestionForm.onsubmit = event => {
  event.preventDefault();
  void askProduct(questionInput.value.trim());
};
clearConsult.onclick = () => {
  if (searchRequest) {
    searchRequest.controller.abort();
    searchRequest = null;
    syncConsultActions();
    status.textContent = "已取消查找，草稿仍可编辑。";
    questionInput.focus({preventScroll:true});
    return;
  }
  forgetConsultation();
  resetConsultation();
  renderFields();
  questionInput.focus({preventScroll:true});
};
get("quantity-minus").onclick = () => changeQuantity(chosenQuantity - 1,true);
get("quantity-plus").onclick = () => changeQuantity(chosenQuantity + 1,true);
quantity.oninput = () => {
  if (quantity.value !== "" && quantity.validity.valid) changeQuantity(quantity.valueAsNumber,true);
  else get("product-bundle-total").hidden = true;
};
quantity.onchange = () => changeQuantity(Number(quantity.value),true);
exactVariant.onchange = () => chooseVariant(selected.variants.find(item => item.id === exactVariant.value));
get("open-variant-combinations").onclick = () => {
  get("variant-combinations").open = true;
  exactVariant.focus();
};
get("consult-change-variant").onclick = event => openVariantChoices(event.currentTarget);
get("ask-variant").onclick = () => {
  if (get("product-question").hidden) get("consult-title").focus();
  else get("product-question-input").focus();
};
function refreshSearch(change = {}, historyEntry = false) {
  cancelSearchUpdate();
  pageIndex = 0;
  updateFacets({...filters(),...change});
  const entries = renderCatalogue();
  saveFilters(historyEntry);
  return entries;
}
const suggestionList = get("store-suggestions");
const suggestionPanel = get("store-suggestion-panel");
let searchSuggestions = [];
let activeSuggestion = -1;
let searchUpdate;

function closeSuggestions() {
  searchSuggestions = [];
  activeSuggestion = -1;
  suggestionPanel.hidden = true;
  query.setAttribute("aria-expanded","false");
  query.removeAttribute("aria-activedescendant");
}
function updateSearchClear() { get("clear-store-query").hidden = !query.value; }

function showSearchSuggestions(entries) {
  closeSuggestions();
  const term = normal(query.value);
  if ([...term].length < 2 || !products.length || document.activeElement !== query) return;
  const active = selected ? {query:query.value} : filters();
  const constrained = restrictCatalogue(active);
  const scope = constrained ? searchEntries(products,{...active,query:""}) : null;
  const values = (field,known) => scope ? [...new Set(scope.map(({item}) => item[field]).filter(Boolean))] : [...known.keys()];
  function matches(items,names,limit,maxRank = 2,key = normal) {
    const needle = key(term);
    const rank = value => {
      const label = key(value);
      return label === needle ? 0 : label.startsWith(needle) ? 1 : label.includes(needle) ? 2 : 3;
    };
    return items.map(item => ({item,rank:Math.min(...names(item).map(rank))}))
      .filter(entry => entry.rank <= maxRank).sort((a,b) => a.rank - b.rank).slice(0,limit).map(entry => entry.item);
  }
  const categories = matches(values("category",categoryPictures),categorySearchNames,2,2,categoryQueryKey);
  const brands = matches(values("brand",brandNames),name => [name,displayBrand(name)],2);
  const goods = matches(entries || searchEntries(products,active),({item}) => [item.name,item.original_name],4,3);
  const channel = !constrained && departments.find(group => group.label === term && categoryPictures.has(group.label));
  searchSuggestions = [
    ...(channel ? [{kind:"频道",value:channel.id,label:channel.label}] : []),
    ...categories.map(value => ({kind:"类目",value,label:displayCategory(value)})),
    ...brands.map(value => ({kind:"品牌",value,label:displayBrand(value)})),
    ...goods.map(({item,variants}) => {
      const sku = variants.find(variant => variant.stock > 0) || variants[0];
      const specific = specificMatch(item,variants,active);
      const facts = drinkwareFacts(item,sku);
      return {kind:"商品",value:specific ? sku.id : item.id,label:item.name,
        photo:specific ? variantPicture(item,sku) : previewImage(item),
        detail:[facts?.capacityLabel,specific ? attributeText(sku) : ""].filter(Boolean).join(" · ")};
    })
  ].slice(0,constrained ? 5 : 6);
  if (constrained) searchSuggestions.push({kind:"",label:"在全部商品中搜索"});
  if (!searchSuggestions.length) return;
  const scopeLabel = get("store-suggestion-scope");
  const restriction = [displayCategory(active.category) || (active.department && categoryLabel(active.department)),
    active.brand && displayBrand(active.brand)].filter(Boolean).join(" · ");
  scopeLabel.hidden = !constrained;
  scopeLabel.textContent = constrained ? "搜索范围 · " + (restriction || "已选筛选条件") : "";
  suggestionList.replaceChildren(...searchSuggestions.map(({kind,label,photo,detail},index) => {
    const choice = node("div","","search-choice");
    choice.id = "store-suggestion-" + index;
    choice.setAttribute("role","option");
    choice.setAttribute("aria-selected","false");
    choice.setAttribute("aria-label",[label,detail,kind].filter(Boolean).join(" "));
    const caption = node("span","","search-choice-caption");
    const name = node("span",label,"search-choice-name");
    const typed = query.value.trim();
    const hit = label.toLowerCase().indexOf(typed.toLowerCase());
    if (hit >= 0) name.replaceChildren(document.createTextNode(label.slice(0,hit)),
      node("mark",label.slice(hit,hit + typed.length)),document.createTextNode(label.slice(hit + typed.length)));
    caption.append(name);
    if (detail) caption.append(node("span",detail,"search-choice-detail"));
    if (kind) choice.append(optionPicture(photo),caption,node("span",kind,"search-choice-kind"));
    else { choice.classList.add("search-expand-scope"); choice.append(caption); }
    choice.onclick = () => chooseSuggestion(index);
    return choice;
  }));
  suggestionList.scrollTop = 0;
  suggestionPanel.hidden = false;
  query.setAttribute("aria-expanded","true");
}
function chooseSuggestion(index) {
  const choice = searchSuggestions[index];
  if (!choice) return;
  closeSuggestions();
  if (!choice.kind) { clearFilters(true); return; }
  if (choice.kind === "频道") {
    if (selected) location.assign("/?" + new URLSearchParams({dept:choice.value}));
    else {
      chooseDepartment(choice.value);
      get("store-heading").focus();
    }
    return;
  }
  if (choice.kind === "商品") {
    const href = "#product/" + encodeURIComponent(choice.value);
    if (selected) location.hash = href;
    else openCatalogueDetail(href,{scope:catalogueScope(),search:true,scroll:window.scrollY});
    return;
  }
  if (selected) {
    const parameters = choice.kind === "类目" ? {dept:departmentFor(choice.value),category:choice.value} : {brand:choice.value};
    location.assign("/?" + new URLSearchParams(parameters));
    return;
  }
  if (restrictCatalogue(filters())) {
    query.value = "";
    if (choice.kind === "类目") department ||= departmentFor(choice.value);
    refreshSearch(choice.kind === "类目" ? {category:choice.value} : {brand:choice.value},true);
  } else if (choice.kind === "类目") chooseDepartment(departmentFor(choice.value),choice.value);
  else chooseDepartment("","",true,choice.value);
  get("store-heading").focus();
}
query.addEventListener("keydown",event => {
  if (event.isComposing) return;
  if (searchUpdate !== undefined && ["ArrowDown","ArrowUp","Escape"].includes(event.key)) changedSearch();
  if (suggestionPanel.hidden && (event.key === "ArrowDown" || event.key === "ArrowUp")) showSearchSuggestions();
  if (suggestionPanel.hidden) return;
  if (event.key === "Escape") { event.preventDefault(); closeSuggestions(); return; }
  if (event.key === "Enter" && activeSuggestion >= 0) {
    event.preventDefault();
    chooseSuggestion(activeSuggestion);
    return;
  }
  if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
  event.preventDefault();
  const length = searchSuggestions.length;
  activeSuggestion = activeSuggestion === -1 ? (event.key === "ArrowDown" ? 0 : length - 1) :
    (activeSuggestion + (event.key === "ArrowDown" ? 1 : -1) + length) % length;
  for (const [index,option] of [...suggestionList.children].entries())
    option.setAttribute("aria-selected",String(index === activeSuggestion));
  const active = suggestionList.children[activeSuggestion];
  query.setAttribute("aria-activedescendant",active.id);
  active.scrollIntoView({block:"nearest"});
});
function changedSearch() {
  cancelSearchUpdate();
  updateSearchClear();
  if (catalogueState !== "ready") {
    catalogueDraft = true;
    return;
  }
  showSearchSuggestions(selected ? null : refreshSearch());
}
function cancelSearchUpdate() {
  clearTimeout(searchUpdate);
  searchUpdate = undefined;
}
function queueSearchUpdate() {
  cancelSearchUpdate();
  updateSearchClear();
  closeSuggestions();
  if (catalogueState !== "ready") {
    catalogueDraft = true;
    return;
  }
  searchUpdate = window.setTimeout(changedSearch,100);
}
query.oninput = event => { if (!event.isComposing) queueSearchUpdate(); };
query.addEventListener("compositionstart",() => {
  cancelSearchUpdate();
  closeSuggestions();
});
query.addEventListener("compositionend",queueSearchUpdate);
suggestionList.addEventListener("mousedown",event => event.preventDefault());
query.addEventListener("blur",closeSuggestions);
query.addEventListener("click",() => {
  if (searchUpdate === undefined && suggestionPanel.hidden) showSearchSuggestions();
});
get("clear-store-query").onclick = () => {
  query.value = "";
  query.focus();
  changedSearch();
};
category.onchange = () => refreshSearch({},true);
brand.onchange = () => refreshSearch();
axis.onchange = () => axis.value ? refreshSearch({option:""}) :
  refreshSearch({axis:axis2.value,option:option2.value,axis2:"",option2:""});
axis2.onchange = () => refreshSearch({option2:""});
option2.onchange = price.onchange = option.onchange = sourceFilter.onchange = stockFilter.onchange = sort.onchange = () => refreshSearch();
get("store-search").onsubmit = event => {
  event.preventDefault();
  closeSuggestions();
  if (catalogueState !== "ready") {
    if (catalogueState === "unavailable") void loadCatalogue();
    return;
  }
  let change = {};
  if (selected) {
    const term = query.value;
    const url = new URL(location.href);
    url.hash = "";
    window.history.pushState(null,"",url);
    route();
    query.value = term;
    department = "";
    price.value = "";
    sourceFilter.checked = stockFilter.checked = false;
    change = {category:"",brand:"",axis:"",option:"",axis2:"",option2:""};
  }
  refreshSearch(change);
  if (products.length) {
    const heading = get("store-heading");
    heading.focus();
    if (event.submitter && event.submitter.matches(":hover")) playMotion(heading,"results");
  }
};
get("clear-store-filters").onclick = () => clearFilters();
get("open-directory").onclick = showDirectory;
get("open-home-directory").onclick = get("open-directory").onclick;
get("close-directory").onclick = () => get("category-directory").close();
for (const rail of document.querySelectorAll("#store-departments,.leaf-navigation,.brand-rail")) {
  rail.addEventListener("focusin",event => {
    const control = event.target;
    if (!control.matches("button:focus-visible")) return;
    requestAnimationFrame(() => {
      if (document.activeElement !== control || rail.scrollWidth <= rail.clientWidth) return;
      const clip = rail.getBoundingClientRect();
      const target = control.getBoundingClientRect();
      if (target.left < clip.left) rail.scrollBy({left:target.left-clip.left,behavior:"instant"});
      else if (target.right > clip.right) rail.scrollBy({left:target.right-clip.right,behavior:"instant"});
    });
  });
}
get("clear-bench").onclick = () => {
  compareLines = [];
  get("bench-limit").hidden = true;
  paintBench();
  get("bench-feedback").textContent = "已清空对比清单。";
  focusAfterBench();
};
get("open-bench-compare").addEventListener("click",leaveForComparison);
get("shop-compare-link").addEventListener("click",leaveForComparison);
get("compare-selected").addEventListener("click",leaveForComparison);
for (const control of document.querySelectorAll("[data-story]"))
  control.onclick = () => activateStory(Number(control.dataset.story));
function showMarketFilters(open) {
  const control = get("market-filter-toggle");
  control.setAttribute("aria-expanded",String(open));
  control.textContent = open ? "收起筛选" : "筛选商品";
  get("market-filters").classList.toggle("filters-expanded",open);
}
get("market-filter-toggle").onclick = event => {
  const open = event.currentTarget.getAttribute("aria-expanded") !== "true";
  showMarketFilters(open);
  if (open && event.detail) playMotion(get("market-filters"),"results");
};
get("view-filter-results").onclick = () => {
  showMarketFilters(false);
  const count = get("store-count");
  count.focus({preventScroll:true});
  count.scrollIntoView({block:"start"});
};
get("product-sections").addEventListener("click",event => {
  const section = event.target.closest("button")?.dataset.section;
  if (section) get(section)?.focus();
});
get("selection-status").tabIndex = -1;
get("save-selection").onclick = event => confirmPurchase("save",event);
if (window.ResizeObserver) {
  const bench = get("compare-bench");
  let barFrame = 0;
  const resize = new ResizeObserver(() => {
    if (barFrame) return;
    barFrame = requestAnimationFrame(() => {
      barFrame = 0;
      const fixed = getComputedStyle(purchaseBar).position === "fixed";
      const height = fixed ? Math.ceil(purchaseBar.getBoundingClientRect().height) : 0;
      const benchHeight = Math.ceil(bench.getBoundingClientRect().height);
      document.documentElement.style.setProperty("--purchase-bar-height",height + "px");
      document.documentElement.style.setProperty("--compare-bar-height",benchHeight + "px");
    });
  });
  resize.observe(purchaseBar);
  resize.observe(bench);
}
get("buy-selected").onclick = event => confirmPurchase("buy",event);
async function confirmPurchase(action,event) {
  if (pendingPurchase) return;
  const {sku,quantity} = scope();
  if (!quantity || selected.category === "药品标签" || (!allowOrder && action === "buy")) return;
  const requested = variant;
  const attempt = {action};
  const focus = stockActionFocus(event);
  let continuation = event.currentTarget;
  resetPurchaseFeedback();
  pendingPurchase = attempt;
  if (action === "save") pendingSaves.set(sku,attempt);
  renderQuantity();
  try {
    await refreshAvailability([sku]);
    const inScope = pendingPurchase === attempt;
    if (action === "save" ? pendingSaves.get(sku) !== attempt : !inScope) return;
    if (quantity > requested.stock) {
      if (inScope) get("selection-status").textContent = requested.stock
        ? "库存刚刚变化，请核对可选数量后重试。"
        : "当前规格已缺货，请选择其他规格。";
      return;
    }
    if (inScope && quantity !== chosenQuantity) {
      get("selection-status").textContent = "所选数量已变化，请核对后重试。";
      return;
    }
    if (action === "buy") {
      beginCheckout([{sku,quantity}],"product");
      continuation = null;
    } else {
      const added = Boolean(saved?.add(requested,quantity,inScope));
      if (inScope) {
        const view = get("view-saved-after-add");
        view.hidden = !added;
        if (added) continuation = view;
      }
      if (added) playMotion(get("open-selection"),"confirm");
    }
  } catch {
    if (pendingPurchase === attempt) get("selection-status").textContent = "暂时无法核对库存，请重试。";
  } finally {
    if (pendingSaves.get(sku) === attempt) pendingSaves.delete(sku);
    if (pendingPurchase === attempt) {
      pendingPurchase = null;
      renderQuantity();
      focus?.(continuation?.disabled ? get("selection-status") : continuation);
    }
  }
}
function changePage(offset, control) {
  const anchor = {scope:catalogueScope(),pagination:control.id,top:control.getBoundingClientRect().top,
    scroll:window.scrollY};
  window.history.replaceState({...window.history.state,catalogueResume:anchor},"",location.href);
  pageIndex += offset;
  renderCatalogue();
  saveFilters(true);
  get("store-count").focus();
}
get("store-prev").onclick = event => changePage(-1,event.currentTarget);
get("store-next").onclick = event => changePage(1,event.currentTarget);
for (const control of document.querySelectorAll(".view-switch button")) {
  control.onclick = event => {
    if (catalogueView === control.dataset.view) return;
    catalogueView = control.dataset.view;
    renderCatalogue();
    saveFilters(true);
    if (event.detail) playMotion(list,"results");
  };
}
const syncProductRoute = () => {
  if (location.hash !== renderedHash) route();
};
function syncConsultationAccount() {
  if (consultMarker === window.ShopFAQAccount.marker()) return false;
  consultDrafts.clear();
  if (!selected) return false;
  forgetConsultation();
  resetConsultation();
  renderFields();
  return true;
}
window.addEventListener("shopfaq:customer-session",syncConsultationAccount);
window.addEventListener("storage",syncConsultationAccount);
document.querySelector(".product-breadcrumb .back-link").addEventListener("click",event => {
  if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  const state = window.history.state;
  const anchor = state?.catalogueOrigin || catalogueOrigin;
  if (anchor?.scope !== catalogueScope()) return;
  event.preventDefault();
  if (state?.directFromCatalogue) window.history.back();
  else {
    window.history.pushState({catalogueResume:anchor},"",anchor.scope);
    route();
  }
});
window.addEventListener("hashchange",syncProductRoute);
window.addEventListener("pagehide",cancelModelWait);
window.addEventListener("pageshow",event => {
  if (!event.persisted || !window.history.state?.restoreSelectionComparison) return;
  const {restoreSelectionComparison,...state} = window.history.state;
  window.history.replaceState(state,"");
  get("saved-dialog").querySelector(".open-full-compare:not([hidden])")?.focus({preventScroll:true});
});

function initializeCatalogue(data) {
  allowOrder = Boolean(data.checkout);
  get("price-filter").hidden = !allowOrder;
  for (const option of [...sort.options].filter(item => item.value.startsWith("price-"))) option.hidden = !allowOrder;
  products = data.products.map(product => ({...withBrandCataloguePhotos(product),department:departmentFor(product.category),
    inStock: product.variants.filter(item=>item.stock > 0).length,
    searchText:normal([
      product.name, product.original_name, product.brand, displayBrand(product.brand),
      ...categorySearchNames(product.category,[product.name,product.original_name].join(" ")),
      ...(searchTranslations[departmentFor(product.category)] || [])
        .filter(([pattern]) => pattern.test(normal(product.original_name || product.name))).map(([,text]) => text),
    ].join(" ")),
    searchId:normal(product.id),
    variants:product.variants.map(item => ({...item,searchId:normal(item.id),searchOptions:variantSearchOptions(item.attributes,displayAttribute,packLabel(item)),searchText:normal(
      [item.condition,...Object.values(item.attributes),attributeText(item)].join(" "))}))
  }));
  const channelData = departments.map(group=>({...group,items:products.filter(item=>item.department===group.id)}))
    .filter(group=>group.items.length);
  for (const item of [...products.filter(item => item.source_url),...products.filter(item => !item.source_url)]) {
    const cover = previewImage(item);
    if (!categoryPictures.has(item.category)) categoryPictures.set(item.category,cover);
    if (item.brand) brandNames.add(item.brand);
    if (!channelPictures.has(item.department)) channelPictures.set(item.department,cover);
  }
  const familyCover = products.find(item => familyOrder.get(item.id) === 0);
  if (familyCover) channelPictures.set("family",previewImage(familyCover));
  const petApparelCover = products.find(item => item.id === "RETAIL-ruffwear-8017299177555" && item.category === "宠物服饰");
  if (petApparelCover) categoryPictures.set(petApparelCover.category,previewImage(petApparelCover));
  buildDirectory(channelData);
  buildHomeCategories(channelData);
  for (const group of [{id:"",label:"全部商品"},...channelData]) {
    const control = button(group.label,() => browseCategory(group.id));
    control.dataset.department = group.id;
    get("store-departments").append(control);
  }
  const ordered = channelData.map(group => group.items);
  const merge = rows => Array.from({length:Math.max(0,...rows.map(group => group.length))}, (_, index) =>
    rows.flatMap(group => group[index] ? [group[index]] : [])).flat();
  const hasBrandPicture = product => product.image && product.source_url;
  products = [...merge(ordered.map(group => group.filter(hasBrandPicture))),
    ...merge(ordered.map(group => group.filter(product => !hasBrandPicture(product))))];
  for (const product of products) for (const variant of product.variants) variantIndex.set(variant.id,{product,variant});
  restoreFilters(catalogueDraft ? query.value : undefined);
  restoreBench();
  window.addEventListener("popstate", () => {
    const previousPage = pageIndex;
    if (restoreFilters()) {
      renderCatalogue();
      if (!selected && location.hash === renderedHash &&
          !scheduleCatalogueRestore(window.history.state?.catalogueResume) && previousPage !== pageIndex) {
        const count = get("store-count");
        count.focus({preventScroll:true});
        requestAnimationFrame(() => { if (document.activeElement === count) count.scrollIntoView({block:"nearest"}); });
      }
    }
    syncProductRoute();
  });
  window.addEventListener("pageshow",event => {
    if (!event.persisted) return;
    if (selected && !syncConsultationAccount()) {
      const stored = readConsultations().get(consultationScopeKey());
      if (stored?.consultRevision !== consultRevision) {
        resetConsultation(true);
        renderFields();
        restoreConsultation(stored);
      }
    }
    if (selected && consumeOrderConsultReturn()) {
      restoreConsultProof();
      get("consult-title").focus();
    }
    restoreBench();
    paintBench();
    const anchor = window.history.state?.catalogueResume;
    if (!selected && anchor?.compareSku) {
      get("compare-bench").querySelector("details").open = false;
      scheduleCatalogueRestore(anchor);
    }
  });
  buildCollections();
  buildQuickScenes();
  activateStory(0,false);
  saved = setupSaved(products,attributeText,valueText,allowOrder,refreshAvailability,showChoicePictures);
  renderCatalogue();
  get("open-home-directory").disabled = false;
  get("market-filter-toggle").hidden = false;
  get("market-filters").inert = false;
  sort.closest(".result-filters").inert = false;
  if (reopenSelection || reopenFavorites || reopenDirectory) {
    const url = new URL(location.href);
    for (const name of ["selection","favorites","directory"]) url.searchParams.delete(name);
    const {restoreSelectionComparison,...state} = window.history.state || {};
    window.history.replaceState(state,"",url);
  }
  saveFilters();
  route();
  updateSearchClear();
  if (reopenSelection) {
    const opener = get("open-selection");
    if (returnToSelectionCompare) opener.focus({preventScroll:true});
    opener.click();
    if (returnToSelectionCompare) get("saved-dialog").querySelector(".open-full-compare:not([hidden])")?.focus({preventScroll:true});
  } else if (reopenFavorites) get("open-favorites").click();
  else if (reopenDirectory) showDirectory();
}

const retryCatalogue = get("retry-store-catalogue");
async function loadCatalogue() {
  if (!["waiting","unavailable"].includes(catalogueState)) return;
  const status = get("store-count");
  const restoringFocus = document.activeElement === retryCatalogue;
  catalogueState = "loading";
  retryCatalogue.disabled = true;
  status.textContent = "正在读取商品目录…";
  list.setAttribute("aria-busy","true");
  try {
    const [data] = await Promise.all([request("/api/store/catalogue"),loadDrinkwareSpecs(),loadPeripheralSpecs(),loadWallLightSpecs(),loadTravelOrganizerSpecs(),loadSupplySpecs(),loadProductGuides(),loadTravelBundleContents()]);
    if (!Array.isArray(data?.products)) throw new Error("Invalid catalogue response");
    catalogueState = "applying";
    initializeCatalogue(data);
    catalogueState = "ready";
    retryCatalogue.hidden = true;
    if (restoringFocus && !selected && !reopenSelection) status.focus({preventScroll:true});
  } catch (error) {
    if (catalogueState === "applying") {
      catalogueState = "invalid";
      retryCatalogue.hidden = true;
      status.textContent = "商品目录加载失败，请刷新页面。";
      console.error(error);
    } else {
      catalogueState = "unavailable";
      status.textContent = "暂时无法读取商品目录，请重试。";
      retryCatalogue.hidden = false;
      retryCatalogue.disabled = false;
      if (restoringFocus) retryCatalogue.focus({preventScroll:true});
    }
  } finally { list.removeAttribute("aria-busy"); }
}
retryCatalogue.onclick = () => void loadCatalogue();
updateSearchClear();
void loadCatalogue();
