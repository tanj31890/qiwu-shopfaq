import {productSource,descriptionUrl} from "/store-source-links.js";

import {displayBrand,displayAttribute,groupDimensionLines,packLabel,variantLabel as spec,comparisonFacts} from "/store-locale.js";
import {categorySearchNames,departmentFor,displayCategory,drinkwareDisplayDetails,drinkwareSummary,loadDrinkwareSpecs,loadPeripheralSpecs,peripheralDisplayDetails,loadTravelOrganizerSpecs,loadSupplySpecs,brandSheetFacts,brandSheetDisplayDetails,loadWallLightSpecs,wallLightDisplayDetails,normal,searchEntries,variantSearchOptions,yuan} from "/store-taxonomy.js";
import {previewImage,variantPicture,withBrandCataloguePhotos} from "/store-media.js";
import {normalLinkClick,readCompareReturn,readComparison,relativeRoute,saveCompareReturn,saveComparison,shopRoute} from "/store-compare-state.js";
const get = id => document.getElementById(id);
const choose = get("compare-picker");
const query = get("picker-query");
const chooserRows = get("picker-results");
const selectedCount = get("compare-count");
const differences = get("differences-only");
const shortlist = [];
const index = new Map();
let products = [];
let pickerTarget = null;
let pickerOpener = null;
let nextPage = 0;
let tableObserver;
let unitPriceRequest;
const limits = 3;
const sizeFactors = {mm:1,cm:10,m:1000};
const identifierFields = new Set(["品牌货号","厂商型号或 SKU","货号","商品编码"]);
const catalogueForExpert = () => fetch("/api/commerce/comparison").then(response => {
  if (!response.ok) throw new Error("高级资料暂不可用，请刷新后重试。");
  return response.json();
});
const expertScripts = new Map();

