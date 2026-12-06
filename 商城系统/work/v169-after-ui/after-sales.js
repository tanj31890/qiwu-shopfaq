"use strict";

const get = (id) => document.getElementById(id);
const accountSession = window.ShopFAQAccount;
const labels = {
  submitted: "已提交", approved: "已批准", received: "已收货", inspection_hold: "质检待处理",
  replacement_shipped: "换发在途", completed: "已完成", rejected: "已拒绝", cancelled: "已撤销",
};
const storeExchangeStates = {
  submitted:"待核实", approved:"换货已批准，待退回", received:"仓库已收货", inspection_hold:"质检待复核",
  replacement_shipped:"换发在途", completed:"已签收", rejected:"未批准", withdrawn:"已撤回", cancelled:"商家已关闭"
};
const storeReturnStates = {
  submitted:"已提交", approved:"退货已批准", received:"仓库已收货", inspection_hold:"质检待复核",
  completed:"模拟退款已记录", rejected:"未批准", withdrawn:"已撤回", cancelled:"商家已关闭"
};
function storeServiceStatus(record, exchange) {
  if (record.held_quantity > 0) return "质检未通过，原商品去向待核对";
  if (record.status === "approved") {
    if (record.received_quantity) return "部分实收";
    if (record.return_handoff) return "等待仓库核对";
  }
  return (exchange ? storeExchangeStates : storeReturnStates)[record.status] || "进度待核对";
}
const claimPath = "/after-sales/claims";
const ticketPath = "/support/order-line-tickets";
const issueNames = { shortage: "少发或缺件", damage: "损坏或故障", wrong_item: "发错或规格不符",
  return_request: "需要退货", multiple: "多个问题", delivery: "包裹记录待核对", unsure: "问题待核对" };
const parcelLabels = {outbound: "原发包裹", return: "退回包裹", replacement: "换发包裹"};
const quoteControls = ["orders", "lines", "kind", "opened", "quantity", "quote"];
const initialOrderParams = new URLSearchParams(location.search);
const serviceRecordsView = initialOrderParams.get("view") === "service-records";
const matchesOrderSku = (line, sku) => Boolean(sku && (line.catalogue_sku === sku || line.sku === sku));
const hasReceipt = (order,line) => line.received_quantity === undefined ?
  order.stage === "received" : line.received_quantity > 0;
const hasAnyReceipt = order => order.lines.some(line=>hasReceipt(order,line));
const orderUnit = line => line?.unit || (orderPackLabel(line) ? "份" : "件");
const linkedSku = initialOrderParams.get("sku") || "";
const requestedService = initialOrderParams.get("service");
let orderScopeSku = !initialOrderParams.has("checkout") && /^[a-z0-9][a-z0-9-]{1,95}$/i.test(linkedSku) ? linkedSku : "";
let scopedService = orderScopeSku && ["exchange","receipt_progress","return","cancel_line"].includes(requestedService)
  ? requestedService : "";
const requestedIssueId = /^MI-[0-9A-F]{14}$/.test(initialOrderParams.get("issue") || "") ? initialOrderParams.get("issue") : "";
const storeIssueNames = {shortage:"少件或缺配件",damage:"商品破损",wrong_item:"发错商品或规格"};
const storeIssueStates = {submitted:"已登记 · 待核实",reviewing:"核实中",resolved:"已处理",withdrawn:"顾客已撤回"};
let issueVisit;
let lineServiceVisit;
const isIssueVisit = requestedService==="receipt_issue" || Object.hasOwn(storeIssueNames,requestedService);
const isLineServiceVisit = scopedService==="return" || scopedService==="cancel_line";
if (orderScopeSku && (isIssueVisit || isLineServiceVisit)) {
  try {
    const visit = JSON.parse(sessionStorage.getItem("shopfaq:order-consult-visit"));
    const source = new URL(visit.scope,location.origin);
    if (visit.fromConsult === true && visit.sku === orderScopeSku && visit.service === requestedService &&
        visit.ticket && location.hash === "#consult-"+visit.ticket && source.origin === location.origin &&
        ["/","/shop"].includes(source.pathname) && source.hash.split("?")[0] === "#product/"+encodeURIComponent(orderScopeSku)) {
      if (isIssueVisit) issueVisit = visit;
      else lineServiceVisit = visit;
    }
  } catch { /* Direct order visits start with a blank report. */ }
}
function consultedLine(service,sku) {
  return lineServiceVisit && service === scopedService && sku === orderScopeSku;
}
function consultedLineQuantity(service, sku) {
  const quantity = lineServiceVisit?.serviceQuantity;
  return consultedLine(service,sku) && Number.isSafeInteger(quantity) && quantity > 0 && quantity <= 100
    ? quantity : null;
}
const consultReturn = get("return-to-product-consult");
if (orderScopeSku) {
  const params = new URLSearchParams();
  const count = Number(initialOrderParams.get("quantity"));
  if (Number.isSafeInteger(count) && count > 1) params.set("quantity",count);
  params.set("consult","1");
  consultReturn.href = "/#product/" + encodeURIComponent(orderScopeSku) + "?" + params;
  consultReturn.hidden = false;
  consultReturn.addEventListener("click",event => {
    if (!orderScopeSku || event.button !== 0 || event.defaultPrevented ||
        event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return;
    try {
      const key = "shopfaq:order-consult-visit";
      const visit = JSON.parse(sessionStorage.getItem(key));
      if (!visit?.ticket || visit.sku !== orderScopeSku || location.hash !== "#consult-" + visit.ticket) return;
      const url = new URL(visit.scope,location.origin);
      if (url.origin !== location.origin || !["/","/shop"].includes(url.pathname) ||
          url.hash.split("?")[0] !== "#product/" + encodeURIComponent(orderScopeSku)) return;
      sessionStorage.setItem(key,JSON.stringify({...visit,returning:true}));
      location.replace(url);
      event.preventDefault();
    } catch { return; }
  });
}
let token = "";
let customerId = "";
let retryId = "";
let ticketRetryId = "";
let pendingTicket;
let followUpParent;
let busy = false;
let sessionVersion = 0;
let lines = [];
let lineQuotes = [];
let quoteOptionsVersion = 0;
let quote;
let pendingCreate;
let pendingCancel;
let pendingHandoff;
let selectedClaim;
let priorServiceView;
let servicePlan;
let currentServiceReply;
let serviceModelWait;
const serviceConversations = new Map();
const serviceHistoryLimit = 12;

function message(id, value = "") {
  const node = get(id);
  node.textContent = value;
  node.hidden = !value;
}

function money(cents) {
  return `¥${(cents / 100).toFixed(2)}`;
}

function kind(value) {
  return value === "exchange" ? "质量换货" : "退货";
}

function claimItem(claim) {
  const line = lines.find(item => get("orders").value === claim.order_id && item.line_id === claim.line_id);
  const purchase = claim.purchase || line?.purchase;
  const name = line ? productLabel(line) : purchase ? `${purchase.name}（${purchase.edition}，${claim.product_id}）` : claim.product_id;
  return `${claim.order_id} · ${name} · 商品行 ${claim.line_id} · ${kind(claim.kind)} × ${claim.quantity}`;
}

function claimStatus(claim) {
  if (claim.held_quantity) return `已拒绝 · ${claim.held_quantity} ${claim.purchase?.unit || "件"}原商品去向待核对`;
  return claim.status === "approved" && claim.received_quantity ? "部分实收，待核对余件" : labels[claim.status] || claim.status;
}

function productLabel(line) {
  return line.product_name ? `${line.product_name}（${line.product_id}）` : line.product_id;
}

function renderFulfillment(line) {
  const panel = get("fulfillment");
  panel.replaceChildren();
  const view = line?.fulfillment;
  const purchase = line?.purchase;
  const unit = purchase?.unit || "件";
  get("quantity-label").textContent = purchase ? `申请数量（${unit}）` : "申请数量";
  panel.hidden = !view;
  if (!view) return;
  if (purchase) {
    append(panel, "p", `成交规格 ${purchase.edition} · 已购 ${line.quantity} ${unit}`);
    const inner = purchase.fields?.[purchase.package_field];
    if (inner) append(panel, "p", `原件记载${purchase.package_field} ${inner.value}${inner.display_unit}。按${unit}计算订单和售后数量。`);
  }
  if (view.mode === "order") {
    append(panel, "p", `订单记录：${view.order_status}${view.signed_on ? ` · 签收日期 ${view.signed_on}` : ""} · 无分包清单`);
    return;
  }
  if (!view.records.length) {
    append(panel, "p", "暂无该商品行的包裹记录。");
    return;
  }
  const list = append(panel, "ul", "");
  for (const record of view.records) {
    const source = record.source ? ` · 关联${parcelLabels[record.source.direction]} ${record.source.ordinal}` : "";
    append(list, "li", `${parcelLabels[record.direction]} ${record.ordinal} · 本商品行 ${record.quantity} ${unit} · ${record.status} · ${record.recorded_on}${source}`);
  }
}

function renderAllocations(panel, allocations, unit = "件") {
  if (!allocations?.length) return;
  const list = append(panel, "ul", "");
  for (const lot of allocations) append(list, "li", `按 ${lot.signed_on} 的妥投记录核算 ${lot.quantity} ${unit}`);
}

function requestId() {
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), (byte) => byte.toString(16).padStart(2, "0")).join("");
}

function getRetryId(customer, lane = "after-sales") {
  try {
    const value = sessionStorage.getItem(`shopfaq:${lane}:${customer}`);
    return /^[a-f0-9]{32}$/.test(value || "") ? value : "";
  } catch {
    return "";
  }
}

function keepRetryId(value, lane = "after-sales") {
  if (lane === "after-sales") retryId = value;
  else ticketRetryId = value;
  try {
    const key = `shopfaq:${lane}:${customerId}`;
    if (value) sessionStorage.setItem(key, value);
    else sessionStorage.removeItem(key);
  } catch {
    // The current page can still retry with the same request ID.
  }
}

async function api(path, payload, credential = token) {
  if (token && credential === token && accountSession.current()?.credential !== token) throw new Error("请使用当前顾客账号。");
  const version = sessionVersion;
  const response = await fetch(`/api/commerce${path}`, {
    method: payload === undefined ? "GET" : "POST",
    headers: { Authorization: `Bearer ${credential}`, ...(payload === undefined ? {} : { "Content-Type": "application/json" }) },
    body: payload === undefined ? undefined : JSON.stringify(payload),
    cache: "no-store",
    credentials: "omit",
    redirect: "error",
    signal: AbortSignal.timeout(15000),
  }).catch(() => { throw new Error("连接失败或响应超时，请重试。"); });
  const data = await response.json().catch(() => null);
  if (version !== sessionVersion) throw new Error();
  if (!response.ok || !data) {
    throw Object.assign(new Error(data?.error || "服务暂不可用，请重试。"), { status: response.status, code: data?.code });
  }
  return data;
}

function controls() {
  const locked = busy || !!pendingCreate || !!pendingTicket;
  const hasLine = Boolean(get("lines").value);
  get("service-guide").hidden = get("quote-fields").hidden = get("issue-handling").hidden = !hasLine;
  renderServiceContext();
  get("service-suggest").disabled = get("service-question").disabled = locked;
  get("service-confirm-kind").disabled = get("service-confirm-object").disabled = locked;
  get("connect").disabled = busy;
  get("token").disabled = busy;
  get("claim-code").disabled = get("redeem").disabled = busy;
  get("disconnect").disabled = busy;
  get("refresh").disabled = busy;
  get("reason").disabled = busy || !!pendingCreate;
  get("create").disabled = busy;
  get("create").textContent = pendingCreate ? "按原申请重试" : "确认提交申请";
  get("issue").disabled = locked || !hasLine;
  get("ticket-summary").disabled = locked;
  get("ticket-issues").disabled = locked;
  const retryFollowUp = pendingTicket && pendingTicket.path !== ticketPath;
  get("send-ticket").disabled = busy || !!pendingCreate || !!retryFollowUp;
  get("send-ticket").textContent = pendingTicket && !retryFollowUp ? "按原工单重试" : "确认提交人工工单";
  get("follow-up-summary").disabled = get("close-follow-up").disabled = locked;
  get("send-follow-up").disabled = busy || !!pendingCreate || (!!pendingTicket && !retryFollowUp);
  get("send-follow-up").textContent = retryFollowUp ? "按原后续工单重试" : "确认提交后续工单";
  get("refresh-tickets").disabled = busy;
  get("order-service-refresh").disabled = busy;
  for (const id of quoteControls) {
    get(id).disabled = locked || (id === "orders" ? get(id).options.length < 2 :
      id === "lines" ? !lines.length : !lineQuotes.length);
  }
  for (const button of get("workspace").querySelectorAll("[data-claim-action]")) button.disabled = locked;
  if (get("handoff-fields")) get("handoff-fields").disabled = locked || pendingHandoff?.id === selectedClaim;
  if (pendingTicket) get("create").disabled = true;
}

async function run(task, attemptedCredential) {
  if (busy) return;
  const version = sessionVersion;
  busy = true;
  controls();
  message("error");
  message("status");
  try {
    await task();
  } catch (error) {
    if (version !== sessionVersion) return;
    if (error.status === 401 || error.status === 403) {
      accountSession.forget(attemptedCredential || token);
      message("error", "顾客令牌无效、已过期或没有访问权限。请重新连接。");
    } else {
      message("error", error.message);
    }
  } finally {
    if (version === sessionVersion) {
      busy = false;
      controls();
    }
  }
}

function options(id, placeholder, rows, key, label) {
  get(id).replaceChildren(new Option(placeholder, ""), ...rows.map((row) => new Option(label(row), key(row))));
}

function clearQuote() {
  quote = undefined;
  pendingCreate = undefined;
  get("create-form").reset();
  get("create-form").hidden = true;
  message("quote-result");
}

function clearDetail() {
  selectedClaim = undefined;
  get("detail").hidden = true;
  get("detail").replaceChildren();
}

function reset() {
  sessionVersion += 1;
  busy = false;
  demoAfterSalesDrafts.clear();
  demoIssueDrafts.clear();
  demoConsultation = undefined;
  demoConsultations.clear();
  demoConsultationMarker = undefined;
  demoOrderBusy = false;
  demoCheckoutPricing = undefined;
  demoOrderRows = [];
  orderNotifications = [];
  orderActivityLoaded = false;
  orderActivityNeedsOrders = false;
  orderActivityNeedsPaint = false;
  orderActivityRequest = undefined;
  get("order-actions").open = get("order-news").open = false;
  get("order-news-list").replaceChildren();
  get("order-actions-list").replaceChildren();
  get("order-news-status").textContent = "";
  get("demo-detail-update").hidden = true;
  demoDetailRequest += 1;
  demoLookupOrder = undefined;
  get("demo-order-detail").close();
  get("demo-detail-content").replaceChildren();
  get("demo-detail-nav").hidden = true;
  get("demo-detail-status").textContent = "";
  get("order-query").value = get("order-stage").value = "";
  message("order-product-scope");
  get("main").removeAttribute("data-order-pane");
  get("session-heading").textContent = "顾客登录";
  get("demo-checkout").hidden = true;
  get("demo-shop-orders").hidden = true;
  for (const id of ["checkout-lines","checkout-status","checkout-destination-options","demo-shop-order-list"]) get(id).replaceChildren();
  setShopOrderStatus("");
  get("checkout-destinations").hidden = true;
  get("checkout-destinations").disabled = false;
  token = "";
  customerId = "";
  retryId = "";
  ticketRetryId = "";
  pendingTicket = undefined;
  closeFollowUp();
  lines = [];
  clearLineOptions();
  renderFulfillment();
  resetOrderService();
  pendingCancel = undefined;
  pendingHandoff = undefined;
  clearQuote();
  clearDetail();
  serviceConversations.clear();
  clearServiceGuide(true);
  get("connect-form").reset();
  get("connect-form").hidden = false;
  get("redeem-form").reset();
  get("advanced-login").hidden = false;
  get("session").hidden = true;
  get("demo-accounts").hidden = !get("demo-account-options").childElementCount && get("retry-demo-accounts").hidden;
  get("workspace").hidden = true;
  get("customer").textContent = "";
  get("claims").replaceChildren();
  get("quote-form").reset();
  get("issue").value = "";
  get("tickets").replaceChildren();
  ticketScope(true);
  message("issue-result");
  message("ticket-recovery");
  message("recovery");
  options("orders", "请选择订单", [], null, null);
  options("lines", "请先选择订单", [], null, null);
  showCheckoutSignIn();
}

function resetOrderService() {
  get("order-service").hidden = true;
  get("order-service").open = false;
  get("order-service-content").replaceChildren();
  message("order-service-status");
}

async function loadOrderService() {
  const id = get("orders").value;
  if (!id) return;
  const version = sessionVersion;
  const content = get("order-service-content");
  get("order-service").hidden = false;
  content.replaceChildren();
  message("order-service-status", "正在读取订单概况…");
  try {
    const {service} = await api(`/orders/${encodeURIComponent(id)}/service`);
    if (version !== sessionVersion || get("orders").value !== id) return;
    if (service?.order_id !== id) throw new Error("订单概况范围不一致。");
    const pay = service.payment;
    append(content, "p", `${id} · ${service.status}`);
    if (pay.paid) {
      append(content, "p", `原实付 ${money(pay.paid_cents)}`);
      append(content, "p", `累计退款 ${money(pay.mock_refunded_cents)} · 账本净额 ${money(pay.net_paid_cents)}`);
      append(content, "p", pay.basis);
    } else {
      append(content, "p", "本订单尚未付款。");
    }
    append(content, "p", `退换申请处理中 ${service.after_sales.active_count} 笔 · 已完成 ${service.after_sales.completed_count} 笔`);
    append(content, "p", service.invoice.basis);
    if (service.after_sales.application_ids.length) {
      const list = append(content, "ul", "");
      for (const claimId of service.after_sales.application_ids) {
        action(append(list, "li", ""), `查看申请尾号 ${claimId.slice(-8)}`, () => run(async () => {
          const {claim} = await api(`${claimPath}/${encodeURIComponent(claimId)}`);
          if (claim.order_id !== id || get("orders").value !== id) throw new Error("请重新选择对应订单。");
          renderDetail(claim);
          get("detail").scrollIntoView({block:"nearest"});
        }));
      }
    }
    message("order-service-status");
  } catch (error) {
    if (version !== sessionVersion || get("orders").value !== id) return;
    if (error.status === 401 || error.status === 403) throw error;
    message("order-service-status", "订单概况暂不可用，金额和发票信息待核对。可继续查看现有申请或刷新概况。");
  }
}

get("order-service-refresh").onclick = () => run(loadOrderService);

function append(parent, tag, value) {
  const node = document.createElement(tag);
  node.textContent = value;
  parent.append(node);
  return node;
}

function action(parent, label, handler) {
  const button = append(parent, "button", label);
  button.type = "button";
  button.className = "quiet-button";
  button.dataset.claimAction = "";
  button.onclick = handler;
  return button;
}

const serviceLabels = {
  eligibility: "核对退换条件", claim: "查看本商品行的申请进度",
  settlement: "查看本商品行的退款", parcel: "查看本商品行的包裹记录",
};
const serviceTopics = {
  eligibility: "退换条件", claim: "申请进度", settlement: "退款记录", parcel: "包裹进度",
};

function guideStatus(text = "", state = "") {
  get("service-guide-status").dataset.state = state;
  message("service-guide-status", text);
}

function renderServiceContext() {
  const scope = serviceScope();
  const line = lines.find(item => item.line_id === scope.line_id);
  get("service-guide-scope").textContent = line ?
    [scope.order_id, "商品行 " + line.line_id, line.product_name || line.product_id, line.purchase?.edition,
      `已购 ${line.quantity} ${line.purchase?.unit || "件"}`].filter(Boolean).join(" · ") : "";
  message("service-guide-memory", priorServiceView && serviceScopeMatches(priorServiceView) ?
    "上次核对 · " + serviceTopics[priorServiceView.intent] : "");
}

function serviceConversation(scope = serviceScope(), create = false) {
  if (!scope.order_id || !scope.line_id) return;
  const key = `${scope.order_id}/${scope.line_id}`;
  if (create && !serviceConversations.has(key)) serviceConversations.set(key, {history:[], previousQuestion:null});
  return serviceConversations.get(key);
}

function recordServiceReply(reply) {
  const conversation = serviceConversation(serviceScope(), true);
  if (!conversation) return;
  conversation.history.unshift(reply);
  if (conversation.history.length > serviceHistoryLimit) conversation.history.pop();
  renderServiceReplyHistory();
}

function recordServiceStatus(question) {
  recordServiceReply({question, text:get("service-guide-status").textContent, source:"查询指引"});
}

function showServiceReply(question, text, source, evidence = "") {
  get("service-guide-reply").hidden = !text;
  message("service-guide-last-question", text && question);
  message("service-guide-source", source);
  message("service-guide-answer", text);
  message("service-guide-evidence", evidence);
  currentServiceReply = text ? {question, text, source, evidence} : undefined;
  if (currentServiceReply && source !== "连接提示") recordServiceReply(currentServiceReply);
}

function renderServiceReplyHistory() {
  const history = get("service-guide-history");
  const list = history.querySelector("ol");
  const replies = serviceConversation()?.history.filter(reply => reply !== currentServiceReply) || [];
  history.hidden = !replies.length;
  if (history.hidden) history.open = false;
  history.querySelector("summary").textContent = `本商品行的最近问答（${replies.length}）`;
  list.replaceChildren();
  for (const reply of replies) {
    const item = append(list, "li", "");
    append(item, "strong", reply.question);
    append(item, "p", reply.text);
    const details = [reply.source, reply.evidence].filter(Boolean).join(" · ");
    if (details) append(item, "p", details).className = "service-history-source";
  }
}

function productReplySource({method, field, understanding, interpretation_source}) {
  if (understanding?.model === "package_parser") {
    if (understanding.kind === "purchase") return "订单记录 · 已购数量";
    const topic = {capacity:"可容纳数量", required:"使用所需数量", volume:"容积", compatibility:"适用范围"}[understanding.kind] || "包装内容";
    const source = interpretation_source === "syntax" ? "提问识别" : "模型理解";
    return source + " · " + topic;
  }
  if (method === "clarify") return "";
  if (method === "model") return ["模型匹配", field].filter(Boolean).join(" · ");
  if (field === "咨询范围") return "咨询指引";
  const source = ["已购数量", "实付单价", "订单账单", "商品行账单"].includes(field) ? "订单记录" : "成交商品资料";
  return [source, field].filter(Boolean).join(" · ");
}

function showServiceFields(scope, question, preferred = []) {
  const line = lines.find(item => item.line_id === scope.line_id);
  const fields = Object.keys(line?.purchase?.fields || {});
  if (!fields.length) return false;
  const details = get("service-guide-fields");
  const options = details.querySelector("div");
  function choose(parent, field) {
    action(parent, field, () => {
      if (busy || pendingCreate || pendingTicket || !serviceScopeMatches(scope) ||
          get("service-question").value.trim() !== question) return;
      const input = get("service-question");
      input.value = field;
      input.focus({preventScroll:true});
      suggestService();
    });
  }
  const quickFields = [...new Set([...preferred, line.purchase?.package_field, ...fields])]
    .filter(field => fields.includes(field)).slice(0, 3);
  for (const field of quickFields) choose(get("service-guide-actions"), field);
  for (const field of fields) choose(options, field);
  details.hidden = false;
  return true;
}

function showServiceConfirmation(understanding) {
  const panel = get("service-guide-confirm");
  const kind = get("service-confirm-kind");
  const object = get("service-confirm-object");
  const item = typeof understanding?.object === "string" ? understanding.object.trim() : "";
  if ([...kind.options].some(option => option.value === understanding?.kind)) kind.value = understanding.kind;
  if (item) object.value = item.slice(0, object.maxLength);
  panel.querySelector("summary").textContent = item ? "更正物品或核对数量" : "手动核对包装或数量";
  panel.hidden = false;
  updateServiceConfirmObject();
}

function showServiceAlternatives(scope, question, result, understanding) {
  const fields = Array.isArray(result.consultation_followup?.fields) ?
    result.consultation_followup.fields.map(field => field?.name) : [];
  const hasFields = showServiceFields(scope, question, fields);
  showServiceConfirmation(understanding);
  if (!hasFields) for (const view of ["eligibility", "claim", "parcel"]) {
    action(get("service-guide-actions"), serviceLabels[view], () => openServiceView(view, scope));
  }
}

function updateServiceConfirmObject() {
  const kind = get("service-confirm-kind").value;
  get("service-confirm-object-field").hidden = !kind || kind === "purchase";
}

function submitServiceConfirmation() {
  const option = get("service-confirm-kind");
  const object = get("service-confirm-object");
  const kind = option.value;
  const item = kind === "purchase" ? "" : object.value.trim();
  if (!kind || (kind !== "purchase" && !item)) {
    guideStatus(kind ? "请填写所问物品。" : "请选择要核对的内容。", "clarify");
    (kind ? object : option).focus();
    return;
  }
  suggestService(false, false, {kind, ...(item && {object:item})});
}

function cancelServiceModelWait() {
  if (!serviceModelWait) return;
  const {controller, timer, deadline} = serviceModelWait;
  serviceModelWait = undefined;
  clearTimeout(timer);
  clearTimeout(deadline);
  controller.abort();
}

function waitForServiceModel(scope, question, confirmLine) {
  const wait = {controller: new AbortController()};
  serviceModelWait = wait;
  const current = () => serviceModelWait === wait && serviceScopeMatches(scope) &&
    get("service-question").value.trim() === question;
  const unavailable = () => {
    if (!current()) return;
    cancelServiceModelWait();
    guideStatus();
    showServiceReply(question, "商品模型暂未就绪。可以先从下方核对当前商品行，或稍后重试原问题。", "核对提示");
    showServiceAlternatives(scope, question, {});
  };
  async function check() {
    if (!current()) return;
    try {
      const response = await fetch("/api/commerce/field-suggestions", {cache:"no-store", signal:wait.controller.signal});
      if (!response.ok) throw new Error("无法读取模型状态");
      const model = await response.json();
      if (!current()) return;
      if (model.ready && !busy && !pendingCreate && !pendingTicket) {
        cancelServiceModelWait();
        suggestService(confirmLine, false);
      } else if (model.enabled) {
        wait.timer = window.setTimeout(check, 2000);
      } else {
        unavailable();
      }
    } catch {
      unavailable();
    }
  }
  guideStatus("正在加载商品模型，就绪后会继续核对这条问题。", "pending");
  wait.timer = window.setTimeout(check, 1000);
  wait.deadline = window.setTimeout(unavailable, 45000);
}

function clearServiceGuide(clearQuestion = false, keepReply = false) {
  cancelServiceModelWait();
  const fields = get("service-guide-fields");
  fields.hidden = true;
  fields.open = false;
  fields.querySelector("div").replaceChildren();
  const confirmation = get("service-guide-confirm");
  confirmation.hidden = true;
  confirmation.open = false;
  confirmation.querySelector("summary").textContent = "手动核对包装或数量";
  get("service-confirm-kind").value = "";
  get("service-confirm-object").value = "";
  updateServiceConfirmObject();
  if (clearQuestion) {
    priorServiceView = undefined;
    get("service-question").value = "";
    get("service-guide").open = false;
    get("service-guide-history").open = false;
    get("service-guide").querySelector(".service-guide-examples").open = false;
  }
  servicePlan = undefined;
  get("service-question").removeAttribute("placeholder");
  guideStatus();
  if (!keepReply) showServiceReply("", "", "");
  renderServiceReplyHistory();
  get("service-guide-actions").replaceChildren();
  get("line-service-result").replaceChildren();
}

