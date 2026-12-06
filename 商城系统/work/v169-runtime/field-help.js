"use strict";

(() => {
  const get = name => document.getElementById("field-help-" + name);
  const form = get("form"), product = get("product"), condition = get("condition"), question = get("question");
  const status = get("status"), buttons = get("options"), answer = get("answer"), earlier = get("earlier");
  let docs = [], version = 0, history = [];
  let productNames = new Map();
  let currentScope = "", confirmation = null, historyTruncated = false, catalogueContext = null;
  let clickTicket = 0;
  const answerRows = new Map();

  function select(control, values) {
    control.replaceChildren(new Option("请选择", ""), ...[...new Set(values)].map(name => new Option(productNames.get(name) || name, name)));
  }

  function clear() {
    version++;
    buttons.replaceChildren();
    earlier.replaceChildren();
    answer.replaceChildren();
    answerRows.clear();
    status.textContent = "";
  }

  function element(tag, text, parent) {
    const node = document.createElement(tag);
    node.textContent = text;
    parent.append(node);
    return node;
  }

  async function post(path, body, timeout = 20000) {
    const response = await fetch(path, {method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify(body), signal: AbortSignal.timeout(timeout)});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "暂时无法核对。");
    return data;
  }

  async function read(scope, field, expected) {
    confirmation = null;
    const ticket = ++clickTicket;
    answerRows.get(field)?.remove();
    const slot = element("section", "", answer);
    answerRows.set(field, slot);
    element("h3", field, slot);
    try {
      const proof = await post("/api/commerce/field-proof", {...scope, field});
      const record = proof.claim;
      if (expected !== version || answerRows.get(field) !== slot) return;
      if (proof.scope.source) element("p", "按《" + proof.scope.source + "》核对", slot);
      if (ticket === clickTicket) confirmation = {field, source: scope.source || null, after: 0};
      if (record.status !== "answered") {
        element("p", record.status === "conflict" ? "现行资料互相冲突，暂不确认。" : "当前工况的资料不足。", slot);
      } else {
        const source = proof.evidence[0];
        const unit = source?.unit;
        const suffix = ["mm", "cm", "m"].includes(unit) ? " 毫米" : unit === "count" ? " " + (source?.display_unit || "件") : "";
        element("p", field + " " + record.value + suffix, slot);
      }
      function showDocs(list) {
        for (const doc of list) {
          const originalUnit = {mm: " 毫米", cm: " 厘米", m: " 米", count: " " + (doc.display_unit || "件")}[doc.unit] || "";
          element("p", doc.id + " · " + doc.title + " · 原载 " + doc.value + originalUnit, slot);
        }
      }
      showDocs(proof.evidence);
      if (proof.other_sources_conflict) {
        element("p", "所选资料的记载如上。其他现行资料与它不一致，整体规格待确认。", slot);
        showDocs(proof.comparison);
      }
    } catch (error) {
      if (expected === version && answerRows.get(field) === slot) element("p", error.message, slot);
    }
  }

  product.addEventListener("change", () => {
    select(condition, docs.filter(row => row.product === product.value).map(row => row.condition));
  });
  form.addEventListener("input", clear);
  form.addEventListener("change", clear);
  for (const control of [product, condition]) control.addEventListener("change", () => { history = []; currentScope = ""; confirmation = null; historyTruncated = false; catalogueContext = null; });
  async function submit(review = false) {
    clear();
    const request = version;
    const scope = {product: product.value, condition: condition.value};
    status.textContent = "正在查找可核对字段…";
    try {
      const key = JSON.stringify(scope);
      if (key !== currentScope) { history = []; currentScope = key; confirmation = null; historyTruncated = false; catalogueContext = null; }
      if (!scope.product || !scope.condition) { status.textContent = "请先选择商品和工况。"; return; }
      const query = review ? "请选择本轮历史问题" : question.value.trim();
      const data = await post("/api/commerce/field-suggestions", {...scope, question: query, history, confirmation, history_truncated: historyTruncated, history_review: review, catalogue_context: catalogueContext}, 120000);
      if (request !== version) return;
      if (data.catalogue_context) {
        if (catalogueContext && JSON.stringify(catalogueContext) !== JSON.stringify(data.catalogue_context)) {
          history = []; historyTruncated = false; confirmation = null;
        }
        catalogueContext = data.catalogue_context;
      }
      if (!review) {
        if (history.length === 12) historyTruncated = true;
        history = [...history, query].slice(-12);
        if (confirmation) {
          confirmation.after++;
          if (data.mode === "clarify" || confirmation.after > 12) confirmation = null;
        }
      }
      if (data.mode === "clarify") {
        status.textContent = data.message;
        if (data.after_sales) element("a", "前往订单与售后", earlier).href = "/after-sales";
        if (data.source_options) {
          const choices = data.source_options.map(name => ["只查《" + name + "》", "只用《" + name + "》。"]);
          choices.push(["核对全部适用来源", "核对全部适用来源。"]);
          for (const [label, next] of choices) {
            const button = element("button", label, earlier);
            button.type = "button"; button.className = "quiet-button";
            button.onclick = () => { question.value = next; form.requestSubmit(); };
          }
        }
        return;
      }
      if (data.mode === "history") status.textContent = "已找回上一项规格，请点选核对。";
      else if (data.mode === "recovered") status.textContent = "已定位你提到的历史问题，请点选要核对的规格。";
      else if (data.mode === "reference_options") status.textContent = data.message;
      else status.textContent = data.fields.length ? (data.mode === "model" ? "字段已根据描述排序，请点选核对。" : "请选择要核对的字段。") : "所选工况暂无可核对字段。";
      if (data.source) status.textContent += " 指定来源：" + data.source + "。";
      const readScope = data.source ? {...scope, source: data.source} : scope;
      const allTools = {space: "到空间核对填写三轴净尺寸", accessory: "到参数对照选择双方接口", purchase: "到购买数量核对选择包装层级", interface: "到配件兼容核对选择两个版本"};
      if (Object.hasOwn(allTools, data.fit_help)) {
        element("a", allTools[data.fit_help], earlier).href = "#comparison-form";
      }
      for (const previous of data.history_options || []) {
        const button = element("button", previous, earlier);
        button.className = "quiet-button";
        button.type = "button";
        button.onclick = () => { question.value = previous; form.requestSubmit(); };
      }
      for (const field of data.fields) {
        const button = element("button", field, buttons);
        button.className = "quiet-button";
        button.type = "button";
        button.onclick = () => { void read(readScope, field, request); };
      }
    } catch (error) {
      if (request === version) status.textContent = error.message;
    }
  }
  form.onsubmit = event => { event.preventDefault(); void submit(); };
  get("review").onclick = () => { void submit(true); };
  get("source-picker").onclick = () => { question.value = "请选择资料来源。"; form.requestSubmit(); };
  (window.shopfaqCompareData || fetch("/api/commerce/comparison").then(response => {
    if (!response.ok) throw new Error();
    return response.json();
  })).then(data => {
    docs = data.documents.filter(row => row.status === "active");
    productNames = new Map(docs.filter(row => row.store?.original_name).map(row => [row.product,row.store.name]));
    select(product, docs.map(row => row.product));
    select(condition, []);
    const route = new URLSearchParams(location.search);
    const initial = docs.find(row=>row.id===route.get("sku"));
    if (initial && !route.has("product")) {
      route.set("product",initial.product);
      route.set("condition",initial.condition);
    }
    if (route.get("product") && [...product.options].some(option => option.value === route.get("product"))) {
      product.value = route.get("product");
      product.dispatchEvent(new Event("change"));
      if ([...condition.options].some(option => option.value === route.get("condition"))) condition.value = route.get("condition");
      form.closest("details").open = true;
    }
    get("submit").disabled = false;
  }).catch(() => { status.textContent = "商品资料暂不可用。"; });
})();