function make(tag, value = "", className = "") {
  const element = document.createElement(tag);
  element.textContent = value;
  element.className = className;
  return element;
}
function action(label, handler, classes) {
  const button = make("button", label, classes);
  button.type = "button";
  button.onclick = handler;
  return button;
}
function link(label, href) {
  const control = make("a",label);
  control.href = href;
  return control;
}
function productUrl(variant, restoreColumn = false) {
  const comparison = new URL(location.href);
  if (restoreColumn) comparison.searchParams.set("column",variant.id);
  const source = shopRoute(comparison.searchParams.get("shop"));
  if (source) comparison.searchParams.set("shop",relativeRoute(source));
  else comparison.searchParams.delete("shop");
  const target = source ? new URL(source) : new URL("/",location.origin);
  if (target.searchParams.get("selection") === "compare") target.searchParams.delete("selection");
  const hash = "#product/" + encodeURIComponent(variant.id);
  if (target.hash.split("?")[0] !== hash) target.hash = hash;
  target.searchParams.set("comparison",relativeRoute(comparison));
  return relativeRoute(target);
}
function photoSources(item) {
  const picture = variantPicture(item.product,item.variant);
  if (!picture) return {missingColour:true};
  const url = item.variant?.image || item.product.image;
  return {url,preview:picture.url || picture,cover:picture.cover || (!item.variant?.image && item.product.cover)};
}
function photo(item, width, tag = "div", textFallback) {
  const surface = make(tag,"","compare-photo");
  const {url,preview,cover,missingColour} = photoSources(item);
  const small = width < 200;
  const blank = missingColour ? "暂无配色图" : small ? "无图" : "暂无商品图";
  const fallback = make("span",url ? (small ? "…" : "正在载入商品图") : blank);
  if (!missingColour) surface.setAttribute("aria-hidden","true");
  surface.append(fallback);
  if (preview) {
    const image = make("img");
    image.alt = "";
    image.decoding = "async";
    if (tag === "span") image.loading = "lazy";
    const source = new URL(preview,location.origin);
    if (source.origin !== location.origin) source.searchParams.set("width",width);
    const paths = [...new Set([source.href,url && new URL(url,location.origin).href,
      !textFallback && cover && new URL(cover,location.origin).href].filter(Boolean))];
    let next = 1;
    image.addEventListener("load",()=>{fallback.hidden=true;},{once:true});
    image.addEventListener("error",()=>{
      if (next < paths.length) { image.src = paths[next++]; return; }
      if (textFallback) surface.replaceWith(textFallback);
      else {
        image.hidden=true;
        fallback.textContent=small ? blank : "商品图暂不可用";
      }
    });
    image.src = source.href;
    surface.append(image);
  }
  return surface;
}
function labelField(value, name) {
  const unit = {mm:" 毫米",cm:" 厘米",m:" 米",count:" " + (value.display_unit || "件")}[value.unit] || "";
  return displayAttribute(name,String(value.value)) + unit;
}
function measurementKey(entry) {
  if (Object.hasOwn(sizeFactors,entry.unit)) {
    const [integer, fraction = ""] = String(entry.value).split(".");
    if (/^\d+$/.test(integer) && /^\d{0,6}$/.test(fraction)) {
      const decimal = BigInt(integer) * 1000000n + BigInt((fraction+"000000").slice(0,6));
      return "length:" + decimal * BigInt(sizeFactors[entry.unit]);
    }
  }
  return [entry.unit,entry.display_unit || "",String(entry.value)].join(":");
}
function asCell(details, field) {
  const values = details[field] || [];
  const labels = [...new Set(values.map(value=>labelField(value,field)))];
  const keys = [...new Set(values.map(measurementKey))];
  if (!keys.length) return {text:"资料未列明", tone:"compare-absent"};
  if (keys.length > 1) return {text:"资料有不同记载",tone:"compare-absent", originals:labels};
  return {text:labels[0], key:keys[0]};
}
function showReturnLink(params) {
  const back = get("compare-return");
  const source = shopRoute(params.get("shop"));
  back.hidden = !source;
  if (source) {
    back.textContent = source.searchParams.get("selection") === "compare" ? "‹ 返回选购清单" :
      source.hash.startsWith("#product/") ? "‹ 返回原商品" : "‹ 返回商品目录";
    back.href = relativeRoute(source);
  }
}
function scopeFromUrl() {
  shortlist.splice(0);
  const params = new URLSearchParams(location.search);
  const requested = params.getAll("sku");
  const load = requested.length ? requested : params.has("product") ? [] : readComparison();
  if (!requested.length && params.has("product")) {
    const fromDetail = [...index.values()].find(entry=>entry.variant.product === params.get("product") &&
      (!params.has("condition") || entry.variant.condition === params.get("condition")));
    if (fromDetail) load.push(fromDetail.variant.id);
  }
  const unknown = load.some(id=>!index.has(id)) || (!load.length && params.has("product"));
  const available = [...new Set(load.filter(id=>index.has(id)))];
  shortlist.push(...available.slice(0,limits));
  differences.checked = shortlist.length > 1 && params.get("diff") === "1";
  saveComparison(shortlist);
  if (!requested.length && !params.has("product") && shortlist.length) updateUrl();
  showReturnLink(params);
  const notice = get("compare-route-status");
  notice.hidden = !unknown && available.length <= limits;
  notice.textContent = unknown ? "部分链接规格已不可用，请重新选择。" : "已保留前 3 个规格。";
}
function updateUrl(column = null) {
  const uri = new URL(location.href);
  for (const key of ["sku","product","condition","column"]) uri.searchParams.delete(key);
  for (const id of shortlist) uri.searchParams.append("sku",id);
  if (shortlist.includes(column)) uri.searchParams.set("column",column);
  if (shortlist.length > 1 && differences.checked) uri.searchParams.set("diff","1");
  else uri.searchParams.delete("diff");
  if (shortlist.includes(uri.searchParams.get("add"))) uri.searchParams.delete("add");
  history.replaceState(history.state,"",uri);
  saveComparison(shortlist);
  get("compare-route-status").hidden = true;
}
function changeItems(column = null) {
  updateUrl(column);
  renderMain();
  renderSuggestions();
}
function remove(id) {
  const position = shortlist.indexOf(id);
  shortlist.splice(position,1);
  const nextPosition = Math.min(position,shortlist.length - 1);
  changeItems(shortlist[nextPosition]);
  const next = get("compare-content").querySelectorAll("h3 a")[nextPosition];
  (next || get("open-picker")).focus();
}
function renderProduct(entry, standalone = false) {
  const {product,variant} = entry;
  const area = make("div","",standalone ? "single-summary" : "comparison-product");
  if (!standalone) area.append(photo(entry,420));
  const heading = make("h3");
  const details=link(product.name,productUrl(variant,!standalone));
  if (!standalone) details.addEventListener("click",event=>{
    if (!normalLinkClick(event)) return;
    const route=new URL(location.href);
    route.searchParams.set("column",variant.id);
    window.history.replaceState(window.history.state,"",relativeRoute(route));
  });
  heading.append(details);
  area.append(make("p",displayBrand(product.brand) || displayCategory(product.category),"compare-brand"),heading,make("p",spec(variant),"compare-spec"));
  if (knownPrice(variant.price_cents)) {
    const price = make("p",packLabel(variant) ? "每份 " : "单价 ","compare-price");
    price.append(make("strong",yuan(variant.price_cents)));
    area.append(price);
  } else {
    area.append(make("p","暂无单价","compare-price compare-absent"));
  }
  const options = make("div","","single-actions");
  const change = product.variants.length>1 ? "更换规格" : "更换商品";
  const edit = action(change,event=>openPicker(variant.id,event.currentTarget));
  edit.setAttribute("aria-label",change + "：" + product.name + " " + spec(variant));
  const removeItem = action("移除",()=>remove(variant.id),"quiet-remove");
  removeItem.setAttribute("aria-label","移除：" + product.name + " " + spec(variant));
  options.append(edit,removeItem);
  area.append(options);
  return area;
}
function knownPrice(price) {
  return Number.isInteger(price) && price >= 0;
}
async function fetchUnitPrices(ids) {
  try {
    const response=await fetch("/api/store/compare-unit-prices",{
      method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({ids}),
      signal:AbortSignal.timeout(6000)
    });
    return response.ok ? await response.json() : null;
  } catch {
    return null;
  }
}
async function showUnitPrices(entries,container) {
  const ids=entries.map(entry=>entry.variant.id);
  const key=JSON.stringify(ids);
  if (unitPriceRequest?.key!==key) {
    unitPriceRequest={key,promise:fetchUnitPrices(ids)};
  }
  const data=await unitPriceRequest.promise;
  if (!data && unitPriceRequest?.key===key) unitPriceRequest=null;
  if (!container.isConnected || typeof data?.unit!=="string" || !data.unit || !data.items) return;
  const amounts=entries.map(({variant})=>{
    const amount=data.items[variant.id];
    return amount && knownPrice(variant.price_cents) && amount.pack_price_cents===variant.price_cents &&
      Number.isSafeInteger(amount.average_cents) && amount.average_cents>=0 && Number.isSafeInteger(amount.count) &&
      amount.count>0 && Number.isSafeInteger(amount.scale) && amount.scale>0 ? amount : null;
  });
  const valid=amounts.filter(Boolean);
  if (valid.length<Math.min(2,entries.length)) return;
  const label="每"+data.unit+"均价";
  const displayRate=amount=>amount.average_cents===0 && amount.pack_price_cents>0 ? "低于 ¥0.01" : yuan(amount.average_cents);
  container.querySelectorAll(".compare-price").forEach((price,index)=>{
    if (amounts[index]) price.firstChild.textContent="整份价 ";
  });
  if (entries.length===1) {
    const line=make("p","","single-unit-price");
    line.append(make("span",label),make("strong",displayRate(valid[0])));
    container.querySelector(".single-actions").before(line);
    return;
  }
  const body=container.tBodies[0];
  const partial=valid.length!==entries.length;
  const delta=body.querySelector("[data-price-delta]");
  if (delta) {
    delta.cells[0].textContent=partial ? "商品价差" : "整份价差";
    const prices=entries.map(({variant})=>variant.price_cents);
    const lowest=Math.min(...prices);
    const tied=prices.filter(price=>price===lowest).length;
    for (const [index,price] of prices.entries()) {
      if (price!==lowest || tied===prices.length) continue;
      delta.cells[index+1].textContent=(partial ? "售价" : "整份")+(tied>1 ? "并列最低" : "最低");
    }
  }
  // A free item and a positive sub-cent rate have different visible prices.
  const displayedRank=amount=>amount.average_cents===0 && amount.pack_price_cents>0 ? 0.5 : amount.average_cents;
  const ranks=valid.map(displayedRank);
  const lowest=Math.min(...ranks);
  const tied=ranks.filter(rank=>rank===lowest).length;
  const different=tied!==valid.length;
  if (differences.checked && !different) return;
  const row=make("tr","","unit-price-row"+(different ? " row-different" : ""));
  const header=make("th",label);header.scope="row";row.append(header);
  if (!different) header.append(make("span",partial ? "可比项同价" : "按分同价","price-rank-note"));
  for (const amount of amounts) {
    const value=make("td","",amount ? "" : "compare-absent");
    value.append(make("span",amount ? displayRate(amount) : "无可比资料","unit-price-value"));
    if (amount && different && displayedRank(amount)===lowest) {
      const scope=partial ? "可比项" : "均价";
      value.append(make("span",scope+(tied>1 ? "并列最低" : "最低"),"price-rank-note"));
    }
    row.append(value);
  }
  body.querySelector("[data-no-difference]")?.remove();
  body.prepend(row);
}
function showTable(content, entries, offset) {
  const viewport = make("div","","compare-table-scroll");
  viewport.id = "compare-table-scroll";
  viewport.tabIndex = 0;
  viewport.setAttribute("role","region");
  viewport.setAttribute("aria-label","商品规格对照表");
  const table = make("table","", "compare-table" + (entries.length===3 ? " cols-3" : ""));
  table.setAttribute("aria-label","所选规格对照");
  const columns=make("colgroup");
  entries.forEach(()=>columns.append(make("col")));
  columns.prepend(make("col"));
  table.append(columns);
  const head = make("thead"), top=make("tr");
  const name=make("th","对照项目");name.scope="col";top.append(name);
  for (const entry of entries) {
    const col=make("th");col.scope="col";col.append(renderProduct(entry));top.append(col);
  }
  head.append(top); table.append(head);
  const body = make("tbody");
  const details = entries.map(({product,variant})=>{
    const coreDetails = wallLightDisplayDetails(product,variant,peripheralDisplayDetails(product,variant,drinkwareDisplayDetails(product,variant,comparisonFacts(variant))));
    return brandSheetDisplayDetails(product,coreDetails);
  });
  const fields = [...new Set(details.flatMap(row=>Object.keys(row)))];
  const ordered = [...fields.filter(field=>!identifierFields.has(field)), ...fields.filter(field=>identifierFields.has(field))];
  const rows = [];
  const prices = entries.map(({variant})=>variant.price_cents);
  if (prices.every(knownPrice)) {
    const lowest = Math.min(...prices);
    const equal = prices.every(price=>price===lowest);
    const minimumLabel = prices.filter(price=>price===lowest).length>1 ? "并列最低价" : "最低价";
    rows.push(["与最低单价相差", prices.map(price=>({
      key:price, text:equal ? "同价" : price===lowest ? minimumLabel : "+" + yuan(price-lowest)
    }))]);
  }
  rows.push(["可选数量", entries.map(({variant})=>({
    key:variant.stock, text:variant.stock ? variant.stock + (packLabel(variant) ? " 份" : " 件") : "缺货"
  }))]);
  for (const field of ordered) rows.push([field,details.map(row=>asCell(row,field))]);
  const unverifiedRows = [];
  for (const [field,cells] of rows) {
    const keys = new Set(cells.flatMap(cell=>cell.key == null ? [] : [cell.key]));
    const differ = keys.size>1 && !identifierFields.has(field);
    const needsVerification = !identifierFields.has(field) &&
      (cells.some(cell=>cell.originals) || (keys.size>0 && cells.some(cell=>cell.key == null)));
    if (differences.checked && !differ && !needsVerification) continue;
    const row=make("tr","",differ ? "row-different" : "");
    if (field==="与最低单价相差") row.dataset.priceDelta="";
    const label=make("th",field);label.scope="row";row.append(label);
    for (const cell of cells) {
      const value=make("td",cell.text,cell.tone);
      if (field === "外部尺寸") groupDimensionLines(value);
      if (cell.originals) {
        const details=make("details");
        details.append(make("summary","查看记载"),...cell.originals.map(text=>make("p",text)));
        value.append(details);
      }
      row.append(value);
    }
    if (differences.checked && !differ) unverifiedRows.push(row);
    else body.append(row);
  }
  if (!body.rows.length) {
    const row=make("tr"),cell=make("td","暂未找到可确认的差异。");
    row.dataset.noDifference="";
    cell.colSpan=entries.length+1;row.append(cell);body.append(row);
  }
  if (!differences.checked) {
    const sourceRow=make("tr");
    const label=make("th","资料来源");label.scope="row";sourceRow.append(label);
    for (const {product,variant} of entries) {
      const cell=make("td");
      const record=productSource(product,variant);
      const source=record.archived ? link("商城留存资料",descriptionUrl(productUrl(variant,true))) :
        record.url ? link("品牌商品资料",record.url) : link("商品资料",productUrl(variant));
      if (record.url) source.rel="noreferrer";
      cell.append(source); sourceRow.append(cell);
    }
    body.append(sourceRow);
  }
  table.append(body);
  if (unverifiedRows.length) {
    const toggle=action("查看待核对资料（" + unverifiedRows.length + "）",()=>{
      const expanded=toggle.getAttribute("aria-expanded")==="true";
      toggle.setAttribute("aria-expanded",String(!expanded));
      toggle.textContent=(expanded ? "查看" : "收起")+"待核对资料（" + unverifiedRows.length + "）";
      if (expanded) {
        unverifiedRows.forEach(row=>row.remove());
        return;
      }
      body.append(...unverifiedRows);
      const first=unverifiedRows[0].cells[0];
      first.tabIndex=-1;
      first.focus({preventScroll:true});
      const navigation=content.querySelector(".compare-column-nav");
      window.scrollTo({top:window.scrollY + first.getBoundingClientRect().top - (navigation?.offsetHeight || 0) - 12});
    },"compare-unverified");
    toggle.setAttribute("aria-expanded","false");
    toggle.setAttribute("aria-controls",viewport.id);
    content.append(toggle);
  }
  viewport.append(table);
  content.append(viewport);
  void showUnitPrices(entries,table);
  viewport.scrollLeft = offset ?? 0;
  const returnSku=offset===null ? new URLSearchParams(location.search).get("column") : null;
  attachColumnNavigation(viewport,top,entries,returnSku);
}
function attachColumnNavigation(viewport, header, entries, returnSku) {
  const nav=make("div","","compare-column-nav");
  const controls=make("div","","compare-column-controls");
  controls.setAttribute("role","group");
  controls.setAttribute("aria-label","定位商品列");
  const reminder=make("p","横向滑动可查看其余规格。","compare-scroll-note");
  reminder.id="compare-scroll-instructions";
  const current=make("div","","compare-column-current");
  const name=make("strong");
  const variant=make("span");
  current.append(name,variant);
  nav.append(controls,current,reminder);
  let offsets=[];
  let active=-1;
  const previews=entries.map(entry=>photoSources(entry).preview);
  const buttons=entries.map(({product,variant},i)=>{
    const button=action("",()=>{
      viewport.scrollLeft=offsets[i];
      setActive(i);
    });
    button.setAttribute("aria-label","第 " + (i+1) + " 列：" + product.name + " " + spec(variant));
    button.setAttribute("aria-controls",viewport.id);
    button.title=product.name + " · " + spec(variant);
    const samePhoto = entries.filter((_,position)=>position!==i && previews[position]===previews[i]);
    const comparable = samePhoto.length ? samePhoto : entries.filter((entry,position)=>position!==i && entry.product.id===product.id);
    const attrs=Object.entries(variant.attributes);
    const distinct=attrs.find(([field,value])=>comparable.every(other=>other.variant.attributes[field]!==value));
    let label=attrs.length ? spec(variant) : "第 " + (i+1) + " 列";
    if (distinct) {
      const [field,value]=distinct;
      label=packLabel(variant,field) || displayAttribute(field,value);
      if (field==="尺码" && /^\d+(?:\.\d+)?$/.test(label)) label+="码";
      if (field==="颜色") {
        const withoutCode = text => text.replace(/\s*（\d+）$/,"");
        const short = withoutCode(label);
        if (comparable.every(other=>withoutCode(displayAttribute(field,other.variant.attributes[field] || ""))!==short)) label=short;
      }
    }
    const text=make("span",label,"compare-column-option");
    button.append(previews[i] && !samePhoto.length ? photo({product,variant},96,"span",text) : text);
    controls.append(button);
    return button;
  });
  controls.addEventListener("keydown",event=>{
    const index=buttons.indexOf(event.target);
    const next={ArrowLeft:index-1,ArrowRight:index+1,Home:0,End:buttons.length-1}[event.key];
    if (index<0 || !Number.isInteger(next)) return;
    event.preventDefault();
    const selected=buttons[Math.max(0,Math.min(buttons.length-1,next))];
    selected.focus({preventScroll:true});
    selected.click();
  });
  function setActive(index) {
    if (index===active) return;
    active=index;
    buttons.forEach((button,i)=>button.setAttribute("aria-pressed",String(i===index)));
    name.textContent=name.title=entries[index].product.name;
    variant.textContent=variant.title=spec(entries[index].variant);
  }
  function trackColumn() {
    if (!offsets.length) return;
    const distance=i=>Math.abs(offsets[i]-viewport.scrollLeft);
    const nearest=offsets.reduce((best,_,i)=>distance(i)+1<distance(best) ? i : best,Math.max(0,active));
    setActive(nearest);
  }
  const checkWidth=()=>{
    const maximum=viewport.scrollWidth-viewport.clientWidth;
    if (maximum>1) {
      if (!nav.isConnected) viewport.before(nav);
      viewport.setAttribute("aria-describedby",reminder.id);
      viewport.dataset.columnsOverflow="";
      const left=viewport.getBoundingClientRect().left;
      const middle=(viewport.clientWidth+header.cells[0].offsetWidth)/2;
      const columns=[...header.cells].slice(1);
      offsets=columns.map(col=>{
        const bounds=col.getBoundingClientRect();
        return Math.max(0,Math.min(maximum,bounds.left-left+viewport.scrollLeft+bounds.width/2-middle));
      });
      offsets[0]=0;
      offsets[offsets.length-1]=maximum;
      trackColumn();
    } else {
      if (nav.contains(document.activeElement)) viewport.focus({preventScroll:true});
      nav.remove();
      viewport.removeAttribute("aria-describedby");
      delete viewport.dataset.columnsOverflow;
      offsets=[];
    }
  };
  viewport.addEventListener("scroll",trackColumn,{passive:true});
  checkWidth();
  const returnIndex=entries.findIndex(({variant})=>variant.id===returnSku);
  if (offsets[returnIndex]!==undefined) {
    viewport.scrollLeft=offsets[returnIndex];
    setActive(returnIndex);
  }
  tableObserver=new ResizeObserver(checkWidth);
  tableObserver.observe(viewport);
}
function starterPairs() {
  // Each pair compares products made for the same use. Resolve the available SKU from today's catalogue.
  const pairings = [
    ["家居收纳", "RETAIL-yamazaki-7879285899351", "RETAIL-yamazaki-7763158171735"],
    ["机械键盘", "RETAIL-keychron-9679400239193", "RETAIL-keychron-8113885184089"]
  ];
  const shelf=make("div","","pair-shelf");
  for (const [label,...ids] of pairings) {
    const entries=ids.map(id=>{
      const product=products.find(item=>item.id===id);
      const variant=product?.variants.find(item=>item.stock > 0);
      return {product,variant};
    });
    if (entries.some(entry=>!entry.variant)) continue;
    const button=action("",()=>{
      shortlist.splice(0,shortlist.length,...entries.map(entry=>entry.variant.id));
      changeItems();
      get("differences-only").focus();
    },"pair-choice");
    const pictures=make("span","","pair-pictures");
    for (const {product} of entries) pictures.append(photo({product},260));
    const caption=make("span","","pair-caption");
    caption.append(make("strong",label),make("span","对比这两款","pair-action"));
    const items=entries.map(entry=>entry.product.name).join("、");
    button.setAttribute("aria-label","对比" + label + "：" + items);
    button.append(pictures,caption,make("span",items,"pair-names"));
    shelf.append(button);
  }
  return shelf;
}
function renderMain(offset = null) {
  tableObserver?.disconnect();
  const content=get("compare-content");
  const entries=shortlist.map(id=>index.get(id));
  const available=entries.length;
  const id = new URL(location.href).searchParams.get("add");
  const candidate = !shortlist.includes(id) && index.get(id);
  const pending = get("compare-candidate");
  pending.hidden = !candidate;
  if (candidate) {
    get("compare-candidate-label").textContent = "要对比的规格：" + candidate.product.name + " · " + spec(candidate.variant);
    const add = get("append-compare-candidate");
    const replace = get("replace-compare-candidate");
    const full = available >= limits;
    add.hidden = full;
    replace.hidden = !full;
    add.onclick = () => { shortlist.push(id); changeItems(id); get("compare-workbench").focus(); };
    if (full) {
      const slot = get("compare-candidate-slot");
      const submit = replace.querySelector("button");
      const selection = shortlist.includes(slot.value) ? slot.value : "";
      slot.replaceChildren(new Option("请选择",""),...entries.map(({product,variant},column)=>
        new Option("第 " + (column + 1) + " 列 · " + product.name + " · " + spec(variant),variant.id)));
      slot.value = selection;
      submit.disabled = !selection;
      slot.onchange = () => { submit.disabled = !slot.value; };
      replace.onsubmit = event => {
        event.preventDefault();
        const position = shortlist.indexOf(slot.value);
        if (position < 0) return;
        shortlist[position] = id;
        changeItems(id);
        content.querySelectorAll(".comparison-product h3 a")[position].focus();
      };
    }
  }
  get("open-picker").disabled = !products.length || available >= limits;
  get("clear-comparison").hidden = !available;
  get("difference-label").hidden = available < 2;
  if (available < 2) differences.checked = false;
  selectedCount.textContent = available ? "已选 " + available + " / 3 个规格" : "还未选择商品";
  content.replaceChildren();
  if (available>=2) return showTable(content,entries,offset);
  if (available===1) {
    const row=make("article","","compare-single");
    row.append(photo(entries[0],360),renderProduct(entries[0],true));
    const specs=brandSheetFacts(entries[0].product);
    if (specs) {
      const list=make("dl","","single-facts");
      for (const [label,value] of Object.entries(specs)) list.append(make("dt",label),make("dd",value));
      row.append(list);
    }
    content.append(row);
    void showUnitPrices(entries,row);
  }
  const empty=make("section","","compare-empty");
  if (available) {
    empty.append(make("p","再选一个商品或同款的其他规格，开始对照。"));
  } else {
    const pairs=starterPairs();
    if (pairs.childElementCount) {
      empty.append(make("h3","从同类商品开始"),make("p","选择一组商品直接对照，或用「添加商品」自己选。"),pairs);
    } else empty.append(make("p","选择「添加商品」并选定规格，即可开始对照。"));
  }
  content.append(empty);
}
function suggested() {
  const activeSku = shortlist.length ? index.get(shortlist[0]) : null;
  const active = activeSku?.product;
  const preferred = new Set(shortlist.map(id=>index.get(id).product.id));
  const candidates = products.filter(product=>!preferred.has(product.id));
  const score = product => {
    const attrs=activeSku?.variant.attributes;
    const similar=attrs && Object.keys(attrs).length && product.variants.some(variant=>
      Object.entries(attrs).some(([key,value])=>variant.attributes[key]===value));
    return (active && product.category===active.category ? 8 : 0) +
      (active?.brand && product.brand===active.brand ? 4 : 0) +
      (similar ? 2 : 0) + (product.image ? 1 : 0);
  };
  return candidates.map(product=>({product,score:score(product)})).sort((a,b)=>b.score-a.score).map(entry=>entry.product);
}
function renderSuggestions() {
  const area=get("compare-suggestions");
  area.replaceChildren();
  const candidates=suggested();
  const category=shortlist.length ? index.get(shortlist[0]).product.category : null;
  const related=category ? candidates.filter(product=>product.category===category) : [];
  get("suggestion-heading").textContent = related.length ? "同类商品" : "选商品";
  let suggestions = related.length ? related : candidates;
  if (!shortlist.length) {
    const categories=new Set();
    const withPhotos=candidates.filter(product=>previewImage(product)?.startsWith("/store-thumbs/"));
    suggestions=[...withPhotos,...candidates].filter(product=>{
      if (categories.has(product.category)) return false;
      categories.add(product.category);
      return true;
    });
  }
  for (const product of suggestions.slice(0,4)) {
    const suggestion = action("",event=>openPicker(null,event.currentTarget,product.id),"suggestion-row");
    suggestion.disabled = shortlist.length >= limits;
    suggestion.setAttribute("aria-label","将" + product.name + "加入对比");
    const plus=make("span","+","suggestion-plus");plus.setAttribute("aria-hidden","true");
    const info=make("span","","suggestion-copy");
    info.append(make("small",displayBrand(product.brand) || displayCategory(product.category)),make("span",product.name));
    suggestion.append(photo({product},120),info,plus);
    area.append(suggestion);
  }
}
function openPicker(target, opener, productId) {
  pickerTarget=target;
  pickerOpener=opener;
  const current=target ? index.get(target).product : products.find(product=>product.id===productId);
  query.value=current?.name || "";
  get("picker-title").textContent=target ? "更换商品规格" : "添加到对比";
  nextPage=0;
  renderPicker();
  choose.showModal();
  query.focus();
}
function renderPicker() {
  const search=query.value.trim();
  const preferred=pickerTarget ? [index.get(pickerTarget).product] : [];
  const matches=search ? searchEntries(products,{query:search}) :
    [...preferred,...suggested().filter(product=>!preferred.includes(product)), ...products.filter(product=>
      shortlist.some(id=>index.get(id).product.id===product.id) && !preferred.includes(product))]
      .map(item => ({item,variants:item.variants}));
  const shown=matches.slice(0,8*(nextPage+1));
  get("reset-picker").hidden=!query.value;
  get("picker-status").textContent=matches.length ? "找到 " + matches.length + " 款商品" : "未找到商品，试试品牌、商品名或规格。";
  chooserRows.replaceChildren();
  for (const {item:product,variants} of shown) {
    const row=make("article","","picker-product");
    const summary=make("div");
    summary.append(make("h3",product.name));
    const controls=make("div","","picker-select");
    const label=make("label","选择规格");
    const select=make("select");
    const taken=new Set(shortlist.filter(id=>id!==pickerTarget));
    const labels = new Map();
    for (const variant of variants) labels.set(spec(variant),(labels.get(spec(variant)) || 0) + 1);
    for (const variant of variants) {
      const label = spec(variant);
      const suffix = labels.get(label)>1 ? " · " + variant.id : "";
      const option=new Option(label + suffix + (variant.stock ? "" : "（缺货）"),variant.id);
      option.disabled=taken.has(variant.id);
      select.append(option);
    }
    if (variants.some(item=>item.id===pickerTarget)) select.value=pickerTarget;
    else {
      const first=variants.find(item=>item.stock && !taken.has(item.id)) || variants.find(item=>!taken.has(item.id));
      select.value=first?.id || "";
    }
    select.disabled=!variants.some(item=>!taken.has(item.id));
    const productFacts=make("p","","picker-quote");
    const quote=make("output","","picker-quote");
    const update=()=>{
      const chosen=index.get(select.value)?.variant;
      add.disabled=!chosen || taken.has(select.value);
      productFacts.textContent=chosen ? drinkwareSummary(product,chosen) : "";
      if (productFacts.textContent) quote.before(productFacts);
      else productFacts.remove();
      quote.textContent=chosen ? [yuan(chosen.price_cents),chosen.stock ? "可选 " + chosen.stock + " 件" : "缺货"].filter(Boolean).join(" · ") : "";
    };
    const add=action(pickerTarget ? "应用" : "加入对比",()=>{
      if (taken.has(select.value) || !index.has(select.value)) return;
      if (pickerTarget) {
        const position=shortlist.indexOf(pickerTarget);
        if (position<0) return;
        shortlist[position]=select.value;
      } else {
        if (shortlist.length>=limits) return;
        shortlist.push(select.value);
      }
      choose.close();
      changeItems();
      (get("open-picker").disabled ? get("clear-comparison") : get("open-picker")).focus();
    },"primary");
    select.onchange=update;
    label.append(select);
    controls.append(label,add);
    summary.append(controls,quote);
    update();
    if (select.disabled) summary.append(make("p","这些规格已在对比清单中。"));
    row.append(photo({product},160),summary);
    chooserRows.append(row);
  }
  if (shown.length<matches.length) chooserRows.append(action("显示更多商品",()=>{nextPage++;renderPicker(); document.querySelectorAll(".picker-select select")[shown.length]?.focus();}));
}
function script(path) {
  if (!expertScripts.has(path)) {
    const load = new Promise((resolve,reject)=>{
      const element=document.createElement("script");element.src=path;
      element.onload=resolve;
      element.onerror=()=>{element.remove();expertScripts.delete(path);reject(new Error("高级工具加载失败，请重开后重试。"));};
      document.head.append(element);
    });
    expertScripts.set(path,load);
  }
  return expertScripts.get(path);
}
async function loadAdvanced() {
  if (!get("advanced").open) return;
  const status=get("advanced-status");
  status.hidden=false;status.textContent="正在打开高级核验…";
  try {
    if (!window.shopfaqCompareData) {
      window.shopfaqCompareData=catalogueForExpert();
      window.shopfaqCompareData.catch(()=>{window.shopfaqCompareData=null;});
    }
    await window.shopfaqCompareData;
    await Promise.all([script("/compare.js"),script("/field-help.js")]);
    status.hidden=true;
  } catch (e) { status.textContent=e.message; }
}
get("advanced").addEventListener("toggle",loadAdvanced);
document.querySelector(".expert-link").addEventListener("click",()=>{get("advanced").open=true;});
if (location.hash==="#advanced") get("advanced").open=true;