function editServiceQuestion() {
  cancelServiceModelWait();
  if (!servicePlan) {
    clearServiceGuide(false, true);
    return;
  }
  guideStatus();
  servicePlan.heading.hidden = false;
  for (const card of servicePlan.cards) delete card.entry.dataset.followUp;
}

function followServicePlan(question) {
  if (!servicePlan || !serviceScopeMatches(servicePlan.anchor)) return false;
  const text = question.normalize("NFKC").replace(/[。!?!！？，,\s]+$/u, "");
  const basis = /(?:的)?(?:依据(?:是)?什么|有(?:什么)?依据吗|怎么(?:查到|知道)的)$/u.exec(text);
  const ending = basis || /(?:(?:现在|目前|最新)?(?:有更新吗|有变化吗|有结果了吗|有动静了吗|怎么样(?:了)?|咋样(?:了)?|什么情况(?:了)?|呢)|(?:再查|重查|重新查)(?:一下|下)?(?:吗|吧)?)$/u.exec(text);
  const subject = text.slice(0, ending?.index ?? text.length).trim();
  const ordinal = /^(?:(?:那|刚才|上一组|上面)(?:的)?\s*)?(?:第\s*([1-9一二三四五六七八九])|最后一)\s*(?:项|条|个)$/u.exec(subject);
  const topic = /^(?:刚才(?:查的|的)?|上一组(?:的)?|上面(?:的)?)\s*(退款(?:记录)?|(?:换发)?(?:包裹|运单|快递)|物流|申请进度|退换条件)$/u.exec(subject);
  const ambiguous = ending && /^(?:那|那么|刚才(?:查的)?(?:那一?[项条个])?|上一组(?:那一?[项条个])?|(?:那|那么)?这项|那个)?$/u.test(subject);
  if (!ordinal && !topic && !ambiguous) return false;

  const {cards, heading} = servicePlan;
  heading.hidden = false;
  for (const card of cards) delete card.entry.dataset.followUp;
  const topicIntents = {"申请进度":"claim", "退换条件":"eligibility"};
  let selected;
  if (ordinal) {
    const number = ordinal[1];
    const index = !number ? cards.length : Number(number) || "一二三四五六七八九".indexOf(number) + 1;
    selected = cards[index - 1];
    if (!selected) {
      guideStatus("上一组共有 " + cards.length + " 项查询，请从下方选择。", "clarify");
      return true;
    }
  } else if (topic) {
    const intent = topicIntents[topic[1]] || (topic[1].startsWith("退款") ? "settlement" : "parcel");
    const matches = cards.filter(card => card.intent === intent &&
      (!topic[1].startsWith("换发") || card.topic === "换发包裹"));
    if (matches.length !== 1) {
      guideStatus(matches.length ? "上一组有多项符合，请按订单和商品选择。" :
        "上一组没有这项查询，可以从下方选择或补充新问题。", "clarify");
      return true;
    }
    [selected] = matches;
  } else {
    guideStatus("上一组有多项查询，请说出序号或直接选择一项。", "clarify");
    return true;
  }
  selected.entry.dataset.followUp = "";
  guideStatus("续问第 " + (cards.indexOf(selected) + 1) + " 项 · " + selected.topic +
    (selected.button.hidden ? " · 已打开试算。" : "。请确认下面这项查询。"), "recognized");
  (selected.button.hidden ? selected.panel : selected.button).focus();
  return true;
}

function serviceScope() {
  return { order_id: get("orders").value, line_id: get("lines").value };
}

function serviceScopeMatches(scope) {
  const current = serviceScope();
  return current.order_id === scope.order_id && current.line_id === scope.line_id;
}

function renderServiceParcels(panel, data, unit, replacementOnly = false) {
  const {records, mode, order_status: orderStatus} = data.fulfillment;
  const matching = replacementOnly ? records.filter(record => record.direction === "replacement") : records;
  if (replacementOnly && !matching.length && !data.replacement_shipments.length) {
    append(panel, "p", "本商品行暂无换发运单记录。");
  } else if (!replacementOnly) {
    if (mode === "order") append(panel, "p", `订单状态 ${orderStatus}。当前缺少商品行分包清单。`);
    else if (!records.length) append(panel, "p", "本商品行暂无包裹记录。");
  }
  for (const record of matching) {
    const card = append(panel, "details", "");
    card.open = matching.length === 1;
    append(card, "summary", `${parcelLabels[record.direction]} ${record.ordinal} · 运单 ${record.tracking} · ${record.quantity} ${unit}`);
    if (record.source) append(card, "p", `关联 ${parcelLabels[record.source.direction]} ${record.source.ordinal}`);
    const list = append(card, "ul", "");
    for (const event of record.events) append(list, "li", `${event.date} · ${event.status}`);
  }
  for (const {claim_id: id, handoff, warehouse_received_quantity: received} of replacementOnly ? [] : data.handoffs) {
    const location = handoff.mode === "courier" ? `${handoff.carrier} · 运单参考号 ${handoff.tracking}` : "线下交回";
    append(panel, "p", `申请 ${id.slice(0, 8)} · 顾客登记交回 ${location} · ${handoff.recorded_at}`);
    append(panel, "p", received ? `该申请仓库累计实收 ${received} ${unit}` : "该申请暂无仓库实收记录。");
  }
  for (const shipment of data.replacement_shipments) renderReplacementShipment(panel, shipment, unit);
  for (const row of data.replacement_tracking_history || []) append(panel, "p", replacementTrackingStatus(row));
}

function renderReplacementShipment(panel, shipment, unit) {
  append(panel, "p", `换发 ${shipment.quantity} ${unit} · ${shipment.carrier} · 运单 ${shipment.tracking}`);
  append(panel, "p", `登记发出 ${shipment.dispatched_at}${shipment.delivered_at ? ` · 已核实签收 ${shipment.delivered_at}` : " · 签收待核实"}`);
}

function replacementTrackingStatus(event) {
  return event.action === "correct_replacement_tracking" ? `换发旧运单 ${event.previous_tracking} 已更正为 ${event.tracking}` :
    `运单 ${event.previous_tracking} 已核实未交寄并作废`;
}

function renderServiceRecord(panel, data, view, scope, active, remoteItem, replacementOnly = false) {
  const purchase = remoteItem || lines.find(line => line.line_id === scope.line_id)?.purchase;
  if (view === "parcel") {
    renderServiceParcels(panel, data, purchase?.unit || "件", replacementOnly);
    return;
  }
  if (view === "settlement") {
    append(panel, "p", scope.order_id + " · 商品行 " + scope.line_id + " · 已记账退款 " + money(data.mock_refunded_cents));
    append(panel, "p", "支付渠道和银行的实际到账状态未核实。");
    return;
  }
  if (!data.claims.length) append(panel, "p", "本商品行暂无售后申请。");
  for (const claim of data.claims) {
    const row = append(panel, "div", "");
    append(row, "p", kind(claim.kind) + " · " + claimStatus({...claim, purchase}));
    action(row, "查看申请 " + claim.id.slice(0, 8), () => run(async () => {
      if (!active()) return;
      const {claim: detail} = await api(claimPath + "/" + encodeURIComponent(claim.id));
      if (active() && detail.order_id === scope.order_id && detail.line_id === scope.line_id) {
        if (remoteItem) {
          let record = row.querySelector("[data-readonly-claim]");
          if (!record) {
            record = append(row, "div", "");
            record.dataset.readonlyClaim = "";
          }
          record.replaceChildren();
          append(record, "p", "申请编号 " + detail.id + " · " + claimStatus({...detail, purchase}));
          if (detail.reason) append(record, "p", "申请原因 " + detail.reason);
          if (detail.replacement_shipment) renderReplacementShipment(record, detail.replacement_shipment, purchase.unit);
        } else {
          renderDetail(detail);
          get("detail").focus();
        }
      }
    }));
  }
}

function loadServiceRecord(scope, view) {
  return api("/after-sales/line-service/" + encodeURIComponent(scope.order_id) + "/" +
    encodeURIComponent(scope.line_id) + "/" + view);
}

function eligibilityAnswer(quotes, question) {
  const asksReturn = /退货|退钱|退款|无理由退|(?:还能|能不能|可不可以)退/u.test(question);
  const asksExchange = /换货|换新|换发|(?:还能|能不能|可不可以)换/u.test(question);
  const asksRemaining = /(?:还|剩|离).{0,12}(?:几|多少)\s*(?:个自然日|天|日)/u.test(question);
  const opened = /已经拆封|已拆封|拆封了|拆了封|开封了|已经开封/u.test(question) &&
    !/未拆封|没拆封|未开封|没开封/u.test(question);
  return quotes.filter(row => asksReturn === asksExchange || row.kind === (asksExchange ? "exchange" : "return")).map(row => {
    let deadline = `截至商城业务日期 ${row.as_of}，当前无法确定截止日。`;
    if (row.deadline) {
      const inWindow = row.as_of <= row.deadline;
      deadline = `截至商城业务日期 ${row.as_of}，${inWindow ? "仍在期限内" : "已超出期限"}，截止日为 ${row.deadline}（含当天）。`;
      if (asksRemaining && inWindow) {
        const daysLeft = (Date.parse(row.deadline) - Date.parse(row.as_of)) / 86400000;
        deadline += daysLeft ? `距离截止日还有 ${daysLeft} 天。` : "业务日期就是截止日，截止日当天仍计入期限。";
      }
    }
    const limit = row.kind === "return" && row.paid_unit_cents > 0
      ? Math.min(row.available_quantity, Math.floor(row.available_refund_cents / row.paid_unit_cents))
      : row.available_quantity;
    const requiresSealed = row.policy?.fields.requires_unopened;
    let conditions = row.reasons.join(" ");
    if (row.eligible) {
      if (requiresSealed && opened) conditions = "已拆封的商品不符合该条款。";
      else if (row.requires_quality_verification) conditions = `质量问题经核实后，最多可申请 ${limit} ${row.purchase?.unit || "件"}。`;
      else conditions = `${requiresSealed ? "商品未拆封时" : "当前"}最多可申请 ${limit} ${row.purchase?.unit || "件"}。`;
    }
    return `${row.policy?.title || kind(row.kind)}：${deadline}申请条件：${conditions}`;
  }).join(" ");
}

function serviceAnswer(view, record, question) {
  if (!record || !record.scope || !serviceScopeMatches(record.scope)) return "";
  if (view === "settlement") {
    return `本商品行已记账退款 ${money(record.mock_refunded_cents)}。支付渠道和银行的实际到账状态未核实。`;
  }
  if (view === "claim") {
    const asksReturn = /退货申请|退件|退款申请/u.test(question);
    const asksExchange = /换货申请|换新申请/u.test(question);
    const claimType = asksReturn === asksExchange ? "" : asksExchange ? "exchange" : "return";
    const matching = claimType ? record.claims.filter(row => row.kind === claimType) : record.claims;
    const topic = claimType ? kind(claimType) : "售后";
    if (!matching.length) return `本商品行暂无${topic}申请。`;
    const purchase = lines.find(line => line.line_id === record.scope.line_id)?.purchase;
    const claims = matching.slice(0, 3).map(claim =>
      `${kind(claim.kind)}申请 ${claim.id.slice(0, 8)}，${claimStatus({...claim, purchase})}。`);
    return `本商品行有 ${matching.length} 项${topic}申请。` + claims.join("");
  }
  const {mode, order_status:orderStatus, signed_on:signedOn, records} = record.fulfillment;
  const replacementOnly = /换发|补发|换货.{0,5}(?:快递|包裹|运单|物流)/u.test(question);
  const returnOnly = /(?:退回|寄回|退货).{0,5}(?:快递|包裹|运单|物流)/u.test(question);
  const matching = records.filter(row =>
    (!replacementOnly && !returnOnly) || row.direction === (replacementOnly ? "replacement" : "return"));
  const parcels = matching.map(row =>
    `${parcelLabels[row.direction]} ${row.ordinal}（${row.tracking}）在 ${row.recorded_on} 记录为${row.status}。`);
  if (!returnOnly) for (const row of record.replacement_shipments) {
    parcels.push(`换发运单 ${row.tracking} 于 ${row.dispatched_at} 登记发出${row.delivered_at ? `，于 ${row.delivered_at} 核实签收` : "，签收待核实"}。`);
  }
  if (!replacementOnly) for (const row of record.handoffs) {
    if (row.handoff.mode === "courier") {
      parcels.push(`顾客于 ${row.handoff.recorded_at} 登记交回，运单参考号 ${row.handoff.tracking}。`);
    }
  }
  if (!replacementOnly && !returnOnly && mode === "order") {
    parcels.unshift(`订单记录为${orderStatus}${signedOn ? `，签收日期 ${signedOn}` : ""}。当前缺少商品行分包清单。`);
  }
  if (!parcels.length) parcels.push(`本商品行暂无${replacementOnly ? "换发" : returnOnly ? "退回" : ""}包裹记录。`);
  if (/收件人|签收人|谁.{0,4}签收/u.test(question)) parcels.unshift("订单物流记录未提供收件人姓名。");
  return parcels.join("");
}

function openServiceView(view, scope, keepOthers = false) {
  if (busy || pendingCreate || pendingTicket || !serviceScopeMatches(scope)) return;
  const results = get("line-service-result");
  let panel = results;
  if (keepOthers) {
    panel = results.querySelector(`[data-service-view="${view}"]`) || append(results, "div", "");
    panel.dataset.serviceView = view;
  }
  panel.replaceChildren();
  if (view === "eligibility") {
    priorServiceView = {...scope, intent: view};
    const instructions = "请选择退换类型、拆封情况和数量，再试算本商品行的条件。";
    if (keepOthers) append(panel, "p", instructions);
    message("status", instructions);
    get("kind").focus();
    renderServiceContext();
    return;
  }
  void run(async () => {
    let data;
    try {
      data = await loadServiceRecord(scope, view);
    } catch (error) {
      if (error.status === 401 || error.status === 403) throw error;
      if (serviceScopeMatches(scope) && panel.isConnected) {
        append(panel, "p", "暂时无法读取" + serviceTopics[view] + "，请点原入口重试。");
      }
      return;
    }
    if (!serviceScopeMatches(data.scope)) return;
    priorServiceView = {...scope, intent: view};
    const heading = append(panel, "h3", serviceTopics[view]);
    heading.tabIndex = -1;
    renderServiceRecord(panel, data, view, scope, () => serviceScopeMatches(scope));
    heading.focus();
  });
}

function changeServiceLine(target) {
  get("lines").value = target;
  get("lines").dispatchEvent(new Event("input", {bubbles:true}));
  clearDetail();
}

async function readQuoteOptions(scope) {
  return Promise.all(["return", "exchange"].map(async kind => {
    const {quote} = await api("/after-sales/quote", {...scope, kind, opened:false, quantity:1});
    if (quote.kind !== kind || quote.order_id !== scope.order_id || quote.line_id !== scope.line_id) {
      throw new Error("商品行与试算记录不一致，请刷新后重试。");
    }
    return quote;
  }));
}

function displayQuoteOptions(rows, select, opened, notice, quantity) {
  const previous = select.value;
  const evaluated = rows.map(row => {
    const sealedOnly = opened.value === "true" && row.policy?.fields.requires_unopened;
    const eligible = row.eligible && !sealedOnly;
    const limit = row.kind === "return" && row.paid_unit_cents > 0
      ? Math.min(row.available_quantity, Math.floor(row.available_refund_cents / row.paid_unit_cents))
      : row.available_quantity;
    const reasons = [...row.reasons, ...(sealedOnly ? ["该条款要求商品保持未拆封。"] : [])];
    return {row, eligible, limit, reasons};
  });
  const available = evaluated.filter(choice => choice.eligible);
  // When neither service can be requested, the quote endpoint still explains each refusal.
  const choices = available.length ? evaluated.filter(choice => choice.eligible || choice.row.kind === previous) : evaluated;
  select.replaceChildren(...choices.map(({row, eligible}) =>
    new Option(kind(row.kind) + (eligible ? "" : "（仅查条件）"), row.kind)));
  if (choices.some(choice => choice.row.kind === previous)) select.value = previous;
  const selected = choices.find(choice => choice.row.kind === select.value);
  quantity.max = String(selected?.eligible ? selected.limit : 0);
  notice.textContent = selected?.eligible
    ? "当前可申请 " + selected.limit + " " + (selected.row.purchase?.unit || "件") + "。"
    : selected?.reasons.join(" ") || "";
  for (const choice of evaluated.filter(choice => !choices.includes(choice))) {
    notice.textContent += " " + kind(choice.row.kind) + "：" + choice.reasons.join(" ");
  }
  notice.hidden = !notice.textContent;
}

function clearLineOptions() {
  quoteOptionsVersion++;
  lineQuotes = [];
  get("kind").replaceChildren();
  message("line-conditions");
}

async function refreshLineOptions() {
  const scope = serviceScope();
  if (!scope.line_id) return;
  const version = ++quoteOptionsVersion;
  message("line-conditions", "正在核对该商品行的退换条件…");
  try {
    const rows = await readQuoteOptions(scope);
    if (version !== quoteOptionsVersion || !serviceScopeMatches(scope)) return;
    lineQuotes = rows;
    displayQuoteOptions(rows, get("kind"), get("opened"), get("line-conditions"), get("quantity"));
  } catch (error) {
    if (version !== quoteOptionsVersion || !serviceScopeMatches(scope)) return;
    clearLineOptions();
    if (error.status === 401 || error.status === 403) {
      accountSession.forget(token);
      message("error", "顾客令牌已失效，请重新连接。");
    } else {
      message("line-conditions", "无法读取退换条件。请点击刷新申请重试。");
    }
  } finally {
    controls();
  }
}

async function planQuote(panel, scope, product, active) {
  if (panel.childElementCount) return;
  const rows = await readQuoteOptions(scope);
  if (!active()) return;
  const inputs = append(panel,"div","");
  inputs.className = "service-quote-inputs";
  const kind = append(append(inputs, "label", "退换类型 "), "select", "");
  kind.setAttribute("aria-label","退换类型");
  const opened = append(append(inputs, "label", "拆封情况 "), "select", "");
  opened.setAttribute("aria-label","拆封情况");
  opened.append(new Option("请选择", ""), new Option("未拆封", "false"), new Option("已拆封", "true"));
  const quantity = append(append(inputs, "label", "数量（" + (product.unit || product.purchase?.unit || "件") + "） "), "input", "");
  Object.assign(quantity, {type:"number", min:"1", step:"1", value:"1"});
  if (Number.isInteger(product.quantity)) quantity.max = String(product.quantity);
  const notice = append(panel, "p", "");
  const update = () => displayQuoteOptions(rows, kind, opened, notice, quantity);
  update();
  opened.onchange = kind.onchange = update;
  const resultPanel = document.createElement("div");
  resultPanel.className = "service-quote-result";
  resultPanel.setAttribute("aria-live","polite");
  let revision = 0;
  inputs.addEventListener("input", () => {
    revision++;
    resultPanel.replaceChildren();
  });
  quantity.addEventListener("keydown", event => {
    if (event.key === "Enter") event.preventDefault();
  });
  const estimate = action(panel, "试算该商品", () => {
    if (busy || pendingCreate || pendingTicket || !active()) return;
    const limit = Number(quantity.max);
    if (!opened.value || !Number.isInteger(quantity.valueAsNumber) || quantity.valueAsNumber < 1 ||
        (limit > 0 && quantity.valueAsNumber > limit)) {
      resultPanel.textContent = "请选择拆封情况并填写有效件数。";
      return;
    }
    const payload = {...scope, kind: kind.value, opened: opened.value === "true", quantity:quantity.valueAsNumber};
    const submitted = revision;
    const isCurrent = () => active() && submitted === revision && payload.kind === kind.value &&
      payload.opened === (opened.value === "true") && payload.quantity === quantity.valueAsNumber;
    resultPanel.textContent = "正在试算…";
    void run(async () => {
      let result;
      try {
        ({quote:result} = await api("/after-sales/quote", payload));
      } catch (error) {
        if (error.status === 401 || error.status === 403) throw error;
        if (isCurrent()) resultPanel.textContent = "暂时无法试算，请按当前条件重试。";
        return;
      }
      if (!isCurrent()) return;
      if (result.order_id !== scope.order_id || result.line_id !== scope.line_id) {
        resultPanel.textContent = "未找到当前商品的试算结果，请重试。";
        return;
      }
      renderQuoteResult(resultPanel,payload,result);
    });
  });
  estimate.classList.add("service-quote-submit");
  panel.append(resultPanel);
}

function showServicePlan(plan, anchor, question, {crossOrder = false, sameLine = false, neural = false} = {}) {
  const ownedOrders = new Set(Array.from(get("orders").options, option => option.value));
  const targets = plan.map(task => ({
    ...task, order_id: crossOrder ? task.order_id : anchor.order_id,
    product: crossOrder ? task.item : lines.find(line => line.line_id === task.line_id),
  }));
  if (targets.length < (crossOrder ? 1 : 2) || targets.length > 4 ||
      targets.some(task => !task.product || !Object.hasOwn(serviceLabels, task.intent)) ||
      new Set(targets.map(task => task.order_id + "/" + task.line_id + "/" + task.intent)).size !== targets.length ||
      (!crossOrder && !sameLine && new Set(targets.map(task => task.line_id)).size < 2)) return false;
  if (crossOrder && (!targets.some(task => task.order_id !== anchor.order_id) ||
      targets.some(task => !ownedOrders.has(task.order_id) || !/^CO-\d+$/.test(task.order_id) ||
        !/^L\d+$/.test(task.line_id) || typeof task.item.name !== "string" ||
        typeof task.item.product_id !== "string" || typeof task.item.unit !== "string"))) return false;
  const actions = get("service-guide-actions");
  const heading = append(actions, "p", "上组查询");
  heading.className = "service-task-history";
  heading.hidden = true;
  const list = append(actions, "ol", "");
  list.className = "service-task-list";
  servicePlan = {anchor, heading, cards:[]};
  get("service-question").placeholder = "可以追问「第二项有更新吗？」";
  const version = sessionVersion;
  const active = entry => version === sessionVersion && actions.contains(entry) &&
    serviceScopeMatches(anchor);
  guideStatus((neural ? "模型按提问顺序拆出 " : "已按提问顺序列出 ") + targets.length + " 项查询，请逐项确认。", "recognized");
  for (const [index, task] of targets.entries()) {
    const scope = {order_id: task.order_id, line_id: task.line_id};
    const replacementOnly = sameLine && task.intent === "parcel" &&
      /(?:新件|换发件?|补寄件?)(?:的)?(?:快递|包裹|运单)/.test(question) &&
      !/(?:原发|寄回|回寄|退回)(?:的)?(?:快递|包裹|运单)/.test(question);
    const topic = replacementOnly ? "换发包裹" : serviceTopics[task.intent];
    const entry = append(list, "li", "");
    entry.dataset.servicePlanEntry = "";
    entry.className = "service-task";
    append(entry, "h3", topic);
    const name = crossOrder ? task.item.name : task.product.product_name || task.product.product_id;
    const productLabel = append(entry, "p", name);
    productLabel.className = "service-task-product";
    productLabel.id = "service-task-product-" + index;
    const scopeLabel = append(entry, "p", scope.order_id + " · 商品行 " + scope.line_id);
    scopeLabel.className = "service-task-scope";
    scopeLabel.id = "service-task-scope-" + index;
    const row = append(entry, "div", "");
    row.className = "service-task-controls";
    const panel = append(entry, "div", "");
    panel.className = "service-task-answer";
    panel.hidden = true;
    panel.tabIndex = -1;
    panel.setAttribute("role", "region");
    panel.setAttribute("aria-label", topic + " · " + name);
    const status = append(row, "span", "待确认");
    status.setAttribute("role", "status");
    const purchase = crossOrder ? task.item : task.product.purchase || {unit:"件"};
    const button = action(row, replacementOnly ? "查看换发运单" : serviceLabels[task.intent], () => {
      if (busy || pendingCreate || pendingTicket || !active(entry)) return;
      status.textContent = "正在读取…";
      entry.dataset.state = "loading";
      void run(async () => {
        try {
          if (task.intent === "eligibility") {
            await planQuote(panel, scope, task.product, () => active(entry));
          } else {
            const data = await loadServiceRecord(scope, task.intent);
            if (!active(entry)) return;
            if (data.scope.order_id !== scope.order_id || data.scope.line_id !== scope.line_id) {
              throw new Error("查询范围已变化");
            }
            panel.replaceChildren();
            renderServiceRecord(panel, data, task.intent, scope, () => active(entry), purchase, replacementOnly);
          }
          if (!active(entry)) return;
          panel.hidden = false;
          entry.dataset.state = "ready";
          status.textContent = task.intent === "eligibility" ? "已打开试算" : "已查询";
          button.textContent = "重新查询";
          if (task.intent === "eligibility") button.hidden = true;
          if (entry.hasAttribute("data-follow-up")) {
            guideStatus("续问第 " + (index + 1) + " 项 · " + topic + " · " + status.textContent + "。", "recognized");
          }
          panel.focus();
        } catch (error) {
          if (error.status === 401 || error.status === 403) throw error;
          if (!active(entry)) return;
          entry.dataset.state = "error";
          status.textContent = panel.hidden ? "读取失败" : "刷新失败 · 保留上次结果";
          button.textContent = "重试此项";
        }
      }).then(() => {
        if (active(entry) && entry.dataset.state === "error" && document.activeElement === document.body) button.focus();
      });
    });
    button.setAttribute("aria-describedby", productLabel.id + " " + scopeLabel.id);
    servicePlan.cards.push({intent:task.intent, topic, entry, panel, button});
  }
  return true;
}

