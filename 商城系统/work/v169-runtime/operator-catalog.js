import {previewImage, variantPicture, withBrandCataloguePhotos} from "/store-media.js";

(() => {
  "use strict";

  const root = document.getElementById("operator-catalog-content");
  if (!root) return;

  const pageSize = 24;
  let state;

  function el(tag, text, className) {
    const element = document.createElement(tag);
    if (text) element.textContent = text;
    if (className) element.className = className;
    return element;
  }

  function button(text, handler) {
    const control = el("button", text, "quiet-button");
    control.type = "button";
    control.addEventListener("click", handler);
    return control;
  }

  function normalize(text) {
    return String(text ?? "").normalize("NFKC").toLowerCase().trim();
  }

  function indexProduct(product) {
    const terms = [product.name, product.original_name, product.brand].map(normalize);
    const variants = product.variants.map(offer => {
      const brandCodes = (offer.details?.["品牌货号"] || []).map(fact => fact.value).filter(Boolean);
      return {offer, brandCodes, codes: [offer.id, ...brandCodes].map(normalize)};
    });
    return {product: withBrandCataloguePhotos(product), terms, variants};
  }

  function findProducts(products, value) {
    const query = normalize(value);
    if (!query) return products;
    const tokens = query.split(/\s+/);
    const results = [];
    for (const entry of products) {
      const exact = entry.variants.filter(({codes}) => codes.includes(query));
      const missing = tokens.filter(token => !entry.terms.some(term => term.includes(token)));
      const matches = missing.length
        ? entry.variants.filter(({codes}) => missing.every(token => codes.some(code => code.includes(token))))
        : entry.variants;
      if (exact.length || matches.length) {
        results.push({
          ...entry,
          matches: [...new Set([...exact, ...matches])],
          rank: exact.length ? 0 : missing.length ? 2 : 1
        });
      }
    }
    return results.sort((left, right) => left.rank - right.rank);
  }

  function thumbnail(picture, className) {
    const frame = el("span", "", "operator-catalog-thumb " + className);
    const url = picture?.url || picture;
    const blank = el("span", "暂无图片", "operator-catalog-no-photo");
    frame.append(blank);
    if (!url) return frame;

    const candidates = [url, picture.cover].filter(Boolean).map(path => new URL(path, location.origin));
    const paths = candidates.filter(source => source.origin === location.origin || source.protocol === "https:");
    if (!paths.length) return frame;
    const first = new URL(paths[0]);
    if (first.origin !== location.origin) first.searchParams.set("width", "180");
    const sources = [...new Set([first.href, ...paths.map(source => source.href)])];
    const image = el("img");
    image.alt = "";
    image.width = 64;
    image.height = 64;
    image.loading = "lazy";
    image.decoding = "async";
    image.referrerPolicy = "no-referrer";
    blank.hidden = true;
    let index = 1;
    image.addEventListener("error", () => {
      if (index < sources.length) image.src = sources[index++];
      else {
        image.remove();
        blank.hidden = false;
      }
    });
    image.src = sources[0];
    frame.prepend(image);
    return frame;
  }

  function offerRow(product, {offer, brandCodes}, showStock) {
    const row = el("li", "", "operator-catalog-offer");
    const info = el("div");
    const attributes = Object.entries(offer.attributes || {}).map(([name, value]) => name + " " + value);
    info.append(el("strong", attributes.join(" · ") || offer.condition || "标准款"));
    info.append(el("p", "SKU " + offer.id, "caption"));
    if (brandCodes.length) info.append(el("p", "品牌货号 " + brandCodes.join(" / "), "caption"));
    if (showStock) {
      const price = Number.isInteger(offer.price_cents) ? "模拟售价 ¥" + (offer.price_cents / 100).toFixed(2) : "";
      const stock = Number.isInteger(offer.stock) ? "可售库存 " + offer.stock : "";
      info.append(el("p", [price, stock].filter(Boolean).join(" · "), "caption"));
    }
    const link = el("a", "在商城查看", "quiet-button");
    link.href = "/#product/" + encodeURIComponent(offer.id);
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    link.setAttribute("aria-label", "在商城查看 " + offer.id + "（新标签页）");
    row.append(thumbnail(variantPicture(product, offer), "operator-sku-thumb"), info, link);
    return row;
  }

  function productRow(entry) {
    const {product, variants, matches = variants} = entry;
    const row = el("li");
    const details = el("details", "", "operator-catalog-product");
    const summary = el("summary");
    const filteredVariants = entry.rank === 0 || matches.length < variants.length;
    const picture = thumbnail(filteredVariants ? variantPicture(product, matches[0].offer) : previewImage(product),
      "operator-product-thumb");
    const info = el("span", "", "operator-catalog-product-info");
    info.append(
      el("strong", product.name),
      el("span", [product.brand, product.category].filter(Boolean).join(" · "), "caption")
    );
    const count = matches.length === variants.length
      ? variants.length + " 个规格"
      : matches.length + " 个匹配规格，共 " + variants.length + " 个";
    const toggle = el("span", "展开 " + count, "operator-catalog-count");
    summary.append(picture, info, toggle);
    details.append(summary);
    const showStock = state.checkout && product.category !== "药品标签";
    details.addEventListener("toggle", () => {
      toggle.textContent = details.open ? "收起规格" : "展开 " + count;
      if (!details.open || details.children.length > 1) return;
      const options = el("ul", "", "operator-catalog-offers");
      options.setAttribute("role", "list");
      options.append(...matches.map(item => offerRow(product, item, showStock)));
      details.append(options);
      const remaining = variants.filter(item => !matches.includes(item));
      if (remaining.length) {
        const more = button("显示其余 " + remaining.length + " 个规格", () => {
          options.append(...remaining.map(item => offerRow(product, item, showStock)));
          const firstNew = options.children[matches.length];
          firstNew.querySelector("a").focus();
          more.remove();
        });
        details.append(more);
      }
    });
    row.append(details);
    return row;
  }

  function render() {
    if (!state.products) return;
    const total = state.results.length;
    const pages = Math.max(1, Math.ceil(total / pageSize));
    state.pages = pages;
    state.page = Math.min(state.page, pages - 1);
    const start = state.page * pageSize;
    state.list.replaceChildren(...state.results.slice(start, start + pageSize).map(productRow));
    state.status.textContent = total
      ? `共 ${total} 件商品，显示第 ${start + 1}–${Math.min(start + pageSize, total)} 件`
      : "没有匹配的商品。请试试完整货号、较短的商品名或品牌名。";
    state.pagination.hidden = pages <= 1;
    state.jump.hidden = pages <= 1;
    state.pageInput.value = String(state.page + 1);
    state.pageTotal.textContent = `共 ${pages} 页`;
    state.pageError.textContent = "";
    state.pageError.hidden = true;
    state.pageInput.removeAttribute("aria-invalid");
    state.pageLabel.textContent = `第 ${state.page + 1} / ${pages} 页`;
    state.previous.disabled = state.page === 0;
    state.next.disabled = state.page + 1 >= pages;
  }

  function filter(resetPage = true) {
    if (!state.products) return;
    if (resetPage) state.page = 0;
    state.results = findProducts(state.products, state.input.value);
    render();
  }

  function goToPage(page) {
    state.page = page - 1;
    render();
    state.status.focus();
  }

  function mount() {
    const search = el("div", "", "operator-catalog-search");
    const label = el("label", "", "field");
    const input = el("input");
    input.type = "search";
    input.placeholder = "例如 SIM-TOTE-1 或 Primary";
    input.autocomplete = "off";
    input.addEventListener("input", event => {
      if (!event.isComposing) filter();
    });
    input.addEventListener("compositionend", () => filter());
    label.append(el("span", "按货号、商品名或品牌搜索"), input);
    const refresh = button("刷新目录", load);
    search.append(label, refresh);

    const status = el("p", "", "caption operator-catalog-status");
    status.setAttribute("role", "status");
    status.tabIndex = -1;
    const error = el("p", "", "caption");
    error.setAttribute("role", "alert");
    error.hidden = true;
    const list = el("ul", "", "operator-catalog-results");
    list.setAttribute("role", "list");
    const jump = el("form", "", "operator-catalog-jump");
    jump.hidden = true;
    const pageInput = el("input");
    pageInput.id = "operator-catalog-page";
    pageInput.type = "text";
    pageInput.inputMode = "numeric";
    pageInput.autocomplete = "off";
    pageInput.maxLength = 10;
    pageInput.setAttribute("aria-describedby", "operator-page-total operator-page-error");
    const pagePrompt = el("label", "页码");
    pagePrompt.htmlFor = pageInput.id;
    const pageTotal = el("span");
    pageTotal.id = "operator-page-total";
    const pageError = el("p", "", "operator-page-error");
    pageError.id = "operator-page-error";
    pageError.setAttribute("role", "alert");
    pageError.hidden = true;
    const submit = el("button", "跳转", "quiet-button");
    submit.type = "submit";
    jump.append(pagePrompt, pageInput, pageTotal, submit, pageError);
    jump.onsubmit = event => {
      event.preventDefault();
      const entered = normalize(pageInput.value);
      const page = Number(entered);
      if (!/^[0-9]+$/.test(entered) || page < 1 || page > state.pages) {
        pageError.textContent = `请输入 1 至 ${state.pages} 的整数页码。`;
        pageError.hidden = false;
        pageInput.setAttribute("aria-invalid", "true");
        pageInput.select();
        return;
      }
      goToPage(page);
    };
    const pagination = el("nav", "", "operator-catalog-pages");
    pagination.setAttribute("aria-label", "商品目录分页");
    pagination.hidden = true;
    const pageLabel = el("span", "", "caption");
    const previous = button("上一页", () => goToPage(state.page));
    const next = button("下一页", () => goToPage(state.page + 2));
    pagination.append(previous, pageLabel, next);
    root.replaceChildren(search, jump, status, error, list, pagination);
    state = {input, refresh, status, error, list, jump, pageInput, pageTotal, pageError, pagination, pageLabel, previous, next, page: 0};
  }

  async function load() {
    if (!state || state.request) return;
    const current = state;
    const request = new AbortController();
    current.request = request;
    current.refresh.disabled = true;
    current.error.hidden = true;
    if (!current.products) current.status.textContent = "正在加载商品目录…";
    try {
      const response = await fetch("/api/store/catalogue", {cache: "no-cache", signal: request.signal});
      if (!response.ok) throw new Error("Catalogue response failed");
      const data = await response.json();
      if (state !== current) return;
      current.products = data.products.map(indexProduct);
      current.checkout = data.checkout;
      filter(false);
    } catch {
      if (state !== current) return;
      if (!current.products) current.status.textContent = "";
      current.error.textContent = current.products
        ? "目录刷新失败。当前显示上次加载的结果，请重试。"
        : "商品目录加载失败。请选择“刷新目录”重试。";
      current.error.hidden = false;
    } finally {
      if (state === current) {
        current.request = undefined;
        current.refresh.disabled = false;
      }
    }
  }

  document.addEventListener("operator:section", event => {
    if (event.detail === "locked") {
      state?.request?.abort();
      state = undefined;
      root.replaceChildren();
    } else if (event.detail === "operator-catalog" && !state) {
      mount();
      load();
    }
  });
})();