get("open-picker").onclick=event=>openPicker(null,event.currentTarget);
get("compare-return").onclick=event=>{
  if (!normalLinkClick(event)) return;
  const anchor = readCompareReturn();
  const source = shopRoute(event.currentTarget.href);
  if (anchor && source && anchor.scope === relativeRoute(source)) saveCompareReturn({...anchor,returning:true});
};
get("close-picker").onclick=()=>choose.close();
choose.addEventListener("close",()=>{if (choose.contains(document.activeElement)) pickerOpener?.focus();});
query.addEventListener("keydown",event=>{
  if (event.key !== "Escape" || event.isComposing) return;
  event.preventDefault();
  choose.close();
});
query.oninput=event=>{if (!event.isComposing) {nextPage=0;renderPicker();}};
query.addEventListener("compositionend",()=>{nextPage=0;renderPicker();});
get("reset-picker").onclick=()=>{query.value="";nextPage=0;renderPicker();query.focus();};
differences.onchange=()=>{
  const offset=get("compare-table-scroll")?.scrollLeft || 0;
  updateUrl();
  renderMain(offset);
};
get("clear-comparison").onclick=()=>{shortlist.splice(0);changeItems();get("open-picker").focus();};
window.addEventListener("popstate",()=>{scopeFromUrl();renderMain();renderSuggestions();});