function suggestService(confirmLine = false, allowModelWait = true, confirmedQuery) {
  if (busy || pendingCreate || pendingTicket) return;
  const scope = serviceScope();
  const question = get("service-question").value.trim();
  if (!scope.line_id) return;
  cancelServiceModelWait();
  if (!question) {
    guideStatus("请输入想核对的问题。", "clarify");
    get("service-question").focus();
    return;
  }
  if (!confirmLine && !confirmedQuery && followServicePlan(question)) {
    recordServiceStatus(question);
    return;
  }
  if (!servicePlan && !confirmedQuery) clearServiceGuide();
  const conversation = serviceConversation(scope, true);
  const previous = conversation.previousQuestion;
  const replyQuestion = confirmedQuery ? ["手动核对", get("service-confirm-kind").selectedOptions[0].textContent,
    confirmedQuery.object].filter(Boolean).join(" · ") : question;
  const anchor = {...scope, question, ...(confirmLine && {confirm_line:true}),
    ...(confirmedQuery && {confirmed_product_query:confirmedQuery})};
  function showBasisAction() {
    action(get("service-guide-actions"), "查看这条答复的依据", () => {
      if (!serviceScopeMatches(scope)) return;
      const input = get("service-question");
      input.value = "查看这条答复的依据";
      input.focus({preventScroll:true});
      suggestService();
    });
  }
  get("service-guide").querySelector(".service-guide-examples").open = false;
  guideStatus("正在核对…", "pending");
  void run(async () => {
    const prior = confirmedQuery ? undefined : priorServiceView;
    const version = sessionVersion;
    let result;
    try {
      result = await api("/after-sales/service-guide", {...scope, question, multiple: true, line_navigation: true, plan_queries: true,
        cross_orders: true, explain: true, product_answers: true,
        ...(confirmLine && {confirm_line: true}), ...(prior && {prior}),
        ...(!confirmLine && !confirmedQuery && {previous_question:previous}),
        ...(confirmedQuery && {confirmed_product_query:confirmedQuery})});
    } catch (error) {
      if (error.status === 401 || error.status === 403) throw error;
      if (version === sessionVersion && serviceScopeMatches(scope) && get("service-question").value.trim() === question) {
        const retry = confirmedQuery ? (error.status === 400 ? "请检查核对内容和物品名称，然后重试。" :
          "暂时无法核对，填写内容已保留。请再次核对。") : "暂时无法读取答案，原问题已保留。请点「提问」重试。";
        if (confirmedQuery) guideStatus(retry, "clarify");
        else {
          guideStatus();
          showServiceReply(question, retry, "连接提示");
        }
      }
      return;
    }
    if (version !== sessionVersion || get("service-question").value.trim() !== question ||
        !serviceScopeMatches(result.scope)) return;
    clearServiceGuide();
    if (typeof result.conversation_answer === "string" && result.conversation_answer) {
      showServiceReply(question, result.conversation_answer, "售后咨询");
      return;
    }
    if (!result.continued && !result.product_model_preparing) conversation.previousQuestion = null;
    if (!result.continued) priorServiceView = undefined;
    if (Array.isArray(result.order_plan)) {
      if (!showServicePlan(result.order_plan, scope, question, {crossOrder:true})) {
        guideStatus("请重新选定要核对的订单和商品。", "clarify");
      }
      recordServiceStatus(question);
      return;
    }
    if (Array.isArray(result.service_plan) && showServicePlan(result.service_plan, scope, question)) {
      recordServiceStatus(question);
      return;
    }
    if (result.scope_confirmation_required) {
      const target = lines.find(item => item.line_id === result.suggested_line_id);
      if (target && !confirmLine) {
        guideStatus("请确认问题对应的成交商品。", "clarify");
        action(get("service-guide-actions"), "确认商品行 " + target.line_id + " · " + productLabel(target), () => {
          if (busy || pendingCreate || pendingTicket || !serviceScopeMatches(scope) ||
              get("service-question").value.trim() !== question) return;
          if (target.line_id !== scope.line_id) {
            changeServiceLine(target.line_id);
            get("service-question").value = question;
            get("service-guide").open = true;
          }
          suggestService(true);
        });
        recordServiceStatus(question);
        return;
      }
      guideStatus("问题中的订单、商品或申请与当前选择无法核对。请在当前账号里选定对应的订单和商品。", "clarify");
      recordServiceStatus(question);
      return;
    }
    if (result.separate_action_required) {
      guideStatus("这条消息同时包含查询和办理要求。请分别提出查询，办理操作请打开对应申请核对。", "clarify");
      recordServiceStatus(question);
      return;
    }
    if (result.condition_confirmation_required) {
      guideStatus("请先核实前面的条件，再决定是否查询后面的事项。", "clarify");
      recordServiceStatus(question);
      return;
    }
    if (result.refund_estimate_requested) {
      guideStatus("你问的是之后可能退多少。请根据商品状态和件数试算售后条件。", "clarify");
      action(get("service-guide-actions"),"去试算售后条件",() => openServiceView("eligibility",scope));
      recordServiceStatus(question);
      return;
    }
    if (typeof result.service_help?.text === "string" && result.service_help.text) {
      if (!result.continued) conversation.previousQuestion = anchor;
      showServiceReply(question, result.service_help.text, "办理指引");
      if (result.service_help.target === "issue") {
        action(get("service-guide-actions"), "选择遇到的问题", () => {
          if (serviceScopeMatches(scope)) get("issue").focus();
        });
      } else if (result.service_help.target === "eligibility") {
        action(get("service-guide-actions"), "去试算售后条件", () => openServiceView("eligibility", scope));
      }
      showBasisAction();
      return;
    }
    const canPickFields = !result.continued && !result.item_confirmation_required &&
      !(Array.isArray(result.intents) && result.intents.length > 1);
    const followup = result.consultation_followup;
    const contextual = typeof followup?.text === "string" ? followup.text.trim() : "";
    const line = lines.find(item => item.line_id === scope.line_id);
    const subject = line?.product_name || line?.purchase?.name || "当前商品";
    if (typeof result.product_answer?.text === "string" && result.product_answer.text) {
      priorServiceView = undefined;
      const reply = result.product_answer;
      const needsContext = reply.method === "clarify" && !reply.understanding?.object &&
        !reply.confirmed_scope && !reply.text.includes(subject);
      const confirmation = confirmedQuery || (result.continued_question && previous?.confirmed_product_query);
      const source = reply.confirmed_scope === true ?
        (confirmation?.kind === "purchase" ? "手动核对 · 订单记录" : "手动核对 · 成交商品资料") :
        needsContext ? "核对提示" : productReplySource(reply);
      const text = needsContext ? contextual || `当前核对的是「${subject}」。${reply.text}` : reply.text;
      if (!result.continued) conversation.previousQuestion = anchor;
      showServiceReply(replyQuestion, text, source,
        typeof reply.evidence === "string" ? reply.evidence : "");
      if (reply.confirmed_scope === true) get("service-guide-reply").focus();
      if (Array.isArray(reply.next_questions) && reply.next_questions.length) {
        for (const next of reply.next_questions) {
          if (typeof next !== "string" || !next.trim()) continue;
          action(get("service-guide-actions"), next, () => {
            if (!serviceScopeMatches(scope)) return;
            const input = get("service-question");
            input.value = next;
            input.focus({preventScroll:true});
            suggestService();
          });
        }
      } else if (reply.method === "clarify" && canPickFields) {
        showServiceAlternatives(scope, question, result, reply.understanding || confirmedQuery);
      }
      if (reply.evidence && reply.method !== "clarify") showBasisAction();
      return;
    }
    if (result.product_model_preparing === true && allowModelWait) {
      waitForServiceModel(scope, question, confirmLine);
      return;
    }
    const multiple = Array.isArray(result.intents) && result.intents.length >= 2 &&
      new Set(result.intents).size === result.intents.length && result.intents.every(view => Object.hasOwn(serviceLabels, view));
    if (multiple && showServicePlan(result.intents.map(intent => ({intent, line_id:scope.line_id})),
        scope, question, {sameLine:true, neural:result.interpretation === "neural_split"})) {
      recordServiceStatus(question);
      return;
    }
    const recognized = Object.hasOwn(serviceLabels, result.intent);
    if (!recognized && canPickFields) {
      const text = result.product_model_preparing ? "商品模型仍在加载。你可以先手动核对当前商品行。" :
        contextual || `目前还不能确定你想核对「${subject}」的哪项内容。可以点选下方资料，或补充你想查的物品。`;
      showServiceReply(question, text, "核对提示");
      showServiceAlternatives(scope, question, result);
      return;
    }
    const choices = recognized ? [result.intent] : Object.keys(serviceLabels);
    if (recognized) {
      let answer;
      const lookupQuestion = result.continued_question || question;
      if (result.intent === "eligibility") {
        try {
          const quotes = lineQuotes.length ? lineQuotes : await readQuoteOptions(scope);
          if (version !== sessionVersion || !serviceScopeMatches(scope) || get("service-question").value.trim() !== question) return;
          answer = eligibilityAnswer(quotes, lookupQuestion);
        } catch (error) {
          if (version !== sessionVersion || !serviceScopeMatches(scope)) return;
          if (error.status === 401 || error.status === 403) throw error;
          showServiceReply(question, "暂时无法读取本商品行的退换条件。请点「提问」重试。", "连接提示");
          return;
        }
      } else {
        answer = serviceAnswer(result.intent, result.service_record, lookupQuestion);
      }
      if (answer) {
        if (!result.continued) conversation.previousQuestion = anchor;
        showServiceReply(question, answer, result.intent === "eligibility" ? "售后规则与订单条件" : "订单记录");
        priorServiceView = {...scope, intent: result.intent};
        showBasisAction();
      } else {
        showServiceReply(question, `已识别你想核对${serviceTopics[result.intent]}。可以打开下方入口查看本商品行。`, "查询指引");
      }
    } else {
      showServiceReply(question, "还有事项需要确认，请先选择你想核对的订单或售后入口。", "核对提示");
    }
    const found = result.continued ? "沿用上次核对 · " + serviceTopics[result.intent] :
      result.interpretation === "revision_learned" ? "模型识别已改口 · " + serviceTopics[result.intent] :
      result.interpretation === "learned" ? "模型识别 · " + serviceTopics[result.intent] :
      "识别到 · " + serviceTopics[result.intent];
    guideStatus(recognized ? found :
      result.item_confirmation_required ? "还有事项需要确认，请逐项选择要核对的入口。" :
      "请选择要核对的事项。", recognized ? "recognized" : "clarify");
    for (const view of choices) {
      const button = action(get("service-guide-actions"), serviceLabels[view],
        () => openServiceView(view, scope, result.item_confirmation_required));
      if (recognized) button.classList.add("service-recommended");
    }
  });
}

get("service-suggest").onclick = () => suggestService();
get("service-confirm-kind").onchange = updateServiceConfirmObject;
get("service-confirm-submit").onclick = submitServiceConfirmation;
get("service-confirm-object").addEventListener("keydown", event => {
  if (event.key !== "Enter" || event.isComposing) return;
  event.preventDefault();
  submitServiceConfirmation();
});
for (const example of get("service-guide").querySelectorAll(".service-guide-tools .service-guide-examples button")) {
  example.onclick = () => {
    const input = get("service-question");
    input.value = example.textContent;
    editServiceQuestion();
    example.parentElement.open = false;
    input.focus();
  };
}

function renderClaims(claims) {
  const panel = get("claims");
  panel.replaceChildren();
  if (!claims.length) append(panel, "p", "暂无售后申请。");
  for (const claim of claims) {
    const row = append(panel, "div", "");
    append(row, "p", `${claimItem(claim)} · ${claimStatus(claim)} · 申请尾号 ${claim.id.slice(-8)}`);
    action(row, "查看申请详情", () => run(async () => {
      clearDetail();
      const { claim: current } = await api(`${claimPath}/${encodeURIComponent(claim.id)}`);
      renderDetail(current);
    }));
  }
}

function renderDetail(claim) {
  selectedClaim = claim.id;
  const panel = get("detail");
  panel.replaceChildren();
  panel.hidden = false;
  append(panel, "h3", "申请详情");
  append(panel, "p", `申请编号 ${claim.id}`);
  append(panel, "p", `${claimItem(claim)} · ${claimStatus(claim)}`);
  const unit = claim.purchase?.unit || "件";
  if (claim.received_quantity) {
    append(panel, "p", `仓库累计实收 ${claim.received_quantity} / ${claim.quantity} ${unit}`);
  }
  append(panel, "p", `申请原因：${claim.reason}`);
  if (claim.kind === "return") append(panel, "p", `申请金额：${money(claim.refund_cents)}`);
  if (claim.manual_review) append(panel, "p", `人工核对结算 · 无需退回 · 关联工单 ${claim.manual_review.ticket_id}`);
  if (claim.replacement_shipment) renderReplacementShipment(panel, claim.replacement_shipment, unit);
  else if (claim.legacy_exchange_unverified) append(panel, "p", "历史换货已结案，当前缺少换发和签收凭据。");
  for (const entry of claim.ledger || []) {
    append(panel, "p", entry.kind === "refund" ? `示例退款已记账 ${money(entry.amount_cents)}` : `示例换发已记账 ${entry.quantity} ${unit}`);
  }
  renderReturnHandoff(panel, claim);
  renderAllocations(panel, claim.parcel_allocations, unit);
  if (claim.timeline?.length) {
    const history = append(panel, "ul", "");
    for (const event of claim.timeline) {
      const status = event.quantity_received ? `仓库本次实收 ${event.quantity_received} ${unit}`
        : event.action === "reconcile_custody" ? `${event.custody_outcome === "returned_to_customer" ? "已核实顾客收回原商品" : "已核实并非该行原件"} ${event.quantity_reconciled} ${unit}`
        : ["correct_replacement_tracking", "void_unshipped_replacement"].includes(event.action) ? replacementTrackingStatus(event)
        : event.action === "close_unshipped" ? "值班核实未退回并关闭"
        : event.action === "finalize_receipt" ? "值班确认按实收件数办理" : labels[event.to_status] || event.to_status;
      append(history, "li", `${event.at} · ${status} · ${event.note}`);
    }
  }
  if (pendingCancel?.id === claim.id) {
    action(panel, "按原撤销请求重试", () => run(cancelClaim));
  } else if (!pendingCancel && pendingHandoff?.id !== claim.id && claim.customer_can_cancel) {
    action(panel, "撤销申请…", () => {
      const confirmation = claim.status === "approved" ? "请确认商品尚未交给快递或店铺。\n确认撤销这笔申请？" : "确认撤销这笔申请？";
      if (!window.confirm(`${confirmation}\n${claimItem(claim)}\n申请尾号 ${claim.id.slice(-8)}`)) return;
      void run(async () => {
        pendingCancel = { id: claim.id, body: { expected_revision: claim.revision, request_id: requestId() } };
        renderDetail(claim);
        controls();
        await cancelClaim();
      });
    });
  }
}

function renderReturnHandoff(panel, claim) {
  const current = claim.return_handoff;
  if (current) {
    const location = current.mode === "courier" ? `快递交寄 · ${current.carrier} · ${current.tracking}` : "线下交回";
    append(panel, "p", `顾客登记：${location} · ${current.recorded_at}`);
    if (claim.status === "approved") {
      append(panel, "p", "交接登记有误时，可在下方更正交接方式或快递信息。如实际尚未交回，请在本商品行提交工单并注明申请编号。");
    }
  }
  if (claim.status !== "approved" || pendingCancel?.id === claim.id) return;
  const form = append(panel, "form", "");
  const fields = append(form, "fieldset", "");
  fields.id = "handoff-fields";
  append(fields, "legend", current ? "更正退回交接" : "登记退回交接");
  append(fields, "p", "请按已经完成的交接填写。仓库收到后会单独更新申请。");
  const modeLabel = append(fields, "label", "交接方式");
  modeLabel.className = "field";
  const mode = append(modeLabel, "select", "");
  mode.id = "handoff-mode";
  mode.required = true;
  mode.append(new Option("请选择", ""), new Option("快递交寄", "courier"), new Option("线下交回", "dropoff"));
  mode.value = current?.mode || "";
  const courierFields = append(fields, "div", "");
  const carrierLabel = append(courierFields, "label", "承运商");
  const trackingLabel = append(courierFields, "label", "运单参考号");
  carrierLabel.className = trackingLabel.className = "field";
  const carrier = append(carrierLabel, "input", "");
  const tracking = append(trackingLabel, "input", "");
  carrier.maxLength = tracking.maxLength = 32;
  tracking.pattern = "[A-Za-z0-9\\-]{4,32}";
  carrier.value = current?.carrier || "";
  tracking.value = current?.tracking || "";
  function syncFields() {
    courierFields.hidden = mode.value !== "courier";
    carrier.disabled = tracking.disabled = courierFields.hidden;
    carrier.required = tracking.required = !courierFields.hidden;
  }
  mode.onchange = syncFields;
  syncFields();
  const retry = pendingHandoff?.id === claim.id;
  fields.disabled = retry;
  const submit = append(form, "button", retry ? "按原交接记录重试" : "保存交接记录");
  submit.dataset.claimAction = "";
  submit.className = "quiet-button";
  submit.type = "submit";
  form.onsubmit = (event) => {
    event.preventDefault();
    if (busy || pendingTicket || pendingCreate) return;
    void run(async () => {
      if (pendingHandoff?.id !== claim.id) {
        pendingHandoff = {id: claim.id, body: {mode: mode.value, expected_revision: claim.revision, request_id: requestId(),
          ...(mode.value === "courier" && {carrier:carrier.value.trim(), tracking:tracking.value.trim()})}};
      }
      const pending = pendingHandoff;
      try {
        const {claim: updated} = await api(`${claimPath}/${encodeURIComponent(claim.id)}/handoff`, pending.body);
        pendingHandoff = undefined;
        renderDetail(updated);
        message("status", updated.status === "approved" ? "已保存交接记录，待仓库确认实收。"
          : "交接登记已确认，已显示申请最新进度。");
      } catch (error) {
        if (error.status === 409 || error.status === 404) {
          pendingHandoff = undefined;
          const {claim: latest} = await api(`${claimPath}/${encodeURIComponent(claim.id)}`);
          renderDetail(latest);
        } else if (error.status === 400 || error.status === 422) {
          pendingHandoff = undefined;
        } else if (!error.status || error.status >= 500) {
          submit.textContent = "按原交接记录重试";
        }
        throw error;
      }
    });
  };
}

async function refreshClaims() {
  if (!pendingCreate) clearQuote();
  const { claims } = await api(claimPath);
  renderClaims(claims);
  if (selectedClaim) {
    const { claim } = await api(`${claimPath}/${encodeURIComponent(selectedClaim)}`);
    renderDetail(claim);
  }
  await loadOrderService();
  await refreshLineOptions();
}

async function refreshAfterWrite() {
  const version = sessionVersion;
  get("line-service-result").replaceChildren();
  try {
    renderClaims((await api(claimPath)).claims);
    await loadOrderService();
    await refreshLineOptions();
  } catch {
    if (version === sessionVersion) message("error", "申请状态已确认，列表暂未更新。可稍后点击刷新申请。");
  }
}

async function cancelClaim() {
  const { id, body } = pendingCancel;
  try {
    const { claim } = await api(`${claimPath}/${encodeURIComponent(id)}/cancel`, body);
    pendingCancel = undefined;
    clearQuote();
    renderDetail(claim);
    message("status", "申请已撤销。");
  } catch (error) {
    if (error.status >= 400 && error.status < 500) {
      pendingCancel = undefined;
      if (error.status === 409) {
        clearQuote();
        clearDetail();
        const {claim: latest} = await api(`${claimPath}/${encodeURIComponent(id)}`);
        renderDetail(latest);
      } else {
        clearDetail();
      }
    }
    throw error;
  }
  await refreshAfterWrite();
}

async function connectCustomer(credential, demoLogin = false, saved = null, priorMarker = accountSession.marker()) {
  if (!credential) return;
  await run(async () => {
    const { customer_id: customer } = await api("/session", undefined, credential);
    const { orders } = serviceRecordsView ? await api("/orders", undefined, credential) : {orders:[]};
    const { claims } = serviceRecordsView ? await api(claimPath, undefined, credential) : {claims:[]};
    const previousId = serviceRecordsView ? getRetryId(customer) : "";
    const restored = previousId ? (await api("/after-sales/recover", { request_id: previousId }, credential)).claim : null;
    if (saved ? accountSession.current()?.credential !== credential : accountSession.marker() !== priorMarker) return;
    token = credential;
    customerId = customer;
    if (!saved && !accountSession.signIn(credential, customer, demoLogin, priorMarker)) return;
    retryId = previousId;
    const displayName = accountSession.accountName(customer);
    message("customer", demoLogin && displayName !== customer ? `${displayName}（${customer}）` : `当前顾客：${customer}`);
    options("orders", orders.length ? "请选择订单" : "暂无订单", orders,
      (order) => order.id, (order) => `${order.id} · ${order.ordered_on} · ${order.status}`);
    renderClaims(claims);
    if (restored) {
      keepRetryId("");
      renderDetail(restored);
      if (!claims.some((claim) => claim.id === restored.id)) renderClaims([restored, ...claims]);
      message("status", "已找回上次提交的申请，请查看申请详情。");
    } else if (previousId) {
      message("recovery", "上次提交暂未找到结果。请按原申请重新选择商品、件数并填写原因，提交时会沿用原请求编号。");
    }
    get("connect-form").hidden = true;
    get("advanced-login").hidden = true;
    get("demo-accounts").hidden = true;
    get("session").hidden = false;
    get("session-heading").textContent = "当前顾客";
    get("workspace").hidden = !serviceRecordsView;
    const lookup = readDemoOrderLookup();
    if (lookup?.customer === customer && !checkoutRequested()) {
      get("order-query").value = lookup.query;
      get("order-stage").value = lookup.stage;
      if (lookup.orderId) demoLookupOrder = {id:lookup.orderId,pane:lookup.pane};
    }
    ticketRetryId = getRetryId(customer, "order-line");
    if (!serviceRecordsView) { void refreshDemoOrders(); return; }
    try {
      await refreshTickets();
    } catch (error) {
      if (error.status === 401 || error.status === 403) throw error;
      message("ticket-recovery", "工单暂未同步。可稍后刷新工单。");
    }
  }, credential);
}


const demoCartKey = "shopfaq:checkout:v1";
const demoBasketKey = "shopfaq:shopping:v1";
const demoRecoveryLabels = {
  "/return":"退货申请", "/exchange":"换货申请", "/issue":"商品问题登记", "/cancel-line":"取消商品",
  "/return-handoff":"退货交接登记", "/exchange-handoff":"换货交接登记",
  "/advance":"确认收货",
};
let demoStoreEnabled = false;
let demoOrderOperation = 0;
let demoOrderBusy = false;
let demoCheckoutPricing;
let demoOrderRows = [];
let demoDetailRequest = 0;
let demoDetailId;
let demoDetailOpener;
let demoDetailRecord;
let demoDetailEventTime = 0;
let demoDetailServiceRevisions = new Map();
let demoDetailShipmentRevisions = new Map();
let demoDetailPaintVersion = 0;
let demoLookupOrder;
let demoConsultation;
let demoConsultationMarker;
const demoConsultations = new Map();
const demoConsultationKey = "shopfaq:order-consultations:v1";
const consultationOrderLimit = 8;
const consultationProductLimit = 8;
const consultationTurnLimit = 64;
const oldConsultationTurnLimit = 12;
const consultationQuestionLimit = 140;
let orderNotifications = [];
let orderActivityLoaded = false;
let orderActivityRequest;
let orderActivityNeedsOrders = false;
let orderActivityNeedsPaint = false;
const demoAfterSalesDrafts = new Map();
const demoIssueDrafts = new Map();
const demoServiceSubmissions = new Map();
let demoAttribute = (_key, value) => value;
let orderPackLabel = () => "";
let orderQuantityLabel = (_line,quantity) => quantity + " 件";
let demoMotion = () => {};
let awaitingOrderLocale = true;
const orderLocaleLabels = new WeakMap();

function readDemoOrderLookup() {
  try {
    return JSON.parse(sessionStorage.getItem(demoOrderLookupKey()));
  } catch {
    return null;
  }
}

function demoOrderLookupKey() {
  return "shopfaq:order-lookup:" + location.pathname + location.search + location.hash;
}

function keepDemoOrderLookup(clear = false) {
  if (!clear && (!customerId || checkoutRequested())) return;
  try {
    const key = demoOrderLookupKey();
    if (clear) {
      sessionStorage.removeItem(key);
      return;
    }
    const orderId = get("demo-order-detail").open ? demoDetailId : undefined;
    const nav = get("demo-detail-nav");
    const pane = orderId && !nav.hidden ?
      nav.querySelector('[role="tab"][aria-selected="true"]')?.getAttribute("aria-controls") : undefined;
    sessionStorage.setItem(key, JSON.stringify({
      customer:customerId,
      query:get("order-query").value,
      stage:get("order-stage").value,
      orderId,pane,
    }));
  } catch { /* Lookup remains usable without browser storage. */ }
}

import("/store-locale.js").then(module => {
  demoAttribute = module.displayAttribute;
  orderPackLabel = module.packLabel;
  orderQuantityLabel = (line,quantity) => line?.unit ? quantity+" "+line.unit : module.purchaseQuantityLabel(line,quantity);
}).catch(() => {}).finally(() => {
  awaitingOrderLocale = false;
  for (const element of document.querySelectorAll("[data-order-locale]")) {
    element.textContent = orderLocaleLabels.get(element)();
    element.removeAttribute("data-order-locale");
    orderLocaleLabels.delete(element);
  }
  if (demoOrderRows.length && get("order-query").value.trim()) paintDemoOrders();
});
import("/store-motion.js").then(module => { demoMotion = module.playMotion; }).catch(() => {});

async function demoOrderRequest(path, body, credential, timeout = 15000) {
  if (accountSession.current()?.credential !== credential) throw new Error("请使用当前顾客账号。");
  const headers = {Authorization:"Bearer " + credential};
  if (body) headers["Content-Type"] = "application/json";
  const options = {headers,cache:"no-store",signal:AbortSignal.timeout(timeout)};
  const current = ["/consult","/after-sales-quote","/notifications"].includes(path) || path === "" && !body;
  const response = await fetch((current ? "/api/store/orders" : "/api/store/demo-orders") + path,
    body ? {...options,method:"POST",body:JSON.stringify(body)} : options);
  const data = await response.json();
  if (!response.ok) throw Object.assign(new Error(data.error || "订单暂不可用。"),{status:response.status,code:data.code});
  return data;
}

async function requestDemoConsultation(body, credential, current, showLoading) {
  const send = () => demoOrderRequest("/consult",body,credential,30000);
  try {
    return await send();
  } catch (error) {
    if (error.code !== "consultation_model_loading" || !current()) throw error;
  }
  showLoading();
  const deadline = performance.now() + 45000;
  while (current() && performance.now() < deadline) {
    await new Promise(resolve=>setTimeout(resolve,1500));
    if (!current()) return null;
    try {
      const response = await fetch("/api/commerce/field-suggestions",{
        cache:"no-store",signal:AbortSignal.timeout(4000)
      });
      if (!response.ok) continue;
      const model = await response.json();
      if (current() && (model.ready || model.enabled === false)) break;
    } catch {
      // The original question remains pending while the readiness check retries.
    }
  }
  if (!current()) return null;
  if (performance.now() >= deadline)
    throw Object.assign(new Error("商品模型仍在加载，问题已保留，请稍后重新提问。"),{status:503});
  return send();
}

function orderNewsReadIds() {
  try {
    const values = JSON.parse(localStorage.getItem("shopfaq:read-order-news:" + customerId) || "[]");
    return new Set(Array.isArray(values) ? values : []);
  } catch {
    return new Set();
  }
}

function markOrderNewsRead(ids) {
  const updated = orderNewsReadIds();
  for (const id of ids) updated.add(id);
  try { localStorage.setItem("shopfaq:read-order-news:" + customerId,JSON.stringify([...updated].slice(-128))); } catch {}
  paintOrderNews(updated);
}

function setActivityCount(id, count) {
  const element = get(id);
  element.hidden = !count;
  element.textContent = count ? String(count) : "";
}

function orderActivityRow(title, detail, label, callback, {unread = false, at, context = ""} = {}) {
  const item = demoNode("li","","order-activity-row");
  if (unread) item.dataset.unread = "true";
  const copy = demoNode("div","","order-activity-copy");
  copy.append(demoNode("strong",title));
  if (context) copy.append(localizedOrderText(demoNode("p","","order-activity-context"),context));
  if (detail) copy.append(demoNode("p",detail));
  if (at) {
    const time = demoNode("time",demoTime(at));
    time.dateTime = at;
    copy.append(time);
  }
  item.append(copy,demoButton(label,callback,"order-activity-link"));
  return item;
}

function orderClaimNoticeContext(item) {
  if (!["return","exchange"].includes(item.kind) || !item.record_id) return "";
  const purchase = item.purchase;
  const quantity = purchase && item.quantity > 0 ? item.quantity + " " + (purchase.unit || "件") : "";
  return () => {
    const edition = describeDemoAttributes(purchase) || purchase?.edition;
    return [purchase?.name,edition,quantity,"申请尾号 "+item.record_id.slice(-8)].filter(Boolean).join(" · ");
  };
}

