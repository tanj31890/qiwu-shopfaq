
import {displayBrand,comparisonFacts,packLabel,purchaseQuantityLabel} from "/store-locale.js";
import {previewImage,variantPicture} from "/store-media.js";
import {displayCategory,hasTravelBundle,normal,travelOrderQuantity,yuan} from "/store-taxonomy.js";
import {comparisonLink,normalLinkClick} from "/store-compare-state.js";

const key = "shopfaq:shopping:v1";
const skippedKey = "shopfaq:shopping-skipped:v1";
const comparedKey = "shopfaq:shopping-compared:v1";
const get = id => document.getElementById(id);

function make(tag, text = "", className = "") {
  const el = document.createElement(tag);
  el.textContent = text;
  el.className = className;
  return el;
}
function control(text, action) {
  const el = make("button", text);
  el.type = "button";
  el.onclick = action;
  return el;
}
export function stockActionFocus(event) {
  const control = event.currentTarget;
  if (event.detail !== 0 || document.activeElement !== control) return null;
  return target => {
    if (document.activeElement === document.body || document.activeElement === control) target?.focus();
  };
}
function validPrice(cents) {
  return Number.isSafeInteger(cents) && cents >= 0;
}
function goTo(id, text, exit, count) {
  const link = make("a", text);
  link.href = "#product/" + encodeURIComponent(id) + (count ? "?quantity=" + count : "");
  link.onclick = event => { if (normalLinkClick(event)) exit(); };
  return link;
}
function productPhoto(source,cover,eager,allowCover) {
  const frame = make("div", "", "basket-photo");
  frame.setAttribute("aria-hidden", "true");
  const image = make("img");
  image.alt = "";
  image.decoding = "async";
  image.loading = eager ? "eager" : "lazy";
  const showCover = allowCover && cover?.startsWith("/") && !source.startsWith("/");
  if (showCover) {
    const placeholder = make("img");
    placeholder.alt = "";
    placeholder.src = cover;
    frame.append(placeholder,make("span","商品图","basket-photo-label"));
    image.className = "basket-pending-photo";
    image.onload = () => {
      image.onload = null;
      image.className = "";
      frame.replaceChildren(image);
    };
  }
  const original = new URL(source,location.origin);
  const url = new URL(original.href);
  if (url.origin !== location.origin && url.hostname.endsWith("shopify.com")) url.searchParams.set("width",240);
  image.onerror = () => {
    if (image.src !== original.href) image.src = original.href;
    else if (showCover) image.hidden = true;
    else frame.hidden = true;
  };
  image.src = url.href;
  frame.append(image);
  return frame;
}
function getState() {
  try {
    const value = JSON.parse(localStorage.getItem(key) || "null");
    const saved = Array.isArray(value?.saved) ? value.saved : [];
    const favorites = Array.isArray(value?.favorites) ? [...new Set(value.favorites.filter(id => typeof id === "string"))] : [];
    const remembered = value?.favoriteVariants;
    return {
      favorites,
      favoriteVariants:Object.fromEntries(favorites.filter(id => typeof remembered?.[id] === "string").map(id => [id,remembered[id]])),
      saved: [...new Map(saved.filter(line => typeof line?.id === "string" && Number.isSafeInteger(line.count) && line.count > 0)
        .map(line => [line.id, {id:line.id, count:line.count}])).values()]
    };
  } catch { return null; }
}
const emptyState = () => ({favorites:[],favoriteVariants:{},saved:[]});

const headerCounts = [...document.querySelectorAll("[data-header-saved]")];
if (headerCounts.length) {
  function renderCounts() {
    const shopping = getState() || emptyState();
    for (const link of headerCounts) link.querySelector("span").textContent = shopping[link.dataset.headerSaved].length;
  }
  renderCounts();
  window.addEventListener("pageshow",renderCounts);
  window.addEventListener("storage",event => {
    if (event.key === key || event.key === null) renderCounts();
  });
}

function readSelection(key, limit) {
  try {
    const value = JSON.parse(sessionStorage.getItem(key));
    return new Set(Array.isArray(value) ? [...new Set(value.filter(id => typeof id === "string"))].slice(0,limit) : []);
  } catch { return new Set(); }
}

export function beginCheckout(lines, source = "saved") {
  const returnTo = location.pathname + location.search + location.hash;
  sessionStorage.setItem("shopfaq:checkout:v1",JSON.stringify({lines,request:crypto.randomUUID(),source,returnTo}));
  location.assign("/after-sales?checkout=1");
}

