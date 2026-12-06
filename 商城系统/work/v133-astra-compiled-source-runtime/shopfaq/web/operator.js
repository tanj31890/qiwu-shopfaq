(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const topics = {order: "订单与物流", returns: "退换与退款", product: "商品咨询", other: "其他问题"};
  const states = {queued: "待处理", resolved: "已处理", cancelled: "已撤销"};
  let key = "", revision = 0;
  let editing, opener, saving = false, editorGeneration = 0;
  function element(tag, cls, text) {
    const node = document.createElement(tag);
    node.className = cls;
    node.textContent = text;
    return node;
  }
  function report(text) { $("operator-status").textContent = text; }
  const tablist = $("operator-tabs");
  const tabs = Array.from(tablist.querySelectorAll("[role=tab]"));
  const filterUpdates = [];
  const motion = $("desk-motion");
  const quietMotion = matchMedia("(prefers-reduced-motion: reduce)");
  function syncMotionPreference() {
    motion.hidden = quietMotion.matches;
  }
  quietMotion.addEventListener("change", syncMotionPreference);
  syncMotionPreference();
  motion.onclick = () => {
    const paused = document.body.toggleAttribute("data-desk-pause");
    motion.setAttribute("aria-pressed", String(paused));
  };

  function showSection(selected, focus = false) {
    for (const tab of tabs) {
      const panel = tab.getAttribute("aria-controls");
      const active = panel === selected;
      $(panel).hidden = !active;
      tab.setAttribute("aria-selected", String(active));
      tab.tabIndex = active ? 0 : -1;
      if (active && focus) tab.focus({preventScroll:true});
    }
    $("sessions-panel").open = selected === "operator-sessions";
    tablist.hidden = !selected;
    if (selected && focus) {
      const active = tablist.querySelector('[aria-selected="true"]');
      if (active.offsetLeft < tablist.scrollLeft ||
          active.offsetLeft + active.offsetWidth > tablist.scrollLeft + tablist.clientWidth) {
        tablist.scrollLeft = active.offsetLeft - (tablist.clientWidth - active.offsetWidth) / 2;
      }
    }
    document.dispatchEvent(new CustomEvent("operator:section", {detail:selected || "locked"}));
  }
  for (const tab of tabs) {
    tab.onclick = () => showSection(tab.getAttribute("aria-controls"), true);
    tab.onkeydown = event => {
      const visible = tabs.filter(item => !item.hidden);
      const index = visible.indexOf(tab);
      const next = {ArrowLeft:(index + visible.length - 1) % visible.length,
        ArrowRight:(index + 1) % visible.length,Home:0,End:visible.length - 1}[event.key];
      if (next === undefined) return;
      event.preventDefault();
      visible[next].click();
    };
  }
  // Native selects still own the filter values and existing request handlers.
  for (const id of ["claims-source", "claims-filter", "issues-filter", "operator-filter"]) {
    const select = $(id);
    const label = select.closest("label");
    const title = label.firstChild.textContent.trim();
    const group = element("div", "desk-filter", "");
    group.setAttribute("role", "group");
    group.setAttribute("aria-label", title);
    group.append(element("span", "desk-filter-name", title));
    const choices = element("div", "desk-options", "");
    for (const option of select.options) {
      const choice = element("button", "", option.textContent);
      choice.type = "button";
      choice.value = option.value;
      choice.onclick = () => {
        if (select.value === choice.value) return;
        select.value = choice.value;
        select.dispatchEvent(new Event("change", {bubbles:true}));
      };
      choices.append(choice);
    }
    group.append(choices);
    label.after(group);
    label.hidden = true;
    const sync = () => {
      for (const button of choices.children) button.setAttribute("aria-pressed", String(select.value === button.value));
    };
    select.addEventListener("change", sync);
    filterUpdates.push(sync);
    sync();
  }
  function lock(message) {
    revision++;
    clearEditor();
    lockClaims();
    lockIssues();
    lockSessions();
    resetOperations();
    showSection(null);
    key = "";
    $("operator-key").value = "";
    $("operator-filter").value = "queued";
    $("operator-list").replaceChildren();
    $("operator-login").hidden = false;
    $("operator-lock").hidden = $("operator-role").hidden = $("operator-queue").hidden = true;
    $("operator-unlock").disabled = false;
    report(message);
    $("operator-key").focus();
  }
  async function request(path, data) {
    const headers = {"X-ShopFAQ-Operator": key};
    const options = {cache: "no-store", redirect: "error", credentials: "omit", headers,
      signal: AbortSignal.timeout(12000)};
    if (data) {
      headers["Content-Type"] = "application/json";
      options.method = "POST";
      options.body = JSON.stringify(data);
    }
    const response = await fetch(path, options);
    if (!response.ok) {
      const payload = await response.json().catch(() => null);
      const message = typeof payload?.error === "string" ? payload.error : "";
      const err = new Error(message || "操作未完成，请稍后重试。");
      err.status = response.status;
      throw err;
    }
    return response.json();
  }
  function fieldValue(value) {
    if (value === null || value === undefined) return "";
    if (typeof value !== "object") return String(value);
    if (Array.isArray(value)) return value.map(fieldValue).filter(Boolean).join(" / ");
    const unit = value.display_unit || (["code","count","boolean"].includes(value.unit) ? "" : value.unit) || "";
    return value.value === undefined ? "" : fieldValue(value.value) + (unit ? " " + unit : "");
  }
  function productDetail(data) {
    const section = element("section", "", "");
    section.classList.add("operator-product-detail");
    section.append(element("h3", "", "关联商品详情"));
    if (!data) {
      section.append(element("p", "caption", "当前记录缺少可唯一核对的商品行。"));
      return section;
    }
    section.append(element("p", "copy", data.name),
      element("p", "caption", [data.order_id, "商品行 " + data.line_id,
        data.sku !== data.line_id && "SKU " + data.sku].filter(Boolean).join(" · ")));
    const attributes = Object.entries(data.attributes || {}).map(([name,value])=>name + " " + fieldValue(value));
    const edition = data.edition || attributes.join(" · ");
    section.append(element("p","copy",edition ? "成交规格 " + edition : "成交版本未单独登记。"));
    const paid = data.paid && Number.isSafeInteger(data.subtotal_cents)
      ? `每${data.unit}实付 ¥${(data.unit_price_cents / 100).toFixed(2)} · 本行原实付 ¥${(data.subtotal_cents / 100).toFixed(2)}`
      : data.source === "case" ? "未付款" : "历史实付金额未登记";
    section.append(element("p", "copy", `原购 ${data.quantity} ${data.unit} · ${paid}`));
    const specs = Object.entries(data.fields || {}).map(([name,value])=>[name,fieldValue(value)]).filter(([,value])=>value);
    if (specs.length) {
      const detail = element("details", "", "");
      const values = element("ul", "", "");
      for (const [name,value] of specs) values.append(element("li","",name+" · "+value));
      detail.append(element("summary","", "规格资料 · " + data.field_source),values);
      section.append(detail);
    } else section.append(element("p","caption","该成交规格暂无可核对的补充资料。"));
    const catalogue = data.catalogue;
    const photos = (catalogue?.photos || []).filter(photo =>
      /^\/(?:catalogue-images|catalogue-details|sample-images)\/[\w-]+\.webp$/.test(photo.url) || photo.url.startsWith("https://"));
    const photo = element("figure","","");
    const missing = element("p","caption","该商品暂无可用的目录图片。");
    if (photos.length) {
      const image = element("img", "", "");
      image.width = 144;
      image.referrerPolicy = "no-referrer";
      const caption = element("figcaption","caption","");
      let index = 0;
      const show = () => {
        if (index >= photos.length) {
          photo.hidden = true;
          missing.hidden = false;
          return;
        }
        const {url,label} = photos[index++];
        image.alt = data.name + " · " + label;
        caption.textContent = label;
        image.src = url;
      };
      image.addEventListener("error",show);
      photo.append(image,caption);
      missing.hidden = true;
      section.append(photo);
      show();
    }
    section.append(missing);
    if (catalogue?.href?.startsWith("/shop#product/")) {
      const link = element("a", "", "打开对应商城详情（新标签页）");
      link.href = catalogue.href;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      section.append(link);
    }
    return section;
  }
  function renderTicket(ticket) {
    const item = element("article", "ticket-item", "");
    item.dataset.ticketId = ticket.id;
    item.dataset.ticketId = ticket.id;
    const header = element("div", "ticket-list-head", "");
    header.append(element("h3", "", topics[ticket.topic] || ticket.topic),
      element("span", "ticket-state", states[ticket.status] || ticket.status));
    item.append(header, element("p", "copy", ticket.summary), element("p", "caption", "编号 " + ticket.id));
    const linked = [ticket.product_id, ticket.order_id, ticket.parent_id && "原工单 " + ticket.parent_id].filter(Boolean);
    if (linked.length) item.append(element("p", "caption", linked.join(" · ")));
    if (ticket.resolution) item.append(element("p", "copy", "处理说明：" + ticket.resolution));
    if (ticket.status === "queued" || ticket.order_id) {
      const handle = element("button", "operator-handle quiet-button", ticket.status === "queued" ? "处理工单" : "查看关联商品");
      handle.type = "button";
      handle.addEventListener("click", () => openEditor(ticket, handle));
      item.append(handle);
    }
    return item;
  }
  function clearEditor() {
    editorGeneration++;
    editing = null;
    saving = false;
    if ($("operator-editor").open) $("operator-editor").close();
    $("operator-subject").textContent = $("operator-id").textContent = $("operator-message").value = "";
    $("operator-outcome").textContent = "";
    $("operator-close").disabled = $("operator-message").disabled = $("operator-resolve").disabled = false;
    $("operator-resolve").textContent = "确认处理完成";
    $("operator-message").removeAttribute("aria-invalid");
    $("operator-product-detail").hidden = true;
    $("operator-product-detail").replaceChildren();
    resetManualReview();
  }
  function openEditor(ticket, handle) {
    clearEditor();
    const readOnly = ticket.status !== "queued";
    editing = readOnly ? null : ticket.id;
    opener = handle;
    $("operator-subject").textContent = ticket.summary;
    $("operator-id").textContent = "编号 " + ticket.id;
    $("operator-editor-title").textContent = readOnly ? "查看工单关联商品" : "填写处理说明";
    $("operator-message").closest("label").hidden = $("operator-resolve").hidden = readOnly;
    $("operator-editor").showModal();
    $(readOnly ? "operator-close" : "operator-message").focus();
    if (ticket.order_id) void loadTicketProduct(ticket);
    if (!readOnly) void loadManualReview(ticket);
  }
  async function loadTicketProduct(ticket) {
    const generation = editorGeneration;
    const holder = $("operator-product-detail");
    holder.replaceChildren(element("p","caption","正在读取关联商品…"));
    holder.hidden = false;
    try {
      const path = `/api/commerce/operator/order-line-tickets/${encodeURIComponent(ticket.id)}/product`;
      const {id,product_detail: detail} = await request(path);
      if (generation !== editorGeneration) return;
      if (id !== ticket.id) throw new Error();
      holder.replaceChildren(productDetail(detail));
    } catch (error) {
      if (generation !== editorGeneration) return;
      if (error.status === 401 || error.status === 403) return lock("值班验证失效，请重新登录。");
      holder.replaceChildren(element("p","caption","关联商品暂时无法读取，请重新打开记录。"));
    }
  }
  function flagMessage() {
    $("operator-message").setAttribute("aria-invalid", "true");
    $("operator-outcome").textContent = "请填写给顾客的处理说明。";
    $("operator-message").focus();
  }
  async function resolve(event) {
    event.preventDefault();
    const id = editing, text = $("operator-message").value.trim(), generation = editorGeneration;
    if (!id || saving) return;
    if (!text) { flagMessage(); return; }
    const decision = prepareManualReview(text);
    saving = true;
    renderManualReview();
    $("operator-close").disabled = $("operator-message").disabled = $("operator-resolve").disabled = true;
    $("operator-outcome").textContent = "正在提交…";
    try {
      if (decision) {
        const {decision: result} = await request(reviewPath(id), decision);
        if (generation !== editorGeneration) return;
        if (result?.ticket_id !== id || result.outcome !== decision.outcome || result.note !== decision.note) throw new Error();
      } else {
        const {ticket} = await request("/api/operator/resolve", {id, message: text});
        if (generation !== editorGeneration) return;
        if (ticket?.id !== id || ticket.status !== "resolved" || ticket.resolution !== text) throw new Error();
      }
      clearEditor();
      await readQueue();
      if (key && !$("operator-queue").hidden) {
        const current = $("queue-status").textContent;
        $("queue-status").textContent = "工单已处理 · " + id + "。 " + current;
        $("queue-status").focus();
      }
    } catch (err) {
      if (generation !== editorGeneration) return;
      if (err.status === 401 || err.status === 403) { lock("验证未通过，请重新输入本机管理员密钥。"); return; }
      saving = false;
      $("operator-close").disabled = false;
      if (err.status === 409 || err.status === 404) {
        $("operator-outcome").textContent = "该工单已变更，请关闭窗口并刷新队列查看最新状态。";
      } else if (err.status === 400 || err.status === 413) {
        pendingReview = null;
        $("operator-resolve").disabled = $("operator-message").disabled = false;
        $("operator-outcome").textContent = "处理说明或审核选项未通过校验，请修改后再提交。";
      } else {
        $("operator-resolve").disabled = false;
        $("operator-resolve").textContent = decision ? "按原决定重试" : "重试同一处理说明";
        $("operator-outcome").textContent = "提交结果未确认。可以使用原说明重试，或关闭后查看已处理队列。";
      }
      renderManualReview();
      $("operator-outcome").focus();
    }
  }
  async function readQueue() {
    const seq = ++revision;
    const filter = $("operator-filter").value;
    const login = !$("operator-login").hidden;
    $("operator-unlock").disabled = true;
    if (login) report("正在验证管理员身份…");
    else $("queue-status").textContent = "正在读取队列…";
    try {
      const {tickets} = await request("/api/operator/tickets?status=" + encodeURIComponent(filter));
      if (seq !== revision) return;
      if (!Array.isArray(tickets)) throw new Error();
      if (login) {
        const demo = await fetch("/api/store/demo-accounts", {cache:"no-store"})
          .then(response=>response.ok ? response.json() : null).catch(()=>null);
        if (seq !== revision || !key) return;
        $("operator-login").hidden = true;
        $("operator-role").hidden = $("operator-lock").hidden = false;
        $("tab-issues").hidden = !demo?.accounts?.length;
        if (demo?.accounts?.length) $("claims-source").value = "store";
        filterUpdates.forEach(sync => sync());
        report("");
        showSection("operator-claims", true);
        void listClaims();
        if (!$("tab-issues").hidden) void listIssues();
      }
      $("operator-list").replaceChildren(...tickets.map(renderTicket));
      if (!tickets.length) $("operator-list").append(element("p", "caption", "暂无" + states[filter] + "工单。"));
      $("queue-status").textContent = states[filter] + " · " + tickets.length + " 张工单";
    } catch (err) {
      if (seq !== revision) return;
      if (err.status === 401 || err.status === 403) lock("验证未通过，请重新输入本机管理员密钥。");
      else if (login) lock("暂时无法读取队列，请检查本地服务后重新进入。");
      else {
        $("operator-list").replaceChildren();
        $("queue-status").textContent = "队列读取失败，请刷新重试。";
      }
    } finally { if (seq === revision) $("operator-unlock").disabled = false; }
  }
  $("operator-access").addEventListener("submit", event => {
    event.preventDefault();
    key = $("operator-key").value;
    $("operator-key").value = "";
    readQueue();
  });
  $("operator-lock").addEventListener("click", () => lock("已退出商城管理员。"));
  $("operator-filter").addEventListener("change", readQueue);
  $("operator-refresh").addEventListener("click", readQueue);
  $("operator-form").addEventListener("submit", resolve);
  $("operator-close").addEventListener("click", () => { clearEditor(); opener?.focus(); });
  $("operator-editor").addEventListener("cancel", event => {
    event.preventDefault();
    if (!saving) { clearEditor(); opener?.focus(); }
  });
  $("operator-message").addEventListener("invalid", flagMessage);
  $("operator-message").addEventListener("input", () => {
    if ($("operator-message").value.trim()) $("operator-message").removeAttribute("aria-invalid");
  });
  const claimsPath = "/api/commerce/operator/claims";
  const issuesPath = "/api/operator/store-issues";
  const issueStates = {submitted:"待核实", reviewing:"核实中", resolved:"已处理", withdrawn:"顾客已撤回"};
  const issueTypes = {shortage:"少件或漏发", damage:"商品破损", wrong_item:"发错商品"};
  let issues = [], issuesGeneration = 0, issueGeneration = 0;
  let currentIssue = null, issuePending = null, issueBusy = false;
  const issueUrl = id => issuesPath + "/" + encodeURIComponent(id);

  function closeIssue() {
    issueGeneration++;
    currentIssue = issuePending = null;
    issueBusy = false;
    $("issue-detail").replaceChildren();
    $("issue-outcome").textContent = $("issue-note").value = $("issue-id").textContent = "";
    $("issue-form").hidden = true;
    if ($("issue-editor").open) $("issue-editor").close();
  }
  function lockIssues() {
    closeIssue();
    issuesGeneration++;
    issues = [];
    $("issues-list").replaceChildren();
    $("issues-query").value = $("issues-filter").value = $("issues-status").textContent = "";
    $("operator-issues").hidden = true;
  }
  function renderIssues() {
    const query = $("issues-query").value.trim().toLocaleLowerCase();
    const filtered = issues.filter(record => (!$("issues-filter").value || record.status === $("issues-filter").value) &&
      [record.id,record.order_id,record.sku,record.name].some(value=>String(value).toLocaleLowerCase().includes(query)));
    $("issues-status").textContent = filtered.length ? `共 ${filtered.length} 条收货问题` : "没有符合条件的收货问题。";
    $("issues-list").replaceChildren(...filtered.map(record=>{
      const item = element("article","ticket-item","");
      item.dataset.issueId = record.id;
      const button = element("button","quiet-button","查看收货问题");
      button.type = "button";
      button.onclick = () => openIssue(record.id);
      const heading = element("div","ticket-list-head","");
      heading.append(element("h3","",record.name),element("span","ticket-state",issueStates[record.status] || record.status));
      item.append(heading,element("p","caption",[issueTypes[record.issue],record.id].filter(Boolean).join(" · ")),
        element("p","copy",record.summary),button);
      return item;
    }));
  }
  async function listIssues() {
    const generation = ++issuesGeneration;
    $("issues-status").textContent = "正在读取收货问题…";
    try {
      const data = await request(issuesPath);
      if (generation !== issuesGeneration) return;
      if (!Array.isArray(data.issues)) throw new Error();
      issues = data.issues;
      renderIssues();
    } catch (error) {
      if (generation !== issuesGeneration) return;
      if ([401,403].includes(error.status)) return lock("值班验证失效，请重新登录。");
      issues = [];
      $("issues-list").replaceChildren();
      $("issues-status").textContent = "收货问题暂时无法读取，请刷新重试。";
    }
  }
  function issueControls() {
    const status = currentIssue?.status;
    const reviewing = status === "reviewing";
    $("issue-close").disabled = issueBusy;
    $("issue-form").hidden = !["submitted","reviewing"].includes(status);
    $("issue-note-row").hidden = !reviewing;
    $("issue-note").disabled = issueBusy || Boolean(issuePending);
    $("issue-action").disabled = issueBusy || (reviewing && !$("issue-note").value.trim());
    $("issue-action").textContent = issueBusy ? "正在提交…" : issuePending ? "重试原操作" : reviewing ? "记录处理结果" : "开始核实";
  }
  function renderIssue(record) {
    if (!Object.hasOwn(record,"product_detail") && currentIssue?.id === record.id)
      record.product_detail = currentIssue.product_detail;
    currentIssue = record;
    $("issue-id").textContent = record.id + " · " + (issueStates[record.status] || record.status);
    const attributes = Object.entries(record.attributes || {}).map(([key,value])=>key+" "+value).join(" · ");
    const content = $("issue-detail");
    content.replaceChildren(element("h3","",record.name),element("p","caption",[attributes,record.sku].filter(Boolean).join(" · ")),
      element("p","caption","订单 "+record.order_id),element("h3","",(issueTypes[record.issue] || "收货问题")+" · 顾客原话"),
      element("blockquote","copy",record.summary),productDetail(record.product_detail));
    if (record.created || record.events?.length) {
      const timeline = element("ol","","");
      const events = record.events || [];
      const steps = record.created && events[0]?.status!=="submitted" ? [{status:"submitted",at:record.created},...events] : events;
      for (const step of steps) {
        const row = element("li","","");
        row.append(element("strong","",step.status==="submitted" ? "顾客已登记" : issueStates[step.status] || step.status));
        if (step.at) row.append(element("span","caption"," · "+new Date(step.at).toLocaleString("zh-CN")));
        if (step.note) row.append(element("p","copy",step.note));
        timeline.append(row);
      }
      content.append(element("h3","","处理记录"),timeline);
    }
    issueControls();
  }
  async function openIssue(id, message="") {
    const generation = ++issueGeneration;
    currentIssue = issuePending = null;
    issueBusy = false;
    $("issue-id").textContent = id;
    $("issue-detail").replaceChildren();
    $("issue-note").value = "";
    $("issue-outcome").textContent = "正在读取问题记录…";
    issueControls();
    if (!$("issue-editor").open) $("issue-editor").showModal();
    try {
      const {issue} = await request(issueUrl(id));
      if (generation !== issueGeneration) return;
      if (issue?.id !== id) throw new Error();
      renderIssue(issue);
      $("issue-outcome").textContent = message;
    } catch (error) {
      if (generation !== issueGeneration) return;
      if ([401,403].includes(error.status)) return lock("值班验证失效，请重新登录。");
      $("issue-outcome").textContent = "收货问题暂时无法读取，请关闭后刷新列表。";
    }
  }
  $("issue-form").onsubmit = async event => {
    event.preventDefault();
    if (issueBusy || !currentIssue || !["submitted","reviewing"].includes(currentIssue.status)) return;
    const resolving = currentIssue.status === "reviewing";
    const note = resolving ? $("issue-note").value.trim() : "";
    if (resolving && (!note || note.length > 200)) return;
    const id = currentIssue.id, generation = issueGeneration;
    issuePending ||= {action:resolving ? "resolve" : "start_review", request_id:crypto.randomUUID(), expected_revision:currentIssue.revision, note};
    const update = issuePending;
    const target = update.action === "resolve" ? "resolved" : "reviewing";
    issueBusy = true;
    issueControls();
    $("issue-outcome").textContent = "正在提交…";
    try {
      const {issue} = await request(issueUrl(id)+"/transition",update);
      if (generation !== issueGeneration) return;
      const applied = issue?.events?.[update.expected_revision];
      if (issue?.id !== id || applied?.status !== target || applied.note !== update.note) throw new Error();
      issuePending = null;
      $("issue-note").value = "";
      renderIssue(issue);
      $("issue-outcome").textContent = issue.revision > update.expected_revision + 1 ? "原操作已确认，已显示工单最新进度。"
        : target === "resolved" ? "处理结果已记录，顾客可在订单中查看。" : "已开始核实。";
      void listIssues();
    } catch (error) {
      if (generation !== issueGeneration) return;
      if ([401,403].includes(error.status)) return lock("值班验证失效，请重新登录。");
      if ([404,409].includes(error.status)) {
        void listIssues();
        return openIssue(id,"工单已变化，请核对最新处理记录。");
      }
      if ([400,413].includes(error.status)) {
        issuePending = null;
        $("issue-outcome").textContent = "处理内容未通过校验，请检查后再提交。";
      } else $("issue-outcome").textContent = "提交结果尚未确认。可重试原操作，或关闭后刷新核对。";
    } finally {
      if (generation === issueGeneration) { issueBusy = false; issueControls(); }
    }
  };
  $("issue-note").oninput = issueControls;
  $("issues-query").oninput = $("issues-filter").onchange = renderIssues;
  $("issues-refresh").onclick = listIssues;
  $("issue-close").onclick = closeIssue;
  $("issue-editor").addEventListener("cancel",event=>{event.preventDefault();if (!issueBusy) closeIssue();});

  const storeClaimsPath = "/api/operator/store-exchanges";
  const storeReturnsPath = "/api/operator/store-returns";
  const claimPath = id => (id.startsWith("MR-") ? storeReturnsPath : id.startsWith("MX-") ? storeClaimsPath : claimsPath) + "/" + encodeURIComponent(id);
  const claimStates = {submitted: "待审批", approved: "已批准", received: "仓库已收货", inspection_hold: "质检待复核",
    replacement_shipped: "换发在途", completed: "已完成", rejected: "已拒绝", cancelled: "已撤销"};
  const claimActions = {approve: "批准申请", reject: "拒绝申请", receive: "确认仓库收货",
    finalize_receipt: "结束分批收货",
    close_unshipped: "核实未退回并关闭",
    flag_dispute: "转质检复核", clear_dispute: "解除质检复核", reconcile_custody: "核对原商品去向",
    dispatch_replacement: "登记模拟换发", confirm_replacement_delivery: "核实签收并结案",
    correct_replacement_tracking: "更正换发运单", void_unshipped_replacement: "核实未交寄并作废运单", complete: "记录模拟结算"};
  let claimSequence = 0, claimEditorVersion = 0;
  let claim, claimPending, claimWorkbenchOrigin, claimSaving = false;
  let claimAttributeLabel = (_axis, value) => value;
  const claimLocale = import("/store-locale.js").then(module => {
    claimAttributeLabel = module.displayAttribute;
  }).catch(() => {});

  function claimEdition(purchase) {
    const attributes = Object.entries(purchase?.attributes || {});
    if (attributes.length) {
      return attributes.map(([axis,value]) => axis + " " + claimAttributeLabel(axis,String(value))).join(" / ");
    }
    return purchase?.edition || "";
  }

  function claimDescription(record) {
    const type = record.kind === "return" ? "退货" : "质量换货";
    const purchase = record.purchase;
    const product = purchase ? `${purchase.name}（${claimEdition(purchase) || "标准款"}，${record.product_id}）` : record.product_id;
    return `${record.order_id} · 商品行 ${record.line_id} · ${product} · ${type} ${record.quantity} ${purchase?.unit || "件"}`;
  }

  function claimStatus(record) {
    if (record.held_quantity) return `已拒绝 · ${record.held_quantity} ${record.purchase?.unit || "件"}原商品去向待核对`;
    return record.status === "approved" && record.received_quantity ? "部分实收，待核对余件" : claimStates[record.status];
  }

  function closeClaimEditor() {
    claimEditorVersion++;
    claim = claimPending = claimWorkbenchOrigin = null;
    claimSaving = false;
    if ($("claim-editor").open) $("claim-editor").close();
    $("claim-detail").replaceChildren();
    $("claim-action-form").reset();
    $("claim-action-form").hidden = true;
    $("claim-outcome").textContent = "";
    claimControls();
  }

  function dismissClaimEditor() {
    const origin = claimWorkbenchOrigin;
    closeClaimEditor();
    if (origin) {
      focusWorkItem(origin);
      void refreshWorkItems(true);
    }
  }

  function lockClaims() {
    claimSequence++;
    closeClaimEditor();
    $("operator-claims").hidden = true;
    $("claims-list").replaceChildren();
    $("claims-status").textContent = "";
    $("claims-filter").value = "submitted";
    $("claims-source").value = "cases";
  }

  async function listClaims() {
    if (!key) return;
    const seq = ++claimSequence, status = $("claims-filter").value;
    const store = $("claims-source").value === "store";
    const query = status ? `?status=${encodeURIComponent(status)}` : "";
    $("claims-status").textContent = "正在读取退换申请…";
    try {
      const sources = store ? [storeReturnsPath, storeClaimsPath] : [claimsPath];
      const results = await Promise.all(sources.map(path=>request(path + query)));
      await claimLocale;
      if (seq !== claimSequence) return;
      const claims = results.flatMap(result=>result.claims);
      if (store) claims.sort((a,b)=>b.created.localeCompare(a.created));
      $("claims-list").replaceChildren(...claims.map(record => {
        const item = element("article", "ticket-item", "");
        item.dataset.claimId = record.id;
        item.append(element("h3", "", claimStatus(record)),
          element("p", "caption", `${claimDescription(record)} · 申请尾号 ${record.id.slice(-8)}`));
        const button = element("button", "quiet-button", "查看退换申请");
        button.type = "button";
        button.onclick = () => { closeClaimEditor(); $("claim-editor").showModal(); loadClaim(record.id); };
        item.append(button);
        return item;
      }));
      $("claims-status").textContent = claims.length ? `${claims.length} 条申请` :
        `${store ? "新下订单" : "历史订单"}中暂无${status ? $("claims-filter").selectedOptions[0].textContent : "退换"}申请。`;
      if (!claims.length) {
        const actions = element("div", "claims-empty", "");
        if (status) {
          const all = element("button", "quiet-button", "查看全部状态");
          all.type = "button";
          all.onclick = () => {
            $("claims-filter").value = "";
            $("claims-filter").dispatchEvent(new Event("change", {bubbles:true}));
            document.querySelector('#operator-claims .desk-filter[aria-label="退换申请状态"] [aria-pressed="true"]').focus();
          };
          actions.append(all);
        }
        const products = element("button", "quiet-button", "浏览商品目录");
        products.type = "button";
        products.onclick = () => showSection("operator-catalog", true);
        actions.append(products);
        $("claims-list").append(actions);
      }
    } catch (error) {
      if (seq !== claimSequence) return;
      if (error.status === 401 || error.status === 403) return lock("值班验证失效，请重新登录。");
      $("claims-list").replaceChildren();
      $("claims-status").textContent = "申请列表读取失败，请刷新重试。";
    }
  }

  function claimControls() {
    const action = $("claim-action").value;
    const quality = claim?.kind === "exchange" && action === "approve";
    const unshipped = action === "close_unshipped";
    const receipt = action === "receive";
    const finalize = action === "finalize_receipt";
    $("claim-quality-label").hidden = !quality;
    $("claim-quality").required = !!quality;
    $("claim-unshipped-label").hidden = !unshipped;
    $("claim-unshipped").required = unshipped;
    $("claim-receipt-label").hidden = !receipt;
    $("claim-receipt").required = receipt;
    if (receipt) {
      const remaining = claim.quantity - claim.received_quantity;
      const unit = claim.purchase?.unit || "件";
      $("claim-receipt-caption").textContent = `本次实际收货数量（${unit}）`;
      $("claim-receipt").max = remaining;
      if (remaining === 1 && !$("claim-receipt").value) $("claim-receipt").value = "1";
    }
    $("claim-remaining-label").hidden = !finalize;
    $("claim-remaining").required = finalize;
    const custody = action === "reconcile_custody";
    $("claim-custody-label").hidden = $("claim-reconciled-label").hidden = !custody;
    $("claim-custody").required = $("claim-reconciled").required = custody;
    if (custody) {
      $("claim-reconciled-caption").textContent = `本次核实数量（${claim.purchase?.unit || "件"}），待核对 ${claim.held_quantity}`;
      $("claim-reconciled").max = claim.held_quantity;
      if (claim.held_quantity === 1 && !$("claim-reconciled").value) $("claim-reconciled").value = "1";
    }
    const dispatch = action === "dispatch_replacement";
    const correction = action === "correct_replacement_tracking";
    const voidShipment = action === "void_unshipped_replacement";
    const delivery = action === "confirm_replacement_delivery";
    $("claim-dispatch").hidden = !(dispatch || correction);
    $("claim-dispatch-title").textContent = correction ? "更正当前换发运单" : "登记模拟换发";
    $("claim-delivery-label").hidden = !delivery;
    $("claim-same-parcel-label").hidden = !correction;
    $("claim-not-dispatched-label").hidden = !voidShipment;
    $("claim-carrier").required = $("claim-tracking").required = dispatch || correction;
    $("claim-same-parcel").required = correction;
    $("claim-not-dispatched").required = voidShipment;
    $("claim-delivery").required = delivery;
    if (dispatch) $("claim-dispatch-quantity").textContent = `按仓库实收换发 ${claim.received_quantity} ${claim.purchase?.unit || "件"}同款商品。`;
    if (correction) $("claim-dispatch-quantity").textContent = `当前运单 ${claim.replacement_shipment.tracking}，更正同一包裹的承运和运单登记。`;
    for (const id of ["claim-action", "claim-note", "claim-quality", "claim-unshipped", "claim-receipt", "claim-remaining",
                      "claim-custody", "claim-reconciled", "claim-carrier", "claim-tracking", "claim-delivery", "claim-same-parcel", "claim-not-dispatched"])
      $(id).disabled = claimSaving || !!claimPending;
    $("claim-submit").disabled = claimSaving;
    $("claim-close").disabled = claimSaving;
    $("claim-submit").textContent = claimPending ? "按原操作重试" : "确认更新申请";
  }

  function renderClaim(record) {
    if (!Object.hasOwn(record,"product_detail") && claim?.id === record.id)
      record.product_detail = claim.product_detail;
    claim = record;
    const holder = $("claim-detail");
    holder.replaceChildren(element("p", "copy", claimDescription(record)),
      element("p", "caption", `顾客 ${record.customer_id} · 申请 ${record.id}`),
      element("p", "", claimStatus(record)), element("p", "copy", `申请原因：${record.reason}`),
      productDetail(record.product_detail));
    const unit = record.purchase?.unit || "件";
    if (record.received_quantity) {
      holder.append(element("p", "", `仓库累计实收 ${record.received_quantity} / ${record.quantity} ${unit}`));
    }
    if (record.kind === "return" && Number.isSafeInteger(record.refund_cents)) {
      holder.append(element("p", "", `申请金额 ¥${(record.refund_cents / 100).toFixed(2)}`));
    }
    if (record.return_handoff) {
      const handoff = record.return_handoff;
      const details = handoff.mode === "courier" ? `${handoff.carrier} · ${handoff.tracking}` : "线下交回";
      holder.append(element("p", "copy", `顾客登记交接：${details} · ${handoff.recorded_at}`));
      if (record.status === "approved") holder.append(element("p", "caption", "请核对实物后再确认仓库收货。"));
    }
    if (record.replacement_shipment) {
      const shipping = record.replacement_shipment;
      holder.append(element("p", "", `换发 ${shipping.quantity} ${unit} · ${shipping.carrier} · 运单 ${shipping.tracking}`));
      holder.append(element("p", "caption", `登记 ${shipping.dispatched_at}${shipping.delivered_at ? ` · 已核实签收 ${shipping.delivered_at}` : " · 待核实签收"}`));
    } else if (record.legacy_exchange_unverified) {
      holder.append(element("p", "caption", "历史换货已有结案记录，尚缺换发和签收凭据。"));
    }
    for (const entry of record.ledger || []) {
      holder.append(element("p", "", entry.kind === "refund" ? `已记录模拟退款 ¥${(entry.amount_cents / 100).toFixed(2)}`
        : `已记录模拟换发 ${entry.quantity} ${unit}`));
    }
    if (record.timeline?.length) {
      const list = element("ul", "", "");
      for (const step of record.timeline) {
        const label = step.quantity_received ? `仓库本次实收 ${step.quantity_received} ${unit}`
          : step.action === "record_handoff" ? (step.corrected_handoff ? "顾客更正退件交接" : "顾客登记退件交接")
          : step.action === "reconcile_custody" ? `${step.custody_outcome === "returned_to_customer" ? "顾客已收回原商品" : "核实并非该行原件"} ${step.quantity_reconciled} ${unit}`
          : step.action === "finalize_receipt" ? "结束分批收货"
          : step.action === "correct_replacement_tracking" ? `换发运单 ${step.previous_tracking} 已更正为 ${step.tracking}`
          : step.action === "void_unshipped_replacement" ? `未交寄运单 ${step.previous_tracking} 已作废` : claimStates[step.to_status];
        list.append(element("li", "", `${label} · ${step.note}`));
      }
      holder.append(list);
    }
    const actions = record.allowed_actions || [];
    $("claim-action-form").reset();
    $("claim-action").replaceChildren(new Option("请选择动作", ""), ...actions.map(action => new Option(claimActions[action], action)));
    $("claim-action-form").hidden = !actions.length;
    claimControls();
  }

  async function loadClaim(id, outcome = "") {
    const seq = ++claimEditorVersion;
    $("claim-action-form").hidden = true;
    $("claim-outcome").textContent = "正在读取申请…";
    try {
      const {claim: record} = await request(claimPath(id));
      await claimLocale;
      if (seq !== claimEditorVersion) return;
      renderClaim(record);
      $("claim-outcome").textContent = outcome;
    } catch (error) {
      if (seq !== claimEditorVersion) return;
      if (error.status === 401 || error.status === 403) return lock("值班验证失效，请重新登录。");
      $("claim-outcome").textContent = "申请读取失败，请关闭后重新打开核对。";
    }
  }

  async function saveClaim(event) {
    event.preventDefault();
    if (!claim || claimSaving) return;
    const action = $("claim-action").value, note = $("claim-note").value.trim();
    if (!claimPending && (!note || !claim.allowed_actions?.includes(action))) return;
    const id = claim.id, seq = claimEditorVersion;
    claimPending ||= {action, note, expected_revision: claim.revision, request_id: crypto.randomUUID(),
      ...(claim.kind === "exchange" && action === "approve" && {quality_verified: $("claim-quality").checked}),
      ...(action === "close_unshipped" && {return_not_handed_off: $("claim-unshipped").checked}),
      ...(action === "receive" && {quantity_received: $("claim-receipt").valueAsNumber}),
      ...(action === "reconcile_custody" && {custody_outcome: $("claim-custody").value, quantity_reconciled: $("claim-reconciled").valueAsNumber}),
      ...(["dispatch_replacement", "correct_replacement_tracking"].includes(action) && {carrier: $("claim-carrier").value.trim(), tracking: $("claim-tracking").value.trim()}),
      ...(action === "correct_replacement_tracking" && {previous_tracking: claim.replacement_shipment.tracking, same_parcel_verified: $("claim-same-parcel").checked}),
      ...(action === "void_unshipped_replacement" && {previous_tracking: claim.replacement_shipment.tracking, not_dispatched_verified: $("claim-not-dispatched").checked}),
      ...(action === "confirm_replacement_delivery" && {delivery_confirmed: $("claim-delivery").checked}),
      ...(action === "finalize_receipt" && {remaining_not_returning: $("claim-remaining").checked})};
    claimSaving = true;
    claimControls();
    $("claim-outcome").textContent = "正在更新申请…";
    try {
      const {claim: result} = await request(claimPath(id) + "/transition", claimPending);
      if (seq !== claimEditorVersion) return;
      if (result?.id !== id || !result.timeline?.some(step => step.revision === claimPending.expected_revision + 1
          && step.actor === "operator" && step.action === claimPending.action && step.note === claimPending.note)) {
        throw new Error("操作结果待核对");
      }
      claimPending = null;
      claimSaving = false;
      renderClaim(result);
      $("claim-outcome").textContent = "已更新申请，顾客可在售后页查看。";
      if (claimWorkbenchOrigin) void refreshWorkItems(true, true);
      else void listClaims();
    } catch (error) {
      if (seq !== claimEditorVersion) return;
      if (error.status === 401 || error.status === 403) return lock("值班验证失效，请重新登录。");
      claimSaving = false;
      if (error.status === 409 || error.status === 404) {
        claimPending = null;
        const message = error.status === 409 ? error.message : "申请已变化，请按最新状态重新核对。";
        await loadClaim(id, message);
        void listClaims();
      } else if (error.status === 400 || error.status === 413) {
        claimPending = null;
        $("claim-outcome").textContent = "操作说明或选项未通过校验，请检查。";
      } else {
        $("claim-outcome").textContent = "未确认提交结果。请按原操作重试，或关闭后查看最新状态。";
      }
      claimControls();
    }
  }

  $("claims-filter").onchange = $("claims-source").onchange = $("claims-refresh").onclick = listClaims;
  $("claim-close").onclick = dismissClaimEditor;
  $("claim-editor").addEventListener("cancel", event => {
    event.preventDefault();
    if (!claimSaving) dismissClaimEditor();
  });
  $("claim-action").onchange = () => {
    $("claim-quality").checked = $("claim-unshipped").checked = $("claim-remaining").checked = false;
    $("claim-receipt").value = "";
    $("claim-custody").value = $("claim-reconciled").value = "";
    $("claim-carrier").value = $("claim-tracking").value = "";
    $("claim-delivery").checked = $("claim-same-parcel").checked = $("claim-not-dispatched").checked = false;
    claimControls();
  };
  $("claim-action-form").onsubmit = saveClaim;

  const customerSessionsPath = "/api/commerce/operator/customers";
  let sessionPanelRevision = 0;
  let sessionPanelBusy = false;

  function clearIssuedToken() {
    $("session-new-token").value = "";
    delete $("session-new-token").dataset.sessionId;
    $("session-secret").hidden = true;
  }

  function sessionPanelControls() {
    const selected = !!$("session-customer").value;
    $("session-customer").disabled = sessionPanelBusy;
    for (const id of ["session-invite", "session-issue", "session-ttl", "session-refresh"]) {
      $(id).disabled = sessionPanelBusy || !selected;
    }
    for (const button of $("session-list").querySelectorAll("button")) button.disabled = sessionPanelBusy;
  }

  function resetSessionsPanel() {
    sessionPanelRevision++;
    sessionPanelBusy = false;
    clearIssuedToken();
    $("session-issue-form").reset();
    $("session-customer").replaceChildren(new Option("请选择模拟顾客", ""));
    $("session-list").replaceChildren();
    $("session-admin-status").textContent = "";
    sessionPanelControls();
  }

  function lockSessions() {
    resetSessionsPanel();
    $("sessions-panel").open = false;
    $("operator-sessions").hidden = true;
  }

  function sessionsPath(customer) {
    return `${customerSessionsPath}/${encodeURIComponent(customer)}/sessions`;
  }

  async function sessionPanelWork(task, fallback) {
    if (sessionPanelBusy || !key || !$("sessions-panel").open) return;
    const seq = sessionPanelRevision;
    const valid = () => seq === sessionPanelRevision && !!key && $("sessions-panel").open;
    sessionPanelBusy = true;
    sessionPanelControls();
    $("session-admin-status").textContent = "正在处理…";
    try {
      await task(valid);
    } catch (error) {
      if (!valid()) return;
      if (error.status === 401 || error.status === 403) return lock("值班验证失效，请重新登录。");
      $("session-admin-status").textContent = fallback;
    } finally {
      if (valid()) {
        sessionPanelBusy = false;
        sessionPanelControls();
      }
    }
  }

  async function renderSessions(customer,valid) {
    const {sessions} = await request(sessionsPath(customer));
    if (!valid() || $("session-customer").value !== customer) return;
    const container = $("session-list");
    container.replaceChildren();
    if (!sessions.length) container.append(element("p", "caption", "暂无有效会话。"));
    for (const record of sessions) {
      const row = element("div", "ticket-item", "");
      const tail = record.session_id.slice(-8);
      row.append(element("p", "caption", `会话尾号 ${tail} · 有效至 ${new Date(record.expires_at).toLocaleString("zh-CN")}`));
      const revoke = element("button", "quiet-button", "撤销顾客会话…");
      revoke.type = "button";
      revoke.onclick = () => {
        if (!window.confirm(`撤销 ${customer} 的会话 ${tail}？该令牌将无法继续访问订单。`)) return;
        void sessionPanelWork(async valid => {
          await request(`${sessionsPath(customer)}/${encodeURIComponent(record.session_id)}/revoke`, {});
          if (!valid()) return;
          if ($("session-new-token").dataset.sessionId === record.session_id) clearIssuedToken();
          await renderSessions(customer,valid);
          if (valid()) $("session-admin-status").textContent = "会话已撤销。";
        },"撤销结果暂未确认。请刷新会话列表核对。");
      };
      row.append(revoke);
      container.append(row);
    }
  }

  async function refreshCustomerSessions() {
    const customer = $("session-customer").value;
    if (!customer) return;
    $("session-list").replaceChildren();
    await sessionPanelWork(async valid => {
      await renderSessions(customer,valid);
      if (valid()) $("session-admin-status").textContent = "";
    },"有效会话读取失败，请刷新重试。");
  }

  $("sessions-panel").addEventListener("toggle", () => {
    if (!$("sessions-panel").open) return resetSessionsPanel();
    void sessionPanelWork(async valid => {
      const {customers} = await request(customerSessionsPath);
      if (!valid()) return;
      $("session-customer").replaceChildren(new Option("请选择模拟顾客", ""),
        ...customers.map(id => new Option({CUST001:"顾客一 · CUST001", CUST002:"顾客二 · CUST002"}[id] || id,id)));
      $("session-admin-status").textContent = "";
    },"顾客列表读取失败，请关闭再打开面板。");
  });
  $("session-customer").onchange = () => { clearIssuedToken(); void refreshCustomerSessions(); };
  $("session-refresh").onclick = refreshCustomerSessions;
  $("session-forget-token").onclick = clearIssuedToken;
  $("session-new-token").onfocus = event => event.currentTarget.select();
  $("session-issue-form").onsubmit = (event) => {
    event.preventDefault();
    const customer = $("session-customer").value, ttl_minutes = $("session-ttl").valueAsNumber;
    if (!customer || !Number.isInteger(ttl_minutes)) return;
    const invite = event.submitter !== $("session-issue");
    clearIssuedToken();
    void sessionPanelWork(async valid => {
      if (invite) {
        const {invite: issued} = await request(`${customerSessionsPath}/${encodeURIComponent(customer)}/invites`, {ttl_minutes});
        if (!valid() || $("session-customer").value !== issued.customer_id) return;
        $("session-secret-label").textContent = "一次性领取码";
        $("session-new-token").value = issued.code;
        $("session-secret-help").textContent = "请私下发给对应顾客，让顾客在登录页选择「使用领取码」。此码在 "
          + new Date(issued.expires_at).toLocaleString("zh-CN") + " 前可使用一次。";
        $("session-secret").hidden = false;
        $("session-admin-status").textContent = "已生成一次性领取码。";
        return;
      }
      const {session} = await request(sessionsPath(customer),{ttl_minutes});
      if (!valid() || $("session-customer").value !== session.customer_id) return;
      const field = $("session-new-token");
      field.value = session.token;
      field.dataset.sessionId = session.session_id;
      $("session-secret-label").textContent = "新令牌";
      $("session-secret-help").textContent = "请私下交给对应顾客，在顾客登录页粘贴。关闭面板会清除显示。";
      $("session-secret").hidden = false;
      $("session-admin-status").textContent = "已签发临时令牌。";
      try {
        await renderSessions(customer,valid);
      } catch (error) {
        if (error.status === 401 || error.status === 403) throw error;
        if (valid()) $("session-admin-status").textContent = "令牌已签发，会话列表暂未刷新。";
      }
    },invite ? "领取码未显示，请重新生成。" : "签发结果暂未确认。请先刷新有效会话再决定是否重签。");
  };

  let manualReview, pendingReview;

  function resetManualReview() {
    manualReview = pendingReview = null;
    $("operator-review").hidden = true;
    $("operator-review-outcome").value = "reply";
    $("operator-review-quantity").value = "";
    $("operator-review-confirmed").checked = false;
    renderManualReview();
  }

  function renderManualReview() {
    const outcome = $("operator-review-outcome").value;
    const refund = !!manualReview && outcome === "refund";
    const decision = !!manualReview && outcome !== "reply";
    $("operator-review-count").hidden = !refund;
    $("operator-review-fact").hidden = !decision;
    const quantity = $("operator-review-quantity");
    const confirmed = $("operator-review-confirmed");
    quantity.required = refund;
    confirmed.required = decision;
    for (const id of ["operator-review-outcome", "operator-review-quantity", "operator-review-confirmed"])
      $(id).disabled = saving || !!pendingReview;
    const count = quantity.valueAsNumber;
    const amount = refund && Number.isInteger(count) && count > 0 && count <= manualReview.max_quantity
      ? ` · 模拟退款 ¥${(count * manualReview.unit_cents / 100).toFixed(2)}` : "";
    $("operator-review-amount").textContent = amount;
  }

  function reviewPath(id) {
    return `/api/commerce/operator/order-line-tickets/${encodeURIComponent(id)}/review`;
  }

  async function loadManualReview(ticket) {
    if (!ticket.topic.includes(" · 商品行 ")) return;
    const generation = editorGeneration;
    try {
      const {review} = await request(reviewPath(ticket.id));
      if (generation !== editorGeneration || !review) return;
      manualReview = review;
      const {order_id, line_id, product, edition, unit, unit_cents, max_quantity, already_refunded} = review;
      const cap = already_refunded ? "原工单已办理退款" : `可办上限 ${max_quantity} ${unit}`;
      $("operator-review-scope").textContent = `${order_id} · ${line_id} · ${product}（${edition}） · 每${unit}实付 ¥${(unit_cents / 100).toFixed(2)} · ${cap}`;
      $("operator-review-unit").textContent = `退款数量（${unit}）`;
      $("operator-review-quantity").max = max_quantity;
      $("operator-review-outcome").querySelector('option[value="refund"]').disabled = max_quantity === 0;
      $("operator-review").hidden = false;
      renderManualReview();
    } catch (error) {
      if (generation !== editorGeneration) return;
      if (error.status === 401 || error.status === 403) lock("验证未通过，请重新输入本机值班密钥。");
      else $("operator-outcome").textContent = "订单审核资料暂不可用。可刷新后核对。";
    }
  }

  function prepareManualReview(text) {
    const outcome = $("operator-review-outcome").value;
    if (!manualReview || outcome === "reply") return null;
    pendingReview ||= {request_id: crypto.randomUUID(), outcome, note: text,
      verified: $("operator-review-confirmed").checked,
      ...(outcome === "refund" && {quantity: $("operator-review-quantity").valueAsNumber})};
    return pendingReview;
  }

  $("operator-review-outcome").onchange = () => {
    $("operator-review-confirmed").checked = false;
    renderManualReview();
  };
  $("operator-review-quantity").oninput = renderManualReview;

  const logisticsPath = "/api/operator/store-logistics";
  const logisticsActions = {ship: "登记发货", out_for_delivery: "登记开始派送", tracking: "更新运单"};
  const deliveryStates = {
    pending: "待发货", shipped: "已发货", out_for_delivery: "派送中", received: "已收货", cancelled: "已取消"
  };
  const dateFormat = new Intl.DateTimeFormat("zh-CN", {dateStyle:"medium", timeStyle:"short", timeZone:"Asia/Shanghai"});
  const formatDate = source => {
    if (!source) return "";
    const normalized = /(?:Z|[+-]\d\d:\d\d)$/.test(source) ? source : source.replace(" ", "T") + "+08:00";
    const date = new Date(normalized);
    return Number.isNaN(+date) ? source : dateFormat.format(date);
  };
  const logisticsFilter = $("logistics-filter");
  for (const [value, label] of Object.entries(deliveryStates)) logisticsFilter.add(new Option(label, value));
  let listGeneration = 0, feedGeneration = 0, shipmentGeneration = 0;
  let logisticsPage = 1, workbenchPage = 1, queryTimer;
  let lastFeed = "", feedReading = false, feedNeedsRefresh = false;
  let shipment = null, shipmentUnitId = "", shipmentDraft = null, shipmentBusy = false;
  const shipmentDialog = $("logistics-editor");

  function applicableActions(order) {
    return (order.logistics_actions || []).filter(action => Object.hasOwn(logisticsActions, action));
  }
  function activeShipmentUnit() {
    return shipment?.shipment_units?.find(unit => unit.id === shipmentUnitId);
  }
  function shipmentUnitLabel(unit) {
    return unit.scope === "order" ? "整单配送" : "原发包裹 " + unit.ordinal;
  }
  function shipmentTracking(order) {
    if (order.shipment_units?.length) {
      return order.shipment_units.map(unit => unit.tracking ? "运单号 " + unit.tracking : "")
        .filter(Boolean).join(" · ");
    }
    return [order.shipment?.carrier, (order.shipment?.tracking || order.tracking) &&
      "运单号 " + (order.shipment?.tracking || order.tracking)].filter(Boolean).join(" · ");
  }
  function renderPager(id, paging, onPage) {
    const nav = $(id);
    const previous = nav.querySelector('[data-page="previous"]');
    const next = nav.querySelector('[data-page="next"]');
    nav.hidden = paging.pages < 2;
    previous.disabled = paging.page <= 1;
    next.disabled = paging.page >= paging.pages;
    nav.querySelector('[data-page="position"]').textContent = "第 " + paging.page + " / " + paging.pages + " 页";
    previous.onclick = () => onPage(paging.page - 1);
    next.onclick = () => onPage(paging.page + 1);
  }
  function renderLogistics(orders, paging) {
    const list = $("logistics-list");
    list.replaceChildren(...orders.map(order => {
      const row = element("article", "shipment-row", "");
      row.dataset.orderId = order.id;
      const body = element("div", "", "");
      const title = element("div", "shipment-row-heading", "");
      const tag = element("span", "ticket-state", order.status || deliveryStates[order.stage]);
      tag.dataset.stage = order.stage;
      title.append(element("h3", "", order.id), tag);
      const names = (order.lines || []).filter(line => line.quantity !== 0)
        .map(line => line.name + (line.quantity ? " × " + line.quantity : "")).join("、");
      body.append(title, element("p", "shipment-items", names || "暂无商品"));
      const summary = [order.owner, shipmentTracking(order), formatDate(order.created)].filter(Boolean);
      if (summary.length) body.append(element("p", "caption", summary.join(" · ")));
      const button = element("button", "quiet-button", applicableActions(order).length ? "管理物流" : "查看物流");
      button.type = "button";
      button.onclick = () => openLogistics(order.id);
      row.append(body, button);
      return row;
    }));
    if (!orders.length) list.append(element("p", "workbench-empty", "没有符合当前条件的订单。"));
    $("logistics-status").textContent = "共 " + paging.total + " 笔订单";
    renderPager("logistics-pages", paging, page => {
      logisticsPage = page;
      void listLogistics();
    });
  }
  async function listLogistics() {
    if (!key) return;
    clearTimeout(queryTimer);
    const seq = ++listGeneration;
    const params = new URLSearchParams({page: logisticsPage, q: $("logistics-query").value.trim(),
      stage: logisticsFilter.value});
    $("logistics-status").textContent = "正在读取订单…";
    try {
      const result = await request(logisticsPath + "?" + params);
      if (seq !== listGeneration) return;
      if (!Array.isArray(result.orders) || !result.paging) throw new Error();
      logisticsPage = result.paging.page;
      renderLogistics(result.orders, result.paging);
    } catch (error) {
      if (seq !== listGeneration) return;
      if (error.status === 401 || error.status === 403) return lock("值班验证失效，请重新登录。");
      $("logistics-status").textContent = "订单暂时无法更新，请刷新重试。";
    }
  }
  function shipmentControls() {
    const action = $("logistics-action").value;
    const reference = action === "ship" || action === "tracking";
    const editingBlocked = shipmentBusy || Boolean(shipmentDraft);
    const form = $("logistics-form");
    form.hidden = !shipment || !applicableActions(activeShipmentUnit() || shipment).length;
    const selector = $("logistics-unit");
    if (selector) selector.disabled = editingBlocked;
    $("logistics-reference").hidden = !reference;
    $("logistics-close").disabled = shipmentBusy;
    $("logistics-action").disabled = editingBlocked;
    for (const id of ["logistics-carrier", "logistics-tracking"]) {
      $(id).disabled = !reference || editingBlocked;
      $(id).required = reference;
    }
    $("logistics-save").disabled = shipmentBusy || !(action || shipmentDraft);
    $("logistics-save").textContent = shipmentDraft ? "按原操作重试" : "保存物流";
  }
  function renderShipment(order, selected = shipmentUnitId) {
    shipment = order;
    const units = order.shipment_units || [];
    shipmentUnitId = (units.find(unit => unit.id === selected) ||
      units.find(unit => applicableActions(unit).length) || units[0])?.id || "";
    const unit = activeShipmentUnit();
    $("logistics-order-heading").textContent = "物流详情 · " + order.id;
    const detail = $("logistics-detail");
    detail.replaceChildren(element("p", "shipment-summary",
      [unit ? deliveryStates[unit.stage] : order.status || deliveryStates[order.stage], order.owner,
        unit ? [unit.carrier, unit.tracking && "运单号 " + unit.tracking].filter(Boolean).join(" · ") : shipmentTracking(order)]
        .filter(Boolean).join(" · ")));
    if (units.length > 1) {
      const label = element("label", "", "配送包裹");
      const selector = element("select", "", "");
      selector.id = "logistics-unit";
      for (const entry of units) {
        selector.add(new Option([shipmentUnitLabel(entry), entry.tracking].filter(Boolean).join(" · "), entry.id));
      }
      selector.value = shipmentUnitId;
      selector.onchange = () => {
        renderShipment(order, selector.value);
        $("logistics-editor-status").textContent = "";
        $("logistics-unit").focus();
      };
      label.append(selector);
      detail.append(label);
    } else if (unit) {
      detail.append(element("p", "caption", shipmentUnitLabel(unit)));
    }
    if (order.delivery) {
      detail.append(element("p", "caption", ["收货点", order.delivery.label, order.delivery.location]
        .filter(Boolean).join(" · ")));
    }
    const lines = element("ul", "shipment-products", "");
    for (const line of order.lines || []) {
      const quantity = unit?.scope === "parcel" ? unit.items.find(item => item.line_id === line.sku)?.quantity || 0 : line.quantity;
      if (quantity === 0) continue;
      lines.append(element("li", "", line.name + (quantity ? " × " + quantity : "")));
    }
    if (lines.children.length) detail.append(lines);
    const updates = unit?.events?.map(event => ({...event, at: event.recorded_at,
      label: event.action === "receive" ? "顾客确认收货" : logisticsActions[event.action]})) || [];
    const seedHistory = unit?.scope === "parcel" ? (order.parcels.find(parcel => parcel.id === unit.id)?.events || [])
      .filter(step => !step.actor).map(step => ({label: step.status, at: step.date})) : (order.timeline || [])
      .filter(step => !unit || !(step.parcel_id || step.recorded_receipt));
    const history = [...seedHistory, ...updates];
    if (history.length) {
      const timeline = element("ol", "shipment-timeline", "");
      for (const step of history.slice().reverse()) {
        timeline.append(element("li", "",
          [step.label, formatDate(step.at), step.carrier, step.tracking].filter(Boolean).join(" · ")));
      }
      detail.append(element("h3", "shipment-timeline-heading", "物流记录"), timeline);
    }
    $("logistics-action").replaceChildren(...applicableActions(unit || order)
      .map(action => new Option(logisticsActions[action], action)));
    const reference = unit || order.shipment;
    $("logistics-carrier").value = reference?.carrier || "";
    $("logistics-tracking").value = reference?.tracking || "";
    shipmentControls();
  }
  function resetShipment() {
    shipmentGeneration++;
    shipment = shipmentDraft = null;
    shipmentUnitId = "";
    shipmentBusy = false;
    if (shipmentDialog.open) shipmentDialog.close();
    $("logistics-form").reset();
    $("logistics-detail").replaceChildren();
    $("logistics-order-heading").textContent = "物流详情";
    $("logistics-editor-status").textContent = "";
    shipmentControls();
  }
  async function openLogistics(id, message = "", unitId = "") {
    resetShipment();
    const seq = shipmentGeneration;
    const status = $("logistics-editor-status");
    $("logistics-order-heading").textContent = "物流详情 · " + id;
    status.textContent = message || "正在读取物流…";
    shipmentDialog.showModal();
    try {
      const {order} = await request(logisticsPath + "?id=" + encodeURIComponent(id));
      if (seq !== shipmentGeneration) return;
      if (order?.id !== id) throw new Error();
      renderShipment(order, unitId);
      status.textContent = message;
    } catch (error) {
      if (seq !== shipmentGeneration) return;
      if (error.status === 401 || error.status === 403) return lock("值班验证失效，请重新登录。");
      status.textContent = "物流详情暂时无法读取，请关闭后重新打开。";
    }
  }
  async function updateShipment(event) {
    event.preventDefault();
    if (!shipment || shipmentBusy) return;
    const status = $("logistics-editor-status");
    if (!shipmentDraft) {
      const action = $("logistics-action").value;
      const unit = activeShipmentUnit();
      if (!applicableActions(unit || shipment).includes(action)) return;
      const update = {order_id: shipment.id, action, expected_stage: unit?.stage || shipment.stage,
        expected_revision: (unit || shipment.shipment)?.revision || 0};
      if (unit) update.parcel_id = unit.id;
      if (action === "ship") update.expected_delivery_updated_at = shipment.delivery_updated_at ?? null;
      if (action === "ship" || action === "tracking") {
        update.carrier = $("logistics-carrier").value.trim();
        update.tracking = $("logistics-tracking").value.trim();
        if (!update.carrier || !/^[A-Za-z0-9-]{4,32}$/.test(update.tracking)) {
          status.textContent = "请填写承运商。运单号使用 4 至 32 位字母、数字或连字符。";
          $(update.carrier ? "logistics-tracking" : "logistics-carrier").focus();
          return;
        }
      }
      shipmentDraft = {...update, request_id: crypto.randomUUID()};
    }
    const update = shipmentDraft;
    const seq = shipmentGeneration;
    shipmentBusy = true;
    shipmentControls();
    status.textContent = "正在保存物流…";
    let refreshRows = false;
    try {
      const result = await request(logisticsPath, update);
      if (seq !== shipmentGeneration) return;
      if (result.order?.id !== update.order_id) throw new Error();
      shipmentDraft = null;
      renderShipment(result.order);
      status.textContent = "已保存，顾客可在订单中查看最新物流。";
      refreshRows = true;
    } catch (error) {
      if (seq !== shipmentGeneration) return;
      if (error.status === 401 || error.status === 403) return lock("值班验证失效，请重新登录。");
      if (error.status === 409) {
        const message = update.action === "ship" ? error.message : error.message + " 请核对最新记录，再选择操作。";
        return void openLogistics(update.order_id, message, update.parcel_id);
      }
      if (error.status && error.status < 500) {
        shipmentDraft = null;
        status.textContent = error.message;
      } else {
        status.textContent = "暂时无法确认保存结果。可按原操作重试，或关闭后查看最新记录。";
      }
    } finally {
      if (seq === shipmentGeneration) {
        shipmentBusy = false;
        shipmentControls();
        if (refreshRows) void listLogistics();
      }
    }
  }

  const workbenchTargets = {
    logistics: "查看物流", details: "查看订单", issue: "查看收货问题", queue: "查看客服工单",
    return: "查看退货", exchange: "查看换货", case_return: "查看退货", case_exchange: "查看换货"
  };
  async function openWorkItem(item, listId) {
    if (item.target === "logistics" || item.target === "details") {
      showSection("operator-logistics", true);
      void openLogistics(item.order_id, "", item.parcel_id);
    } else if (item.target === "issue") {
      showSection("operator-issues", true);
      void openIssue(item.record_id);
    } else if (item.target === "queue") {
      showSection("operator-queue", true);
      const filter = $("operator-filter");
      for (const state of ["queued", "resolved", "cancelled"]) {
        filter.value = state;
        filterUpdates.forEach(sync => sync());
        await readQueue();
        if (!key || $("operator-queue").hidden) return;
        const ticket = Array.from($("operator-list").children).find(row => row.dataset.ticketId === item.record_id);
        if (ticket) {
          const handle = ticket.querySelector(".operator-handle");
          if (handle) handle.click();
          else ticket.scrollIntoView({block: "nearest"});
          return;
        }
      }
      $("queue-status").textContent = "当前队列没有这条工单。";
    } else if (item.record_id) {
      closeClaimEditor();
      claimWorkbenchOrigin = {listId, feedId: item.id, recordId: item.record_id};
      $("claim-editor").showModal();
      void loadClaim(item.record_id);
    }
  }
  function focusWorkItem({listId, feedId, recordId}) {
    const buttons = Array.from($(listId).querySelectorAll("button[data-feed-id]"));
    const target = buttons.find(button => button.dataset.feedId === feedId) ||
      (recordId && buttons.find(button => button.dataset.recordId === recordId));
    (target || ($("workbench-refresh").disabled ? $("tab-workbench") : $("workbench-refresh"))).focus({preventScroll:true});
  }
  function workbenchList(id, items, empty) {
    const list = $(id);
    const rows = items.map((item, index) => {
      const row = element("li", "workbench-entry", "");
      const content = element("div", "workbench-entry-content", "");
      content.append(element("h4", "", item.title), element("p", "", item.message));
      const details = [];
      const isClaim = !!item.record_id && Number.isSafeInteger(item.quantity);
      if (isClaim) {
        const purchase = item.purchase;
        const unit = purchase?.unit || "件";
        const kind = item.kind === "return" ? "退货" : "换货";
        const edition = claimEdition(purchase);
        details.push(purchase?.name || item.sku, edition !== "标准款" && edition,
          `${kind} ${item.quantity} ${unit}`);
      }
      const meta = [item.order_id, isClaim && "申请尾号 " + item.record_id.slice(-8), formatDate(item.at)];
      const describedBy = [];
      for (const [suffix, parts] of [["context",details],["reference",meta]]) {
        const text = parts.filter(Boolean).join(" · ");
        if (!text) continue;
        const caption = element("p", suffix === "context" ? "caption workbench-claim-context" : "caption", text);
        caption.id = `${id}-${index}-${suffix}`;
        describedBy.push(caption.id);
        content.append(caption);
      }
      row.append(content);
      if (workbenchTargets[item.target] && (item.order_id || item.record_id)) {
        const link = element("button", "quiet-button", workbenchTargets[item.target]);
        link.type = "button";
        link.dataset.feedId = item.id;
        if (item.record_id) link.dataset.recordId = item.record_id;
        if (isClaim) link.setAttribute("aria-describedby", describedBy.join(" "));
        link.onclick = () => openWorkItem(item, id);
        row.append(link);
      }
      return row;
    });
    const active = list.contains(document.activeElement) ? document.activeElement.dataset : null;
    list.replaceChildren(...(rows.length ? rows : [element("li", "workbench-empty", empty)]));
    if (active?.feedId) focusWorkItem({listId: id, feedId: active.feedId, recordId: active.recordId});
  }
  async function refreshWorkItems(quiet = false, afterWrite = false) {
    if (!key) return;
    if (feedReading) {
      if (afterWrite) feedNeedsRefresh = true;
      return;
    }
    const seq = ++feedGeneration;
    const status = $("workbench-status");
    feedReading = true;
    $("workbench-refresh").disabled = true;
    if (!quiet) status.textContent = "正在更新工作台…";
    try {
      const {todos, notifications, paging} = await request("/api/operator/store-workbench?page=" + workbenchPage);
      await claimLocale;
      if (seq !== feedGeneration) return;
      if (!Array.isArray(todos) || !Array.isArray(notifications) || !paging) throw new Error();
      workbenchPage = paging.page;
      const snapshot = JSON.stringify([todos, notifications, paging]);
      if (lastFeed !== snapshot) {
        lastFeed = snapshot;
        $("workbench-todo-count").textContent = String(paging.total);
        renderPager("workbench-pages", paging, page => {
          if (feedReading) return;
          workbenchPage = page;
          void refreshWorkItems();
        });
        workbenchList("workbench-todos", todos, "当前没有待处理事项。");
        workbenchList("workbench-notifications", notifications, "暂无新的订单或售后动态。");
      }
      status.textContent = "";
    } catch (error) {
      if (seq !== feedGeneration) return;
      if (error.status === 401 || error.status === 403) return lock("值班验证失效，请重新登录。");
      status.textContent = "暂时无法更新工作台，请刷新重试。";
    } finally {
      if (seq === feedGeneration) {
        feedReading = false;
        $("workbench-refresh").disabled = false;
        if (feedNeedsRefresh) {
          feedNeedsRefresh = false;
          void refreshWorkItems(true);
        }
      }
    }
  }
  function resetOperations() {
    listGeneration++;
    feedGeneration++;
    clearTimeout(queryTimer);
    logisticsPage = workbenchPage = 1;
    $("logistics-pages").hidden = $("workbench-pages").hidden = true;
    lastFeed = "";
    feedReading = feedNeedsRefresh = false;
    resetShipment();
    $("logistics-query").value = "";
    logisticsFilter.value = "";
    $("workbench-refresh").disabled = false;
    for (const id of ["logistics-list", "logistics-status", "workbench-todo-count", "workbench-status",
        "workbench-todos", "workbench-notifications"]) $(id).replaceChildren();
  }
  $("logistics-query").oninput = () => {
    ++listGeneration;
    logisticsPage = 1;
    $("logistics-pages").hidden = true;
    $("logistics-status").textContent = "正在搜索订单…";
    clearTimeout(queryTimer);
    queryTimer = setTimeout(listLogistics, 200);
  };
  logisticsFilter.onchange = () => {
    logisticsPage = 1;
    void listLogistics();
  };
  $("logistics-refresh").onclick = listLogistics;
  $("logistics-close").onclick = resetShipment;
  $("logistics-action").onchange = shipmentControls;
  $("logistics-form").onsubmit = updateShipment;
  shipmentDialog.addEventListener("cancel", event => {
    event.preventDefault();
    if (!shipmentBusy) resetShipment();
  });
  $("workbench-refresh").onclick = () => refreshWorkItems();
  document.addEventListener("operator:section", event => {
    if (event.detail === "operator-logistics") void listLogistics();
    if (event.detail === "operator-workbench") void refreshWorkItems(Boolean(lastFeed));
  });
  function syncActivity() {
    document.body.toggleAttribute("data-desk-still", document.hidden);
    if (!document.hidden && !$("operator-workbench").hidden && !shipmentDialog.open && !$("claim-editor").open)
      void refreshWorkItems(true);
  }
  document.addEventListener("visibilitychange", syncActivity);
  window.setInterval(syncActivity, 15000);
  window.addEventListener("pagehide", () => lock(""));
})();