function paintOrderNews(read = orderNewsReadIds()) {
  const unread = orderNotifications.filter(item=>!read.has(item.id)).length;
  setActivityCount("order-news-count",unread);
  const readAll = get("read-all-order-news");
  if (readAll === document.activeElement && !unread) get("refresh-order-news").focus();
  readAll.hidden = !unread;
  const container = get("order-news-list");
  const focusedId = container.contains(document.activeElement) ?
    document.activeElement.closest("[data-notification-id]")?.dataset.notificationId : null;
  if (!orderNotifications.length) {
    container.replaceChildren(demoNode("p",orderActivityLoaded ? "暂无订单通知。" : "正在读取订单通知…","order-activity-empty"));
    return;
  }
  const list = demoNode("ul","","order-activity-list");
  for (const item of orderNotifications) {
    const row = orderActivityRow(item.title,[item.order_id,item.message].filter(Boolean).join(" · "),
      "查看详情",event => {
        const opener = event.currentTarget;
        const version = sessionVersion;
        const target = item.target === "logistics" ? (item.parcel_id ? "demo-shipment-"+item.parcel_id : "demo-shipping-heading") :
          item.record_id ? (item.kind === "issue" ? "demo-issue-" : "demo-store-service-")+item.record_id : "";
        void openDemoDetail(item.order_id,target,opener);
        get("demo-order-detail").addEventListener("close",() => {
          if (version === sessionVersion) markOrderNewsRead([item.id]);
        },{once:true});
      },{unread:!read.has(item.id),at:item.at,context:orderClaimNoticeContext(item)});
    row.dataset.notificationId = item.id;
    list.append(row);
  }
  container.replaceChildren(list);
  if (focusedId) container.querySelector(`[data-notification-id="${CSS.escape(focusedId)}"] button`)?.focus({preventScroll:true});
}

function paintOrderActions() {
  const pending = [];
  for (const order of demoOrderRows) {
    for (const unit of order.shipment_units || []) {
      if (unit.can_confirm) pending.push({id:order.id,details:unit.tracking || order.id,
        title:"收到商品后确认收货",target:"demo-shipment-"+unit.id});
    }
    if (!order.shipment_units?.length && (!order.initial_purchase || order.shipment?.managed) && order.stage === "out_for_delivery")
      pending.push({id:order.id,title:"收到商品后确认收货",target:"demo-shipping-heading"});
    const handoffs = order.pending_handoffs ?? [...(order.returns || []),...(order.exchanges || [])]
      .filter(record=>record.status === "approved" && !record.return_handoff && !record.received_quantity);
    for (const record of handoffs) {
      const line = order.lines.find(item=>item.sku===record.sku);
      const details = [order.id,line?.name,line && describeDemoAttributes(line),"申请尾号 "+record.id.slice(-8)]
        .filter(Boolean).join(" · ");
      pending.push({id:order.id,details,title:"登记退件交接",target:"demo-store-service-"+record.id});
    }
  }
  const container = get("order-actions-list");
  const signature = JSON.stringify(pending);
  if (container.dataset.tasks === signature && container.childElementCount) return;
  const focusedTask = container.contains(document.activeElement)
    ? document.activeElement.closest("[data-task-id]")?.dataset.taskId : "";
  container.dataset.tasks = signature;
  setActivityCount("order-actions-count",pending.length);
  if (!pending.length) {
    container.replaceChildren(demoNode("p","当前无需处理。","order-activity-empty"));
    if (focusedTask) get("order-actions").querySelector("summary").focus();
    return;
  }
  const list = demoNode("ul","","order-activity-list");
  for (const item of pending) {
    const row = orderActivityRow(item.title,item.details || item.id,"查看订单",event =>
      openDemoDetail(item.id,item.target,event.currentTarget));
    row.dataset.taskId = item.id + ":" + item.target;
    list.append(row);
  }
  container.replaceChildren(list);
  if (focusedTask) {
    const sameTask = list.querySelector(`[data-task-id="${CSS.escape(focusedTask)}"] button`);
    (sameTask || get("order-actions").querySelector("summary")).focus({preventScroll:true});
  }
}

function exposeDemoDetailUpdates() {
  if (!demoDetailEventTime || !get("demo-order-detail").open) return false;
  const pending = orderNotifications.filter(item=>{
    if (item.order_id !== demoDetailId) return false;
    const shipment = demoDetailShipmentRevisions.get(item.parcel_id);
    if (Number.isInteger(shipment) && Number.isInteger(item.shipment_revision))
      return item.shipment_revision > shipment;
    const seen = demoDetailServiceRevisions.get(item.record_id);
    return Number.isInteger(seen) && Number.isInteger(item.service_revision) ?
      item.service_revision > seen : Date.parse(item.at) > demoDetailEventTime;
  });
  if (!pending.length) return false;
  const approvals = new Set(pending.filter(item=>item.service_status === "approved" &&
    ["return","exchange"].includes(item.kind)).map(item=>item.kind));
  const label = approvals.size > 1 ? "退换货" : approvals.has("return") ? "退货" : "换货";
  const update = get("demo-detail-update");
  update.textContent = approvals.size ? label+"已批准，查看最新进度" : "订单有更新，查看最新进度";
  update.hidden = false;
  return approvals.size > 0;
}

function demoServiceViewIdle() {
  const pane = get("order-pane-service");
  return pane && !pane.hidden && !pane.querySelector("details[open] form,form:focus-within") &&
    !get("demo-detail-content").querySelector(".demo-consult-progress");
}

async function refreshOrderActivity({poll = false} = {}) {
  if (!token || serviceRecordsView || orderActivityRequest || document.hidden) return;
  const credential = token, version = sessionVersion;
  const request = {};
  orderActivityRequest = request;
  const current = () => token === credential && sessionVersion === version;
  const status = get("order-news-status");
  if (!poll) status.textContent = "正在读取通知…";
  try {
    const {notifications} = await demoOrderRequest("/notifications",null,credential);
    if (!current()) return;
    const known = new Set(orderNotifications.map(item=>item.id));
    const changed = !orderActivityLoaded || notifications.some(item=>!known.has(item.id)) ||
      notifications.length !== orderNotifications.length;
    const fresh = orderActivityLoaded ? notifications.filter(item=>!known.has(item.id)) : [];
    if (fresh.length) orderActivityNeedsOrders = true;
    orderNotifications = notifications;
    orderActivityLoaded = true;
    status.textContent = "";
    if (changed) paintOrderNews();
    if (exposeDemoDetailUpdates() && demoServiceViewIdle()) void refreshOpenDemoDetail({automatic:true});
    if (orderActivityNeedsOrders && !demoOrderBusy) {
      const revision = demoOrderOperation;
      const {orders} = await demoOrderRequest("",null,credential);
      if (current() && revision === demoOrderOperation && !demoOrderBusy) {
        demoOrderRows = orders;
        orderActivityNeedsOrders = false;
        orderActivityNeedsPaint = true;
        paintOrderActions();
      }
    }
    if (orderActivityNeedsPaint && !get("demo-shop-order-list").contains(document.activeElement)) {
      paintDemoOrders();
      orderActivityNeedsPaint = false;
    }
  } catch (error) {
    if (current()) status.textContent = error.status ? error.message : "暂时无法读取通知，请刷新重试。";
  } finally {
    if (orderActivityRequest === request) orderActivityRequest = undefined;
  }
}

async function recoverDemoOrderUpdate(orderId, credential, visible, committed) {
  for (const [attempt, timeout] of [2500,2500,4000].entries()) {
    if (attempt) await new Promise(resolve => setTimeout(resolve,180 * attempt));
    if (!visible()) return null;
    const route = "/detail?" + new URLSearchParams({id:orderId, check:crypto.randomUUID()});
    try {
      const {order} = await demoOrderRequest(route,null,credential,timeout);
      if (order && committed(order)) return order;
    } catch (error) {
      if (error.status && error.status < 500) throw error;
    }
  }
  return null;
}
function demoNode(tag, text = "", style = "") {
  const element = document.createElement(tag);
  element.textContent = text;
  element.className = style;
  return element;
}
function demoButton(text, action, style = "") {
  const button = demoNode("button",text,style);
  button.type = "button";
  button.onclick = action;
  return button;
}
function checkoutRequested() {
  return new URLSearchParams(location.search).has("checkout");
}
function demoDraft() {
  if (!checkoutRequested()) return null;
  try {
    const draft = JSON.parse(sessionStorage.getItem(demoCartKey) || "null");
    return Array.isArray(draft?.lines) && draft.lines.length && typeof draft.request === "string" && draft.request ? draft : null;
  } catch { return null; }
}
function checkoutReturnTarget(draft) {
  let target = new URL("/",location.origin);
  try {
    const previous = new URL(draft?.returnTo || "/",location.origin);
    if (previous.origin === location.origin && ["/","/shop"].includes(previous.pathname)) target = previous;
  } catch {}
  return target;
}
function setCheckoutReturn(draft) {
  const target = checkoutReturnTarget(draft);
  if (draft?.source !== "product") target.searchParams.set("selection","1");
  const link = get("checkout-return");
  link.href = target.pathname + target.search + target.hash;
  link.textContent = draft?.source === "product" ? "返回商品" : "返回选购清单";
}
function setCheckoutHeading(draft) {
  const title = draft ? "核对订单" : "我的订单与售后";
  get("orders-page-heading").textContent = title;
  get("orders-page-description").textContent = draft ? "核对商品、金额和收货点。" : "咨询已购商品、查看物流、办理售后。";
  get("checkout-heading").textContent = draft ? "订单明细" : "核对订单";
  document.title = title + " · 绮物集";
}
function showCheckoutSignIn() {
  const panel = get("demo-checkout");
  panel.hidden = !checkoutRequested();
  const draft = demoDraft();
  setCheckoutHeading(draft);
  if (panel.hidden) return;
  panel.toggleAttribute("data-checkout-empty",!draft);
  setCheckoutReturn(draft);
  get("checkout-payment-note").hidden = !draft || Boolean(draft.submittedBy);
  setCheckoutStatus(draft?.submittedBy ? "请登录原顾客账号核对提交结果。" :
    draft ? "登录后可核对价格、库存和收货点。" : "当前没有待核对的结算清单。");
  get("submit-demo-order").hidden = true;
}
function setCheckoutStatus(message, retryLabel = "") {
  get("checkout-status").textContent = message;
  const retry = get("retry-checkout-quote");
  retry.hidden = !retryLabel;
  if (retryLabel) retry.textContent = retryLabel;
  get("submit-demo-order").hidden = Boolean(retryLabel);
}
function setShopOrderStatus(message, orderId, continueTarget, remaining) {
  const status = get("shop-orders-status");
  const detail = get("open-submitted-order");
  const next = get("checkout-continue");
  status.textContent = message;
  status.classList.remove("checkout-confirmed");
  detail.hidden = !orderId;
  detail.onclick = orderId ? event => openDemoDetail(orderId,"",event.currentTarget) : null;
  next.hidden = !continueTarget;
  if (continueTarget) {
    next.href = continueTarget.pathname + continueTarget.search + continueTarget.hash;
    next.textContent = remaining ? "返回选购清单" : "继续选购";
  }
  if (orderId) requestAnimationFrame(() => {
    if (!detail.hidden && status.textContent === message) status.classList.add("checkout-confirmed");
  });
}
function describeDemoAttributes(line) {
  return Object.entries(line?.attributes || {}).map(([axis,value]) => {
    const pack=orderPackLabel(line,axis);
    return (pack && axis==="尺寸" ? "包装规格" : axis) + " " + (pack || demoAttribute(axis,value));
  }).join("、");
}
function describeDemoLine(line) {
  if (line.quantity===0 && line.placed_quantity) return [describeDemoAttributes(line),"此规格已取消"].filter(Boolean).join("，");
  return [describeDemoAttributes(line),orderQuantityLabel(line,line.quantity)].filter(Boolean).join("，");
}
function localizedOrderText(element,render) {
  element.textContent = render();
  if (awaitingOrderLocale) {
    orderLocaleLabels.set(element,render);
    element.setAttribute("data-order-locale","");
  }
  return element;
}
function demoLineText(line) {
  return localizedOrderText(demoNode("p"),() => describeDemoLine(line));
}
const demoCurrency = new Intl.NumberFormat("zh-CN", {style:"currency", currency:"CNY"});
function demoLineAmount(line,byPack = false) {
  if (line.unit_price_cents == null || line.subtotal_cents == null) return "历史订单未记录价格";
  return (byPack ? "每份 " : "单价 ") + demoCurrency.format(line.unit_price_cents / 100) +
    " · 小计 " + demoCurrency.format(line.subtotal_cents / 100);
}
function demoTotal(total) {
  return total == null ? "历史订单未记录总额" : "合计 " + demoCurrency.format(total / 100);
}
function finishDemoDraft(order, draft) {
  let remaining = false;
  if (draft.source !== "product") {
    try {
      const basket = JSON.parse(localStorage.getItem(demoBasketKey) || "null");
      if (Array.isArray(basket?.saved)) {
        const ordered = new Map(order.lines.map(line=>[line.sku,line.placed_quantity ?? line.quantity]));
        basket.saved = basket.saved.filter(line=>ordered.get(line.id)!==line.count);
        localStorage.setItem(demoBasketKey,JSON.stringify(basket));
        remaining = basket.saved.length > 0;
      }
    } catch {}
  }
  try { sessionStorage.removeItem(demoCartKey); } catch {}
  const target = checkoutReturnTarget(draft);
  if (remaining) target.searchParams.set("selection","1");
  else target.hash = "";
  window.history.replaceState(null,"","/after-sales");
  get("demo-checkout").hidden = true;
  setCheckoutHeading(null);
  setShopOrderStatus("订单已提交，编号 " + order.id + "。",order.id,target,remaining);
  get("shop-orders-heading").setAttribute("tabindex","-1");
  get("shop-orders-heading").focus();
}
function demoTime(value) {
  if (!value) return "时间未记录";
  if (/^\d{4}-\d{2}-\d{2}$/.test(value)) return value;
  const date = new Date(value);
  if (!Number.isFinite(date.valueOf())) return "时间未记录";
  return new Intl.DateTimeFormat("zh-CN",{dateStyle:"medium",timeStyle:"short",timeZone:"Asia/Shanghai"}).format(date);
}

function appendShipmentUnit(row,order,unit) {
  const labels = {shipped:"运输中",out_for_delivery:"派送中",received:"已收货"};
  row.id = "demo-shipment-" + unit.id;
  row.tabIndex = -1;
  row.classList.add("managed-order-shipment");
  row.append(demoNode("p",[labels[unit.stage],unit.carrier].filter(Boolean).join(" · "),"order-shipment-progress"));
  if (unit.can_confirm) {
    const confirm = demoButton(unit.scope === "order" ? "确认收货" : "确认收到此包裹",()=> {
      const body = {order_id:order.id,action:"receive",parcel_id:unit.id,
        expected_revision:unit.revision,request_id:crypto.randomUUID()};
      void updateDemoDetail("/advance",body,confirm,"正在确认收货…","已确认收货。");
    },"primary");
    row.append(confirm,demoInlineStatus());
  }
}

async function updateDemoDetail(path, body, control, progress, complete) {
  if (demoOrderBusy || !token) return;
  const credential = token;
  const version = sessionVersion;
  const request = demoDetailRequest;
  const banner = get("demo-detail-status");
  const receipt = demoServiceSubmission(path,body);
  const requestId = body.request ?? body.request_id;
  if (receipt) {
    const pending = receipt.submissions[receipt.key];
    if (pending && (pending.body.request ?? pending.body.request_id) !== requestId) {
      banner.textContent = "请先确认上一次提交的结果。";
      focusDemoSection("demo-pending-" + (pending.body.request ?? pending.body.request_id));
      return;
    }
    receipt.save({path,body,progress,complete});
  }
  const status = control.closest(".exchange-handoff,.return-entry,.exchange-entry,.return-record,.edit-delivery,.cancel-line,.line-issue-entry,.line-issue-record,.managed-order-shipment")
    ?.querySelector(".detail-inline-status") || banner;
  const exchange = control.closest("[data-service-kind]")?.dataset.serviceKind === "exchange" || path === "/exchange" || Boolean(control.closest(".demo-exchanges"));
  const fields = [...(control.form?.querySelectorAll("input,textarea,select,button") || [])].filter(field => !field.disabled);
  const current = () => version === sessionVersion && credential === token;
  const visible = () => request === demoDetailRequest && get("demo-order-detail").open;
  const showResult = order => {
    receipt?.save();
    const kind = path.slice(1);
    const draft = demoAfterSalesDrafts.get(order.id)?.[kind];
    if (draft) clearSubmittedDemoDraft(draft,body);
    clearSubmittedServiceVisit(path,body);
    const reopened = (draft || receipt) && !visible() && demoDetailId === order.id && get("demo-order-detail").open;
    if (reopened) demoDetailRequest += 1;
    if (visible() || reopened) {
      banner.textContent = complete;
      paintDemoDetail(order,path === "/advance" && !body.parcel_id);
      if (path === "/advance" && body.parcel_id) focusDemoSection("demo-shipment-"+body.parcel_id);
      else if (path === "/advance" && body.action === "receive") focusDemoSection("demo-consult-heading");
      else if (path === "/issue") focusDemoSection("demo-line-issue-record-"+body.sku);
      else if (path === "/withdraw-issue") focusDemoSection("demo-issue-"+body.issue_id);
      else if (path !== "/advance") focusDemoSection(path === "/cancel-line" ? "demo-goods-heading" :
        path === "/delivery" ? "demo-delivery-heading" : exchange ? "demo-exchanges-heading" : "demo-returns-heading");
    }
    void refreshDemoOrders();
  };
  demoOrderBusy = true;
  control.disabled = true;
  for (const field of fields) field.disabled = true;
  banner.textContent = "";
  status.textContent = progress;
  try {
    const result = await demoOrderRequest(path,body,credential);
    if (current()) showResult(result.order);
  } catch (error) {
    if (current() && [400,404,409].includes(error.status)) {
      receipt?.save();
      if (receipt && visible() && control.closest("#demo-service-recovery,#demo-purchase-recovery"))
        paintDemoServiceRecovery(body.order_id);
    }
    if (current() && visible()) {
      const handoff = ["/exchange-handoff","/return-handoff"].includes(path);
      const recovery = (handoff || ["/advance","/delivery","/return","/exchange","/withdraw-return","/cancel-line","/issue","/withdraw-issue"].includes(path)) &&
        (!error.status || error.status >= 500 || error.status === 408);
      if (recovery) status.textContent = path === "/advance" ? "正在确认配送进度…" :
        path === "/delivery" ? "正在确认收货点…" :
        path === "/cancel-line" ? "正在确认取消记录…" : "正在确认申请记录…";
      if (recovery || ((handoff || ["/delivery","/cancel-line","/return","/exchange","/withdraw-return","/withdraw-issue"].includes(path)) && error.status === 409)) {
        try {
          const committed = order => {
            if (receipt) return demoServiceRecorded(order,path,body);
            if (path === "/advance") {
              const stages = ["shipped","out_for_delivery","received"];
              const expected = {ship:"shipped",out_for_delivery:"out_for_delivery",receive:"received"}[body.action];
              return Boolean(expected) && stages.indexOf(order.stage) >= stages.indexOf(expected);
            }
            if (path === "/delivery") return order.delivery?.id === body.destination_id;
            if (path === "/withdraw-issue") return order.issues?.some(record=>record.id===body.issue_id && record.status==="withdrawn");
            const records = exchange ? order.exchanges : order.returns;
            if (path === "/withdraw-return")
              return records?.some(record=>record.id===body.return_id && record.status==="withdrawn");
            return false;
          };
          const order = recovery ? await recoverDemoOrderUpdate(body.order_id,credential,() => current() && visible(),committed) :
            (await demoOrderRequest("/detail?" + new URLSearchParams({id:body.order_id}),null,credential)).order;
          if (!current() || !visible()) return;
          if (order) {
            if (recovery) { showResult(order); return; }
            paintDemoDetail(order);
            banner.textContent = error.message;
            if (path === "/delivery") focusDemoSection("demo-delivery-heading");
            if (path === "/cancel-line") focusDemoSection("demo-goods-heading");
            if (handoff || ["/return","/exchange","/withdraw-return"].includes(path))
              focusDemoSection(exchange ? "demo-exchanges-heading" : "demo-returns-heading",path !== "/withdraw-return");
            if (path === "/withdraw-issue") focusDemoSection("demo-issue-"+body.issue_id);
            return;
          }
        } catch {}
      }
      if (current() && visible()) {
        status.textContent = recovery ? "暂时无法确认操作结果，可在这里重试。" :
          error.status ? error.message : "暂时无法更新订单，请重试。";
        if (receipt?.submissions[receipt.key] && !get("demo-pending-" + requestId)) paintDemoServiceRecovery(body.order_id);
      }
    }
  } finally {
    if (version === sessionVersion) demoOrderBusy = false;
    control.disabled = false;
    for (const field of fields) field.disabled = false;
  }
}

function demoInlineStatus() {
  const status = demoNode("p","","detail-inline-status");
  status.setAttribute("role","status");
  return status;
}

function demoServiceableLines(order,kind) {
  if (order.initial_purchase) return order.lines.filter(line=>line.service?.[kind]?.eligible)
    .map(line=>({...line,remaining:line.service[kind].available_quantity}));
  if (order.stage !== "received") return [];

  const submitted = new Map();
  for (const record of [...(order.returns || []),...(order.exchanges || [])]) {
    const count=record.reserved_quantity ?? (record.status==="submitted" ? record.quantity : 0);
    if (count) submitted.set(record.sku,(submitted.get(record.sku) || 0) + count);
  }
  return order.lines.map(line => ({
    ...line, remaining:line.quantity - (submitted.get(line.sku) || 0)
  })).filter(line => line.remaining > 0);
}

function demoReturnRecorded(records,body) {
  const matches = (records || []).filter(record =>
    record.request === body.request || record.request?.startsWith(body.request + ":"));
  const submitted = body.lines || [body];
  return matches.length === submitted.length && submitted.every(line =>
    matches.some(record => record.sku === line.sku && record.quantity === line.quantity && record.reason === line.reason));
}

function readDemoServiceSubmissions() {
  const storageKey = "shopfaq:pending-store-service:" + customerId;
  if (!demoServiceSubmissions.has(customerId)) {
    let records;
    try { records = JSON.parse(sessionStorage.getItem(storageKey)); } catch {}
    demoServiceSubmissions.set(customerId,records || {});
  }
  return {storageKey,submissions:demoServiceSubmissions.get(customerId)};
}

function demoServiceSubmission(path,body) {
  if (!Object.hasOwn(demoRecoveryLabels,path) || path === "/advance" && !body.parcel_id) return null;
  const {storageKey,submissions} = readDemoServiceSubmissions();
  const scope = body.parcel_id || body.claim_id || (path === "/issue" || path === "/cancel-line" ? body.sku : "");
  const key = body.order_id + path + (scope ? "/" + scope : "");
  return {key,submissions,save(pending) {
    if (pending) submissions[key] = pending;
    else delete submissions[key];
    try {
      if (Object.keys(submissions).length) sessionStorage.setItem(storageKey,JSON.stringify(submissions));
      else sessionStorage.removeItem(storageKey);
    } catch { /* Retain the original request while this page stays open. */ }
  }};
}

function demoServiceRecorded(order,path,body) {
  if (path === "/advance") {
    const unit = order.shipment_units?.find(entry=>entry.id===body.parcel_id);
    return unit?.events?.some(event=>event.action==="receive" && event.request_id===body.request_id);
  }
  if (path === "/issue") return order.issues?.some(record => record.request === body.request &&
    record.sku === body.sku && record.issue === body.issue && record.summary === body.summary);
  if (path === "/cancel-line") return order.line_cancellations?.some(record =>
    record.request === body.request && record.sku === body.sku && record.quantity === body.quantity);
  if (path.endsWith("-handoff")) {
    const claims = path === "/exchange-handoff" ? order.exchanges : order.returns;
    return claims?.find(record=>record.id===body.claim_id)?.timeline.some(step=>
      step.action==="record_handoff" && step.request_id===body.request);
  }
  return demoReturnRecorded(path === "/exchange" ? order.exchanges : order.returns,body);
}

function paintDemoServiceRecovery(orderId, order) {
  const {submissions} = readDemoServiceSubmissions();
  const recovered = [];
  const orderEntries = [], serviceEntries = [];
  const products = (order || demoOrderRows.find(item=>item.id===orderId))?.lines || [];
  for (const pending of Object.values(submissions)) {
    const {path,body,progress,complete} = pending;
    if (body.order_id !== orderId || !Object.hasOwn(demoRecoveryLabels,path)) continue;
    if (order && demoServiceRecorded(order,path,body)) {
      demoServiceSubmission(path,body).save();
      const draft = demoAfterSalesDrafts.get(orderId)?.[path.slice(1)];
      if (draft) clearSubmittedDemoDraft(draft,body);
      clearSubmittedServiceVisit(path,body);
      recovered.push(complete);
      continue;
    }
    const label = demoRecoveryLabels[path];
    const entry = demoNode("div","","return-record");
    entry.id = "demo-pending-" + (body.request ?? body.request_id);
    entry.tabIndex = -1;
    entry.append(demoNode("p",label + "的提交结果待确认。"));
    const reasons = demoNode("ul");
    if (path === "/advance") {
      const unit = order?.shipment_units?.find(candidate=>candidate.id===body.parcel_id);
      reasons.append(demoNode("li",unit?.tracking ? "运单 " + unit.tracking : "包裹 " + body.parcel_id));
    } else if (path === "/cancel-line") {
      const product = products.find(line => line.sku === body.sku);
      reasons.append(localizedOrderText(demoNode("li"),()=>product ?
        product.name + " · 取消 " + orderQuantityLabel(product,body.quantity) : "取消数量 " + body.quantity));
    } else if (path.endsWith("-handoff")) {
      const handoff = body.mode === "courier" ? body.carrier + " · " + body.tracking : "当面交回";
      reasons.append(demoNode("li","申请尾号 " + body.claim_id.slice(-8) + " · " + handoff));
    } else {
      for (const line of body.lines || [body]) {
        reasons.append(demoNode("li",line.issue ? storeIssueNames[line.issue] + " · " + line.summary : line.reason));
      }
    }
    entry.append(reasons);
    const retry = demoButton("按原内容重试" + label, () => {
      void updateDemoDetail(path,body,retry,progress,complete);
    },"primary");
    entry.append(retry);
    const entries = path === "/cancel-line" || path === "/advance" ? orderEntries : serviceEntries;
    entries.push(entry);
  }
  for (const [id, entries] of [["demo-purchase-recovery",orderEntries],["demo-service-recovery",serviceEntries]]) {
    const panel = get(id);
    if (!panel) continue;
    panel.replaceChildren(...entries);
    panel.hidden = !entries.length;
  }
  if (recovered.length) get("demo-detail-status").textContent = "已找回上次提交的结果。" + recovered.join("");
}

function clearSubmittedDemoDraft(draft, body) {
  if (draft.pending?.request === body.request) draft.pending = undefined;
  for (const line of body.lines || [body]) {
    const saved = draft.edits.get(line.sku);
    const queued = draft.queued.get(line.sku);
    if (saved && Number(saved.quantity) === line.quantity && saved.reason.trim() === line.reason) {
      draft.edits.delete(line.sku);
      if (draft.selected === line.sku) draft.selected = undefined;
    }
    if (queued?.quantity === line.quantity && queued.reason === line.reason) draft.queued.delete(line.sku);
  }
}

function clearSubmittedServiceVisit(path,body) {
  if (!lineServiceVisit) return;
  const servicePath = lineServiceVisit.service === "cancel_line" ? "/cancel-line" : "/return";
  if (path !== servicePath || !(body.lines || [body]).some(line => line.sku === lineServiceVisit.sku)) return;
  const visit = lineServiceVisit;
  lineServiceVisit = null;
  try {
    const key = "shopfaq:order-consult-visit";
    const stored = JSON.parse(sessionStorage.getItem(key));
    if (stored?.ticket === visit.ticket) sessionStorage.setItem(key,JSON.stringify({...stored,serviceQuantity:null}));
  } catch { /* The draft is already cleared in this view. */ }
}