export function setupSaved(items, attributes, valueText, allowOrder, refreshAvailability, showChoicePictures) {
  const groups = new Map(items.map(item => [item.id, item]));
  const variants = new Map(items.flatMap(item => item.variants.map(variant => [variant.id, {item, variant}])));
  const dialog = get("saved-dialog");
  let dialogOpener;
  const records = get("saved-items");
  const comparison = get("saved-compare");
  const body = make("div", "", "basket-body");
  records.before(body);
  const compareActions = make("div","","basket-compare-actions");
  const compareStatus = make("p");
  compareStatus.setAttribute("role","status");
  const openPage = make("a","打开完整商品对比","open-full-compare");
  openPage.onclick = event => {
    if (normalLinkClick(event)) history.replaceState({...history.state,restoreSelectionComparison:true},"");
  };
  compareActions.append(compareStatus,openPage);
  body.before(compareActions);
  const chooseAll = make("input");
  chooseAll.type = "checkbox";
  chooseAll.id = "saved-select-all";
  chooseAll.onchange = () => {
    if (!changing.size) editMessage = "";
    for (const line of state.saved.filter(purchasable)) setSkipped(line.id,!chooseAll.checked);
    saveSkipped();
    render();
  };
  const selectionTools = make("label", "", "basket-select-tools");
  selectionTools.append(chooseAll,"全选可下单规格");
  body.append(selectionTools,records,comparison);
  const favoriteSearch = make("input");
  favoriteSearch.id = "favorites-query";
  favoriteSearch.type = "search";
  favoriteSearch.placeholder = "商品、品牌或规格";
  favoriteSearch.maxLength = 120;
  favoriteSearch.setAttribute("aria-label","搜索收藏");
  favoriteSearch.oninput = event => {
    if (!event.isComposing) { render(); body.scrollTop = 0; }
  };
  favoriteSearch.addEventListener("compositionend",() => { render(); body.scrollTop = 0; });
  const clearSearch = control("清除搜索",() => {
    favoriteSearch.value = "";
    render();
    body.scrollTop = 0;
    favoriteSearch.focus();
  });
  clearSearch.id = "clear-favorites-query";
  const favoriteTools = make("div","","favorites-search");
  favoriteTools.append(favoriteSearch,clearSearch);
  const favoriteFeedback = make("div","","basket-removal-feedback");
  const favoriteStatus = make("p");
  favoriteStatus.setAttribute("role","status");
  const undo = control("撤销移除",undoFavorite);
  undo.id = "undo-favorite";
  favoriteFeedback.append(favoriteStatus,undo);
  body.before(favoriteTools,favoriteFeedback);
  const selectionFeedback = make("div","","basket-removal-feedback");
  const selectionStatus = make("p");
  selectionStatus.id = "selection-removal-status";
  selectionStatus.setAttribute("role","status");
  const undoRemoval = control("撤销移除",undoSelection);
  undoRemoval.id = "undo-selection";
  undoRemoval.setAttribute("aria-describedby",selectionStatus.id);
  selectionFeedback.append(selectionStatus,undoRemoval);
  body.before(selectionFeedback);
  const footer = make("div", "", "saved-footer");
  const total = make("div", "", "basket-total");
  total.setAttribute("aria-live", "polite");
  total.setAttribute("aria-atomic", "true");
  const checkout = control("",confirmCheckout);
  checkout.className = "primary";
  checkout.id = "begin-checkout";
  const error = make("p");
  error.id = "saved-checkout-error";
  error.tabIndex = -1;
  error.setAttribute("role","status");
  const retry = control("重新核对库存",retryStock);
  retry.id = "retry-basket-stock";
  retry.className = "primary";
  footer.append(total,checkout,error,retry);
  dialog.append(footer);
  const listCount = make("span", "", "basket-count");
  get("saved-title").after(listCount);
  get("open-selection").setAttribute("aria-haspopup","dialog");
  get("open-favorites").setAttribute("aria-haspopup","dialog");
  let state = getState() || emptyState();
  let lane = "selection";
  let detail;
  let detailVariant;
  let removedFavorite;
  let removedSelection;
  let checkingStock = false;
  let stockMessage = "";
  let editMessage = "";
  let panelVersion = 0;
  const marked = readSelection(comparedKey,3);
  const skipped = readSelection(skippedKey);
  const changing = new Map();

  function favoriteVariant(id) {
    const entry = variants.get(state.favoriteVariants[id]);
    return entry?.item.id === id ? entry.variant : null;
  }
  function forgetFavorite(value,id) {
    value.favorites = value.favorites.filter(entry => entry !== id);
    delete value.favoriteVariants[id];
  }
  function removeFavorite(id) {
    const durable = commit(value => {
      const index = value.favorites.indexOf(id);
      if (index < 0) return;
      removedFavorite = {id,index,sku:value.favoriteVariants[id]};
      forgetFavorite(value,id);
    });
    if (!durable) favoriteStatus.textContent = "当前浏览器未能保存这次移除。";
  }
  function undoFavorite() {
    if (!removedFavorite) return;
    const {id,index,sku} = removedFavorite;
    removedFavorite = undefined;
    commit(value => {
      if (value.favorites.includes(id)) return;
      value.favorites.splice(index,0,id);
      if (sku) value.favoriteVariants[id] = sku;
    });
    const row = records.querySelector(`[data-line="${CSS.escape(id)}"]`);
    (row?.querySelector("a,button") || favoriteSearch).focus();
  }

  function removeSelection(id) {
    commit(value => {
      const index = value.saved.findIndex(line => line.id === id);
      if (index < 0) return;
      const [line] = value.saved.splice(index,1);
      removedSelection = {line,index,excluded:skipped.has(id),compareIndex:[...marked].indexOf(id)};
      changing.delete(id);
      if (!changing.size) editMessage = "";
    });
    if (!selectionFeedback.hidden) undoRemoval.focus({preventScroll:true});
  }

  function undoSelection() {
    if (!removedSelection) return;
    const {line,index,excluded,compareIndex} = removedSelection;
    removedSelection = undefined;
    commit(value => {
      if (value.saved.some(entry => entry.id === line.id)) return;
      value.saved.splice(index,0,line);
      setSkipped(line.id,excluded);
      if (compareIndex >= 0 && marked.size < 3) {
        const comparisonIds = [...marked];
        comparisonIds.splice(compareIndex,0,line.id);
        marked.clear();
        for (const id of comparisonIds) marked.add(id);
      }
    });
    records.querySelector(`[data-line="${CSS.escape(line.id)}"] .basket-remove`)?.focus();
    if (allowOrder) void syncStock();
  }

  function saveSkipped() {
    try { sessionStorage.setItem(skippedKey,JSON.stringify([...skipped])); } catch {}
  }
  function setSkipped(id, excluded) {
    if (excluded) skipped.add(id);
    else skipped.delete(id);
  }
  function pruneSkipped() {
    const ids = new Set(state.saved.map(line => line.id));
    for (const id of skipped) if (!ids.has(id)) skipped.delete(id);
    saveSkipped();
  }

  function purchasable(line) {
    const item = variants.get(line.id);
    return item && item.item.category !== "药品标签" &&
      validPrice(item.variant.price_cents) &&
      item.variant.stock > 0 && line.count <= item.variant.stock;
  }
  function checkoutSelection() {
    return state.saved.filter(line => purchasable(line) && !skipped.has(line.id));
  }

  function refreshControls() {
    get("favorite-count").textContent = state.favorites.length;
    get("selection-count").textContent = state.saved.length;
    const starred = Boolean(detail && state.favorites.includes(detail.id));
    get("save-favorite").setAttribute("aria-pressed", String(starred));
    get("save-favorite").textContent = starred ? "已收藏" : "收藏";
    get("save-favorite-variant").hidden = !starred || !detailVariant || favoriteVariant(detail.id) === detailVariant;
  }
  function commit(change, renderPanel = true) {
    const stored = getState();
    const externalChange = !renderPanel && stored && JSON.stringify(stored) !== JSON.stringify(state);
    state = stored || state;
    change(state);
    pruneSkipped();
    let durable = true;
    try { localStorage.setItem(key, JSON.stringify(state)); }
    catch { durable = false; }
    refreshControls();
    if (dialog.open && (renderPanel || externalChange)) render();
    const status = get("selection-status");
    if (!durable) status.textContent = "未能在此浏览器保存。";
    return durable;
  }
  function open(which, opener) {
    if (dialog.open) return;
    dialogOpener = opener;
    lane = which;
    removedSelection = undefined;
    changing.clear();
    checkingStock = false;
    stockMessage = "";
    editMessage = "";
    render();
    body.scrollTop = 0;
    dialog.showModal();
    if (lane === "selection" && allowOrder && state.saved.length) void syncStock();
    if (lane === "favorites" && allowOrder) {
      const ids = state.favorites.map(id => favoriteVariant(id)?.id).filter(Boolean);
      void refreshAvailability(ids).then(changed => {
        if (changed && dialog.open && lane === "favorites") render();
      }).catch(() => {});
    }
  }
  async function syncStock(lines = state.saved) {
    const version = ++panelVersion;
    let changed = false;
    checkingStock = true;
    stockMessage = "正在核对当前库存。";
    renderCheckout();
    try {
      changed = await refreshAvailability(lines.map(line => line.id));
      if (version !== panelVersion) return false;
      stockMessage = changed ? "可选库存已更新，已按当前库存调整下单选项。" : "";
      return true;
    } catch {
      if (version === panelVersion) stockMessage = "暂时无法核对库存，请重试。";
      return false;
    } finally {
      if (version === panelVersion) {
        checkingStock = false;
        if (dialog.open && lane === "selection") {
          if (changed) render();
          else renderCheckout();
        }
      }
    }
  }
  function renderComparison() {
    comparison.replaceChildren();
    const lines = [...marked].map(id => variants.get(id)).filter(Boolean);
    compareActions.hidden = !lines.length;
    if (lines.length) {
      compareStatus.textContent = lines.length === 1 ? "已选 1 项对比，再勾选一项即可比较。" : "已选 " + lines.length + " / 3 项对比";
    }
    openPage.hidden = lines.length < 2;
    try { sessionStorage.setItem(comparedKey,JSON.stringify([...marked])); } catch {}
    comparison.hidden = lines.length < 2;
    if (comparison.hidden) return;
    const source = new URL(location.href);
    source.searchParams.set("selection","compare");
    openPage.href = comparisonLink(lines.map(({variant}) => variant.id),source.href);
    const table = make("table");
    const facts = lines.map(({variant})=>comparisonFacts(variant));
    const keys = [...new Set(facts.flatMap(row=>Object.keys(row)))];
    const thead = make("thead");
    const header = make("tr");
    header.append(make("th", "规格项目"));
    for (const {item, variant} of lines) {
      const th = make("th");
      th.scope = "col";
      th.append(goTo(variant.id, item.name, () => dialog.close()), make("div", attributes(variant), "compare-attributes"));
      header.append(th);
    }
    thead.append(header);
    table.append(thead);
    const body = make("tbody");
    for (const field of keys) {
      const row = make("tr");
      const title = make("th", field);
      title.scope = "row";
      row.append(title);
      for (const details of facts) {
        const values = details[field] || [];
        row.append(make("td", values.length > 1 ? "资料记载不同" : values[0] ? valueText(values[0], field) : "无资料"));
      }
      body.append(row);
    }
    table.append(body);
    const scroll = make("div", "", "basket-table");
    scroll.tabIndex = 0;
    scroll.setAttribute("role","region");
    scroll.setAttribute("aria-label","所选规格对比表");
    scroll.append(table);
    comparison.append(make("h3", "所选规格对比"), scroll);
  }
  function rowOptions(line, item, variant) {
    const options = make("div", "", "basket-options");
    if (allowOrder) {
      const choose = make("input");
      choose.type = "checkbox";
      choose.dataset.checkout = "";
      choose.disabled = !purchasable(line);
      choose.checked = !choose.disabled && !skipped.has(line.id);
      choose.setAttribute("aria-label", "本次下单 " + item.name + " " + attributes(variant));
      choose.onchange = () => {
        if (!changing.size) editMessage = "";
        setSkipped(line.id,!choose.checked);
        saveSkipped();
        renderCheckout();
      };
      const label = make("label");
      label.append(choose, "本次下单");
      options.append(label);
    }
    const check = make("input");
    check.type = "checkbox";
    check.dataset.compare = "";
    check.checked = marked.has(line.id);
    check.disabled = !check.checked && marked.size >= 3;
    check.setAttribute("aria-label", "对比 " + item.name + " " + attributes(variant));
    check.onchange = () => {
      if (check.checked) marked.add(line.id);
      else marked.delete(line.id);
      for (const option of records.querySelectorAll("[data-compare]"))
        option.disabled = !option.checked && marked.size >= 3;
      renderComparison();
    };
    const label = make("label");
    label.append(check, "对比");
    options.append(label);
    return options;
  }

  function chooseVariant(line,item,variant) {
    const select = make("select");
    select.dataset.variant = "";
    const pictures = new Map();
    const savedIds = new Set(state.saved.map(entry => entry.id));
    for (const candidate of item.variants) {
      const current = candidate.id === variant.id;
      const stocked = candidate.stock >= line.count;
      const priced = validPrice(candidate.price_cents);
      const duplicate = savedIds.has(candidate.id);
      const label = attributes(candidate) + (current ? "" : duplicate ? "（已在清单）" :
        !candidate.stock ? "（缺货）" : !stocked ? `（剩 ${candidate.stock} ${hasTravelBundle(item) || packLabel(candidate) ? "份" : "件"}）` : !priced ? "（暂不可下单）" : "");
      const option = new Option(label,candidate.id,false,current);
      option.disabled = !current && (duplicate || !stocked || !priced);
      select.append(option);
      pictures.set(candidate.id,variantPicture(item,candidate));
    }
    select.onchange = () => {
      const next = variants.get(select.value)?.variant;
      select.value = variant.id;
      if (next && next !== variant) void replaceVariant(line,next);
    };
    const field = make("div", "", "basket-variant");
    const scope = make("p",attributes(variant),"basket-variant-scope");
    scope.id = "basket-variant-scope-" + line.id;
    const picker = control("更换规格",event => openPicker(event.currentTarget));
    picker.dataset.variantControl = "";
    picker.setAttribute("aria-haspopup","dialog");
    picker.setAttribute("aria-controls","image-choices");
    picker.setAttribute("aria-label","更换 " + item.name + " 的规格");
    picker.setAttribute("aria-describedby",scope.id);
    field.append(scope,picker,select);
    const openPicker = showChoicePictures(select,"更换商品规格",pictures,{inlinePicture:false});
    return field;
  }

  async function replaceVariant(line,next) {
    const token = {};
    changing.set(line.id,token);
    editMessage = "正在核对新规格的库存。";
    renderCheckout();
    let replaced = false;
    let message = "";
    try {
      await refreshAvailability([next.id]);
      if (changing.get(line.id) !== token || !dialog.open || lane !== "selection") return;
      const latest = getState() || state;
      const original = latest.saved.find(entry => entry.id === line.id);
      if (!original || latest.saved.some(entry => entry.id === next.id)) message = "清单已更新，请重新选择规格。";
      else if (next.stock < original.count) message = "新规格库存不足，已保留原规格。请调整件数后再试。";
      else {
        setSkipped(next.id,skipped.delete(line.id));
        if (marked.has(line.id)) {
          const ids = [...marked].map(id => id === line.id ? next.id : id);
          marked.clear();
          for (const id of ids) marked.add(id);
        }
        const durable = commit(value => { value.saved.find(entry => entry.id === line.id).id = next.id; },false);
        message = durable ? "已更换规格。" : "规格已更换，当前浏览器无法保存改动。";
        replaced = true;
      }
    } catch {
      message = "暂时无法核对新规格库存，请重试。";
    } finally {
      if (changing.get(line.id) === token) {
        changing.delete(line.id);
        if (dialog.open && lane === "selection") {
          const focus = document.activeElement.closest(".saved-row")?.dataset.line === line.id &&
            document.activeElement.matches("[data-variant-control]");
          editMessage = changing.size ? "正在核对新规格的库存。" : message;
          render();
          if (replaced && focus) records.querySelector(`[data-line="${CSS.escape(next.id)}"] [data-variant-control]`)?.focus({preventScroll:true});
        }
      }
    }
  }

  function renderLine(line,isFavorites,index,pictures) {
    const record = make("div", "", "saved-row");
    record.dataset.line = line.id;
    const item = isFavorites ? groups.get(line.id) : variants.get(line.id)?.item;
    const variant = isFavorites ? null : variants.get(line.id)?.variant;
    const preferred = isFavorites ? favoriteVariant(line.id) : null;
    const packed = variant && (hasTravelBundle(item) || Boolean(packLabel(variant)));
    const target = preferred?.id || line.id;
    const description = make("div", "", "basket-description");
    let stockRepair;
    if (item) {
      const cover = previewImage(item);
      const picture = variantPicture(item,variant || preferred);
      const source = picture?.url || picture;
      if (!source) description.append(make("span","所选配色暂无实拍","basket-brand"));
      if (source) {
        if (!pictures.has(item.id)) pictures.set(item.id,new Set());
        const shown = pictures.get(item.id);
        if (!shown.has(source)) {
          record.append(productPhoto(source,cover,index < 4,!shown.size));
          shown.add(source);
        }
      }
      const brand = displayBrand(item.brand || "");
      if (brand || item.category) description.append(make("div", brand || displayCategory(item.category), "basket-brand"));
      description.append(goTo(target,item.name,() => dialog.close(),variant?.stock ? Math.min(variant.stock,line.count) : 0));
      if (variant) {
        if (allowOrder && item.category !== "药品标签" && item.variants.length > 1)
          description.append(chooseVariant(line,item,variant));
        else description.append(make("p", attributes(variant), "basket-attributes"));
        if (packed && variant.stock) description.append(make("p",travelOrderQuantity(item,line.count) || purchaseQuantityLabel(variant,line.count),"basket-pack-count"));
        if (!variant.stock) description.append(make("p","缺货 · 原选 " + (travelOrderQuantity(item,line.count) || purchaseQuantityLabel(variant,line.count)),"basket-stock"));
        else if (item.category === "药品标签") description.append(make("p","仅供查阅","basket-stock"));
        else if (line.count > variant.stock) {
          const unit = packed ? " 份" : " 件";
          const notice = make("div","","basket-stock basket-stock-recovery");
          stockRepair = make("button","改为 " + variant.stock + unit);
          stockRepair.type = "button";
          notice.append(make("span","原选 " + line.count + unit + "，当前剩 " + variant.stock + unit + "。"),stockRepair);
          description.append(notice);
        }
        if (allowOrder && item.category !== "药品标签" && validPrice(variant.price_cents)) {
          const prices = make("p","","saved-price");
          prices.append(make("span",(packed ? "每份 " : "单价 ") + yuan(variant.price_cents) + " × " + line.count),
            make("strong","小计 " + yuan(variant.price_cents * line.count),"basket-line-total"));
          description.append(prices);
        }
      } else if (preferred) {
        description.append(make("p","收藏规格 · " + attributes(preferred),"basket-attributes"));
        if (!preferred.stock && item.category !== "药品标签") description.append(make("p","该收藏规格暂缺","basket-stock"));
        if (allowOrder && item.category !== "药品标签" && validPrice(preferred.price_cents))
          description.append(make("p","单价 " + yuan(preferred.price_cents),"saved-price"));
      } else {
        const category = displayCategory(item.category);
        const detail = category && category !== brand ? category + " · " : "";
        description.append(make("p", detail + item.variants.length + " 个规格", "basket-attributes"));
        if (state.favoriteVariants[line.id]) description.append(make("p","原收藏规格已下架，请重新选规格。","basket-stock"));
      }
    } else {
      description.append(make("p","商品已不在当前目录"));
      record.classList.add("basket-missing");
    }
    record.classList.toggle("basket-favorite",isFavorites && Boolean(item));
    record.append(description);
    const tools = make("div", "", "basket-tools");
    if (isFavorites && item) {
      const choose = goTo(target,"继续选购",() => dialog.close());
      choose.className = "favorite-continue";
      choose.setAttribute("aria-label",`继续选购 ${item.name}`);
      tools.append(choose);
    }
    if (variant?.stock && item.category !== "药品标签") {
      const qty = make("input");
      qty.type = "number";
      qty.inputMode = "numeric";
      qty.min = 1;
      qty.max = variant.stock;
      qty.value = line.count;
      qty.setAttribute("aria-label", "调整 " + item.name + " " + attributes(variant) + " 数量");
      const decrement = control("−",() => changeQuantity(Number(qty.value) - 1));
      const increment = control("+",() => changeQuantity(Number(qty.value) + 1));
      decrement.setAttribute("aria-label",`减少 ${item.name} ${attributes(variant)} 的数量`);
      increment.setAttribute("aria-label",`增加 ${item.name} ${attributes(variant)} 的数量`);
      decrement.dataset.quantity = "minus";
      increment.dataset.quantity = "plus";
      const updateSteps = count => {
        decrement.disabled = count <= 1;
        increment.disabled = count >= variant.stock;
        if ((document.activeElement === decrement && decrement.disabled) || (document.activeElement === increment && increment.disabled))
          qty.focus({preventScroll:true});
      };
      function changeQuantity(value) {
        if (!changing.size) editMessage = "";
        const count = Math.max(1, Math.min(variant.stock, Math.trunc(value) || 1));
        qty.value = count;
        updateSteps(count);
        commit(value => {
          const saved = value.saved.find(entry => entry.id === line.id);
          if (saved) saved.count = count;
        }, false);
        if (!record.isConnected) return;
        line.count = count;
        const packCount = description.querySelector(".basket-pack-count");
        if (packCount) packCount.textContent = travelOrderQuantity(item,count) || purchaseQuantityLabel(variant,count);
        const link = description.querySelector("a");
        link.href = "#product/" + encodeURIComponent(line.id) + "?quantity=" + count;
        description.querySelector(".basket-stock")?.remove();
        const choose = record.querySelector("[data-checkout]");
        if (choose) {
          choose.disabled = !purchasable(line);
          choose.checked = !choose.disabled && !skipped.has(line.id);
        }
        const subtotal = description.querySelector(".basket-line-total");
        if (subtotal) subtotal.textContent = "小计 " + yuan(variant.price_cents * count);
        const priceMath = description.querySelector(".saved-price span");
        if (priceMath) priceMath.textContent = (packed ? "每份 " : "单价 ") + yuan(variant.price_cents) + " × " + count;
        description.querySelector(".basket-variant")?.replaceWith(chooseVariant(line,item,variant));
        if (!footer.hidden) renderCheckout();
      }
      qty.onchange = () => changeQuantity(Number(qty.value));
      if (stockRepair) stockRepair.onclick = () => {
        changeQuantity(variant.stock);
        records.querySelector('[data-line="' + CSS.escape(line.id) + '"] input[type=number]')?.focus({preventScroll:true});
      };
      updateSteps(line.count);
      const quantity = make("div", "", "basket-quantity");
      quantity.append(decrement,qty,increment);
      tools.append(quantity);
    }
    if (variant) tools.append(rowOptions(line,item,variant));
    const remove = control("移除", () => isFavorites ? removeFavorite(line.id) : removeSelection(line.id));
    remove.className = "basket-remove";
    remove.setAttribute("aria-label","移除 " + (item?.name || line.id) + (variant ? " " + attributes(variant) : ""));
    tools.append(remove);
    record.append(tools);
    return record;
  }

  async function retryStock(event) {
    const focus = stockActionFocus(event);
    const version = panelVersion + 1;
    const fresh = await syncStock();
    if (dialog.open && lane === "selection" && version === panelVersion) {
      const next = checkout.disabled ? error : checkout;
      focus?.(fresh ? next : retry);
    }
  }

  async function confirmCheckout(event) {
    const focus = stockActionFocus(event);
    const chosen = checkoutSelection();
    const intended = new Map(chosen.map(line => [line.id,line.count]));
    const version = panelVersion + 1;
    const fresh = await syncStock(chosen);
    if (!dialog.open || lane !== "selection" || version !== panelVersion) return;
    if (!fresh) { focus?.(retry); return; }
    if (changing.size) { focus?.(error); return; }
    const current = checkoutSelection();
    if (current.length !== intended.size || current.some(line => intended.get(line.id) !== line.count)) {
      stockMessage = "清单或库存已变化，请重新确认本次选购。";
      renderCheckout();
      focus?.(checkout.disabled ? error : checkout);
      return;
    }
    try {
      beginCheckout(current.map(line => ({sku:line.id,quantity:line.count})));
    } catch {
      error.textContent = "当前浏览器无法保留这次下单清单。";
      focus?.(checkout);
    }
  }

  function renderCheckout() {
    const chosen = checkoutSelection();
    const eligible = state.saved.filter(purchasable).length;
    chooseAll.checked = eligible > 0 && chosen.length === eligible;
    chooseAll.indeterminate = chosen.length > 0 && chosen.length < eligible;
    chooseAll.disabled = !eligible;
    checkout.textContent = "核对 " + chosen.length + " 个规格并结算";
    checkout.disabled = checkingStock || changing.size > 0 || !chosen.length || chosen.length > 20;
    const count = chosen.reduce((sum,line) => sum + line.count,0);
    const packs = chosen.reduce((sum,line) => {
      const {item,variant} = variants.get(line.id);
      return sum + (hasTravelBundle(item) || packLabel(variant) ? line.count : 0);
    },0);
    const amounts = [count > packs || !packs ? (count - packs) + " 件" : "",packs ? packs + " 份" : ""].filter(Boolean);
    total.replaceChildren(make("span","已选 " + amounts.join("、")));
    const shortfalls = state.saved.filter(line => {
      const entry = variants.get(line.id);
      return entry && entry.item.category !== "药品标签" && !skipped.has(line.id) && entry.variant.stock < line.count;
    }).length;
    if (shortfalls) total.append(make("span",shortfalls + " 个规格库存不足，未计入结算","basket-excluded"));
    const subtotal = chosen.reduce((sum,line) => sum + line.count * variants.get(line.id).variant.price_cents,0);
    if (Number.isInteger(subtotal)) total.append(make("strong","合计 " + yuan(subtotal)));
    error.textContent = stockMessage || (chosen.length > 20 ? "一次最多选择 20 个规格。" :
      editMessage || (chosen.length ? "" : "请勾选至少一个可下单的规格。"));
    const stockUnavailable = stockMessage === "暂时无法核对库存，请重试。";
    checkout.hidden = stockUnavailable;
    retry.hidden = !stockUnavailable;
  }

  function render() {
    const active = document.activeElement;
    const activeLine = active?.closest(".saved-row");
    const selector = activeLine && (active.matches("[data-checkout]") ? "[data-checkout]" :
      active.matches("[data-compare]") ? "[data-compare]" : active.matches("input[type=number]") ? "input[type=number]" :
      active.matches("[data-variant-control]") ? "[data-variant-control]" : active.dataset.quantity ? `[data-quantity="${active.dataset.quantity}"]` :
      active.matches(".basket-remove") ? ".basket-remove" : active.matches(".favorite-continue") ? ".favorite-continue" : active.matches("a") ? "a" : null);
    const oldIndex = activeLine ? [...records.children].indexOf(activeLine) : -1;
    const isFavorites = lane === "favorites";
    const term = isFavorites ? normal(favoriteSearch.value) : "";
    const list = isFavorites ? state.favorites.slice().reverse().filter(id => {
      if (!term) return true;
      const item = groups.get(id), sku = favoriteVariant(id);
      return normal([id,item?.name,item?.original_name,item?.brand,displayBrand(item?.brand || ""),displayCategory(item?.category),
        sku && attributes(sku),sku?.id].filter(Boolean).join(" ")).includes(term);
    }).map(id => ({id})) : state.saved;
    favoriteTools.hidden = !isFavorites || !state.favorites.length;
    clearSearch.hidden = !favoriteSearch.value;
    if (removedFavorite && state.favorites.includes(removedFavorite.id)) removedFavorite = undefined;
    favoriteFeedback.hidden = !isFavorites || !removedFavorite;
    favoriteStatus.textContent = removedFavorite ? `已移除 ${groups.get(removedFavorite.id)?.name || "该收藏"}` : "";
    if (removedSelection && state.saved.some(line => line.id === removedSelection.line.id)) removedSelection = undefined;
    selectionFeedback.hidden = isFavorites || !removedSelection;
    const removed = variants.get(removedSelection?.line.id);
    selectionStatus.textContent = removedSelection
      ? "已从清单移除 " + (removed ? removed.item.name + " · " + attributes(removed.variant) : "该规格")
      : "";
    selectionTools.hidden = isFavorites || !allowOrder || !list.length;
    get("saved-title").textContent = isFavorites ? "收藏商品" : "选购清单";
    listCount.textContent = isFavorites && term && state.favorites.length ? `${list.length} / ${state.favorites.length} 款商品` :
      list.length + (isFavorites ? " 款商品" : " 个规格");
    for (const id of [...marked]) {
      if (!state.saved.some(line => line.id === id) || !variants.has(id)) marked.delete(id);
    }
    const pictures = new Map();
    records.replaceChildren(...list.map((line,index) => renderLine(line,isFavorites,index,pictures)));
    if (!list.length) {
      const empty = make("div", "", "basket-empty");
      if (isFavorites && term && state.favorites.length) empty.append(make("h3","没有匹配的收藏"),
        make("p","试试商品名、品牌或收藏时选择的规格。"));
      else empty.append(make("h3", isFavorites ? "还没有收藏商品" : "清单里还没有商品"),
        make("p", isFavorites ? "在商品详情中点「收藏」，就能在这里找到它。" : "在商品详情中选好规格和数量，加入选购清单。"),
        control("继续选购", () => dialog.close()));
      records.append(empty);
    }
    if (isFavorites) comparison.hidden = compareActions.hidden = true;
    else renderComparison();
    footer.hidden = isFavorites || !allowOrder || !list.length;
    if (!footer.hidden) renderCheckout();

    if (selector && dialog.open) {
      const row = records.querySelector('[data-line="' + CSS.escape(activeLine.dataset.line) + '"]') ||
        records.children[Math.min(oldIndex,records.children.length - 1)];
      const next = row?.querySelector(selector + ":not(:disabled)") || row?.querySelector("a,button:not(:disabled)") || get("close-saved");
      next.focus({preventScroll:true});
    }
  }
  get("open-selection").onclick = event => open("selection",event.currentTarget);
  get("view-saved-after-add").onclick = event => open("selection",event.currentTarget);
  get("open-favorites").onclick = event => open("favorites",event.currentTarget);
  get("open-selection").disabled = get("open-favorites").disabled = false;
  get("close-saved").onclick = () => dialog.close();
  dialog.addEventListener("close",() => {
    if (dialog.open) return;
    panelVersion += 1;
    changing.clear();
    if (dialogOpener?.isConnected && dialogOpener.getClientRects().length)
      dialogOpener.focus({preventScroll:true});
    dialogOpener = undefined;
  });
  get("save-favorite").onclick = () => {
    if (!detail) return;
    commit(value => {
      if (value.favorites.includes(detail.id)) forgetFavorite(value,detail.id);
      else {
        value.favorites.push(detail.id);
        if (detailVariant) value.favoriteVariants[detail.id] = detailVariant.id;
      }
    });
  };
  const remember = get("save-favorite-variant");
  remember.onclick = () => {
    if (!detail || !detailVariant) return;
    const durable = commit(value => {
      if (value.favorites.includes(detail.id)) value.favoriteVariants[detail.id] = detailVariant.id;
    });
    if (durable) get("selection-status").textContent = "已更新收藏规格。";
    get("save-favorite").focus({preventScroll:true});
  };
  window.addEventListener("storage", event => {
    if (event.key !== key && event.key !== null) return;
    state = getState() || emptyState();
    pruneSkipped();
    refreshControls();
    if (dialog.open) render();
  });
  refreshControls();
  return {
    detail(item,sku) { detail = item; detailVariant = sku; refreshControls(); },
    add(variant, count, announce = true) {
      if (!variant.stock) return false;
      const durable = commit(value => {
        const line = value.saved.find(entry => entry.id === variant.id);
        if (line) line.count = count;
        else value.saved.push({id:variant.id, count});
      });
      if (durable && announce) get("selection-status").textContent = "已保存 " + count + (hasTravelBundle(variants.get(variant.id).item) || packLabel(variant) ? " 份" : " 件") + "到选购清单。";
      return durable;
    }
  };
}
