(() => {
  "use strict";

  const $ = id => document.getElementById(id);
  const publicPageSku = new URLSearchParams(location.search).get("public_sku");
  const baseStorageKey = "shopfaq.desk.sessions.v1";
  const storageKey = publicPageSku && /^[a-z0-9][a-z0-9_.-]{2,79}$/.test(publicPageSku)
    ? baseStorageKey + ".public-page." + publicPageSku : baseStorageKey;
  const actions = {answer: "已解答", clarify: "待补充", tool: "订单查询", uncovered: "暂无依据"};
  const topics = {
    product: "商品信息", spec: "商品规格", specs: "商品规格", price: "价格",
    return: "退货", returns: "退货", refund: "退款", warranty: "保修",
    shipping: "配送", freight: "运费", fee: "费用", exchange: "换货",
    logistics: "物流", order: "订单", compatibility: "兼容性", promotion: "优惠",
    invoice: "发票", compare: "商品对比", general: "其他咨询"
  };
  const metricNames = {
    accuracy: "准确率", coverage: "覆盖率", pass_rate: "通过率",
    citation_accuracy: "引用准确率", recall_at_5: "Recall@5", mrr: "MRR",
    action_accuracy: "动作准确率", latency_p95_ms: "P95 延迟（毫秒）"
  };
  let catalog = null;
  let busy = null;
  let readerSeq = 0;
  let reportSeq = 0;
  let readerTrigger = null;
  let lastReportTab = false;
  let composing = false;
  let storageAvailable = true;
  let state = restore();
  let publicPageSelection = null;

  async function selectionForPage(signal) {
    if (!publicPageSku) return null;
    if (!publicPageSelection || publicPageSelection.expires_at * 1000 <= Date.now() + 2000) {
      publicPageSelection = await api("/api/public-page-selection", {
        method: "POST", signal, headers: {"Content-Type": "application/json"},
        body: JSON.stringify({public_sku: publicPageSku}),
      });
    }
    return publicPageSelection.page_selection;
  }

  function elem(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  }
  function button(label, cls, onClick) {
    const b = elem("button", cls, label);
    b.type = "button";
    b.addEventListener("click", onClick);
    return b;
  }
  function option(value, label) {
    const o = elem("option", "", label);
    o.value = value;
    return o;
  }
  function printable(value) {
    if (value == null) return "";
    if (typeof value === "string") return value;
    if (Array.isArray(value)) return value.map(printable).join("\n");
    return typeof value === "object" ? JSON.stringify(value, null, 2) : String(value);
  }
  function topicName(key) { return topics[key] || key || ""; }
  function fresh() {
    return {id: Date.now().toString(36) + "-" + Math.random().toString(36).slice(2, 8),
      created: Date.now(), messages: [], draft: "", context: {}};
  }
  function restore() {
    try {
      const stored = JSON.parse(sessionStorage.getItem(storageKey));
      if (stored && Array.isArray(stored.chats) && stored.chats.length &&
          stored.chats.every(c => c && typeof c.id === "string" && Array.isArray(c.messages) && c.context)) {
        if (!stored.chats.some(c => c.id === stored.active)) stored.active = stored.chats[0].id;
        return stored;
      }
    } catch { /* Storage can be unavailable for an offline/local browser profile. */ }
    const chat = fresh();
    return {active: chat.id, chats: [chat]};
  }
  function current() { return state.chats.find(c => c.id === state.active); }
  function persist() {
    try {
      sessionStorage.setItem(storageKey, JSON.stringify(state));
      storageAvailable = true;
    } catch { storageAvailable = false; }
  }
  async function api(url, init = {}, timeout = 12000) {
    const controller = new AbortController();
    const cancel = () => controller.abort();
    if (init.signal?.aborted) cancel();
    init.signal?.addEventListener("abort", cancel, {once: true});
    const timer = setTimeout(cancel, timeout);
    try {
      const response = await fetch(url, {...init, cache: "no-store", signal: controller.signal});
      if (!response.ok) {
        const body = await response.json().catch(() => null);
        const error = new Error(body?.error || "请求返回 HTTP " + response.status);
        error.status = response.status;
        throw error;
      }
      return await response.json();
    } finally {
      clearTimeout(timer);
      init.signal?.removeEventListener("abort", cancel);
    }
  }
  function health(ok, label) {
    $("connection-dot").className = "dot " + (ok ? "online" : "offline");
    $("connection-text").textContent = label;
  }
  async function bootstrap() {
    $("notice").hidden = true;
    health(false, "正在连接");
    try {
      const data = await api("/api/bootstrap");
      if (!Array.isArray(data.products) || !Array.isArray(data.policies) || !Array.isArray(data.orders))
        throw new Error("资料格式有误");
      catalog = data;
      $("as-of").textContent = data.as_of || "—";
      if (data.as_of) $("as-of").dateTime = data.as_of;
      $("topic").replaceChildren(option("", "全部主题"));
      [...new Set(data.policies.map(p => p.topic).filter(Boolean))].forEach(t =>
        $("topic").append(option(t, topicName(t))));
      health(true, data.mode || "服务已连接");
      renderPolicies();
    } catch (err) {
      health(false, "连接失败");
      $("notice").replaceChildren(document.createTextNode("商城资料加载失败。" + err.message + "。"),
        button("重新连接", "quiet-button", bootstrap));
      $("notice").hidden = false;
    }
    renderSession();
  }

  function goPage() {
    const knowledge = location.hash === "#knowledge" || location.hash === "#results";
    $("desk").hidden = knowledge;
    $("knowledge").hidden = !knowledge;
    $("page-title").textContent = knowledge ? "知识与评测" : "客服工作台";
    document.title = $("page-title").textContent + " · 商城客服";
    for (const [id, selected] of [["nav-desk", !knowledge], ["nav-knowledge", knowledge]]) {
      if (selected) $(id).setAttribute("aria-current", "page");
      else $(id).removeAttribute("aria-current");
    }
    if (knowledge) selectPanel(location.hash === "#results" || lastReportTab);
  }
  function selectPanel(showReports) {
    lastReportTab = showReports;
    $("rules-tab").setAttribute("aria-pressed", String(!showReports));
    $("results-tab").setAttribute("aria-pressed", String(showReports));
    $("rules-panel").hidden = showReports;
    $("results-panel").hidden = !showReports;
    if (showReports) loadReports();
    else renderPolicies();
  }
  function renderSessions() {
    const choices = state.chats.slice().reverse().map(chat => {
      const title = chat.messages.find(m => m.role === "user")?.content || chat.draft || "新会话";
      const time = new Date(chat.created).toLocaleTimeString("zh-CN", {hour: "2-digit", minute: "2-digit", hour12: false});
      const pending = chat.messages.at(-1)?.pending;
      const flag = pending ? (busy?.chatId === chat.id ? " · 等待回复" : " · 待重试") : "";
      return option(chat.id, time + flag + " · " + title.replace(/\s+/g, " ").slice(0, 26));
    });
    $("sessions").replaceChildren(...choices);
    $("sessions").value = state.active;
    $("session-note").textContent = storageAvailable ? "可切换会话，刷新后保留本页记录与草稿。" : "浏览器存储不可用，当前记录仅在本次打开期间保留。";
  }
  function latestFailed() {
    const last = current().messages.at(-1);
    return last?.role === "user" && last.pending ? last : null;
  }
  function toggleInputs() {
    const error = !busy && latestFailed();
    $("send").disabled = !catalog || !!busy || !!error || !$("question").value.trim();
    $("product").disabled = !catalog || !!busy || !!error;
    $("order").disabled = !catalog || !!busy || !!error;
    $("policy-date").disabled = !catalog || !!busy || !!error;
    $("chat-error").hidden = !error;
    if (error) {
      $("chat-error").replaceChildren(document.createTextNode(error.error || "页面重新打开，上一轮问题已保留。"),
        button("重试", "quiet-button", () => requestReply(error)),
        button("编辑问题", "quiet-button", () => {
          const chat = current();
          chat.messages.pop();
          chat.draft = error.content + (chat.draft ? "\n" + chat.draft : "");
          persist(); renderSession(); $("question").focus();
        }));
    }
  }
  function row(parent, key, value) {
    if (value === undefined || value === null || value === "") return;
    const r = elem("div", "data-row");
    r.append(elem("span", "", key), elem("span", "", printable(value)));
    parent.append(r);
  }
  function renderContext() {
    const ctx = current().context;
    const products = catalog?.products || [];
    const orders = catalog?.orders || [];
    const selectedOrder = orders.find(o => o.id === ctx.order_id);
    const productId = ctx.product_id || selectedOrder?.product_id || "";
    const selected = products.find(p => p.id === productId);
    $("product").replaceChildren(option("", "未指定商品"), ...products.map(p => option(p.id, p.name)));
    $("product").value = productId;
    $("order").replaceChildren(option("", "未指定订单"), ...orders.filter(o => !productId || o.product_id === productId)
      .map(o => option(o.id, o.id)));
    $("order").value = selectedOrder?.id || "";
    $("policy-date").value = ctx.as_of || catalog?.as_of || "";
    $("as-of").dateTime = ctx.as_of || catalog?.as_of || "";
    $("as-of").textContent = $("as-of").dateTime || "—";
    const details = $("context-detail");
    details.replaceChildren();
    if (selected) {
      row(details, "商品类别", selected.category);
      if (Number.isFinite(selected.price_cents)) row(details, "商品标价", "¥" + (selected.price_cents / 100).toFixed(2));
      row(details, "接口", selected.connector);
    }
    if (selectedOrder) {
      const reference = ctx.as_of || catalog.as_of;
      const historical = reference < catalog.as_of;
      const recorded = (selectedOrder.events || []).filter(event => event.date <= reference).at(-1);
      row(details, "订单状态", historical ? recorded?.status || "参考日暂无记录" : selectedOrder.status);
      if (selectedOrder.signed_on <= reference) row(details, "签收日期", selectedOrder.signed_on);
    } else if (ctx.signed_on) row(details, "自述签收日", ctx.signed_on);
    if (typeof ctx.opened === "boolean") row(details, "开封情况", ctx.opened ? "已开封" : "未开封");
    if (ctx.as_of && ctx.as_of !== catalog?.as_of) row(details, "咨询日期", ctx.as_of);
    const needed = current().messages.at(-1)?.reply?.missing || [];
    if (ctx.pending?.length && ((needed.includes("product_id") && selected) || (needed.includes("order_id") && selectedOrder)))
      details.append(button("继续核对上个问题", "quiet-button", () => submitText("请继续核对上个问题。")));
    if (!details.childNodes.length) details.append(elem("p", "caption", "可直接输入问题，也可先选择商品或模拟订单。"));
  }
  function chooseContext(productId, orderId) {
    const previous = current().context;
    const ctx = {};
    if (previous.as_of || catalog?.as_of) ctx.as_of = previous.as_of || catalog.as_of;
    if (Array.isArray(previous.pending) && previous.pending.length) ctx.pending = previous.pending;
    if (productId) ctx.product_id = productId;
    if (orderId) ctx.order_id = orderId;
    if (productId && (!previous.product_id || productId === previous.product_id) &&
        (orderId || "") === (previous.order_id || "")) {
      for (const key of ["opened", "signed_on", "target_connector", "quality_verified"]) {
        if (Object.hasOwn(previous, key)) ctx[key] = previous[key];
      }
    }
    current().context = ctx;
    persist(); renderContext(); toggleInputs();
    if (!current().messages.length) renderMessages(false);
    $("chat-status").textContent = "已更新本次咨询的商品与订单。";
  }
  function renderWelcome(container) {
    const welcome = elem("div", "welcome");
    const mark = elem("span", "welcome-mark", "问");
    mark.setAttribute("aria-hidden", "true");
    welcome.append(mark, elem("h3", "", "有什么想了解的？"),
      elem("p", "", "咨询商品和售后规则，或输入模拟订单号查询进度。"));
    const group = elem("div", "suggestions");
    if (catalog) {
      const ctx = current().context;
      const product = catalog.products.find(p => p.id === ctx.product_id) || catalog.products[0];
      const order = catalog.orders.find(o => o.id === ctx.order_id) ||
        catalog.orders.find(o => !ctx.product_id || o.product_id === ctx.product_id);
      const add = (title, subject, question) => {
        const b = button("", "suggestion", () => submitText(question));
        const label = elem("span");
        label.append(elem("strong", "", title), elem("small", "", subject));
        b.append(label);
        group.append(b);
      };
      if (order) add("查物流", "模拟订单 " + order.id, "请查模拟订单 " + order.id + " 的物流进度。");
      if (product) {
        add("核对退货条件", product.name, product.name + " 可以无理由退货吗？");
        add("查商品规格", product.name, product.name + " 的规格是什么？");
      }
      add("问发货时效", "店铺配送政策", "多久发货？");
    }
    if (group.childNodes.length) welcome.append(group);
    container.append(welcome);
  }
  function citeButtons(citations) {
    const line = elem("div", "sources");
    const seen = new Set();
    for (const c of citations || []) {
      if (!c || !c.id || !c.version) continue;
      const key = citationKey(c);
      if (seen.has(key)) continue;
      seen.add(key);
      const b = button("↗ " + (c.title || c.id) + " · " + c.version, "chip", () => openEvidence(c, b));
      b.setAttribute("aria-label", "查看引用原文：" + (c.title || c.id) + "，版本 " + c.version);
      line.append(b);
    }
    return line;
  }
  function citationKey(c) { return [c.id, c.version, c.as_of || ""].join("/"); }
  function drawPart(part, showLabel) {
    const n = elem("div", "part");
    if (showLabel) n.append(elem("span", "part-label",
      [topicName(part.topic), actions[part.action] || ""].filter(Boolean).join(" · ")));
    if (part.text) n.append(elem("p", "copy", part.text));
    const compared = new Set();
    if (part.topic === "compare" && part.facts?.prices) {
      const entries = Object.entries(part.facts.prices).filter(([, cents]) => Number.isSafeInteger(cents) && cents >= 0);
      if (entries.length > 1) {
        const list = elem("ul", "price-compare");
        list.setAttribute("aria-label", "商品价格对比");
        for (const [id, cents] of entries) {
          const sku = catalog?.products.find(p => p.id === id);
          const ref = (part.citations || []).find(c => c.id === id && c.version === "catalog");
          const card = elem("li");
          card.append(elem("span", "", sku?.name || ref?.title || id), elem("strong", "", "¥" + (cents / 100).toFixed(2)));
          if (ref) {
            card.append(citeButtons([ref]));
            compared.add(id);
          }
          list.append(card);
        }
        n.append(list);
      }
    }
    const sources = citeButtons((part.citations || []).filter(c => c.version !== "catalog" || !compared.has(c.id)));
    if (sources.childNodes.length) n.append(sources);
    return n;
  }
  function clarification(reply) {
    const area = elem("div", "followups");
    const missing = new Set(reply.missing || []);
    const suggestions = (reply.next_actions || []).filter(a =>
      a?.kind === "reply" && typeof a.label === "string" && a.label.trim() &&
      typeof a.text === "string" && a.text.trim() && a.text.length <= 1200);
    const addReply = (label, text) => area.append(button(label, "quiet-button", () => submitText(text)));
    const addPicker = (label, choices, query) => {
      if (!choices.length) return;
      const wrap = elem("label", "field", label);
      const select = elem("select");
      select.append(option("", "请选择"), ...choices.map(([key, name]) => option(key, name)));
      const confirm = button("确认" + label, "quiet-button", () => submitText(query(select.value)));
      confirm.disabled = true;
      select.addEventListener("change", () => { confirm.disabled = !select.value; });
      wrap.append(select);
      area.append(wrap, confirm);
    };
    const ctx = current().context;
    if (missing.has("product_id") || missing.has("compare_product_id")) {
      const compare = missing.has("compare_product_id") && !missing.has("product_id");
      const options = catalog.products.filter(p => !compare || p.id !== ctx.product_id);
      addPicker(compare ? "对比商品" : "咨询商品", options.map(p => [p.id, p.name]), key => {
        const product = options.find(p => p.id === key);
        if (compare && ctx.product_id) return "请对比 " + ctx.product_id + " 和 " + product.name + "。";
        return "咨询商品是" + product.name + "。";
      });
    }
    if (missing.has("order_id"))
      addPicker("模拟订单", catalog.orders.map(o => [o.id, o.id]), key => "请继续核对模拟订单 " + key + "。");
    if (missing.has("signed_on")) {
      const field = elem("label", "field", "签收日期");
      const date = elem("input");
      date.type = "date";
      date.max = ctx.as_of || catalog.as_of;
      const confirm = button("确认签收日期", "quiet-button", () => submitText(date.value + "签收。"));
      confirm.disabled = true;
      date.addEventListener("input", () => { confirm.disabled = !date.value || !date.validity.valid; });
      field.append(date);
      area.append(field, confirm);
    }
    suggestions.forEach(a => addReply(a.label, a.text));
    if (!suggestions.length && missing.has("opened")) {
      addReply("未拆封", "商品未拆封。");
      addReply("已拆封", "商品已经拆封。");
    }
    if (!suggestions.length && missing.has("quality_verified"))
      addReply("质量问题已核实", "质量问题已核实。");
    return area;
  }
  function orderCard(reply) {
    const part = (reply.parts || []).find(p => p?.topic === "order" && p.action === "tool") ||
      (reply.action === "tool" ? reply : null);
    const reference = (part?.citations || reply.citations || []).find(c => c.version === "orders");
    const snapshot = reply.order;
    const fallback = reference && part && catalog?.orders.find(o => o.id === reference.id);
    const order = snapshot || fallback;
    if (!order?.id) return null;
    const dates = [snapshot?.as_of, reference?.as_of].filter(Boolean).sort();
    const cutoff = dates[0] || reply.context?.as_of || catalog?.as_of;
    if (!cutoff) return null;
    const events = (order.events || []).filter(e => e?.date && e.status && e.date <= cutoff)
      .sort((a, b) => a.date.localeCompare(b.date));
    const historical = cutoff < (catalog?.as_of || snapshot?.as_of || cutoff);
    const status = historical ? events.at(-1)?.status : snapshot?.status || part?.facts?.status;
    const tracking = historical ? events.filter(e => e.tracking).at(-1)?.tracking :
      snapshot?.tracking || part?.facts?.tracking;
    const card = elem("section", "order-card");
    card.setAttribute("aria-label", "模拟订单详情");
    card.append(elem("h3", "", "模拟订单 " + order.id), elem("p", "caption", "截至 " + cutoff));
    const product = catalog?.products.find(p => p.id === order.product_id);
    row(card, "商品", product?.name || order.product_id);
    row(card, "订单状态", status || "参考日暂无记录");
    row(card, "物流单号", tracking);
    if (events.length) {
      const timeline = elem("ol", "order-timeline");
      for (const event of events) {
        const item = elem("li"), stamp = elem("time", "", event.date);
        stamp.dateTime = event.date;
        item.append(stamp, elem("span", "", event.status));
        timeline.append(item);
      }
      card.append(timeline);
    }
    return card;
  }
  function drawMessage(message) {
    const user = message.role === "user";
    const node = elem("article", "message " + (user ? "user" : "assistant"));
    const speaker = elem("div", "speaker", user ? "你" : "商城客服");
    const reply = message.reply || {};
    const box = elem("div", "bubble");
    if (user) box.append(elem("p", "copy", message.content));
    else {
      const source = reply.mode;
      const names = {rules: "本地规则", fallback: "模型回退", vllm: "vLLM", bm25: "BM25", learned: "学习型重排"};
      if (source && (source.generator || source.reranker))
        speaker.append(elem("span", "execution", [source.generator ? "回答 " + (names[source.generator] || printable(source.generator)) : "",
          source.reranker ? "排序 " + (names[source.reranker] || printable(source.reranker)) : ""].filter(Boolean).join(" · ")));
      const parts = Array.isArray(reply.parts) ? reply.parts.filter(p => p && typeof p.text === "string" && p.text.trim()) : [];
      let hasPartCard = false;
      if (parts.length) {
        const orderParts = parts.filter(p => p.topic === "order" && p.action === "tool");
        for (const [index, part] of parts.entries()) {
          const section = drawPart(part, parts.length > 1 || part.action === "clarify" || part.action === "uncovered");
          if (part.order || orderParts.includes(part)) {
            const card = orderCard({...part, context: reply.context,
              order: part.order || (orderParts.length === 1 && reply.order)});
            if (card) { section.append(card); hasPartCard = true; }
          }
          if (part.handoff) section.append(handoffControl(message, part.handoff, index));
          box.append(section);
        }
        const partIds = new Set(parts.flatMap(p => p.citations || []).map(citationKey));
        const extra = citeButtons((reply.citations || []).filter(c => !partIds.has(citationKey(c))));
        if (extra.childNodes.length) box.append(extra);
      } else box.append(drawPart({...reply, text: message.content}, false));
      if (!hasPartCard) {
        const order = orderCard(reply);
        if (order) box.append(order);
      }
      if (!parts.some(p => p.handoff) && (reply.handoff || reply.action === "uncovered" || parts.some(p => p.action === "uncovered")))
        box.append(handoffControl(message, reply.handoff));
      if (catalog && !busy && current().messages.at(-1) === message &&
          (reply.missing?.length || reply.next_actions?.length)) {
        const controls = clarification(reply);
        if (controls.childNodes.length) box.append(controls);
      }
    }
    node.append(speaker, box);
    return node;
  }
  function renderMessages(scroll) {
    const container = $("chat-body");
    const chat = current();
    container.replaceChildren();
    if (!chat.messages.length) renderWelcome(container);
    chat.messages.forEach(m => container.append(drawMessage(m)));
    if (busy) {
      const waiting = elem("div", "waiting", "正在等待客服回复… ");
      waiting.append(button("停止等待", "quiet-button", () => {
        abandonRequest("已停止等待，上轮问题可重试或编辑。");
        renderSession();
        $("chat-error").querySelector("button")?.focus();
      }));
      container.append(waiting);
    }
    if (scroll && chat.messages.length) $("chat-scroll").scrollTop = $("chat-scroll").scrollHeight;
  }
  function renderSession() {
    $("question").value = current().draft || "";
    renderSessions(); renderContext(); renderMessages(true); toggleInputs();
  }
  function abandonRequest(reason = "切换会话时已停止等待，上轮问题可重试或编辑。") {
    if (!busy) return;
    const chat = state.chats.find(c => c.id === busy.chatId);
    const last = chat?.messages.at(-1);
    if (last?.pending) last.error = reason;
    busy.controller.abort();
    busy = null;
    persist();
  }
  function chatPayload(chat, pending, pageSelection) {
    const messages = chat.messages.map(m => ({role: m.role, content: m.content}));
    const context = pending.before || chat.context;
    const encoder = new TextEncoder();
    const payload = {messages, context};
    if (pageSelection) payload.page_selection = pageSelection;
    let body = JSON.stringify(payload);
    while (messages.length > 2 && encoder.encode(body).byteLength > 64000) {
      messages.splice(0, 2);
      body = JSON.stringify(payload);
    }
    return body;
  }
  async function requestReply(pending) {
    if (busy || !catalog || !pending) return;
    const chat = current();
    if (chat.messages.at(-1) !== pending) return;
    const req = {controller: new AbortController(), chatId: chat.id, fromAction: $("chat-body").contains(document.activeElement)};
    busy = req;
    pending.error = "";
    persist(); renderSessions(); renderMessages(true); toggleInputs();
    $("chat-status").textContent = "正在等待客服回复。";
    try {
      const firstQuestion = !chat.messages.some(message => message.role === "user" && message !== pending);
      const pageSelection = firstQuestion ? await selectionForPage(req.controller.signal) : null;
      const reply = await api("/api/chat", {
        method: "POST", signal: req.controller.signal, headers: {"Content-Type": "application/json"},
        body: chatPayload(chat, pending, pageSelection)
      }, 90000);
      if (busy !== req || chat.id !== state.active) return;
      if (typeof reply.text !== "string" || !reply.text.trim()) throw new Error("服务返回了空答复");
      health(true, reply.mode?.generator === "fallback" ? "本轮模型回退" : catalog.mode || "服务已连接");
      pending.pending = false;
      delete pending.before;
      chat.messages.push({role: "assistant", content: reply.text, reply});
      if (reply.context && typeof reply.context === "object") chat.context = structuredClone(reply.context);
      $("chat-status").textContent = "收到客服回复。" + reply.text;
    } catch (err) {
      if (busy !== req || req.controller.signal.aborted) return;
      pending.error = err.name === "AbortError" ? "等待回复超时，问题已保留。" : "未收到回复，问题已保留。" + (err.message || "");
      health(false, !navigator.onLine ? "浏览器离线" : err.status ? "聊天服务返回错误" : "聊天请求未完成");
      $("chat-status").textContent = pending.error;
    } finally {
      if (busy === req) {
        busy = null;
        persist(); renderSession();
        if (req.fromAction && document.activeElement === document.body && !$("desk").hidden) {
          const next = $("chat-body").querySelector(".followups :is(select,input,button):not(:disabled)");
          (next || $("question")).focus({preventScroll: true});
        }
      }
    }
  }
  function submitText(input, clearDraft = false) {
    const content = input.trim();
    if (!content || busy || !catalog || latestFailed()) return;
    const chat = current();
    const before = {...chat.context};
    if (!before.as_of && catalog.as_of) before.as_of = catalog.as_of;
    const msg = {role: "user", content, pending: true, before};
    if (clearDraft) { chat.draft = ""; $("question").value = ""; }
    chat.messages.push(msg);
    persist(); renderSessions();
    requestReply(msg);
  }

  function policyLabel(p) { return (p.title || p.id) + " · " + p.version; }
  function policyStamp(p) {
    return [topicName(p.topic), "版本 " + p.version, p.effective_from ? p.effective_from + " 起生效" : ""]
      .filter(Boolean).join(" · ");
  }
  function renderPolicies() {
    const term = $("rule-search").value.trim().toLocaleLowerCase();
    const topic = $("topic").value;
    const cutoff = current().context.as_of || catalog?.as_of;
    const records = catalog?.policies || [];
    const active = new Map();
    for (const p of records) if (p.effective_from <= cutoff &&
        (!active.has(p.id) || active.get(p.id).effective_from < p.effective_from)) active.set(p.id, p);
    const status = p => p.effective_from > cutoff ? "future" : active.get(p.id) === p ? "active" : "past";
    const labels = {future: "尚未生效", active: "参考日生效", past: "历史版本"};
    const scope = $("policy-scope").value;
    const policies = records.filter(p => (scope === "all" || status(p) === scope) &&
      (!topic || p.topic === topic) && (!term || [p.title,p.id,p.version,p.topic,topicName(p.topic)]
        .some(x => String(x || "").toLocaleLowerCase().includes(term))));
    const list = $("policy-list");
    list.replaceChildren();
    $("policy-count").textContent = policies.length + " 条记录";
    $("open-compare").disabled = (catalog?.policies?.length || 0) < 2;
    for (const p of policies) {
      const b = button("", "policy-row", () => openEvidence(p, b));
      const title = elem("span");
      title.append(elem("span", "policy-name", p.title || p.id), elem("span", "policy-meta", labels[status(p)] + " · " + policyStamp(p)));
      const arrow = elem("span", "open-arrow", "查看 ↗");
      arrow.setAttribute("aria-hidden", "true");
      b.append(title, arrow);
      list.append(b);
    }
    if (!policies.length) list.append(elem("p", "empty", "没有匹配的条款。"));
  }
  function beginReader(kind, title, trigger, compare = false) {
    readerTrigger = trigger;
    const dialog = $("reader");
    dialog.classList.toggle("compare", compare);
    $("reader-kind").textContent = kind;
    $("reader-title").textContent = title;
    $("reader-content").replaceChildren();
    if (!dialog.open) dialog.showModal();
    $("close-reader").focus();
    return ++readerSeq;
  }
  async function getEvidence(ref) {
    const query = new URLSearchParams({id: ref.id, version: ref.version});
    if (ref.as_of) query.set("as_of", ref.as_of);
    const ev = await api("/api/evidence?" + query);
    if (String(ev.id) !== String(ref.id) || String(ev.version) !== String(ref.version) ||
        (ref.as_of && ref.as_of !== ev.as_of))
      throw new Error("返回的版本与引用不一致");
    if (ev.body == null || !printable(ev.body).trim()) throw new Error("原文为空");
    return ev;
  }
  function evidenceBody(ev, ref) {
    const section = elem("section");
    section.append(elem("h3", "", ev.title || ev.id),
      elem("p", "evidence-meta", [ev.id, "版本 " + ev.version, ev.effective_from ? ev.effective_from + " 起生效" : ""]
        .filter(Boolean).join(" · ")));
    const body = printable(ev.body);
    const clause = elem("blockquote", "clause");
    const quote = typeof ref.quote === "string" ? ref.quote : "";
    const pos = quote ? body.indexOf(quote) : -1;
    if (pos >= 0) clause.append(document.createTextNode(body.slice(0,pos)), elem("mark", "", quote),
      document.createTextNode(body.slice(pos + quote.length)));
    else clause.append(elem("mark", "full-clause", body));
    section.append(clause);
    if (typeof ev.source_section === "string" && ev.source_section.trim()) {
      section.append(elem("p", "evidence-meta", "资料章节 · " + ev.source_section));
    }
    if (typeof ev.source_url === "string") {
      let location;
      try { location = new URL(ev.source_url); } catch { location = null; }
      if (location?.protocol === "https:" && !location.username && !location.password) {
        const link = elem("a", "quiet-button evidence-source", "查看发布方资料");
        link.href = location.href;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        section.append(link);
      }
    }
    return section;
  }
  function errorBlock(msg, retry) {
    const box = elem("div", "notice");
    box.append(elem("span", "", msg), button("重试", "quiet-button", retry));
    return box;
  }
  function openEvidence(ref, trigger) {
    const seq = beginReader("引用依据", "条款原文", trigger);
    const content = $("reader-content");
    async function load() {
      content.replaceChildren(elem("p", "caption", "正在读取指定版本…"));
      try {
        const ev = await getEvidence(ref);
        if (seq === readerSeq) content.replaceChildren(evidenceBody(ev, ref));
      } catch (err) {
        if (seq === readerSeq) content.replaceChildren(errorBlock("无法读取 " + policyLabel(ref) + "。" + err.message, load));
      }
    }
    load();
  }
  function openCompare() {
    const policies = catalog?.policies || [];
    if (policies.length < 2) return;
    const topic = $("topic").value;
    const filtered = topic ? policies.filter(p => p.topic === topic) : policies;
    const first = filtered.find(p => policies.some(q => q !== p && p.id === q.id && p.version !== q.version)) ||
      filtered[0] || policies[0];
    const second = policies.find(q => q !== first && q.id === first.id && q.version !== first.version) ||
      policies.find(q => q !== first && q.topic === first.topic) || policies.find(q => q !== first);
    const seq = beginReader("条款依据", "对照条款", $("open-compare"), true);
    const grid = elem("div", "compare-grid");
    $("reader-content").append(grid);
    for (const [index, start] of [first, second].entries()) {
      const column = elem("div");
      const picker = elem("label", "field", index === 0 ? "条款 A" : "条款 B");
      const select = elem("select");
      policies.forEach((p,i) => select.append(option(i, policyLabel(p) + " · " + p.id)));
      select.value = String(policies.indexOf(start));
      picker.append(select);
      const area = elem("div");
      column.append(picker, area);
      grid.append(column);
      let change = 0;
      async function reload() {
        const rev = ++change;
        const p = policies[Number(select.value)];
        area.replaceChildren(elem("p", "caption", "正在读取…"));
        try {
          const ev = await getEvidence(p);
          if (readerSeq === seq && change === rev) area.replaceChildren(evidenceBody(ev, p));
        } catch (err) {
          if (readerSeq === seq && change === rev) area.replaceChildren(errorBlock("原文读取失败。" + err.message, reload));
        }
      }
      select.addEventListener("change", reload);
      reload();
    }
  }
  function metric(key, val) {
    const box = elem("div", "metric");
    box.append(elem("small", "", key), elem("b", "", printable(val)));
    return box;
  }
  function formatMetric(k, v) {
    if (typeof v !== "number") return printable(v);
    if (/(?:accuracy|rate|coverage|recall|precision)(?:$|_at_)/i.test(k) && v >= 0 && v <= 1)
      return (100 * v).toLocaleString("zh-CN", {maximumFractionDigits: 1}) + "%";
    return v.toLocaleString("zh-CN", {maximumFractionDigits: 4});
  }
  function drawReport(report) {
    const box = elem("article", "report");
    const title = elem("div", "report-title");
    title.append(elem("h3", "", report.label || "评测记录"), elem("span", "report-meta", report.created_at || ""));
    box.append(title);
    const metrics = elem("div", "metrics");
    if (report.cases != null && report.passed != null)
      metrics.append(metric("通过 / 总样本", report.passed + " / " + report.cases));
    else if (report.cases != null) metrics.append(metric("评测样本", report.cases));
    for (const [k,v] of Object.entries(report.metrics || {})) {
      if (v != null && typeof v !== "object") metrics.append(metric(metricNames[k] || k, formatMetric(k,v)));
    }
    if (metrics.childNodes.length) box.append(metrics);
    const nested = Object.fromEntries(Object.entries(report.metrics || {}).filter(([,v]) => v && typeof v === "object"));
    if (Object.keys(nested).length) {
      const details = elem("details");
      details.append(elem("summary", "", "分项指标"), elem("pre", "", printable(nested)));
      box.append(details);
    }
    if (Array.isArray(report.failures) && report.failures.length) {
      const details = elem("details");
      details.append(elem("summary", "", "查看失败示例（" + report.failures.length + "）"));
      report.failures.forEach(f => details.append(elem("pre", "", printable(f))));
      box.append(details);
    }
    return box;
  }
  async function loadReports() {
    const seq = ++reportSeq;
    const area = $("report-list");
    area.replaceChildren(elem("p", "empty", "正在读取评测记录…"));
    try {
      const data = await api("/api/results");
      if (seq !== reportSeq) return;
      if (!Array.isArray(data.reports)) throw new Error("记录格式有误");
      area.replaceChildren(...data.reports.map(drawReport));
      if (!data.reports.some(report => report.mode?.hardware === "A100 80GB" &&
          Object.keys(report.metrics || {}).some(key => key.includes("由错转对"))))
        area.append(elem("p", "caption", "暂无 A100 双版本对照记录。"));
      if (!data.reports.length) area.append(elem("p", "empty", "暂无评测记录。运行评测后可在此查看样本数、指标和失败示例。"));
    } catch (err) {
      if (seq === reportSeq) area.replaceChildren(errorBlock("评测记录读取失败。" + err.message, loadReports));
    }
  }

  const ticketTopics = {order: "订单与物流", returns: "退换与退款", product: "商品咨询", other: "其他问题"};
  const ticketStates = {queued: "待处理", cancelled: "已撤销", resolved: "已处理"};
  let ticketVisitor;
  let persistentVisitor = false;
  let ticketOwner, editingDraft, ticketTrigger, ticketSending = false, ticketListSeq = 0;
  function identifyVisitor() {
    if (ticketVisitor) return;
    const key = "shopfaq.support.visitor.v1";
    const generate = () => Array.from(crypto.getRandomValues(new Uint8Array(16)),
      n => n.toString(16).padStart(2, "0")).join("");
    try {
      const existing = localStorage.getItem(key);
      ticketVisitor = /^[0-9a-f]{32}$/.test(existing) ? existing : generate();
      localStorage.setItem(key, ticketVisitor);
      persistentVisitor = true;
    } catch { ticketVisitor = generate(); }
  }
  function ticketApi(path, data) {
    const headers = {"X-ShopFAQ-Visitor": ticketVisitor};
    if (data === undefined) return api(path, {headers});
    headers["Content-Type"] = "application/json";
    return api(path, {method: "POST", headers, body: JSON.stringify(data)});
  }
  function handoffControl(message, handoff, index = 0) {
    const label = "转模拟人工工单" + (handoff?.reason ? " · " + handoff.reason : "");
    const control = button(label, "quiet-button handoff-ticket", () =>
      openTicket(true, control, message, null, handoff && {...handoff, index}));
    return control;
  }
  function ticketDraft(chat, message, parent, handoff) {
    if (parent) {
      chat.feedbackDrafts ??= {};
      if (!chat.feedbackDrafts[parent.id]) {
        const data = {request_id: crypto.randomUUID(), parent_id: parent.id, topic: parent.topic, summary: ""};
        if (parent.product_id) data.product_id = parent.product_id;
        if (parent.order_id) data.order_id = parent.order_id;
        chat.feedbackDrafts[parent.id] = {data};
        persist();
      }
      return chat.feedbackDrafts[parent.id];
    }
    const index = message ? chat.messages.indexOf(message) : chat.messages.length;
    const sourceKey = handoff ? index + "." + handoff.index : "";
    if (sourceKey) {
      chat.messageTicketDrafts ??= {};
      chat.lastTicketDraftKey = sourceKey;
      if (chat.messageTicketDrafts[sourceKey]) return chat.messageTicketDrafts[sourceKey];
    } else {
      if (chat.ticketDraft) return chat.ticketDraft;
      if (chat.messageTicketDrafts?.[chat.lastTicketDraftKey]) return chat.messageTicketDrafts[chat.lastTicketDraftKey];
    }
    const question = chat.messages.slice(0, index).reverse().find(m => m.role === "user");
    const context = message?.reply?.context || chat.context;
    const scopedOrder = handoff && Object.hasOwn(handoff, "order_id");
    const scopedProduct = handoff && Object.hasOwn(handoff, "product_id");
    const orderId = scopedOrder ? handoff.order_id : scopedProduct ? null : context.order_id;
    const order = catalog?.orders.find(o => o.id === orderId);
    const productId = scopedProduct ? handoff.product_id : order?.product_id || (!scopedOrder && context.product_id);
    const product = catalog?.products.find(p => p.id === productId);
    const topic = {"修改收货信息": "order", "修改发票": "order", "人工客服": "other", "服务投诉": "other"}[handoff?.reason];
    const data = {request_id: crypto.randomUUID(), topic: topic || (order ? "order" : "other"),
      summary: (handoff?.summary || question?.content || chat.draft || "").slice(0, 1000)};
    if (order) data.order_id = order.id;
    if (product) data.product_id = product.id;
    const draft = {data};
    if (sourceKey) {
      Object.assign(draft, {sourceKey, reason: handoff.reason});
      chat.messageTicketDrafts[sourceKey] = draft;
    } else chat.ticketDraft = draft;
    persist();
    return draft;
  }
  function openTicket(create, trigger, message, parent, handoff) {
    identifyVisitor();
    ticketOwner = current();
    if (!$("ticket-dialog").open) ticketTrigger = trigger;
    $("ticket-title").textContent = parent ? "继续反馈处理结果" : create ? "新建模拟工单" : "我的模拟工单";
    $("ticket-privacy").textContent = "仅在本地模拟值班台处理。请填写演示信息，避免输入姓名、电话或地址。" +
      (persistentVisitor ? " 此浏览器可查看已提交工单。" : " 浏览器存储不可用，仅当前页面可查看此次工单。");
    $("ticket-status").textContent = "";
    $("ticket-summary").removeAttribute("aria-invalid");
    $("ticket-records").hidden = create;
    $("ticket-form").hidden = !create;
    if (create) {
      const draft = editingDraft = ticketDraft(ticketOwner, message, parent, handoff);
      $("ticket-topic").value = draft.data.topic;
      $("ticket-summary").value = draft.data.summary;
      $("ticket-context").textContent = [draft.reason && "转接原因：" + draft.reason, parent && "原工单 " + parent.id, draft.data.order_id, draft.data.product_id,
        parent?.resolution && "原处理说明：" + parent.resolution].filter(Boolean).join(" · ");
      syncTicketForm(draft);
      if (draft.attempted) $("ticket-status").textContent = "上次提交尚未确认。重试将查询或提交同一张工单。";
    }
    if (!$("ticket-dialog").open) $("ticket-dialog").showModal();
    if (create) (editingDraft.attempted ? $("ticket-submit") : $("ticket-summary")).focus();
    else loadTickets();
  }
  function saveTicketForm() {
    if (!editingDraft || editingDraft.attempted) return;
    Object.assign(editingDraft.data, {topic: $("ticket-topic").value, summary: $("ticket-summary").value});
    if ($("ticket-summary").value.trim()) $("ticket-summary").removeAttribute("aria-invalid");
    persist();
  }
  function syncTicketForm(draft) {
    const locked = Boolean(ticketSending || draft?.attempted);
    $("ticket-topic").disabled = locked || Boolean(draft?.data.parent_id);
    $("ticket-summary").disabled = locked;
    $("close-ticket").disabled = ticketSending;
    $("ticket-submit").disabled = ticketSending;
    $("ticket-submit").textContent = ticketSending ? "正在提交…" : draft?.attempted ? "重试同一工单" : "确认提交工单";
  }
  async function sendTicket(event) {
    event.preventDefault();
    if (ticketSending || !editingDraft) return;
    const owner = ticketOwner;
    saveTicketForm();
    const draft = editingDraft;
    if (!draft.data.summary.trim()) {
      flagSummary(); return;
    }
    draft.attempted = true;
    persist();
    ticketSending = true;
    syncTicketForm(draft);
    $("ticket-status").textContent = "正在提交…";
    try {
      const {ticket} = await ticketApi("/api/support/tickets", draft.data);
      if (!ticket?.id) throw new Error("回复中缺少工单编号");
      if (draft.data.parent_id) delete owner.feedbackDrafts[draft.data.parent_id];
      else if (draft.sourceKey) {
        delete owner.messageTicketDrafts[draft.sourceKey];
        if (owner.lastTicketDraftKey === draft.sourceKey) delete owner.lastTicketDraftKey;
      }
      else delete owner.ticketDraft;
      editingDraft = null;
      persist();
      $("ticket-form").hidden = true;
      $("ticket-status").textContent = "工单已提交 · " + ticket.id;
      $("ticket-status").focus();
      $("ticket-records").hidden = false;
      await loadTickets();
    } catch (err) {
      if ([400, 413, 415].includes(err.status)) {
        draft.attempted = false;
        $("ticket-status").textContent = "请修改后提交。" + err.message;
      } else {
        $("ticket-status").textContent = "提交未确认。可以重试同一工单，或在“我的工单”查看状态。";
      }
      persist();
    } finally { ticketSending = false; syncTicketForm(editingDraft); }
  }
  function flagSummary() {
    $("ticket-summary").setAttribute("aria-invalid", "true");
    $("ticket-status").textContent = "请填写问题摘要。";
    $("ticket-summary").focus();
  }
  function cancelControl(ticket, item) {
    const controls = elem("div", "ticket-control");
    const initial = button("撤销工单", "quiet-button ticket-cancel", () => {
      const confirm = button("确认撤销", "quiet-button", async () => {
        confirm.disabled = true; back.disabled = true;
        try {
          const {ticket: updated} = await ticketApi("/api/support/cancel", {id: ticket.id});
          if (updated?.id !== ticket.id || updated.status !== "cancelled") throw new Error("撤销结果尚未确认");
          $("ticket-status").textContent = "已撤销工单 " + ticket.id;
          await loadTickets();
          if ($("ticket-dialog").open) $("ticket-status").focus();
        } catch (err) {
          $("ticket-status").textContent = "请核对工单状态。" + err.message + "。";
          await loadTickets();
          if ($("ticket-dialog").open) $("ticket-status").focus();
        }
      });
      const back = button("保留工单", "quiet-button", () => {controls.replaceChildren(initial); initial.focus();});
      controls.replaceChildren(confirm, back); back.focus();
    });
    controls.append(initial);
    item.append(controls);
  }
  async function loadTickets() {
    const seq = ++ticketListSeq;
    const area = $("ticket-list");
    $("ticket-sync").textContent = "正在读取工单…";
    try {
      const {tickets} = await ticketApi("/api/support/tickets");
      if (seq !== ticketListSeq) return;
      if (!Array.isArray(tickets)) throw new Error("工单列表格式无效");
      area.replaceChildren();
      $("ticket-sync").textContent = "已更新至 " + new Date().toLocaleTimeString("zh-CN", {hour12: false});
      if (!tickets.length) area.append(elem("p", "caption", "此浏览器暂无模拟工单。"));
      const children = new Map();
      for (const t of tickets) if (t.parent_id) {
        if (!children.has(t.parent_id)) children.set(t.parent_id, []);
        children.get(t.parent_id).push(t);
      }
      const jump = (label, id) => button(label, "quiet-button related-ticket", () => {
        const target = document.getElementById("ticket-" + id);
        if (target) { target.focus({preventScroll: true}); target.scrollIntoView({block: "center"}); }
      });
      for (const ticket of tickets) {
        const item = elem("article", "ticket-item");
        item.dataset.ticketId = ticket.id;
        item.id = "ticket-" + ticket.id;
        item.tabIndex = -1;
        const head = elem("div", "ticket-list-head");
        head.append(elem("h3", "", ticketTopics[ticket.topic] || ticket.topic),
          elem("span", "ticket-state", ticketStates[ticket.status] || ticket.status));
        item.append(head, elem("p", "copy", ticket.summary), elem("p", "caption", "编号 " + ticket.id));
        const product = catalog?.products.find(p => p.id === ticket.product_id);
        row(item, "关联商品", product?.name || ticket.product_id);
        row(item, "关联模拟订单", ticket.order_id);
        if (ticket.updated_at) {
          const when = new Date(ticket.updated_at);
          if (Number.isFinite(when.getTime())) row(item, "更新时间", when.toLocaleString("zh-CN", {hour12: false}));
        }
        if (ticket.resolution) row(item, "处理说明", ticket.resolution);
        if (ticket.parent_id) item.append(jump("查看原工单 " + ticket.parent_id, ticket.parent_id));
        for (const child of children.get(ticket.id) || [])
          item.append(jump("查看复核单 · " + (ticketStates[child.status] || child.status) + " · " + child.id, child.id));
        if (ticket.status === "queued") cancelControl(ticket, item);
        if (ticket.status === "resolved") {
          const feedback = button("继续反馈", "quiet-button ticket-followup", () => openTicket(true, feedback, null, ticket));
          item.append(feedback);
        }
        area.append(item);
      }
    } catch (err) {
      if (seq === ticketListSeq)
        $("ticket-sync").replaceChildren(errorBlock("工单未更新。" + err.message, loadTickets));
    }
  }
  $("open-ticket").addEventListener("click", e => openTicket(true, e.currentTarget));
  $("my-tickets").addEventListener("click", e => openTicket(false, e.currentTarget));
  $("refresh-tickets").addEventListener("click", loadTickets);
  $("ticket-summary").addEventListener("input", saveTicketForm);
  $("ticket-summary").addEventListener("invalid", flagSummary);
  $("ticket-topic").addEventListener("change", saveTicketForm);
  $("ticket-form").addEventListener("submit", sendTicket);
  $("close-ticket").addEventListener("click", () => $("ticket-dialog").close());
  $("ticket-dialog").addEventListener("cancel", e => { if (ticketSending) e.preventDefault(); });
  $("ticket-dialog").addEventListener("close", () => { (ticketTrigger?.isConnected ? ticketTrigger : $("open-ticket")).focus(); });
  $("rules-tab").addEventListener("click", () => selectPanel(false));
  $("results-tab").addEventListener("click", () => selectPanel(true));
  $("reload-results").addEventListener("click", loadReports);
  $("open-compare").addEventListener("click", openCompare);
  $("topic").addEventListener("change", renderPolicies);
  $("policy-scope").addEventListener("change", renderPolicies);
  $("rule-search").addEventListener("input", renderPolicies);
  $("close-reader").addEventListener("click", () => $("reader").close());
  $("reader").addEventListener("click", e => {
    if (e.target !== $("reader")) return;
    const r = $("reader").getBoundingClientRect();
    if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) $("reader").close();
  });
  $("reader").addEventListener("close", () => {
    readerSeq++;
    if (readerTrigger?.isConnected) readerTrigger.focus({preventScroll: true});
    else $("question").focus({preventScroll: true});
  });
  document.querySelector(".skip").addEventListener("click", event => {
    event.preventDefault();
    $("main").focus();
  });
  $("compose").addEventListener("submit", e => { e.preventDefault(); if (!composing) submitText($("question").value, true); });
  $("question").addEventListener("compositionstart", () => { composing = true; });
  $("question").addEventListener("compositionend", () => { composing = false; });
  $("question").addEventListener("keydown", e => {
    if (e.key !== "Enter" || composing || e.isComposing || e.keyCode === 229 ||
        e.shiftKey || e.altKey || e.ctrlKey || e.metaKey) return;
    e.preventDefault();
    submitText(e.currentTarget.value, true);
  });
  $("question").addEventListener("input", () => {
    current().draft = $("question").value; persist(); toggleInputs();
  });
  $("product").addEventListener("change", () => chooseContext($("product").value, ""));
  $("order").addEventListener("change", () => {
    const order = catalog?.orders.find(o => o.id === $("order").value);
    chooseContext(order?.product_id || $("product").value, order?.id || "");
  });
  $("policy-date").addEventListener("change", () => {
    current().context.as_of = $("policy-date").value || catalog.as_of;
    persist(); renderContext();
  });
  $("jump-context").addEventListener("click", () => {
    $("product").scrollIntoView({block: "center"});
    if (!$("product").disabled) $("product").focus({preventScroll: true});
  });
  $("back-to-chat").addEventListener("click", () => $("question").focus());
  $("sessions").addEventListener("change", () => {
    abandonRequest(); state.active = $("sessions").value; persist(); renderSession();
    $("chat-status").textContent = "已切换会话。";
  });
  $("new-chat").addEventListener("click", () => {
    abandonRequest();
    const chat = fresh();
    state.chats.push(chat); state.active = chat.id; persist(); renderSession();
    $("question").focus({preventScroll: true});
    $("chat-status").textContent = "已新建会话。";
  });
  window.addEventListener("offline", () => health(false, "浏览器离线"));
  window.addEventListener("online", bootstrap);
  window.addEventListener("hashchange", goPage);
  goPage();
  renderSession();
  bootstrap();
})();