function renderStoreServiceProgress(record,item,exchange) {
  const content=demoNode("div","","store-exchange-progress");
  const units=quantity=>item ? orderQuantityLabel(item,quantity) : quantity+" 件";
  if (record.return_handoff) {
    const handoff=record.return_handoff;
    const label=handoff.mode==="courier" ? handoff.carrier+" · 退件运单 "+handoff.tracking : "当面交回";
    content.append(demoNode("p", "顾客交接登记 · "+label,"exchange-handoff-record"));
  }
  if (record.received_quantity) content.append(localizedOrderText(demoNode("p"),()=>
    "仓库实收 " + units(record.received_quantity)+"，申请 "+units(record.quantity)));
  if (record.held_quantity > 0) content.append(localizedOrderText(demoNode("p"),()=>
    "还有 " + units(record.held_quantity) + " 原商品在等待商家核对去向。"));
  const shipment=record.replacement_shipment;
  if (shipment) {
    const tracking=demoNode("div","","exchange-shipment");
    tracking.append(localizedOrderText(demoNode("strong"),()=>"同规格换发 "+units(shipment.quantity)),
      demoNode("p",shipment.carrier+" · 运单 "+shipment.tracking),
      demoNode("p",(shipment.delivered_at ? "已核实签收 " : "登记换发 ") +
        demoTime(shipment.delivered_at || shipment.dispatched_at)));
    const correction = record.timeline.findLast(step => step.action === "correct_replacement_tracking");
    if (correction) tracking.append(demoNode("p",replacementTrackingStatus(correction)));
    content.append(tracking);
  }
  for (const entry of record.ledger || []) {
    if (entry.kind === "refund") content.append(demoNode("p","模拟退款 ¥" + (entry.amount_cents / 100).toFixed(2)));
  }
  const states = exchange ? storeExchangeStates : storeReturnStates;
  const history=demoNode("ol","","exchange-timeline");
  for (const step of record.timeline) {
    const row=demoNode("li");
    row.append(localizedOrderText(demoNode("strong"),()=>step.action==="correct_replacement_tracking" ?
      replacementTrackingStatus(step) : step.quantity_received ?
      "本次实收 "+units(step.quantity_received) : step.action==="record_handoff" ?
        (step.corrected_handoff ? "更正交接登记" : "顾客登记退件交接") : step.action==="cancel" ?
        "顾客已撤回" : step.action==="reconcile_custody" ?
        (step.custody_outcome==="returned_to_customer" ? "已退还顾客 " : "已核实非原订单商品 ") +
          units(step.quantity_reconciled) : step.action==="finalize_receipt" ?
        exchange ? "确认按实收数量换发" : "确认按实收数量办理退货" : states[step.to_status]),
      demoNode("time",demoTime(step.at)),demoNode("p",step.note));
    row.querySelector("time").dateTime=step.at;
    history.append(row);
  }
  const detail=demoNode("details","","exchange-history");
  detail.id = "demo-service-history-"+record.id;
  detail.append(demoNode("summary","处理记录"),history);
  if (!shipment) {
    const latest=record.timeline.at(-1);
    if (latest.action!=="record_handoff") content.append(demoNode("p",latest.note,"exchange-status-note"));
  }
  content.append(detail);
  return content;
}

function storeHandoffForm(order,record,exchange) {
  const current=record.return_handoff;
  const entry=demoNode("details","","exchange-handoff");
  entry.id = "demo-service-handoff-"+record.id;
  const form=demoNode("form");
  const mode=demoNode("select");
  mode.required=true;
  mode.append(new Option("请选择交接方式",""),new Option("快递寄回","courier"),new Option("当面交回","counter"));
  mode.value=current?.mode || "";
  const carrier=demoNode("input"), tracking=demoNode("input");
  carrier.maxLength=tracking.maxLength=32;
  tracking.minLength=4;
  tracking.pattern=/[A-Za-z0-9\-]{4,32}/.source;
  tracking.autocomplete="off";
  carrier.value=current?.carrier || "";
  tracking.value=current?.tracking || "";
  const field=(title,control)=>{
    const label=demoNode("label",title,"field");
    label.append(control);
    return label;
  };
  const fields=demoNode("div","","exchange-courier");
  fields.append(field("承运商",carrier),field("退件运单号",tracking));
  const button=demoNode("button",current ? "保存更正" : "保存交接登记","primary");
  button.type="submit";
  mode.onchange=()=>{
    const courier=mode.value==="courier";
    fields.hidden=!courier;
    carrier.disabled=tracking.disabled=!courier;
    carrier.required=tracking.required=courier;
  };
  mode.onchange();
  let pending;
  form.onsubmit=event=>{
    event.preventDefault();
    if (!form.reportValidity()) return;
    const selection={order_id:order.id,claim_id:record.id,expected_revision:record.revision,mode:mode.value};
    if (mode.value==="courier") Object.assign(selection,{carrier:carrier.value.trim(),tracking:tracking.value.trim()});
    const signature=JSON.stringify(selection);
    if (pending?.signature!==signature) pending={signature,request:crypto.randomUUID()};
    void updateDemoDetail(exchange ? "/exchange-handoff" : "/return-handoff",{...selection,request:pending.request},button,
      "正在保存交接登记…","退件交接已登记，等待仓库核对。");
  };
  form.append(field("交接方式",mode),fields,button,demoInlineStatus());
  entry.append(demoNode("summary",current ? "更正退件交接" : "登记退件交接"),form);
  return entry;
}

function demoReturnSection(order, available, kind="return") {
  const exchange = kind === "exchange";
  const label = exchange ? "换货" : "退货";
  const section = demoNode("section","",exchange ? "demo-exchanges" : "demo-returns");
  const heading = demoNode("h3",exchange ? "同款换货申请" : "退货申请");
  heading.id = exchange ? "demo-exchanges-heading" : "demo-returns-heading";
  heading.tabIndex = -1;
  const records = (exchange ? order.exchanges : order.returns) || [];
  if (!demoAfterSalesDrafts.has(order.id)) demoAfterSalesDrafts.set(order.id,{});
  const orderDrafts = demoAfterSalesDrafts.get(order.id);
  const draftState = orderDrafts[kind] ??= {edits:new Map(),queued:new Map()};
  const {edits,queued} = draftState;
  if (draftState.pending && demoReturnRecorded(records,draftState.pending))
    clearSubmittedDemoDraft(draftState,draftState.pending);
  const capacity = new Map(available.map(item => [item.sku,item.remaining]));
  for (const sku of edits.keys()) {
    if (!capacity.has(sku)) edits.delete(sku);
  }
  let changedQuantity = false;
  for (const [sku,line] of queued) {
    if (!capacity.has(sku)) queued.delete(sku);
    else if (line.quantity > capacity.get(sku)) {
      queued.delete(sku);
      if (!draftState.selected) draftState.selected = sku;
      changedQuantity = true;
    }
  }
  section.append(heading);
  if (records.length) {
    const refresh=demoButton("刷新"+label+"进度",()=>openDemoDetail(order.id,heading.id),"exchange-refresh");
    section.append(refresh);
  }
  for (const record of records) {
    const active = record.status === "submitted";
    const item = order.lines.find(line => line.sku === record.sku);
    const row = demoNode("div","","return-record");
    row.id = "demo-store-service-" + record.id;
    row.dataset.serviceKind = kind;
    row.tabIndex = -1;
    const title = demoNode("strong",item?.name || "订单商品");
    const scope = localizedOrderText(demoNode("p"),() => {
      const variant = describeDemoAttributes(item) || "规格编号 " + record.sku;
      const amount=item ? orderQuantityLabel(item,record.quantity) : record.quantity + " 件";
      return variant + " · " + (exchange ? "申请换货" : label) + " " + amount;
    });
    const reference = demoNode("small","申请编号 " + record.id);
    title.id = "return-name-" + record.id;
    scope.id = "return-variant-" + record.id;
    reference.id = "return-reference-" + record.id;
    row.setAttribute("role","group");
    row.setAttribute("aria-labelledby",title.id + " " + scope.id);
    const statusDate = record.updated_at || (active ? record.created : record.withdrawn_at);
    const actions = demoNode("div","","checkout-actions");
    const recordHeading = demoNode("div","","return-record-heading");
    recordHeading.append(title,demoNode("span",storeServiceStatus(record,exchange),"return-state"));
    row.append(recordHeading,scope,demoNode("p",label+"原因：" + record.reason),reference);
    if (statusDate) row.append(demoNode("p",demoTime(statusDate),"return-record-date"));
    if (record.timeline?.length) row.append(renderStoreServiceProgress(record,item,exchange));
    if (record.status==="approved" && !record.received_quantity)
      row.append(storeHandoffForm(order,record,exchange));
    if (record.customer_can_cancel ?? (active || (!exchange && record.status==="approved" && !record.return_handoff && !record.received_quantity))) {
      const withdraw = demoButton("撤回申请",() => {
        const payload = {order_id:order.id,return_id:record.id};
        if (order.initial_purchase) Object.assign(payload,{expected_revision:record.revision,request_id:crypto.randomUUID()});
        const confirm = demoButton("确认撤回",() => updateDemoDetail("/withdraw-return",
          payload,confirm,"正在撤回"+label+"申请…",label+"申请已撤回。"),"primary");
        confirm.setAttribute("aria-describedby",scope.id + " " + reference.id);
        actions.replaceChildren(confirm,demoButton("保留申请",() => {
          actions.replaceChildren(withdraw);
          withdraw.focus();
        }));
        confirm.focus();
      });
      withdraw.setAttribute("aria-describedby",scope.id + " " + reference.id);
      actions.append(withdraw);
      row.append(demoInlineStatus(),actions);
    }
    section.append(row);
  }
  if (!available.length) {
    if (order.initial_purchase) {
      section.append(demoNode("p","当前商品暂无符合条件的自助"+label+"名额，可在售后咨询中核对各件商品的条件。",
                              "return-capacity"));
      return section;
    }
    const note = order.exchanges?.some(record=>record.reserved_quantity>0 || record.status==="submitted") ?
      "本单商品已全部提交售后申请。" : "本单商品已全部申请退货。";
    section.append(demoNode("p",exchange ? "当前订单没有可申请换货的剩余件数。" : note,"return-capacity"));
    return section;
  }
  const disclosure = demoNode("details","",exchange ? "exchange-entry" : "return-entry");
  disclosure.id = "demo-"+kind+"-entry";
  disclosure.append(demoNode("summary",exchange ? "申请同款换货" : "申请退货"));
  disclosure.open = Boolean(edits.size || queued.size);
  const form = demoNode("form","",exchange ? "demo-exchange-form" : "demo-return-form");
  const sku = demoNode("select");
  sku.required = true;
  const placeholder = new Option(exchange ? "请选择要换的商品" : "请选择要退的商品","");
  placeholder.disabled = true;
  sku.append(placeholder);
  const selectedLine = demoNode("div","","return-selected-line");
  selectedLine.id = "demo-"+kind+"-selected-line";
  selectedLine.setAttribute("aria-live","polite");
  sku.setAttribute("aria-describedby",selectedLine.id);
  const count = demoNode("input");
  const amount = demoNode("output","","return-pack-amount");
  amount.id = "demo-"+kind+"-pack-amount";
  const draftNotice = demoNode("p","","return-pack-amount");
  draftNotice.id = "demo-"+kind+"-consult-count";
  count.id = "demo-"+kind+"-quantity";
  amount.setAttribute("for",count.id);
  count.setAttribute("aria-describedby",amount.id + " " + draftNotice.id);
  const reason = demoNode("textarea");
  const opened = demoNode("select");
  opened.required = true;
  opened.append(new Option("请选择包装状态",""),new Option("未拆封","false"),new Option("已拆封","true"));
  count.type = "number";
  count.inputMode = "numeric";
  count.min = "1";
  count.required = true;
  reason.required = true;
  reason.maxLength = 200;
  reason.rows = 2;
  for (const item of available) {
    const option = localizedOrderText(demoNode("option"),() => item.name + " · " + describeDemoLine(item));
    option.value = item.sku;
    sku.append(option);
  }
  const linkedItem = available.find(item => matchesOrderSku(item,orderScopeSku));
  const restored = draftState.selected;
  sku.value = restored === "" || (capacity.has(restored) && !queued.has(restored)) ? restored :
    (linkedItem && !queued.has(linkedItem.sku) ? linkedItem.sku :
      !orderScopeSku && available.length === 1 && !queued.has(available[0].sku) ? available[0].sku : "");
  let selectedSku = "";
  let selectedItem;
  const saveEdit = () => {
    if (!selectedSku) return;
    draftState.selected = selectedSku;
    edits.set(selectedSku,{quantity:count.value,reason:reason.value,opened:opened.value});
  };
  const showAmount = () => {
    const n=count.valueAsNumber;
    minus.disabled = !selectedItem || n<=1;
    plus.disabled = !selectedItem || n>=selectedItem.remaining;
    localizedOrderText(amount,() => {
      if (!selectedItem || !orderPackLabel(selectedItem) || !count.value) return "";
      if (!count.validity.valid) return "请输入 1 至 " + selectedItem.remaining + " 之间的整份数量。";
      return "本次"+label+" " + orderQuantityLabel(selectedItem,count.valueAsNumber);
    });
  };
  const step = delta => {
    if (!selectedItem || count.disabled) return;
    const n=Number.isFinite(count.valueAsNumber) ? Math.trunc(count.valueAsNumber)+delta : 1;
    count.value=String(Math.max(1,Math.min(selectedItem.remaining,n)));
    saveEdit();
    showAmount();
  };
  const minus=demoButton("−",()=>step(-1)),plus=demoButton("+",()=>step(1));
  minus.setAttribute("aria-label","减少"+label+"数量");
  plus.setAttribute("aria-label","增加"+label+"数量");
  const stepper=demoNode("div","","return-stepper");
  stepper.append(minus,count,plus);
  const syncLimit = () => {
    const item = available.find(item => item.sku === sku.value);
    selectedItem = item;
    selectedSku = item?.sku || "";
    const draft = edits.get(selectedSku);
    const fromConsult=consultedLineQuantity(kind,selectedSku);
    count.disabled = reason.disabled = submit.disabled = opened.disabled = !item;
    opened.value = draft?.opened ?? "";
    add.disabled = !item;
    count.max = String(item?.remaining || 1);
    const initialCount = fromConsult!==null && fromConsult<=item?.remaining ? String(fromConsult) : consultedLine(kind,selectedSku) ? "" : "1";
    count.value = item ? draft?.quantity ?? initialCount : "";
    localizedOrderText(draftNotice,()=>item && fromConsult!==null && fromConsult>item.remaining
      ? "咨询中填写的是 " + orderQuantityLabel(item,fromConsult) + "，此单最多可退 " + orderQuantityLabel(item,item.remaining) + "，请重新填写。" : "");
    draftNotice.hidden = !item || fromConsult===null || fromConsult<=item.remaining;
    reason.value = draft?.reason ?? "";
    reason.setCustomValidity("");
    localizedOrderText(quantityLabel,() => {
      if (!item) return label+"数量";
      const unit=orderUnit(item);
      return label + unit + "数（最多 " + item.remaining + " " + unit + "）";
    });
    showAmount();
    selectedLine.hidden = !item;
    selectedLine.replaceChildren(...(item ? [demoNode("strong",item.name),
      localizedOrderText(demoNode("p"),() => "已购 · " + describeDemoLine(item))] : []));
    if (item?.service?.[kind]?.deadline)
      selectedLine.append(demoNode("p",label+"截止日 "+item.service[kind].deadline+"（含当天）"));
  };
  const field = (label, input) => {
    const element = demoNode("label");
    element.append(demoNode("span",label),input);
    return element;
  };
  const quantityLabel = demoNode("label",label+"数量");
  quantityLabel.htmlFor=count.id;
  const amountField = demoNode("div","","return-amount-field");
  amountField.append(quantityLabel,stepper,amount,draftNotice);
  const submit = demoNode("button","提交"+label+"申请","primary");
  submit.type = "submit";
  const add = demoButton("加入退货清单",() => {
    if (!form.reportValidity()) return;
    const line = readSelection();
    if (!line) return;
    saveEdit();
    queued.set(line.sku,line);
    sku.value = "";
    changeSelection();
    paintQueue();
    sku.focus();
  });
  const itemChoice = field("选择商品",sku);
  itemChoice.classList.add("return-item-choice");
  const review = demoNode("section","","return-review");
  const reviewList = demoNode("ul","","return-review-list");
  const reviewHeading = demoNode("h4","本次退货清单");
  reviewHeading.id = "return-review-heading";
  review.setAttribute("aria-labelledby",reviewHeading.id);
  const confirm = demoButton("提交清单",() => {
    if (!queued.size) return;
    const lines = [...queued.values()].sort((first,second)=>first.sku.localeCompare(second.sku));
    void submitReturn({lines},confirm,lines.length);
  },"primary");
  const actions = demoNode("div","","return-editor-actions");
  actions.append(submit);
  if (!order.initial_purchase && !exchange && available.length > 1) actions.append(add);
  review.append(reviewHeading,reviewList,confirm);
  form.append(itemChoice,selectedLine,amountField);
  if (order.initial_purchase) form.append(field("商品包装状态",opened));
  form.append(field(label+"原因",reason),actions);
  if (!exchange && !order.initial_purchase) form.append(review);
  const status = demoInlineStatus();
  form.append(status);
  if (changedQuantity) status.textContent = "可退数量已变更，请重新核对受影响的商品后再加入退货清单。";

  function changeSelection() {
    draftState.selected = sku.value;
    syncLimit();
  }

  function paintQueue() {
    review.hidden = !queued.size;
    submit.hidden = Boolean(queued.size);
    confirm.textContent = "提交清单（" + queued.size + " 项）";
    for (const option of [...sku.options].slice(1)) option.disabled = queued.has(option.value);
    const rows = [...queued.values()].map(line => {
      const item = available.find(candidate => candidate.sku === line.sku);
      const row = demoNode("li","","return-review-line");
      const edit = demoButton("修改",() => {
        queued.delete(line.sku);
        paintQueue();
        sku.value = line.sku;
        changeSelection();
        count.focus();
      });
      edit.dataset.editReturnSku = line.sku;
      edit.setAttribute("aria-label","修改 " + item.name + " " + describeDemoAttributes(item));
      const remove = demoButton("移出清单",() => {
        queued.delete(line.sku);
        paintQueue();
        sku.focus();
      });
      remove.setAttribute("aria-label","移出清单 " + item.name + " " + describeDemoAttributes(item));
      const variant = localizedOrderText(demoNode("p"),() => {
        const attributes = describeDemoAttributes(item);
        return (attributes ? attributes + " · " : "") + "退货 " + orderQuantityLabel(item,line.quantity);
      });
      const buttons = demoNode("div","","return-review-actions");
      buttons.append(edit,remove);
      row.append(demoNode("strong",item.name),variant,demoNode("p",line.reason),buttons);
      return row;
    });
    reviewList.replaceChildren(...rows);
  }
  function readSelection() {
    if (!selectedSku || !count.validity.valid) return null;
    const note = reason.value.trim();
    if (!note) {
      reason.setCustomValidity("请填写"+label+"原因。");
      reason.reportValidity();
      return null;
    }
    return {sku:selectedSku,quantity:count.valueAsNumber,reason:note,
      ...(order.initial_purchase ? {opened:opened.value === "true"} : {})};
  }
  function submitReturn(selection,control,size=1) {
    if (demoOrderBusy) return;
    const line = {order_id:order.id,...selection};
    const signature = JSON.stringify(line);
    if (draftState.pending?.signature !== signature)
      draftState.pending = {...line,signature,request:crypto.randomUUID()};
    const complete = size>1 ? size+" 项退货申请已登记。" : label+"申请已登记。";
    return updateDemoDetail("/"+kind,{...line,request:draftState.pending.request},control,"正在提交"+label+"申请…",complete);
  }
  count.oninput = () => {
    saveEdit();
    showAmount();
  };
  sku.onchange = changeSelection;
  syncLimit();
  paintQueue();
  form.onsubmit = event => {
    event.preventDefault();
    if (queued.size || submit.disabled) return;
    const line = readSelection();
    if (!line) return;
    if (!order.initial_purchase) { void submitReturn(line,submit); return; }
    const credential = token;
    submit.disabled = true;
    status.textContent = "正在核对所选商品的"+label+"条件…";
    void (async () => {
      try {
        const {quote} = await demoOrderRequest("/after-sales-quote",
          {order_id:order.id,sku:line.sku,kind,quantity:line.quantity,opened:line.opened},credential);
        if (!form.isConnected || token !== credential) return;
        if (quote.eligible && JSON.stringify(line) === JSON.stringify(readSelection())) {
          await submitReturn(line,submit);
        } else status.textContent = quote.eligible ? "申请内容已改动，请重新核对并提交。" : quote.reasons.join("");
      } catch (error) {
        if (form.isConnected && token === credential) status.textContent = error.status ? error.message : "暂时无法核对，请重试。";
      } finally {
        if (form.isConnected && token === credential) submit.disabled = !selectedItem;
      }
    })();
  };
  opened.onchange = saveEdit;
  reason.oninput = () => {
    saveEdit();
    reason.setCustomValidity("");
  };
  disclosure.append(demoNode("p",exchange ? "换货对应原订单的同一规格。提交后待核实问题和可换库存。" : "此申请不会产生实际退款。"));
  if (orderScopeSku && !linkedItem && !order.initial_purchase) {
    const hasExchange=order.exchanges?.some(record=>record.sku===orderScopeSku &&
      (record.reserved_quantity>0 || record.status==="submitted"));
    const note = exchange || hasExchange ? "本单中这个规格已全部提交售后申请，可以另选商品。" :
      "本单中这个规格已全部申请退货，可以另选商品。";
    disclosure.append(demoNode("p",note,"return-capacity"));
  }
  disclosure.append(form);
  section.append(disclosure);
  return section;
}

function demoDeliverySection(order) {
  const section = demoNode("section","","order-delivery");
  const heading = demoNode("h3","收货点");
  heading.id = "demo-delivery-heading";
  heading.tabIndex = -1;
  section.append(heading,demoNode("p",order.delivery ? order.delivery.label + " · " + order.delivery.location : "本单未记录收货点。"));
  if (order.delivery_updated_at) section.append(demoNode("p","更新于 " + demoTime(order.delivery_updated_at),"delivery-timestamp"));
  if (!order.delivery_choices?.length) return section;
  const edit = demoNode("details","","edit-delivery");
  edit.id = "demo-delivery-edit";
  edit.append(demoNode("summary","更改收货点"));
  const form = demoNode("form","","delivery-form");
  const select = demoNode("select");
  select.required = true;
  const current = order.delivery?.id || "";
  if (!current || !order.delivery_choices.some(site => site.id === current)) {
    const placeholder = new Option("请选择收货点","");
    placeholder.disabled = true;
    select.append(placeholder);
  }
  for (const site of order.delivery_choices) select.append(new Option(site.label + " · " + site.location,site.id));
  select.value = order.delivery_choices.some(site => site.id === current) ? current : "";
  const label = demoNode("label","选择新的收货点");
  label.append(select);
  const save = demoNode("button","保存收货点","primary");
  save.type = "submit";
  const sync = () => { save.disabled = !select.value || select.value === current; };
  sync();
  select.onchange = sync;
  form.onsubmit = event => {
    event.preventDefault();
    if (save.disabled) return;
    void updateDemoDetail("/delivery",{order_id:order.id,destination_id:select.value,previous_destination_id:current || null},
      save,"正在保存收货点…","收货点已更新。");
  };
  form.append(label,save);
  edit.append(form,demoInlineStatus());
  section.append(edit);
  return section;
}

function orderLineIssues(order,line) {
  const section = demoNode("div","","order-line-issues");
  const progress = scopedService === "receipt_progress";
  if (progress && !matchesOrderSku(line,orderScopeSku)) return section;
  const records = (order.issues || []).filter(record=>record.sku===line.sku &&
    (!progress || !requestedIssueId || record.id===requestedIssueId));
  if (records.length || progress) {
    const heading = demoNode("h4",line.name+" · 问题记录");
    heading.id = "demo-line-issue-record-"+line.sku;
    heading.tabIndex = -1;
    section.append(heading);
    for (const record of records) {
      const entry = demoNode("article","","line-issue-record");
      entry.id = "demo-issue-"+record.id;
      entry.tabIndex = -1;
      entry.dataset.issueId = record.id;
      entry.dataset.status = record.status;
      entry.append(demoNode("strong",storeIssueNames[record.issue] || "商品问题"),
        demoNode("span",storeIssueStates[record.status] || "状态待确认","issue-progress-state"),demoNode("p",record.summary),
        demoNode("p",`工单 ${record.id} · ${demoTime(record.created)}`,"return-record-date"));
      if (record.decision?.note) entry.append(demoNode("p",record.decision.note));
      if (record.events?.length) {
        const timeline = demoNode("ol","","issue-progress-events");
        timeline.setAttribute("aria-label","处理记录");
        for (const event of record.events) {
          const item = demoNode("li");
          const at = demoNode("time",demoTime(event.at));
          if (event.at) at.dateTime = event.at;
          item.append(demoNode("strong",storeIssueStates[event.status] || "状态更新"),at);
          if (event.note) item.append(demoNode("p",event.note));
          timeline.append(item);
        }
        entry.append(timeline);
      }
      if (["submitted","reviewing"].includes(record.status) && Number.isSafeInteger(record.revision) && record.customer_can_cancel !== false) {
        const controls = demoNode("div","","issue-withdraw-controls");
        const withdraw = demoButton("撤回登记",() => {
          const form = demoNode("form","","issue-withdraw-confirm");
          const prompt = demoNode("p","确认撤回这条登记？撤回后将结束本次核实，已有记录仍可查看。");
          prompt.id = "withdraw-prompt-"+record.id;
          const keep = demoButton("保留登记",()=>{controls.replaceChildren(withdraw);withdraw.focus();});
          const confirm = demoNode("button","确认撤回","primary");
          confirm.type = "submit";
          confirm.setAttribute("aria-describedby",prompt.id);
          const payload = {order_id:order.id,issue_id:record.id,expected_revision:record.revision,request_id:crypto.randomUUID()};
          form.onsubmit = event => {
            event.preventDefault();
            void updateDemoDetail("/withdraw-issue",payload,confirm,"正在撤回登记…","收货问题登记已撤回。");
          };
          form.append(prompt,keep,confirm);
          controls.replaceChildren(form);
          keep.focus();
        });
        controls.append(withdraw);
        entry.append(controls,demoInlineStatus());
      }
      section.append(entry);
    }
    if (!records.length) section.append(demoNode("p","这件商品在本单暂无已登记的问题。","issue-history-empty"));
  }
  if (progress || line.quantity < 1 || !hasReceipt(order,line) && !order.initial_purchase) return section;
  const types = order.initial_purchase ? {
    ...(hasReceipt(order,line) ? storeIssueNames : {}), delivery:"包裹进度或未收到", unsure:"其它问题或退换核对"
  } : storeIssueNames;
  const visit = matchesOrderSku(line,orderScopeSku) && !records.some(record=>
    record.issue===issueVisit?.service && record.summary===issueVisit?.question) ? issueVisit : null;
  const draftKey = order.id + "/" + line.sku;
  let draft = demoIssueDrafts.get(draftKey);
  if (draft?.request && records.some(record=>record.request===draft.request)) {
    demoIssueDrafts.delete(draftKey);
    draft = undefined;
  }
  const entry = demoNode("details","","line-issue-entry");
  entry.id = "demo-line-issue-"+line.sku;
  entry.setAttribute("name","order-line-report");
  entry.append(demoNode("summary","登记商品问题"));
  const form = demoNode("form");
  const item = localizedOrderText(demoNode("p","","line-issue-item"),()=>line.name+" · "+describeDemoLine(line));
  const issueLabel = demoNode("label","遇到的问题","field");
  const issue = demoNode("select");
  issue.required = true;
  issue.append(new Option("请选择问题类型",""));
  for (const [key,name] of Object.entries(types)) issue.append(new Option(name,key));
  const selectedIssue = draft?.issue ?? visit?.service;
  issue.value = Object.hasOwn(types,selectedIssue) ? selectedIssue : "";
  issueLabel.append(issue);
  const textLabel = demoNode("label","","field");
  const description = demoNode("span","问题说明");
  textLabel.append(description);
  const text = demoNode("textarea");
  text.required = true;
  text.maxLength = 200;
  text.rows = 3;
  text.placeholder = "写下缺少、破损或收到的商品，以及涉及的数量";
  const savedText = draft?.summary ?? visit?.question;
  if (typeof savedText === "string" && savedText.length <= text.maxLength) text.value = savedText;
  textLabel.append(text);
  const submit = demoNode("button","确认登记","primary");
  submit.type = "submit";
  const saveDraft = request => demoIssueDrafts.set(draftKey,{issue:issue.value,summary:text.value,request});
  const sync = () => { submit.disabled = !issue.value || !text.value.trim(); };
  const describeIssue = () => {
    description.textContent = issue.value === "wrong_item" ? "订单所选规格和实际收到的规格" : "问题说明";
    text.placeholder = {wrong_item:"例如：订单选了蓝色 M 码，实际收到蓝色 L 码。",
      shortage:"写下缺少的物品和数量",damage:"写下损坏的位置及发现时的情况"}[issue.value] || "写下商品和涉及的数量";
    sync();
  };
  text.oninput = () => { saveDraft(); sync(); };
  issue.onchange = () => { saveDraft(); describeIssue(); };
  describeIssue();
  form.onsubmit = event => {
    event.preventDefault();
    const summary = text.value.trim();
    if (demoOrderBusy || submit.disabled || !summary || !Object.hasOwn(types,issue.value)) return;
    const request = demoIssueDrafts.get(draftKey)?.request || crypto.randomUUID();
    saveDraft(request);
    const report = {order_id:order.id,sku:line.sku,request,issue:issue.value,summary};
    void updateDemoDetail("/issue",report,submit,"正在登记商品问题…","商品问题已登记，等待核实。");
  };
  form.append(item,issueLabel,textLabel,submit,demoInlineStatus());
  entry.append(form);
  section.append(entry);
  return section;
}