async function fetchCatalogue() {
  for (const delay of [0,180]) {
    if (delay) await new Promise(resolve=>setTimeout(resolve,delay));
    try {
      const response=await fetch("/api/store/catalogue",{signal:AbortSignal.timeout(6000),cache:"no-cache"});
      if (response.ok) return await response.json();
      if (response.status<500) break;
    } catch {}
  }
  throw new Error("商品目录暂不可用。");
}
const retryCatalogue=get("retry-compare-catalogue");
async function loadCatalogue(returnFocus=false) {
  showReturnLink(new URLSearchParams(location.search));
  retryCatalogue.hidden=true;
  selectedCount.textContent="正在读取商品目录…";
  try {
    const [data]=await Promise.all([fetchCatalogue(),loadDrinkwareSpecs(),loadPeripheralSpecs(),loadWallLightSpecs(),loadTravelOrganizerSpecs(),loadSupplySpecs()]);
    products=data.products.map(product=>({...withBrandCataloguePhotos(product),
      department:departmentFor(product.category),
      searchId:normal(product.id),
      searchText:normal([product.name,product.original_name,product.brand,displayBrand(product.brand),
        displayCategory(product.category),...categorySearchNames(product.category,[product.name,product.original_name].join(" "))].filter(Boolean).join(" ")),
      variants:product.variants.map(variant=>({...variant,searchId:normal(variant.id),
        searchOptions:variantSearchOptions(variant.attributes,displayAttribute,packLabel(variant)),
        searchText:normal([variant.condition,spec(variant),...Object.values(variant.attributes)].join(" "))}))
    }));
    index.clear();
    for (const product of products) for (const variant of product.variants) index.set(variant.id,{product,variant});
    scopeFromUrl();renderMain();renderSuggestions();
    if (returnFocus) get("compare-workbench").focus();
  } catch {
    selectedCount.textContent="商品目录暂不可用。";
    retryCatalogue.hidden=false;
    if (returnFocus) retryCatalogue.focus();
  }
}
retryCatalogue.onclick=()=>void loadCatalogue(true);
void loadCatalogue();