function showOrderDetailTab(id) {
  for (const tab of get("demo-detail-nav").querySelectorAll("[role=tab]")) {
    const panel = get(tab.getAttribute("aria-controls"));
    const selected = panel.id === id;
    panel.hidden = !selected;
    tab.setAttribute("aria-selected",String(selected));
    tab.tabIndex = selected ? 0 : -1;
  }
}

function focusDemoSection(id, openForm = false, returnSku = "") {
  const target = get(id);
  if (!target) return;
  const pane = target.closest("[role=tabpanel]");
  if (target.matches('[id^="demo-issue-"],[id^="demo-store-service-"]')) demoDetailRecord = target.id;
  if (pane?.hidden) showOrderDetailTab(pane.id);
  if (openForm && target.matches(".line-issue-entry,.cancel-line")) {
    target.open = true;
    target.querySelector("select,input").focus({preventScroll:true});
    target.scrollIntoView({block:"start"});
    return;
  }
  if (openForm && (id === "demo-returns-heading" || id === "demo-exchanges-heading")) {
    const form = target.parentElement.querySelector(".return-entry,.exchange-entry");
    if (form) {
      form.open = true;
      if (returnSku) {
        const select = form.querySelector("select");
        const option = [...select.options].find(option => option.value === returnSku);
        if (option && !select.disabled) {
          if (option.disabled) {
            const edit = form.querySelector(`[data-edit-return-sku="${CSS.escape(returnSku)}"]`);
            if (edit) {
              edit.focus({preventScroll:true});
              edit.closest("li").scrollIntoView({block:"nearest"});
              return;
            }
          } else {
            if (select.value !== returnSku) {
              select.value = returnSku;
              select.dispatchEvent(new Event("change",{bubbles:true}));
            }
            select.focus({preventScroll:true});
            select.closest("label").scrollIntoView({block:"start"});
            return;
          }
        }
      }
    }
  }
  target.focus({preventScroll:true});
  target.scrollIntoView({block:"start"});
}

function focusDemoConsult(sku) {
  const select = get("demo-consult-line");
  if (sku && select && [...select.options].some(option => option.value === sku)) {
    select.value = sku;
    select.dispatchEvent(new Event("change"));
  }
  focusDemoSection("demo-consult-heading");
}

function demoConsultationContext(reply, question) {
  const context = typeof reply?.context_question === "string" ? reply.context_question.trim() : "";
  return context.length <= consultationQuestionLimit ? context : question;
}

function consultationOffer(reply) {
  const offer = reply?.followup;
  if (offer && ["purchase_fields","document_fields"].includes(offer.kind) &&
      Array.isArray(offer.fields) && offer.fields.length >= 1 && offer.fields.length <= 6 &&
      offer.fields.every(field=>typeof field === "string" && field.trim() && field.length <= 48))
    return {kind:offer.kind,fields:offer.fields};
  return null;
}

function startDemoConsultation(orderId) {
  const marker = accountSession.current()?.marker || "";
  if (demoConsultationMarker !== marker) {
    demoConsultations.clear();
    demoConsultation = undefined;
    demoConsultationMarker = marker;
    try {
      const saved = JSON.parse(sessionStorage.getItem(demoConsultationKey));
      if (marker && saved?.marker === marker && saved.customer === customerId && Array.isArray(saved.orders)) {
        for (const order of saved.orders.slice(-consultationOrderLimit)) {
          if (typeof order?.id !== "string" || !Array.isArray(order.turns)) continue;
          const turns = new Map();
          for (const entry of order.turns.slice(-consultationProductLimit)) {
            if (!Array.isArray(entry)) continue;
            const [sku, turn] = entry;
            if (typeof sku !== "string" || !Array.isArray(turn?.history)) continue;
            const retained = turn.history.slice(-consultationTurnLimit);
            const history = retained.filter(record=>typeof record?.value === "string" &&
              record.value.length <= consultationQuestionLimit && typeof record.reply?.text === "string");
            const savedStart = Number.isSafeInteger(turn.firstRound) && turn.firstRound >= 0 ? turn.firstRound :
              turn.history.length < oldConsultationTurnLimit ? 1 : 0;
            const firstRound = savedStart && history.length === retained.length ?
              savedStart + turn.history.length - retained.length : 0;
            const latest = history.at(-1);
            const previous = typeof turn.previousQuestion === "string" &&
              turn.previousQuestion.length <= consultationQuestionLimit ? turn.previousQuestion :
              demoConsultationContext(latest?.reply,latest?.value);
            turns.set(sku,{
              draft:typeof turn.draft === "string" ? turn.draft.slice(0,consultationQuestionLimit) : "",
              previousQuestion:previous,
              firstRound,history
            });
          }
          demoConsultations.set(order.id,{orderId:order.id,sku:order.sku,turns});
        }
      } else if (saved) sessionStorage.removeItem(demoConsultationKey);
    } catch { /* The current view can still retain drafts in memory. */ }
  }
  if (demoConsultation?.orderId === orderId) return demoConsultation;
  const state = demoConsultations.get(orderId) || {orderId,turns:new Map()};
  state.openedAt = Date.now();
  demoConsultations.delete(orderId);
  demoConsultations.set(orderId,state);
  demoConsultation = state;
  return state;
}

function saveDemoConsultations() {
  const account = accountSession.current();
  if (!account?.marker || account.marker !== demoConsultationMarker || account.customer !== customerId ||
      !demoConsultations.size) return;
  const orders = [...demoConsultations.values()].slice(-consultationOrderLimit).map(({orderId, sku, turns}) => ({
    id:orderId,sku,
    turns:[...turns].slice(-consultationProductLimit).map(([id,{draft,previousQuestion,firstRound,history}]) =>
      [id,{draft,previousQuestion,firstRound,history}])
  }));
  while (orders.length) {
    try {
      sessionStorage.setItem(demoConsultationKey,JSON.stringify({marker:account.marker,customer:customerId,orders}));
      return;
    } catch (error) {
      if (error.name !== "QuotaExceededError") return;
      if (orders.length > 1) orders.shift();
      else if (orders[0].turns.length > 1) orders[0].turns.shift();
      else return;
    }
  }
}

window.addEventListener("pagehide",saveDemoConsultations);

function consultServiceRecordMenu(line, records, exchange) {
  const disclosure = demoNode("details","","demo-consult-records");
  disclosure.id = exchange ? "demo-consult-exchange-records" : "demo-consult-return-records";
  const label = exchange ? "换货记录" : "退货记录";
  disclosure.append(demoNode("summary",label+"（"+records.length+"）"));
  const list = demoNode("ul","","demo-consult-record-list");
  const ordered = records.toSorted((a,b) => (Date.parse(b.created) || 0) - (Date.parse(a.created) || 0));
  for (const record of ordered) {
    const row = demoNode("li");
    const button = demoButton("",() => focusDemoSection("demo-store-service-"+record.id));
    const status = localizedOrderText(demoNode("strong"),() =>
      storeServiceStatus(record,exchange) + " · " + orderQuantityLabel(line,record.quantity));
    status.id = "consult-record-status-"+record.id;
    const caption = demoNode("span",demoTime(record.created)+" · 申请编号 "+record.id,"demo-consult-record-caption");
    caption.id = "consult-record-caption-"+record.id;
    button.setAttribute("aria-label","查看此申请");
    button.setAttribute("aria-describedby",status.id+" "+caption.id);
    button.append(status,caption);
    if (record.reason) button.append(demoNode("span",record.reason,"demo-consult-record-caption"));
    button.append(demoNode("span","查看此申请","demo-consult-record-action"));
    row.append(button);
    list.append(row);
  }
  disclosure.append(list);
  return disclosure;
}

function demoConsultSection(order, returnsBySku, exchangesBySku) {
  const section = demoNode("section","","demo-consultation");
  const heading = demoNode("h3",hasAnyReceipt(order) ? "售后与咨询" : "订单咨询");
  heading.id = "demo-consult-heading";
  heading.tabIndex = -1;
  section.setAttribute("aria-labelledby",heading.id);
  section.append(heading);
  const lines = order.lines.filter(line => line.quantity > 0);
  if (!lines.length) return section;

  const state = startDemoConsultation(order.id);
  const lineLabel = demoNode("label","选择本单商品","field");
  const select = demoNode("select");
  select.id = "demo-consult-line";
  if (lines.length > 1) select.append(new Option("请选择商品规格",""));
  for (const line of lines) {
    const render = () => [line.name,describeDemoLine(line)].filter(Boolean).join(" · ");
    const option = localizedOrderText(demoNode("option"),render);
    option.value = line.sku;
    select.append(option);
  }
  select.value = lines.some(line => line.sku === state.sku) ? state.sku : lines.length === 1 ? lines[0].sku : "";
  lineLabel.append(select);
  const panel = demoNode("div","","demo-consult-panel");
  section.append(lineLabel,panel);

  let refreshReply;
  select.addEventListener("consultation-result",event => {
    if (event.detail.sku === select.value) refreshReply?.(event.detail.answered);
  });
  const paintLine = () => {
    const sku = select.value;
    const line = lines.find(entry => entry.sku === sku);
    state.sku = sku;
    panel.replaceChildren();
    refreshReply = undefined;
    if (!line) {
      panel.append(demoNode("p","选择商品后即可核对订单、使用说明和售后条件。","demo-consult-empty"));
      return;
    }
    const turn = state.turns.get(sku) || {firstRound:1,history:[]};
    state.turns.delete(sku);
    state.turns.set(sku,turn);
    const returns = returnsBySku.get(sku);
    const exchanges = exchangesBySku.get(sku);
    const selection = demoNode("div","","demo-consult-selection");
    const scope = localizedOrderText(demoNode("p","","demo-consult-scope"),() => {
      const receipt = !hasReceipt(order,line) ? "本商品尚未确认收货" :
        line.received_quantity !== undefined ? "已收货 " + orderQuantityLabel(line,line.received_quantity) : "";
      const available = returns && returns === exchanges ?
        ["可申请退换 " + orderQuantityLabel(line,returns)] :
        [returns && "可退 " + orderQuantityLabel(line,returns), exchanges && "可换 " + orderQuantityLabel(line,exchanges)];
      return [describeDemoLine(line),receipt,...available].filter(Boolean).join(" · ");
    });
    selection.append(demoNode("strong",line.name),scope);
    const services = demoNode("div","","demo-consult-actions demo-consult-services");
    const recordMenus = [];
    if (returns) services.append(demoButton("申请退货",() => focusDemoSection("demo-returns-heading",true,sku)));
    if (exchanges) services.append(demoButton("申请换货",() => focusDemoSection("demo-exchanges-heading",true,sku)));
    for (const [exchange,records] of [[false,order.returns],[true,order.exchanges]]) {
      const related = (records || []).filter(entry => entry.sku === sku);
      if (related.length > 1) recordMenus.push(consultServiceRecordMenu(line,related,exchange));
      else if (related.length === 1) {
        services.append(demoButton(exchange ? "查看换货记录" : "查看退货记录",() =>
          focusDemoSection("demo-store-service-"+related[0].id)));
      }
    }
    const progressVisit = scopedService === "receipt_progress";
    const hasIssues = order.issues?.some(record => record.sku === sku &&
      (!progressVisit || matchesOrderSku(line,orderScopeSku) && (!requestedIssueId || record.id === requestedIssueId)));
    if (!progressVisit && (hasReceipt(order,line) || order.initial_purchase))
      services.append(demoButton(hasReceipt(order,line) ? "登记收货问题" : "登记物流问题",
        () => focusDemoSection("demo-line-issue-"+sku,true)));
    if (hasIssues) services.append(demoButton("查看问题记录",() => focusDemoSection("demo-line-issue-record-"+sku)));

    const form = demoNode("form","","demo-consult-form");
    const questionLabel = demoNode("label","咨询这件商品","field");
    const question = demoNode("textarea");
    question.id = "demo-consult-question";
    question.rows = 2;
    question.maxLength = consultationQuestionLimit;
    question.required = true;
    question.placeholder = "例如：什么时候不能退货？说明书里怎么操作？";
    question.value = turn.draft || "";
    questionLabel.append(question);
    const actions = demoNode("div","","demo-consult-actions demo-consult-submit");
    const submit = demoNode("button","咨询客服","primary");
    submit.type = "submit";
    const output = demoNode("div","","demo-consult-reply");
    output.setAttribute("role","status");
    output.setAttribute("aria-atomic","true");
    const history = demoNode("details","","demo-consult-history");
    history.id = "demo-consult-history";
    const historySummary = demoNode("summary","此前咨询");
    const historyList = demoNode("ol");
    history.append(historySummary,historyList);
    const historyEntries = new Map();
    const previousTurn = demoButton("查看上一轮问答",() => {
      const item = historyEntries.get(turn.history.at(-2));
      if (!item) return;
      history.open = true;
      item.focus({preventScroll:true});
      item.scrollIntoView({block:"start"});
    });
    previousTurn.setAttribute("aria-controls",history.id);
    const historyActions = demoNode("div","","demo-consult-actions");
    historyActions.append(previousTurn);
    const replyActions = demoNode("div","","demo-consult-reply-actions");
    const continueQuestion = demoButton("继续提问",() => {
      question.focus({preventScroll:true});
      question.scrollIntoView({block:"center"});
    });
    const changeProduct = demoButton("回到商品选择",() => {
      select.focus({preventScroll:true});
      select.scrollIntoView({block:"center"});
    });
    replyActions.append(continueQuestion,changeProduct);
    const errorNotice = demoNode("p","","demo-consult-error");
    const progressNotice = demoNode("p","","demo-consult-progress");
    let displayedReply = null;
    let displayedAsPrevious = false;
    const followupActions = demoNode("div","","demo-consult-actions");
    followupActions.setAttribute("role","group");
    followupActions.setAttribute("aria-label","继续核对");
    followupActions.hidden = true;
    const prompts = demoNode("details","","demo-consult-prompts");
    const promptLabel = demoNode("summary","常见问法");
    const examples = demoNode("div","","demo-consult-examples");
    prompts.append(promptLabel,examples);
    const sync = () => {
      submit.disabled = !question.value.trim() || Boolean(turn.pending);
      submit.textContent = turn.pending ? "正在查询" : "咨询客服";
      for (const group of [examples,followupActions]) {
        for (const action of group.querySelectorAll("button")) action.disabled = Boolean(turn.pending);
      }
      turn.draft = question.value;
    };
    const appendAnswer = (container,value,reply,previous = false) => {
      const asked = demoNode("p",value,"demo-consult-asked");
      asked.prepend(demoNode("span","你的问题","demo-consult-speaker"));
      const response = demoNode("div","","demo-consult-response");
      response.append(demoNode("strong",reply.recall === "previous_answer" ? "上一轮客服原答" :
        previous ? "上次回复" : "客服回复","demo-consult-speaker"));
      container.append(asked,response);
      for (const part of reply.parts || [reply]) {
        const item = demoNode("div","","demo-consult-part");
        if (part.method === "missing" && !reply.recall) item.classList.add("demo-consult-part-missing");
        if (reply.parts?.length > 1 && part.title) item.append(demoNode("strong",part.title));
        item.append(demoNode("p",part.text));
        if (part.source) {
          const source = demoNode("p","依据 · ","demo-consult-source");
          [{source:part.source,url:part.url}, ...(part.links || [])].forEach((reference,index) => {
            if (index) source.append(" · ");
            if (typeof reference.url !== "string" || !reference.url.startsWith("https://")) {
              source.append(reference.source);
              return;
            }
            const link = demoNode("a",reference.source);
            link.href = reference.url;
            link.target = "_blank";
            link.rel = "noopener noreferrer";
            source.append(link);
          });
          item.append(source);
        }
        response.append(item);
      }
    };
    const showNotice = (notice,text) => {
      if (!text) { notice.remove(); return; }
      if (notice.textContent !== text) notice.textContent = text;
      if (notice.parentNode !== output) output.prepend(notice);
    };
    const renderReply = () => {
      const scroller = get("demo-detail-content");
      const clip = scroller.getBoundingClientRect();
      const focus = document.activeElement;
      const readingHistory = history.open && !history.hidden &&
        (history.contains(focus) || history.getBoundingClientRect().top < clip.top);
      // Hold the visible turn steady when the latest answer changes height above it.
      const anchor = readingHistory && [...historyList.children].find(item => {
        const rect = item.getBoundingClientRect();
        return rect.bottom > clip.top && rect.top < clip.bottom;
      });
      const anchorTop = anchor ? anchor.getBoundingClientRect().top : 0;
      const historyHasFocus = historyList.contains(focus);
      showNotice(progressNotice,turn.pending ? turn.progress || "正在核对这件商品的资料…" : "");
      showNotice(errorNotice,turn.error);
      const latest = turn.history.at(-1) || null;
      const previous = Boolean(latest && latest.at < state.openedAt);
      if (latest !== displayedReply || previous !== displayedAsPrevious) {
        output.querySelector(".demo-consult-asked")?.remove();
        output.querySelector(".demo-consult-response")?.remove();
        if (latest) appendAnswer(output,latest.value,latest.reply,previous);
        const offer = consultationOffer(latest?.reply);
        followupActions.replaceChildren();
        followupActions.hidden = !offer;
        if (offer) {
          for (const field of [...offer.fields,"查看全部"]) {
            followupActions.append(demoButton(field,()=>askSuggestedQuestion(field)));
          }
        }
        displayedReply = latest;
        displayedAsPrevious = previous;
      }
      history.hidden = turn.history.length < 2;
      const reply = latest?.reply;
      replyActions.hidden = !reply;
      changeProduct.hidden = reply?.method !== "scope" || lines.length < 2;
      historyActions.hidden = history.hidden || !(reply?.method === "missing" ||
        (reply?.parts?.length && reply.parts.every(part => part.method === "missing")));
      historyList.start = turn.firstRound || 1;
      const summary = turn.firstRound === 0 ? "保留的咨询记录" : "此前咨询";
      if (historySummary.textContent !== summary) historySummary.textContent = summary;
      const earlier = turn.history.slice(0,-1);
      for (const [record,item] of historyEntries) {
        if (earlier.includes(record)) continue;
        item.remove();
        historyEntries.delete(record);
      }
      for (const record of earlier) {
        if (historyEntries.has(record)) continue;
        const item = demoNode("li");
        item.tabIndex = -1;
        appendAnswer(item,record.value,record.reply);
        historyList.append(item);
        historyEntries.set(record,item);
      }
      if (historyHasFocus && !focus.isConnected) historySummary.focus({preventScroll:true});
      if (anchor && anchor.isConnected) scroller.scrollTop += anchor.getBoundingClientRect().top - anchorTop;
      return readingHistory;
    };
    refreshReply = answered => {
      const draft = turn.draft || "";
      if (question.value !== draft) question.value = draft;
      const readingHistory = renderReply();
      sync();
      const scroller = get("demo-detail-content");
      if (answered && !readingHistory && document.activeElement !== question && output.offsetHeight &&
          output.getBoundingClientRect().bottom > scroller.getBoundingClientRect().bottom - 12) {
        output.scrollIntoView({block:"start"});
      }
    };
    question.oninput = sync;
    question.onchange = saveDemoConsultations;
    question.onkeydown = event => {
      if (event.key !== "Enter" || (!event.ctrlKey && !event.metaKey) || event.isComposing) return;
      event.preventDefault();
      if (!submit.disabled) form.requestSubmit();
    };
    const ask = async value => {
      if (turn.pending || !token) return;
      const credential = token;
      const version = sessionVersion;
      const current = () => sessionVersion === version && token === credential &&
        demoConsultations.get(order.id) === state;
      const redraw = (answered = false) => {
        if (current() && demoConsultation === state && get("demo-order-detail").open) {
          get("demo-consult-line")?.dispatchEvent(new CustomEvent("consultation-result",{detail:{sku,answered}}));
        }
      };
      turn.pending = true;
      turn.progress = "";
      turn.error = "";
      renderReply();
      sync();
      let answered = false;
      try {
        const body = {order_id:order.id,sku,question:value};
        if (turn.previousQuestion) body.previous_question = turn.previousQuestion;
        if (turn.history.length) {
          body.history_start = turn.firstRound;
          body.history = turn.history.map(record=>{
            const offer = consultationOffer(record.reply);
            return {question:record.value,context_question:demoConsultationContext(record.reply,record.value),
              ...(offer && {followup:offer})};
          });
        }
        let reply = await requestDemoConsultation(body,credential,current,() => {
          turn.progress = "正在加载商品模型，就绪后会继续核对这条问题。";
          redraw();
        });
        if (!current() || !reply) return;
        if (reply.recall === "previous_answer") {
          const prior = turn.history.at(-1)?.reply;
          if (prior) {
            // Replay the local answer as it appeared, without making it new consultation evidence.
            reply = {recall:reply.recall,text:prior.text,parts:prior.parts || [prior]};
          }
        }
        turn.history.push({value,reply,at:Date.now()});
        if (turn.history.length > consultationTurnLimit) {
          turn.history.shift();
          if (turn.firstRound > 0) turn.firstRound += 1;
        }
        const context = demoConsultationContext(reply,value);
        if (context) turn.previousQuestion = context;
        if (turn.draft?.trim() === value) turn.draft = "";
        answered = true;
        saveDemoConsultations();
      } catch (error) {
        if (current()) turn.error = error.status ? error.message : "暂时无法核对商品资料，请重试。";
      } finally {
        turn.pending = false;
        redraw(answered);
      }
    };
    form.onsubmit = event => {
      event.preventDefault();
      const value = question.value.trim();
      if (value) void ask(value);
    };
    const askSuggestedQuestion = value => {
      question.value = value;
      prompts.open = false;
      sync();
      void ask(value);
    };
    actions.append(submit);
    for (const example of ["核对成交规格","什么时候不能退货？","还能退换几件？","结合订单总结商品说明"]) {
      examples.append(demoButton(example,() => askSuggestedQuestion(example)));
    }
    const controls = demoNode("div","","demo-consult-controls");
    controls.append(prompts,actions);
    form.append(questionLabel,controls,output,followupActions,replyActions,historyActions,history);
    panel.append(selection,...recordMenus,form);
    if (services.childElementCount) panel.append(services);
    sync();
    renderReply();
  };
  select.onchange = () => {
    paintLine();
    saveDemoConsultations();
  };
  paintLine();
  return section;
}

function paintDemoDetail(order, updated = false) {
  const content = get("demo-detail-content");
  demoDetailPaintVersion += 1;
  const activityTimes = [
    order.created,order.delivery_updated_at,...order.timeline.map(step=>step.at),
    ...(order.shipment_units || []).flatMap(unit=>(unit.events || []).map(event=>event.recorded_at || event.at)),
    ...[...(order.returns || []),...(order.exchanges || []),...(order.issues || [])]
      .map(record=>record.updated_at || record.events?.at(-1)?.at || record.created),
  ];
  demoDetailEventTime = Math.max(0,...activityTimes.map(value=>Date.parse(value)).filter(Number.isFinite));
  demoDetailServiceRevisions = new Map([...(order.returns || []),...(order.exchanges || [])]
    .map(record=>[record.id,record.revision]));
  demoDetailShipmentRevisions = new Map((order.shipment_units || []).map(unit=>[unit.id,unit.revision]));
  get("demo-detail-update").hidden = true;
  const activePane = content.querySelector("[role=tabpanel]:not([hidden])")?.id;
  const overview = demoNode("div","","order-detail-overview");
  overview.dataset.stage = order.stage;
  const identity = demoNode("div","","order-identity");
  const placed = demoNode("time",demoTime(order.created));
  if (order.created) placed.dateTime = order.created;
  identity.append(demoNode("strong",order.id),placed);
  const orderMeta = demoNode("div","","order-overview-meta");
  orderMeta.append(demoNode("span",order.status,"order-state"),demoNode("strong",demoTotal(order.total_cents),"order-amount"));
  overview.append(identity,orderMeta);
  const goods = demoNode("section","","order-detail-goods");
  const goodsHeading = demoNode("h3","订单商品");
  goodsHeading.id = "demo-goods-heading";
  goodsHeading.tabIndex = -1;
  const itemList = demoNode("ul","","detail-items");
  const returnable = demoServiceableLines(order,"return");
  const exchangeable = demoServiceableLines(order,"exchange");
  const returnsBySku = new Map(returnable.map(line => [line.sku,line.remaining]));
  const exchangesBySku = new Map(exchangeable.map(line => [line.sku,line.remaining]));
  const orderUnits=order.lines.reduce((n,line)=>n+line.quantity,0);
  const issueList = demoNode("section","","order-product-issues");
  const issueHeading = demoNode("h3","商品问题");
  issueHeading.id = "demo-product-issues-heading";
  issueHeading.tabIndex = -1;
  issueList.append(issueHeading);
  const requestedSkus = new Set([...(order.returns || []),...(order.exchanges || [])].map(record=>record.sku));
  for (const line of order.lines) {
    const item = demoNode("li");
    item.dataset.lineSku = line.sku;
    const summary = demoNode("div","","order-line-summary");
    summary.append(demoNode("p",demoLineAmount(line)));
    if (line.placed_quantity) summary.append(localizedOrderText(demoNode("p"),()=>
      "已取消 " + orderQuantityLabel(line,line.placed_quantity-line.quantity)));
    if (requestedSkus.has(line.sku)) {
      const remaining=Math.max(returnsBySku.get(line.sku) || 0,exchangesBySku.get(line.sku) || 0);
      const activeExchange=order.exchanges?.some(record=>record.sku===line.sku &&
        (record.reserved_quantity>0 || record.status==="submitted"));
      summary.append(localizedOrderText(demoNode("p","","return-balance"),() =>
        remaining ? "还可申请 " + orderQuantityLabel(line,remaining) :
          order.initial_purchase ? "查看本商品的售后条件或申请记录" : activeExchange ? "已全部提交售后申请" : "已全部申请退货"));
    }
    const spec = demoLineText(line);
    if (line.sku) {
      const actions = demoNode("div","","order-line-actions");
      const catalogueSku = order.initial_purchase ? line.catalogue_sku : line.sku;
      if (catalogueSku) {
        const product = demoNode("a","查看原规格","order-product-link");
        product.href = "/#product/" + encodeURIComponent(catalogueSku);
        product.target = "_blank";
        product.rel = "noopener";
        product.setAttribute("aria-label","查看" + line.name + "的原规格（新标签页）");
        actions.append(product);
      }
      spec.id = "demo-detail-spec-" + line.sku;
      if (line.quantity > 0) {
        const consult = demoButton("咨询这件",() => focusDemoConsult(line.sku),"order-line-return");
        consult.setAttribute("aria-describedby",spec.id);
        actions.append(consult);
      }
      if (returnsBySku.has(line.sku)) {
        const apply = demoButton("退货这件",() => focusDemoSection("demo-returns-heading",true,line.sku),"order-line-return");
        apply.setAttribute("aria-describedby",spec.id);
        actions.append(apply);
      }
      if (exchangesBySku.has(line.sku)) {
        const exchange = demoButton("换货这件",() => focusDemoSection("demo-exchanges-heading",true,line.sku),"order-line-return");
        exchange.setAttribute("aria-describedby",spec.id);
        actions.append(exchange);
      }
      summary.append(actions);
      if (!order.initial_purchase && order.stage==="pending" && line.quantity && orderUnits>1)
        summary.append(cancelLineForm(order,line,Math.min(line.quantity,orderUnits-1)));
    }
    item.append(demoNode("strong",line.name),spec,summary);
    if (line.purchase_facts && Object.keys(line.purchase_facts).length) {
      const snapshot = demoNode("details","","order-purchase-facts");
      snapshot.id = "demo-purchase-facts-"+line.sku;
      const fields = demoNode("dl");
      for (const [key,value] of Object.entries(line.purchase_facts))
        fields.append(demoNode("dt",key),demoNode("dd",value));
      snapshot.append(demoNode("summary","查看成交资料"),fields);
      item.append(snapshot);
    }
    if (hasReceipt(order,line) || order.initial_purchase || (scopedService==="receipt_progress" && orderScopeSku===line.sku) || order.issues?.some(record=>record.sku===line.sku)) {
      const issue = orderLineIssues(order,line);
      if (issue.childElementCount) {
        const wrapper = demoNode("div","","order-issue-line");
        wrapper.dataset.lineSku = line.sku;
        if (!issue.querySelector("h4")) wrapper.append(demoNode("h4",line.name));
        wrapper.append(issue);
        issueList.append(wrapper);
      }
    }
    itemList.append(item);
  }
  goods.append(goodsHeading,itemList);
  const shipping = demoNode("section","","order-detail-shipping");
  const heading = demoNode("h3","配送进度");
  heading.id = "demo-shipping-heading";
  heading.tabIndex = -1;
  const shippingStatus = demoNode("div","","order-shipping-status");
  shippingStatus.append(demoNode("strong",order.status));
  if (order.shipment?.carrier) shippingStatus.append(demoNode("span",order.shipment.carrier));
  const tracking = order.shipment?.tracking || order.tracking;
  if (tracking && (order.shipment?.tracking || !order.parcels?.length)) {
    const number = demoNode("p","运单号 " + tracking,"order-tracking");
    shippingStatus.append(number);
  }
  const timeline = demoNode("ol","","order-timeline");
  for (const event of order.timeline) {
    const step = demoNode("li");
    const at = demoNode(event.at ? "time" : "span",demoTime(event.at));
    if (event.at) at.dateTime = event.at;
    step.append(demoNode("strong",event.label),at);
    if (event.tracking) {
      const waybill = [event.carrier,"运单 " + event.tracking].filter(Boolean).join(" · ");
      step.append(demoNode("p",waybill,"order-timeline-note"));
    }
    if (event.note) step.append(demoNode("p",event.note,"order-timeline-note"));
    timeline.append(step);
  }
  shipping.append(heading,shippingStatus,timeline);
  if (order.parcels?.length || order.shipment_units?.length) {
    const packages = demoNode("ul","","order-package-list");
    const directions = {outbound:"发货包裹",return:"退回包裹",replacement:"换发包裹"};
    const units = order.shipment_units || [];
    for (const parcel of order.parcels || []) {
      const unit = units.find(entry=>entry.id===parcel.id);
      const goods = parcel.items.map(item => {
        const line = order.lines.find(line=>line.sku===item.line_id);
        return line ? line.name+" × "+item.quantity : "";
      }).filter(Boolean);
      const node = demoNode("li");
      node.append(demoNode("strong",(directions[parcel.direction] || "包裹") + " " + (unit?.tracking || parcel.tracking)),
        demoNode("p",goods.join("、")));
      const latest = parcel.events.at(-1);
      if (latest) node.append(demoNode("p",(latest.recorded_at ? demoTime(latest.recorded_at) : latest.date) + " · " + latest.status));
      if (unit) appendShipmentUnit(node,order,unit);
      packages.append(node);
    }
    for (const unit of units.filter(entry=>entry.scope === "order")) {
      const node = demoNode("li");
      node.append(demoNode("strong","整单配送" + (unit.tracking ? " · 运单 " + unit.tracking : "")));
      appendShipmentUnit(node,order,unit);
      packages.append(node);
    }
    shipping.append(packages);
  }
  if (order.delivery || order.delivery_choices?.length) shipping.append(demoDeliverySection(order));
  if (!order.shipment_units?.length && order.stage === "out_for_delivery" && (!order.initial_purchase || order.shipment?.managed)) {
    const advance = demoButton("确认收货",() => updateDemoDetail("/advance",{order_id:order.id,action:"receive"},
      advance,"正在确认收货…","已确认收货。"),"primary");
    const actions = demoNode("div","","checkout-actions");
    actions.append(advance);
    shipping.append(actions);
  }
  const nav = get("demo-detail-nav");
  const panes = [];
  const addPane = (key,label,children) => {
    const pane = demoNode("div","","order-detail-pane");
    pane.id = "order-pane-"+key;
    pane.setAttribute("role","tabpanel");
    pane.setAttribute("aria-labelledby","order-tab-"+key);
    pane.tabIndex = 0;
    pane.append(...children);
    panes.push({key,label,pane});
  };
  const recovery = demoNode("section");
  recovery.id = "demo-service-recovery";
  recovery.setAttribute("aria-label","待确认的售后提交");
  const orderRecovery = demoNode("section");
  orderRecovery.id = "demo-purchase-recovery";
  orderRecovery.setAttribute("aria-label","待确认的订单操作");
  if (order.lines.some(line=>line.quantity>0))
    addPane("consult","商品咨询",[demoConsultSection(order,returnsBySku,exchangesBySku)]);
  addPane("order","订单与物流",[orderRecovery,goods,shipping]);
  const service = [];
  if (hasAnyReceipt(order)) {
    service.push(demoReturnSection(order,returnable),demoReturnSection(order,exchangeable,"exchange"));
  } else demoAfterSalesDrafts.delete(order.id);
  if (issueList.childElementCount > 1) service.push(issueList);
  const unbound = order.issues?.filter(issue=>!issue.sku);
  if (unbound?.length) {
    const heading = demoNode("h3","整单工单");
    heading.id = "order-wide-issues";
    heading.tabIndex = -1;
    const notes = demoNode("section","","order-wide-issues");
    notes.append(heading);
    for (const issue of unbound) {
      const record = demoNode("p",issue.id+" · "+(storeIssueStates[issue.status] || "待核对")+" · "+issue.summary);
      record.id = "demo-issue-"+issue.id;
      record.tabIndex = -1;
      notes.append(record);
    }
    service.push(notes);
  }
  if (service.length || Object.values(readDemoServiceSubmissions().submissions)
    .some(item=>item.body.order_id===order.id && !["/cancel-line","/advance"].includes(item.path))) {
    const shortcuts = demoNode("nav","","order-service-nav");
    shortcuts.setAttribute("aria-label","售后办理项目");
    for (const section of service) {
      const sectionHeading = section.querySelector("h3");
      shortcuts.append(demoButton(sectionHeading.textContent,() => focusDemoSection(sectionHeading.id)));
    }
    addPane("service","售后办理", service.length > 1 ? [recovery,shortcuts,...service] : [recovery,...service]);
  }
  content.replaceChildren(overview,...panes.map(({pane})=>pane));
  paintDemoServiceRecovery(order.id,order);
  nav.replaceChildren(...panes.map(({key,label,pane}) => {
    const tab = demoButton(label,() => {
      showOrderDetailTab(pane.id);
      content.scrollTop = 0;
    });
    tab.id = "order-tab-"+key;
    tab.setAttribute("role","tab");
    tab.setAttribute("aria-controls",pane.id);
    return tab;
  }));
  nav.onkeydown = event => {
    const tabs = Array.from(nav.querySelectorAll("[role=tab]"));
    const index = tabs.indexOf(event.target);
    if (index < 0 || !["ArrowLeft","ArrowRight","Home","End"].includes(event.key)) return;
    const next = event.key === "Home" ? tabs[0] : event.key === "End" ? tabs.at(-1) :
      tabs[(index + (event.key === "ArrowLeft" ? tabs.length - 1 : 1)) % tabs.length];
    event.preventDefault();
    next.click();
    next.focus();
  };
  showOrderDetailTab(panes.some(({pane})=>pane.id===activePane) ? activePane : "order-pane-order");
  nav.hidden = false;
  if (updated) {
    focusDemoSection(heading.id);
    demoMotion(timeline.lastElementChild,"event");
  }
}

async function openDemoDetail(id, target = "", opener, {pane, openForm = true} = {}) {
  if (!token) return;
  const dialog = get("demo-order-detail");
  const status = get("demo-detail-status");
  const update = get("demo-detail-update");
  update.hidden = true;
  update.disabled = false;
  const credential = token;
  const version = sessionVersion;
  const request = ++demoDetailRequest;
  demoDetailId = id;
  demoDetailEventTime = 0;
  if (!dialog.open) {
    demoDetailOpener = opener;
    demoDetailRecord = undefined;
  }
  const visible = () => request === demoDetailRequest && version === sessionVersion && dialog.open;
  const content = get("demo-detail-content");
  content.replaceChildren();
  content.scrollTop = 0;
  get("demo-detail-nav").hidden = true;
  status.textContent = "正在读取订单详情…";
  if (!dialog.open) dialog.showModal();
  else get("close-demo-detail").focus({preventScroll:true});
  keepDemoOrderLookup();
  try {
    const {order} = await demoOrderRequest("/detail?" + new URLSearchParams({id}),null,credential);
    if (!visible()) return;
    status.textContent = "";
    paintDemoDetail(order);
    const line = order.lines.find(line=>matchesOrderSku(line,orderScopeSku));
    if (target === "demo-consult-heading" && openForm) focusDemoConsult(line?.sku);
    else if (target && get(target)) focusDemoSection(target,openForm,line?.sku);
    else if (["order-pane-consult","order-pane-order","order-pane-service"].includes(pane) && get(pane)) {
      showOrderDetailTab(pane);
      get(pane).focus({preventScroll:true});
      content.scrollTop = 0;
    }
    keepDemoOrderLookup();
  } catch (error) {
    if (visible()) {
      status.textContent = error.status ? error.message : "暂时无法读取订单详情。";
      if (!error.status || error.status >= 500) {
        const retry = demoButton("重新读取订单详情",() => openDemoDetail(id,target,opener,{pane,openForm}),"primary");
        content.append(retry);
        retry.focus({preventScroll:true});
      }
    }
  }
}

async function refreshOpenDemoDetail({automatic = false} = {}) {
  const dialog = get("demo-order-detail");
  const update = get("demo-detail-update");
  if (!dialog.open || !token || !demoDetailId || demoOrderBusy || update.disabled) return;
  const id = demoDetailId;
  const credential = token;
  const version = sessionVersion;
  const request = demoDetailRequest;
  const paintVersion = demoDetailPaintVersion;
  const content = get("demo-detail-content");
  const status = get("demo-detail-status");
  const startingFocus = document.activeElement;
  const visible = () => request === demoDetailRequest && version === sessionVersion && dialog.open;
  let editedWhileWaiting = false;
  const markEdited = () => { editedWhileWaiting = true; };
  content.addEventListener("input",markEdited,{once:true});
  update.disabled = true;
  if (!automatic) status.textContent = "正在核对最新订单进度…";
  try {
    const {order} = await demoOrderRequest("/detail?" + new URLSearchParams({id}),null,credential);
    if (!visible() || paintVersion !== demoDetailPaintVersion || demoOrderBusy) return;
    if (automatic && !demoServiceViewIdle()) return;
    const focused = document.activeElement;
    if (editedWhileWaiting ||
        (focused !== startingFocus && content.contains(focused) && focused.closest("form"))) {
      status.textContent = "当前操作已保留。请完成后再查看最新进度。";
      return;
    }
    const openDisclosures = [...content.querySelectorAll("details[open][id]")].map(details=>details.id);
    const focusId = content.contains(focused) ? focused.id : "";
    const scrollTop = content.scrollTop;
    const claim = demoDetailRecord ? get(demoDetailRecord) : null;
    const claimTop = claim?.getBoundingClientRect().top;
    const bounds = content.getBoundingClientRect();
    const claimOnScreen = claim && claim.getClientRects().length && claimTop >= bounds.top - 1 && claimTop < bounds.bottom;
    paintDemoDetail(order);
    for (const key of openDisclosures) {
      const details = get(key);
      if (details) details.open = true;
    }
    content.scrollTop = scrollTop;
    const refreshedClaim = claimOnScreen ? get(demoDetailRecord) : null;
    if (refreshedClaim?.getClientRects().length)
      content.scrollTop += refreshedClaim.getBoundingClientRect().top - claimTop;
    const selectedTab = get("demo-detail-nav").querySelector('[aria-selected="true"]');
    const replacement = focusId && get(focusId);
    if (replacement) replacement.focus({preventScroll:true});
    else if (focused === update || !dialog.contains(document.activeElement)) selectedTab?.focus({preventScroll:true});
    exposeDemoDetailUpdates();
    status.textContent = automatic ? "已同步最新售后进度。" : "订单进度已更新。";
  } catch (error) {
    if (!visible() || paintVersion !== demoDetailPaintVersion || demoOrderBusy) return;
    if ([401,403,404].includes(error.status)) {
      content.replaceChildren();
      get("demo-detail-nav").hidden = true;
      update.hidden = true;
      status.textContent = error.message;
    } else {
      status.textContent = "暂时无法更新订单详情，仍显示上次内容。可以重试。";
      update.hidden = false;
    }
  } finally {
    content.removeEventListener("input",markEdited);
    if (visible()) update.disabled = false;
  }
}

function cancelLineForm(order,line,maximum) {
  const box=demoNode("details","","cancel-line");
  box.id="demo-cancel-line-"+line.sku;
  box.append(demoNode("summary","取消此商品"));
  const form=demoNode("form");
  const label=demoNode("label","取消数量");
  const input=demoNode("input");
  input.type="number";
  input.inputMode="numeric";
  input.min="1";
  input.max=String(maximum);
  input.required=true;
  const fromConsult=consultedLineQuantity("cancel_line",line.sku);
  input.value = fromConsult!==null && fromConsult<=maximum ? String(fromConsult) : consultedLine("cancel_line",line.sku) ? "" : "1";
  label.append(input);
  const preview=demoNode("p","","cancel-line-preview");
  preview.setAttribute("aria-live","polite");
  const confirm=demoNode("button","确认取消所选数量","primary");
  confirm.type="submit";
  const update=()=>{
    confirm.disabled=!input.validity.valid;
    localizedOrderText(preview,()=>{
      const count=input.valueAsNumber;
      if (!input.validity.valid) return (fromConsult!==null && fromConsult>maximum
        ? "咨询中填写的是 " + orderQuantityLabel(line,fromConsult) + "。" : "") + "可取消数量为 1 至 " + maximum + "。";
      const left=line.quantity-count;
      return "本次取消 " + orderQuantityLabel(line,count) + (left ? "，此规格保留 " +
        orderQuantityLabel(line,left) : "，订单中继续保留其他商品。");
    });
  };
  input.oninput=update;
  let last;
  form.onsubmit=event=>{
    event.preventDefault();
    if (confirm.disabled || demoOrderBusy) return;
    const quantity=input.valueAsNumber;
    if (last?.quantity!==quantity) last={quantity,request:crypto.randomUUID()};
    void updateDemoDetail("/cancel-line",{order_id:order.id,sku:line.sku,expected:line.quantity,...last},
      confirm,"正在更新商品数量…","所选数量已取消。");
  };
  form.append(label,preview,confirm,demoInlineStatus());
  box.append(form);
  update();
  return box;
}

function orderSearchText(value) {
  return value.normalize("NFKC").toLowerCase();
}

const orderSizePattern = /\d+(?:\.\d+)?(?:\s*[-~–—至]\s*\d+(?:\.\d+)?)?/.source;
const orderSearchPattern = new RegExp(String.raw`(?:^|\s)(?:尺码\s*(${orderSizePattern})(?:\s*码)?|(${orderSizePattern})\s*码|(\S+))(?=\s|$)`, "g");

function normalizeOrderSize(value) {
  return orderSearchText(value).replace(/\s/g, "").replace(/码$/, "").replace(/[~–—至]/g, "-");
}

function orderLineMatches(line, terms) {
  const text = orderSearchText([line.name, describeDemoAttributes(line),
    ...Object.values(line.attributes || {})].join(" "));
  const skus = [line.sku,line.catalogue_sku,line.product_id].filter(Boolean).map(orderSearchText);
  const size = normalizeOrderSize(line.attributes?.["尺码"] || "");
  return terms.every(({word, sizeQuery}) => {
    if (sizeQuery) return size === sizeQuery;
    if (skus.includes(word)) return true;
    if (/^\d+$/.test(word)) return (text.match(/\d+/g) || []).includes(word);
    return text.includes(word);
  });
}

function paintDemoOrders() {
  paintOrderActions();
  const list = get("demo-shop-order-list");
  const query = orderSearchText(get("order-query").value).trim();
  const terms = Array.from(query.matchAll(orderSearchPattern), ([, afterLabel, beforeLabel, word]) =>
    ({word, sizeQuery: normalizeOrderSize(afterLabel || beforeLabel || "")}));
  const progress = scopedService === "receipt_progress";
  const scoped = orderScopeSku ? demoOrderRows.filter(order => order.lines.some(line => matchesOrderSku(line,orderScopeSku)) &&
    (!progress || !requestedIssueId || order.issues?.some(issue => issue.id === requestedIssueId && order.lines.some(line=>line.sku===issue.sku && matchesOrderSku(line,orderScopeSku))))) : demoOrderRows;
  const focus = orderScopeSku && scoped[0]?.lines.find(line => matchesOrderSku(line,orderScopeSku));
  const scope = get("order-product-scope");
  scope.hidden = !orderScopeSku;
  localizedOrderText(scope,() => orderScopeSku ? focus ?
    [progress ? "查询商品问题" : "所选规格",focus.name,describeDemoAttributes(focus),progress && requestedIssueId].filter(Boolean).join(" · ") :
    progress && requestedIssueId ? "查询工单 · "+requestedIssueId : "正在查看咨询时所选规格的订单" : "");
  const matchedLines = new Map();
  const matching = query ? scoped.filter(order => {
    const lines = order.lines.filter(line => orderLineMatches(line, terms));
    if (lines.length) matchedLines.set(order, lines);
    return lines.length || orderSearchText(order.id).includes(query);
  }) : scoped;
  const stage = get("order-stage").value;
  for (const option of get("order-stage").options) {
    option.dataset.label ||= option.textContent;
    const count = option.value ? matching.filter(order => order.stage === option.value).length : matching.length;
    option.textContent = option.dataset.label + "（" + count + "）";
    option.disabled = Boolean(option.value && option.value !== stage && !count);
  }
  const visible = matching.filter(order => !stage || order.stage === stage);
  get("order-filters").hidden = !demoOrderRows.length;
  get("order-result-bar").hidden = !demoOrderRows.length && !orderScopeSku;
  get("order-result-count").textContent = visible.length ? `共 ${visible.length} 笔订单` :
    progress && requestedIssueId && !scoped.length ? "当前账号下未找到这件商品对应的工单。" : "没有符合条件的订单。";
  const clear = get("clear-order-filters");
  clear.hidden = !query && !stage && !orderScopeSku;
  clear.textContent = orderScopeSku ? "查看全部订单" : "清除筛选";
  list.replaceChildren();
  if (!demoOrderRows.length) {
    const empty = demoNode("div","","order-empty");
    const shop = demoNode("a","逛商品");
    shop.href = "/";
    empty.append(demoNode("p","还没有商城订单。"),shop);
    list.append(empty);
  }
  for (const order of visible) {
    const article = demoNode("article","","demo-order");
    article.dataset.orderId = order.id;
    article.dataset.stage = order.stage;
    const header = demoNode("header","","order-card-top");
    const identity = demoNode("div","","order-identity");
    const placed = demoNode("time",demoTime(order.created));
    if (order.created) placed.dateTime = order.created;
    identity.append(demoNode("h3",order.id),placed);
    header.append(identity,demoNode("span",order.status,"order-state"));
    const items = demoNode("ul","","order-card-lines");
    const scopedLines = order.lines.filter(line => matchesOrderSku(line,orderScopeSku));
    const preview = new Set([...scopedLines, ...(matchedLines.get(order) || []), ...order.lines]);
    for (const line of [...preview].slice(0,2)) {
      const entry = demoNode("li");
      entry.append(demoNode("strong",line.name),demoLineText(line));
      items.append(entry);
    }
    article.append(header,items);
    if (order.lines.length > 2) article.append(demoNode("p",`另有 ${order.lines.length - 2} 个商品规格`,"order-extra-lines"));
    const actions = demoNode("div","","checkout-actions");
    if (progress) {
      const view = demoButton("查看已登记的问题",event=>
        openDemoDetail(order.id,"demo-line-issue-record-"+(scopedLines[0]?.sku || orderScopeSku),event.currentTarget),"primary");
      view.classList.add("open-demo-issues");
      actions.append(view);
    }
    const detail = demoButton("查看详情",event => openDemoDetail(order.id,"",event.currentTarget));
    detail.classList.add("open-demo-detail");
    actions.append(detail);
    const received = hasAnyReceipt(order);
    if (order.lines.some(line=>line.quantity>0)) {
      const consult = demoButton(received ? "售后与咨询" : "订单咨询",event =>
        openDemoDetail(order.id,"demo-consult-heading",event.currentTarget),progress || scopedService ? "" : "primary");
      consult.classList.add("open-demo-consult");
      consult.setAttribute("aria-haspopup","dialog");
      actions.prepend(consult);
    }
    if (received) {
      if (issueVisit && scopedLines.some(line=>line.quantity>0 && hasReceipt(order,line))) {
        const report = demoButton("登记"+(storeIssueNames[issueVisit.service] || "商品问题"),event=>
          openDemoDetail(order.id,"demo-line-issue-"+scopedLines[0].sku,event.currentTarget),"primary");
        actions.append(report);
      }
      const service = demoButton("退货服务",event => openDemoDetail(order.id,"demo-returns-heading",event.currentTarget),
        scopedService === "return" ? "primary" : "");
      service.classList.add("open-demo-return");
      const exchange = demoButton("换货服务",event=>openDemoDetail(order.id,"demo-exchanges-heading",event.currentTarget),
        scopedService === "exchange" ? "primary" : "");
      exchange.classList.add("open-demo-exchange");
      actions.append(service,exchange);
    }
    if (!order.initial_purchase && order.stage === "pending") {
      if (scopedService === "cancel_line" && order.lines.some(line=>line.sku===orderScopeSku && line.quantity>0)
          && order.lines.reduce((total,line)=>total+line.quantity,0)>1) {
        const partial=demoButton("取消这件商品的部分数量",event=>
          openDemoDetail(order.id,"demo-cancel-line-"+orderScopeSku,event.currentTarget),"primary");
        actions.append(partial);
      }
      const cancel = demoButton("取消整单",() => {
        const scope=demoNode("div","","cancel-order-scope");
        scope.append(demoNode("strong","将取消以下全部商品"));
        for (const line of order.lines.filter(line=>line.quantity>0))
          scope.append(localizedOrderText(demoNode("p"),()=>line.name+" · "+describeDemoLine(line)));
        const confirm = demoButton("确认取消整单",async () => {
          if (demoOrderBusy || !token) return;
          const credential = token;
          const version = sessionVersion;
          const current = () => version === sessionVersion && credential === token;
          const focusOrder = () => (list.querySelector(`[data-order-id="${CSS.escape(order.id)}"] .open-demo-detail`) || get("order-result-count")).focus();
          demoOrderBusy = true;
          confirm.disabled = true;
          setShopOrderStatus("正在取消订单…");
          try {
            try {
              await demoOrderRequest("/cancel",{order_id:order.id},credential);
            } catch (error) {
              if (!current()) return;
              if (error.status && error.status < 500) {
                if (error.status === 409 && await refreshDemoOrders() && current()) focusOrder();
                throw error;
              }
              setShopOrderStatus("正在核对取消结果…");
              const recovered = await recoverDemoOrderUpdate(order.id,credential,current,entry=>entry.stage==="cancelled");
              if (!recovered) {
                if (current()) setShopOrderStatus("暂时无法确认取消结果，可在这里重试。");
                return;
              }
            }
            if (!current()) return;
            setShopOrderStatus("订单已取消，可售件数已恢复。");
            await refreshDemoOrders();
            if (current()) focusOrder();
          } catch (error) {
            if (current()) setShopOrderStatus(error.status ? error.message : "暂时无法确认取消结果，可在这里重试。");
          } finally {
            if (version === sessionVersion) demoOrderBusy = false;
            confirm.disabled = false;
          }
        },"primary");
        actions.replaceChildren(scope,confirm,demoButton("保留订单",()=>{actions.replaceChildren(detail,cancel); cancel.focus();}));
        confirm.focus();
      });
      actions.append(cancel);
    }
    const footer = demoNode("footer","","order-card-footer");
    footer.append(demoNode("strong",demoTotal(order.total_cents),"order-amount"),actions);
    article.append(footer);
    list.append(article);
  }
}
get("close-demo-detail").onclick = () => get("demo-order-detail").close();
get("demo-detail-update").onclick = () => void refreshOpenDemoDetail();
get("demo-order-detail").addEventListener("close",() => {
  if (get("demo-order-detail").open) return;
  keepDemoOrderLookup();
  demoDetailRequest += 1;
  saveDemoConsultations();
  demoConsultation = undefined;
  get("demo-detail-content").replaceChildren();
  get("demo-detail-nav").hidden = true;
  get("demo-detail-status").textContent = "";
  get("demo-detail-update").hidden = true;
  if (demoDetailId && token) {
    const opener = demoDetailOpener?.isConnected && demoDetailOpener.getClientRects().length ? demoDetailOpener : null;
    const task = demoDetailOpener?.closest("[data-task-id]")?.dataset.taskId;
    const notice = demoDetailOpener?.closest("[data-notification-id]")?.dataset.notificationId;
    const activity = task ? get("order-actions-list").querySelector(`[data-task-id="${CSS.escape(task)}"] button`) :
      notice ? get("order-news-list").querySelector(`[data-notification-id="${CSS.escape(notice)}"] button`) : null;
    const controls = get("demo-shop-order-list").querySelector(`[data-order-id="${CSS.escape(demoDetailId)}"]`);
    const matching = [".open-demo-consult",".open-demo-return",".open-demo-exchange",".open-demo-issues"]
      .map(selector=>demoDetailOpener?.matches(selector) && controls?.querySelector(selector)).find(Boolean);
    (opener || activity || matching || controls?.querySelector(".open-demo-detail") || get("order-result-count")).focus();
  }
  demoDetailId = undefined;
  demoDetailOpener = undefined;
  demoDetailRecord = undefined;
});
window.addEventListener("pagehide",() => {
  saveDemoConsultations();
  keepDemoOrderLookup();
});
document.addEventListener("visibilitychange",() => { if (document.hidden) saveDemoConsultations(); });
get("order-query").oninput = get("order-stage").onchange = () => {
  keepDemoOrderLookup();
  paintDemoOrders();
};
get("clear-order-filters").onclick = () => {
  const search = get("order-query");
  search.value = get("order-stage").value = "";
  if (orderScopeSku) {
    keepDemoOrderLookup(true);
    orderScopeSku = "";
    scopedService = "";
    const url = new URL(location.href);
    url.searchParams.delete("sku");
    url.searchParams.delete("quantity");
    url.searchParams.delete("service");
    url.searchParams.delete("issue");
    consultReturn.hidden = true;
    if (url.hash.startsWith("#consult-")) url.hash = "";
    history.replaceState(history.state,"",url);
  }
  keepDemoOrderLookup();
  paintDemoOrders();
  (demoOrderRows.length ? search : get("refresh-demo-orders")).focus();
};
function showDeliveryChoices(sites, request) {
  const options = get("checkout-destination-options");
  const owner = customerId;
  const draft = demoDraft();
  const previous = draft?.request === request ? draft.destinations?.[owner] : undefined;
  const selected = sites.some(site => site.id === previous) ? previous : sites[0]?.id;
  options.replaceChildren(...sites.map(site => {
    const choice = demoNode("label","","checkout-destination");
    const radio = demoNode("input");
    radio.type = "radio";
    radio.name = "checkout-destination";
    radio.value = site.id;
    radio.checked = site.id === selected;
    radio.onchange = () => {
      const current = demoDraft();
      if (!radio.checked || customerId !== owner || current?.request !== request) return;
      current.destinations = {...current.destinations,[owner]:site.id};
      try { sessionStorage.setItem(demoCartKey,JSON.stringify(current)); } catch { /* The current choice remains selectable. */ }
    };
    const copy = demoNode("span");
    copy.append(demoNode("strong",site.label),demoNode("span",site.location));
    choice.append(radio,copy);
    return choice;
  }));
  get("checkout-destinations").hidden = !sites.length;
}

let checkoutBundleData;
function loadCheckoutBundleData() {
  return checkoutBundleData ||= import("/store-taxonomy.js").then(async module => {
    await Promise.all([module.loadTravelOrganizerSpecs(),module.loadTravelBundleContents()]);
    return module;
  }).catch(() => null);
}

async function refreshDemoOrders() {
  if (!token || serviceRecordsView) return;
  const version = sessionVersion;
  const current = ++demoOrderOperation;
  const credential = token;
  const valid = () => current === demoOrderOperation && version === sessionVersion && credential === token;
  get("demo-shop-orders").hidden = false;
  const draft = demoStoreEnabled ? demoDraft() : null;
  demoCheckoutPricing = undefined;
  const foreignDraft = Boolean(draft?.submittedBy && draft.submittedBy !== customerId);
  const place = get("submit-demo-order");
  let checkingQuote = false;
  setCheckoutHeading(draft);
  if (draft) {
    get("demo-checkout").hidden = false;
    get("demo-checkout").removeAttribute("data-checkout-empty");
    get("checkout-payment-note").hidden = foreignDraft;
    get("checkout-destinations").hidden = true;
    get("checkout-lines").replaceChildren();
    setCheckoutReturn(draft);
    setCheckoutStatus(foreignDraft ?
      "这份结算由原顾客账号提交。请切回原顾客账号核对结果，或返回重新发起结算。" : "正在核对订单…");
    place.hidden = foreignDraft;
    place.disabled = true;
  }
  try {
    const {orders} = await demoOrderRequest("",null,credential);
    if (!valid()) return;
    demoOrderRows = orders;
    paintDemoOrders();
    void refreshOrderActivity();
    if (!draft) {
      showCheckoutSignIn();
      const {id:orderId,pane} = demoLookupOrder || {};
      demoLookupOrder = undefined;
      if (orderId && orders.some(order => order.id === orderId)) {
        const opener = get("demo-shop-order-list").querySelector(`[data-order-id="${CSS.escape(orderId)}"] .open-demo-detail`);
        void openDemoDetail(orderId,"",opener,{pane});
      }
      return true;
    }
    if (foreignDraft) return true;
    const recovered = orders.find(order=>order.request === draft.request);
    if (recovered) { finishDemoDraft(recovered,draft); return true; }
    checkingQuote = true;
    setCheckoutStatus("正在核对价格和库存…");
    const quote = await demoOrderRequest("/quote",{lines:draft.lines},credential);
    const bundles = quote.lines.some(item=>item.source_url) ? await loadCheckoutBundleData() : null;
    if (!valid()) return;
    showDeliveryChoices(quote.destinations || [],draft.request);
    const lines = demoNode("ul","","checkout-line-list");
    for (const item of quote.lines) {
      const row = demoNode("li");
      const contents = bundles?.travelOrderQuantity(item,item.quantity);
      const description = contents ? localizedOrderText(demoNode("p"),() =>
        [describeDemoAttributes(item),contents].filter(Boolean).join("，")) : demoLineText(item);
      row.append(demoNode("strong",item.name),description,demoNode("p",demoLineAmount(item,Boolean(contents))));
      if (!item.eligible) row.append(demoNode("p","当前最多可选 " + item.remaining + (contents || orderPackLabel(item) ? " 份。" : " 件。"),"checkout-error"));
      lines.append(row);
    }
    get("checkout-lines").replaceChildren(lines,demoNode("strong",demoTotal(quote.total_cents)));
    if (quote.eligible) demoCheckoutPricing = {
      request:draft.request, unitPrices:Object.fromEntries(quote.lines.map(item=>[item.sku,item.unit_price_cents]))
    };
    setCheckoutStatus(quote.eligible ? "" : "清单中有规格库存不足，请返回调整。",
      quote.eligible ? "" : "重新核对库存");
    place.disabled = !quote.eligible;
    get("checkout-heading").focus();
    return true;
  } catch (error) {
    if (!valid()) return;
    if (draft && !foreignDraft) {
      const action = checkingQuote ? "核对价格和库存" : "核对订单";
      setCheckoutStatus(error.status ? error.message : "暂时无法" + action + "，请重试。","重新" + action);
    }
    else if (get("open-submitted-order").hidden) setShopOrderStatus(error.message);
  }
}
get("refresh-demo-orders").onclick = () => { void refreshDemoOrders(); };
get("refresh-order-news").onclick = () => { void refreshOrderActivity({poll:false}); };
get("read-all-order-news").onclick = () => markOrderNewsRead(orderNotifications.map(item=>item.id));
for (const panel of ["order-news","order-actions"]) {
  get(panel).ontoggle = () => {
    if (!get(panel).open) return;
    get(panel === "order-news" ? "order-actions" : "order-news").open = false;
    if (panel === "order-news") void refreshOrderActivity({poll:true});
  };
}
window.setInterval(() => { void refreshOrderActivity({poll:true}); },12000);
document.addEventListener("visibilitychange",() => { if (!document.hidden) void refreshOrderActivity({poll:true}); });
get("retry-checkout-quote").onclick = async event => {
  const retry = event.currentTarget;
  if (demoOrderBusy) return;
  await refreshDemoOrders();
  if (!retry.hidden && !get("demo-checkout").hidden) retry.focus();
};
get("submit-demo-order").onclick = async event => {
  const draft = demoDraft();
  if (!draft || !token || !customerId || demoOrderBusy || (draft.submittedBy && draft.submittedBy !== customerId)) return;
  const pricing = demoCheckoutPricing;
  if (!pricing || pricing.request !== draft.request) return;
  const version = sessionVersion;
  const credential = token;
  const button = event.currentTarget;
  const status = get("checkout-status");
  const delivery = get("checkout-destinations");
  const destination = get("checkout-destination-options").querySelector("input:checked")?.value;
  if (!draft.submittedBy) {
    draft.submittedBy = customerId;
    try { sessionStorage.setItem(demoCartKey,JSON.stringify(draft)); }
    catch {
      status.textContent = "无法保留结算，请返回重新发起结算。";
      return;
    }
  }
  demoOrderBusy = true;
  button.disabled = true;
  delivery.disabled = true;
  status.textContent = "正在提交订单…";
  try {
    const payload = {lines:draft.lines,request:draft.request,quoted_prices:pricing.unitPrices};
    if (destination) payload.destination_id = destination;
    const {order} = await demoOrderRequest("",payload,credential);
    if (version !== sessionVersion || token !== credential) return;
    finishDemoDraft(order,draft);
    await refreshDemoOrders();
  } catch (error) {
    if (version === sessionVersion && token === credential) {
      const refreshed = await refreshDemoOrders();
      if (refreshed && !get("demo-checkout").hidden && !get("submit-demo-order").disabled) {
        status.textContent = error.status ? error.message : "提交结果暂未确认，请核对后重试。";
      }
    }
  } finally {
    if (version === sessionVersion) {
      demoOrderBusy = false;
      delivery.disabled = false;
    }
  }
};

get("connect-form").onsubmit = event => {
  event.preventDefault();
  const credential = get("token").value.trim();
  get("token").value = "";
  void connectCustomer(credential);
};

get("redeem-form").onsubmit = async event => {
  event.preventDefault();
  const code = get("claim-code").value.trim();
  const priorMarker = accountSession.marker();
  get("claim-code").value = "";
  if (!code) return;
  const button = get("redeem");
  button.disabled = true;
  try {
    const response = await accountSession.request("/redeem", "", {code});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "暂时无法领取顾客账号。");
    await connectCustomer(data.token, false, null, priorMarker);
  } catch (error) {
    message("error", error.message || "暂时无法领取顾客账号。");
  } finally {
    button.disabled = false;
  }
};

const retryDemoAccounts = get("retry-demo-accounts");
async function loadDemoAccounts() {
  if (retryDemoAccounts.disabled) return;
  const fromRetry = document.activeElement === retryDemoAccounts;
  const section = get("demo-accounts");
  const accountOptions = get("demo-account-options");
  retryDemoAccounts.disabled = true;
  if (!retryDemoAccounts.hidden) message("demo-account-help", "正在读取顾客账号…");
  try {
    const {accounts} = await accountSession.loadOptions();
    demoStoreEnabled = accounts.length > 0;
    accountOptions.replaceChildren(...accounts.map(account => {
      const button = document.createElement("button");
      button.className = "quiet-button";
      button.type = "button";
      button.textContent = {"demo-01":"登录顾客一", "demo-02":"登录顾客二"}[account] || "登录顾客";
      button.onclick = async () => {
        const priorMarker = accountSession.marker();
        for (const control of accountOptions.children) control.disabled = true;
        try {
          const response = await fetch("/api/store/demo-login", {
            method: "POST", headers: {"Content-Type":"application/json"}, body: JSON.stringify({account})
          });
          const data = await response.json();
          if (!response.ok) throw new Error(data.error || "示例登录暂不可用。");
          await connectCustomer(data.token, true, null, priorMarker);
        } catch (error) {
          message("error", error.message || "示例登录暂不可用。");
        } finally {
          for (const control of accountOptions.children) control.disabled = false;
        }
      };
      return button;
    }));
    retryDemoAccounts.hidden = true;
    section.hidden = !demoStoreEnabled || Boolean(token);
    message("demo-account-help", "选择顾客后，可查看该账号的订单并办理售后。");
    if (!demoStoreEnabled) get("advanced-login").open = true;
    if (token) void refreshDemoOrders();
  } catch {
    section.hidden = Boolean(token);
    retryDemoAccounts.hidden = false;
    message("demo-account-help", "暂时无法读取顾客账号。");
  } finally {
    retryDemoAccounts.disabled = false;
    if (fromRetry && !token && [document.body,retryDemoAccounts].includes(document.activeElement)) {
      const target = retryDemoAccounts.hidden ? accountOptions.firstElementChild || get("advanced-login").querySelector("summary") : retryDemoAccounts;
      target.focus({preventScroll:true});
    }
  }
}
retryDemoAccounts.onclick = () => void loadDemoAccounts();
void loadDemoAccounts();

get("disconnect").onclick = () => accountSession.signOut();

function restoreCustomerSession() {
  const saved = accountSession.current();
  if (saved && token !== saved.credential) void connectCustomer(saved.credential, saved.demo, saved);
}

window.addEventListener("shopfaq:customer-session", ({detail:{reason}}) => {
  const saved = accountSession.current();
  if (token && saved?.credential === token) return;
  if (token) keepDemoOrderLookup(true);
  reset();
  controls();
  message("error");
  message("status");
  if (saved) restoreCustomerSession();
  else if (reason === "expired") message("error", "顾客登录已失效，请重新登录。");
  else if (reason === "logout" || reason === "switch") {
    message("status", reason === "switch" ? "请选择要登录的顾客。" : "已退出顾客账号。");
    const target = get("demo-account-options").querySelector("button") || (!retryDemoAccounts.hidden && retryDemoAccounts);
    (target || get("advanced-login").querySelector("summary")).focus();
  }
});

const issueHints = {
  shortage: "少发或缺件：请选对应订单商品行，在工单中写清缺少的商品或配件和数量。补发方式需由值班人员确认。",
  damage: "商品损坏或故障：在工单中说明到货状态和具体异常。若希望换货，可在上方「自助退换」选择质量换货并试算。",
  wrong_item: "商品发错或规格不符：在工单中写清订单所选规格和实收规格，保留商品标签以便核对。",
  return_request: "要退货，可在上方「自助退换」选择退货、拆封状态和数量，再试算退货条件。",
  multiple: "涉及同一商品行时，请勾选问题并在一张工单里分别说明。涉及不同商品行时，请分别提交。",
  unsure: "请描述实物和订单有什么差异，或观察到了什么异常，由值班人员核对。",
  delivery: "请说明哪个包裹未收到，或实际收件情况和记录哪里不一致。可填写上方包裹序号。",
};

function clearIssue() {
  get("issue").value = "";
  message("issue-result");
  ticketScope(true);
}

function ticketScope(clear) {
  const issue = get("issue").value;
  const line = lines.find(item => item.line_id === get("lines").value);
  get("ticket-form").hidden = !line || !["shortage", "damage", "wrong_item", "multiple", "delivery", "unsure"].includes(issue);
  if (clear) get("ticket-form").reset();
  get("ticket-issues").hidden = issue !== "multiple";
  if (!get("ticket-form").hidden) {
    get("ticket-scope").textContent = `${get("orders").value} · ${productLabel(line)} · 商品行 ${line.line_id} · ${issueNames[issue]}`;
  }
}

function renderTickets(tickets) {
  const panel = get("tickets");
  panel.replaceChildren();
  if (!tickets.length) append(panel, "p", "暂无商品问题工单。");
  const statuses = {queued: "待处理", resolved: "已处理", cancelled: "已撤销"};
  const followed = new Set(tickets.filter(t => t.parent_id && t.status !== "cancelled").map(t => t.parent_id));
  for (const ticket of tickets) {
    const card = append(panel, "article", "");
    const category = ticket.issues ? ticket.issues.map(issue => issueNames[issue]).join("、") : issueNames[ticket.issue];
    append(card, "h3", `${category} · ${statuses[ticket.status] || ticket.status}`);
    append(card, "p", `${ticket.order_id} · ${ticket.product_id} · 商品行 ${ticket.line_id}`);
    append(card, "p", `工单编号 ${ticket.id}`);
    if (ticket.parent_id) append(card, "p", `关联原工单 ${ticket.parent_id}`);
    append(card, "p", `问题说明：${ticket.summary}`);
    if (ticket.decision) {
      const decision = ticket.decision;
      const result = decision.outcome === "refund"
        ? `无需退回 · ${decision.quantity} ${decision.unit}的退款已记账 ${money(decision.amount_cents)}`
        : "人工核对已结案 · 本次不退款";
      append(card, "p", result);
      append(card, "p", `值班说明：${decision.note}`);
      if (decision.claim_id) action(card, "查看退款记录", () => run(async () => {
        const {claim} = await api(`${claimPath}/${encodeURIComponent(decision.claim_id)}`);
        renderDetail(claim);
        get("detail").scrollIntoView({block: "start"});
      }));
    } else if (ticket.resolution) append(card, "p", `值班答复：${ticket.resolution}`);
    if (ticket.status === "queued") {
      action(card, "撤销工单…", () => {
        if (!window.confirm(`确认撤销商品行 ${ticket.line_id} 的工单？\n${ticket.order_id} · ${ticket.id}`)) return;
        void run(async () => {
          await api(`${ticketPath}/${encodeURIComponent(ticket.id)}/cancel`, {});
          message("status", `工单 ${ticket.id} 已撤销。`);
          try {
            await refreshTickets();
          } catch {
            message("ticket-recovery", "撤销已确认，列表暂未更新。可稍后刷新工单。");
          }
        });
      });
    }
    if (ticket.status === "resolved" && !followed.has(ticket.id)) {
      action(card, "答复后仍需帮助…", () => {
        followUpParent = ticket;
        get("follow-up").reset();
        get("follow-up").hidden = false;
        message("follow-up-scope", `${ticket.order_id} · ${ticket.product_id} · 商品行 ${ticket.line_id} · 原工单 ${ticket.id}`);
        message("follow-up-previous", `已有答复：${ticket.resolution}`);
        get("follow-up-summary").focus();
      });
    }
  }
}

function closeFollowUp() {
  followUpParent = undefined;
  get("follow-up").reset();
  get("follow-up").hidden = true;
  message("follow-up-scope");
  message("follow-up-previous");
}

get("close-follow-up").onclick = closeFollowUp;

async function storeTicketResult(ticket, status) {
  keepRetryId("", "order-line");
  pendingTicket = undefined;
  closeFollowUp();
  ticketScope(true);
  message("ticket-recovery");
  message("status", `${status} 工单编号 ${ticket.id}`);
  try {
    renderTickets((await api(ticketPath)).tickets);
  } catch {
    message("ticket-recovery", "工单状态已确认，列表暂未更新。可稍后刷新工单。");
  }
}

async function refreshTickets() {
  let restored;
  if (ticketRetryId) {
    restored = (await api(`${ticketPath}/recover`, {request_id: ticketRetryId})).ticket;
    if (restored) {
      keepRetryId("", "order-line");
      pendingTicket = undefined;
      closeFollowUp();
      ticketScope(true);
      message("ticket-recovery", `已找回原工单 ${restored.id}。`);
    } else {
      message("ticket-recovery", "上次工单暂未找到结果。请重新选择原商品行，或打开原工单继续补充，提交时会沿用原请求编号。");
    }
  } else {
    message("ticket-recovery");
  }
  const {tickets} = await api(ticketPath);
  renderTickets(restored && !tickets.some(t => t.id === restored.id) ? [restored, ...tickets] : tickets);
}

get("refresh-tickets").onclick = () => run(refreshTickets);

function submitTicket(path, data) {
  return run(async () => {
    pendingTicket ||= {path, data: {...data, confirmed: true, request_id: ticketRetryId || requestId()}};
    keepRetryId(pendingTicket.data.request_id, "order-line");
    controls();
    try {
      const {ticket} = await api(pendingTicket.path, pendingTicket.data);
      await storeTicketResult(ticket, "工单已提交。");
    } catch (error) {
      if ([400, 404, 409, 422].includes(error.status)) {
        const {ticket} = await api(`${ticketPath}/recover`, {request_id: ticketRetryId});
        if (ticket) {
          await storeTicketResult(ticket, "已找回原工单，请核对原提交内容。");
          return;
        }
        pendingTicket = undefined;
      }
      throw error;
    }
  });
}

get("follow-up").onsubmit = (event) => {
  event.preventDefault();
  if (busy || pendingCreate || !followUpParent || pendingTicket?.path === ticketPath) return;
  const summary = get("follow-up-summary").value.trim();
  if (!summary && !pendingTicket) {
    message("error", "请填写补充说明。");
    return;
  }
  void submitTicket(`${ticketPath}/${encodeURIComponent(followUpParent.id)}/follow-up`, {summary});
};

get("ticket-form").onsubmit = (event) => {
  event.preventDefault();
  if (busy || pendingCreate || get("ticket-form").hidden || (pendingTicket && pendingTicket.path !== ticketPath)) return;
  const summary = get("ticket-summary").value.trim();
  const issue = get("issue").value;
  const issues = Array.from(get("ticket-issues").querySelectorAll("input:checked"), node => node.value);
  if (!summary && !pendingTicket) {
    message("error", "请填写问题说明。");
    return;
  }
  if (!pendingTicket && issue === "multiple" && issues.length < 2) {
    message("error", "同一商品行有多个问题时，请勾选至少两项。");
    return;
  }
  void submitTicket(ticketPath, {order_id: get("orders").value, line_id: get("lines").value, issue,
    ...(issue === "multiple" ? {issues} : {}), summary});
};

get("issue").onchange = (event) => {
  const issue = event.target.value;
  message("issue-result", issueHints[issue] || "");
  ticketScope(true);
};

get("orders").onchange = () => {
  const id = get("orders").value;
  clearQuote();
  clearDetail();
  clearServiceGuide(true);
  resetOrderService();
  lines = [];
  clearLineOptions();
  renderFulfillment();
  options("lines", "请选择商品行", [], null, null);
  clearIssue();
  get("quantity").value = "1";
  get("opened").value = "";
  controls();
  if (!id) return;
  void run(async () => {
    try {
      const orderContext = await api(`/after-sales/order-context/${encodeURIComponent(id)}`);
      if (get("orders").value !== id) return;
      lines = orderContext.lines;
      options("lines", "请选择商品行", lines, (line) => line.line_id,
        (line) => `${productLabel(line)} · 商品行 ${line.line_id} · 已购 ${line.quantity} ${line.purchase?.unit || "件"}`);
      await loadOrderService();
    } catch (error) {
      get("orders").value = "";
      throw error;
    }
  });
};

get("quote-form").addEventListener("input", (event) => {
  if (event.target.closest("[data-service-plan-entry], #service-guide-confirm")) return;
  if (event.target.id === "service-question") {
    editServiceQuestion();
    return;
  }
  clearQuote();
  if (event.target.id === "lines") {
    clearServiceGuide(true);
    const line = lines.find((item) => item.line_id === event.target.value);
    clearLineOptions();
    renderFulfillment(line);
    get("quantity").max = line?.quantity || 1;
    get("quantity").value = "1";
    get("opened").value = "";
    clearIssue();
    controls();
    void refreshLineOptions();
  } else if (["opened", "kind"].includes(event.target.id) && lineQuotes.length) {
    displayQuoteOptions(lineQuotes, get("kind"), get("opened"), get("line-conditions"), get("quantity"));
  }
});

function renderQuoteResult(panel, payload, result) {
  panel.replaceChildren();
  panel.hidden = false;
  const card = append(panel,"section","");
  card.className = "quote-outcome";
  card.dataset.eligible = String(result.eligible);
  const heading = append(card,"div","");
  heading.className = "quote-outcome-heading";
  append(heading,"strong",result.eligible ? "当前可提交申请。" : "当前无法提交申请。");
  if (result.eligible && payload.kind === "return") {
    const refund = append(heading,"p","");
    refund.className = "quote-outcome-amount";
    append(refund,"span","预计退货金额 ");
    append(refund,"strong",money(result.refund_cents));
  }
  const scope = append(card,"p",claimItem({ ...payload, product_id: result.product_id, purchase: result.purchase }));
  scope.className = "quote-outcome-scope";
  const unit = result.purchase?.unit || "件";
  const facts = [["拆封情况",payload.opened ? "已拆封" : "未拆封"]];
  if (result.eligible || (result.reason_codes.length === 1 && result.reason_codes[0] === "quantity_exceeded")) {
    facts.push(["数量上限",`${Math.max(0,result.available_quantity)} ${unit}`]);
    if (result.deadline) facts.push(["本次试算截止",result.deadline]);
  }
  const factsList = append(card,"dl","");
  for (const [label,value] of facts) {
    const fact = append(factsList,"div","");
    append(fact,"dt",label);
    append(fact,"dd",value);
  }
  if (result.eligible) renderAllocations(card,result.parcel_allocations,unit);
  if (result.eligible && result.requires_quality_verification) append(card,"p","换货需核实质量问题。");
  for (const reason of result.reasons) append(card,"p",reason);
}

get("quote-form").onsubmit = (event) => {
  event.preventDefault();
  if (busy || pendingCreate || pendingTicket) return;
  const line = lines.find(item => item.line_id === get("lines").value);
  const quantity = get("quantity");
  if (!line || !lineQuotes.length || !get("kind").reportValidity() || !get("opened").reportValidity()) return;
  // A buyer can still ask the server why a purchased unit is unavailable.
  if (!Number.isInteger(quantity.valueAsNumber) || quantity.valueAsNumber < 1 || quantity.valueAsNumber > line.quantity) {
    quantity.reportValidity();
    return;
  }
  void run(async () => {
    clearQuote();
    const payload = {
      order_id: get("orders").value,
      line_id: get("lines").value,
      kind: get("kind").value,
      opened: get("opened").value === "true",
      quantity: get("quantity").valueAsNumber,
    };
    const { quote: result } = await api("/after-sales/quote", payload);
    renderQuoteResult(get("quote-result"), payload, result);
    if (result.eligible) {
      quote = payload;
      get("create-form").hidden = false;
    }
  });
};

get("create-form").onsubmit = (event) => {
  event.preventDefault();
  if (busy || pendingTicket || !quote) return;
  const reason = get("reason").value.trim();
  if (!reason && !pendingCreate) {
    message("error", "请填写申请原因。");
    return;
  }
  void run(async () => {
    pendingCreate ||= { ...quote, reason, request_id: retryId || requestId() };
    keepRetryId(pendingCreate.request_id);
    controls();
    try {
      const { claim } = await api(claimPath, pendingCreate);
      keepRetryId("");
      clearQuote();
      message("recovery");
      renderDetail(claim);
      message("status", "申请已提交。");
    } catch (error) {
      if (error.code === "idempotency_conflict") {
        const { claim } = await api("/after-sales/recover", { request_id: retryId });
        if (claim) {
          keepRetryId("");
          clearQuote();
          message("recovery");
          renderDetail(claim);
          message("status", "已找回原申请。本次修改没有提交，请核对后再操作。");
          await refreshAfterWrite();
          return;
        }
      }
      if ([400, 404, 409, 422].includes(error.status)) {
        keepRetryId("");
        message("recovery");
        if (error.status === 409 || error.status === 404) clearQuote();
        else pendingCreate = undefined;
      }
      throw error;
    }
    await refreshAfterWrite();
  });
};

get("refresh").onclick = () => run(refreshClaims);
window.addEventListener("pagehide", reset);
reset();
controls();
restoreCustomerSession();
window.addEventListener("pageshow", event => { if (event.persisted) restoreCustomerSession(); });
