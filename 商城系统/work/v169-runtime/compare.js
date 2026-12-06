"use strict";

const endpoint = "/api/commerce/comparison";
const form = document.querySelector("#comparison-form");
const jobs = document.querySelector("#jobs");
const add = document.querySelector("#add-job");
const run = document.querySelector("#run-jobs");
const statusLine = document.querySelector("#comparison-status");
const results = document.querySelector("#comparison-results");
const definitions = {
  read: ["查规格或件数", ["资料字段"]],
  consensus: ["两份来源是否一致", ["来源一", "来源二"]],
  difference: ["计算尺寸或件数差", ["被减项", "减项"]],
  space_fit: ["按三维外廓核对能否放下", []],
  at_most: ["单项尺寸是否超限", ["商品尺寸"]],
  purchase_quantity: ["按需求算最少买几个销售单位", []],
  match: ["比较所选接口参数", ["配件接口", "商品接口"]],
  interface_compat: ["核对配件兼容性", []],
  fit: ["检查接口和最小尺寸", ["配件接口", "支座接口", "配件尺寸", "支座最低要求"]],
  multiply: ["多个销售单位的总件数", ["每个销售单位含几件"]],
  pack: ["箱、袋多级包装总件数", ["每盒含几袋", "每袋含几件"]],
  capacity: ["按代号及用量估算配套数量", ["每包件数", "每台用量", "配件接口", "商品接口"]],
  nested: ["按多级包装、代号及用量估算配套数量", ["每盒含几袋", "每袋含几件", "每台用量", "配件接口", "商品接口"]]
};
const exact = {at_most: ["length"], match: ["code", "code"], fit: ["code", "code", "length", "length"],
               multiply: ["count"], pack: ["count", "count"], capacity: ["count", "count", "code", "code"],
               nested: ["count", "count", "count", "code", "code"]};
let catalogue = [];
let productNames = new Map();
let sequence = 0;
let busy = false;

function element(tag, text, parent) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  if (parent) parent.append(node);
  return node;
}

function options(control, pairs) {
  control.replaceChildren(new Option("请选择", ""), ...pairs.map(([key, title]) => new Option(title, key)));
}

function choices(control, values) {
  options(control, [...new Set(values)].map(value => [value, productNames.get(value) || value]));
}

function select(parent, title) {
  const control = element("select", "", element("label", title, parent));
  control.setAttribute("aria-label", title);
  control.required = true;
  return control;
}

function kind(unit) {
  return ["mm", "cm", "m"].includes(unit) ? "length" : unit;
}

function selectInput(parent, title, requiredKind, sourceRequired) {
  const group = element("div", "", parent);
  element("strong", title, group);
  const product = select(group, "商品");
  const condition = select(group, "工况或款式");
  const field = select(group, "字段");
  const source = select(group, "来源");
  source.required = sourceRequired;
  const applicable = catalogue.filter(row => row.status === "active" && Object.values(row.fields)
    .some(value => !requiredKind || requiredKind === kind(value.unit)));
  function scoped() {
    return applicable.filter(row => row.product === product.value && row.condition === condition.value);
  }
  function fields() {
    const available = scoped().flatMap(row => Object.entries(row.fields)
      .filter(([, value]) => !requiredKind || requiredKind === kind(value.unit)).map(([key]) => key));
    choices(field, available);
    sources();
  }
  function sources() {
    choices(source, scoped().filter(row => field.value in row.fields).map(row => row.source));
    if (!sourceRequired) source.options[0].textContent = "核对全部适用来源";
  }
  function conditions() {
    choices(condition, applicable.filter(row => row.product === product.value).map(row => row.condition));
    fields();
  }
  product.addEventListener("change", conditions);
  condition.addEventListener("change", fields);
  field.addEventListener("change", sources);
  choices(product, applicable.map(row => row.product));
  conditions();
  return () => {
    const selector = {product: product.value, condition: condition.value, field: field.value};
    if (source.value) selector.source = source.value;
    return selector;
  };
}

function spaceInput(parent) {
  const product = select(parent, "商品");
  const condition = select(parent, "工况或款式");
  const known = catalogue.filter(row => row.status === "active" && row.dimensions);
  const dimensions = {width: "空间净宽", height: "空间净高", depth: "空间净深"};
  choices(product, known.map(row => row.product));
  const updateConditions = () => choices(condition, known.filter(row => row.product === product.value).map(row => row.condition));
  product.onchange = updateConditions;
  updateConditions();
  function length(title, optional) {
    const input = element("input", "", element("label", `${title}（毫米）`, parent));
    input.type = "number";
    input.step = "0.000001";
    input.min = optional ? "0" : "0.000001";
    input.max = "999999999";
    input.required = !optional;
    if (optional) input.value = "0";
    return input;
  }
  const measurements = Object.entries(dimensions).map(([axis, title]) => [axis, length(title, false)]);
  const clearance = length("每侧预留", true);
  const turn = element("input", "", element("label", "允许保持直立并水平旋转 90°", parent));
  turn.type = "checkbox";
  const help = element("p", "按规则空间与商品外廓核对。门洞、把手和安装路径请另行测量。", parent);
  help.className = "caption";
  return () => ({product: product.value, condition: condition.value, rotate: turn.checked,
    clearance: clearance.value || "0", limits: Object.fromEntries(measurements.map(([axis, input]) => [axis, input.value]))});
}

function interfaceInput(parent) {
  function pair(role, title) {
    const group = element("div", "", parent);
    const product = select(group, title + "商品");
    const condition = select(group, title + "工况或款式");
    const available = catalogue.filter(row => row.status === "active" && row.interface_profile?.role === role);
    const update = () => choices(condition, available.filter(row => row.product === product.value).map(row => row.condition));
    choices(product, available.map(row => row.product));
    product.onchange = update;
    update();
    return () => ({product: product.value, condition: condition.value});
  }
  const component = pair("part", "配件");
  const target = pair("target", "主体");
  return () => ({part: component(), target: target()});
}

function purchaseInput(parent) {
  const product = select(parent, "商品");
  const condition = select(parent, "工况或款式");
  const path = select(parent, "包装层级");
  const amountLabel = element("label", "", parent);
  const label = element("span", "实际需要数量", amountLabel);
  const amount = element("input", "", amountLabel);
  amount.type = "number";
  amount.min = "1";
  amount.max = "1000000000";
  amount.step = "1";
  amount.required = true;
  const available = catalogue.filter(row => row.status === "active" && row.purchase_paths?.length);
  let paths = [];
  function updatePaths() {
    const matching = available.filter(row => row.product === product.value && row.condition === condition.value);
    paths = [...new Map(matching.flatMap(row => row.purchase_paths).map(p => [JSON.stringify(p),p])).values()];
    options(path, paths.map((p, i) => [String(i), p.fields.join(" × ") + " → 需求按" + p.required_unit + "计"]));
    updateUnit();
  }
  function updateUnit() {
    label.textContent = path.value === "" ? "实际需要数量" : "实际需要数量（" + paths[Number(path.value)].required_unit + "）";
    amount.value = "";
  }
  function updateConditions() {
    choices(condition, available.filter(row => row.product === product.value).map(row => row.condition));
    updatePaths();
  }
  product.onchange = updateConditions;
  condition.onchange = updatePaths;
  path.onchange = updateUnit;
  choices(product, available.map(row => row.product));
  updateConditions();
  return () => {
    const selected = paths[Number(path.value)];
    return {product: product.value, condition: condition.value, fields: selected.fields,
            required_unit: selected.required_unit, required_count: Number(amount.value)};
  };
}

function addJob() {
  if (jobs.children.length >= 8) return;
  const key = String(++sequence);
  const row = element("fieldset", "", jobs);
  element("legend", `查询 ${key}`, row);
  const operation = select(row, "要核对什么");
  options(operation, Object.entries(definitions).map(([op, [title]]) => [op, title]));
  const fields = element("div", "", row);
  fields.className = "inputs";
  const extra = element("div", "", row);
  const remove = element("button", "移除此项", row);
  remove.type = "button";
  remove.className = "quiet-button";
  remove.onclick = () => {
    row.remove();
    if (!jobs.children.length) addJob();
    add.disabled = jobs.children.length >= 8;
    clear();
  };
  let readers = [], number, readSpace, readPurchase, readInterface;
  operation.onchange = () => {
    const op = operation.value;
    fields.replaceChildren();
    extra.replaceChildren();
    number = undefined;
    readSpace = undefined;
    if (!op) return;
    if (op === "interface_compat") { readInterface = interfaceInput(fields); return; }
    if (op === "purchase_quantity") { readPurchase = purchaseInput(fields); return; }
    if (op === "space_fit") {
      readSpace = spaceInput(fields);
      return;
    }
    readers = definitions[op][1].map((title, i) => selectInput(fields, title, exact[op]?.[i], op === "consensus"));
    if (["multiply", "pack", "capacity", "nested", "at_most"].includes(op)) {
      const limit = op === "at_most";
      const label = element("label", limit ? "可用净尺寸（毫米）" : "购买数量（按销售单位）", extra);
      number = element("input", "", label);
      number.type = "number";
      number.min = limit ? "0" : "1";
      number.max = limit ? "999999999" : "10000";
      number.step = limit ? "0.000001" : "1";
      number.required = true;
      if (!limit) number.value = "1";
    }
  };
  row.readQuery = () => {
    const op = operation.value;
    if (op === "space_fit") return {key, op, ...readSpace()};
    if (op === "interface_compat") return {key, op, ...readInterface()};
    if (op === "purchase_quantity") return {key, op, ...readPurchase()};
    const queries = readers.map(read => read());
    if (op === "consensus") {
      const [a, b] = queries;
      if (a.product !== b.product || a.condition !== b.condition || a.field !== b.field || a.source === b.source) {
        throw new Error("核对两份来源时，请为同一商品、工况和字段选择两个不同来源。");
      }
    }
    const request = {key, op: {pack: "multiply", nested: "capacity", fit: "match"}[op] || op,
                     inputs: op === "consensus" ? [queries] : queries.map(value => [value])};
    if (op === "fit") request.minimum = [1];
    if (number) {
      if (op === "at_most") request.limit = number.value;
      else request.quantity = Number(number.value);
    }
    return request;
  };
  add.disabled = jobs.children.length >= 8;
}

function clear() {
  statusLine.textContent = "";
  results.replaceChildren();
}

function display(claim, query) {
  const row = element("article", "", results);
  row.className = "result";
  element("h2", `查询 ${claim.key}`, row);
  if (claim.interface_check) {
    const d = claim.interface_check;
    const states = {published_pair:"现行原件列明所选版本组合，所核接口参数满足要求。",
      published_exclusion:"现行制造商原件明确排除所选版本组合。",
      different_axis:"至少一项接口条件不一致，所选配件与主体的接口不匹配。",
      different_interface_family:"公布的接口系列不同。",
      missing_declaration:"已核对的参数一致，尚缺所选版本组合的适用声明。",
      missing_profile:"当前版本的接口资料不足，兼容性待确认。",
      profile_conflict:"现行接口资料冲突，兼容性待确认。",
      declaration_conflict:"适用声明与现行接口证据冲突，兼容性待确认。",
      invalid_profile:"当前接口资料的量纲无效，兼容性待确认。"};
    element("p", states[d.verdict], row);
    element("p", d.part.product + "／" + d.part.condition + " → " + d.target.product + "／" + d.target.condition, row);
    const list=element("ul", "", row);
    const labels={equal:"一致",within:"满足上限",different:"不符合",missing:"缺现行参数",conflict:"原件冲突"};
    for (const check of d.checks) {
      const show = entries => entries.map(item => item.value + (item.unit==="code" ? "" : " "+item.unit)
        + "（" + item.id + " · " + item.field + "）").join("；") || "缺证";
      const rule=check.relation === "at_most" ? "（配件值不超过主体上限）" : "";
      element("li", check.axis + rule + " " + labels[check.state] + "。配件 " + show(check.part) + "。主体 " + show(check.target) + "。", list);
    }
    if (d.declaration_refs.length) element("p", "适用声明 " + d.declaration_refs.join("、"), row);
    if (d.rejection_refs.length) element("p", "制造商排除声明 " + d.rejection_refs.join("、"), row);
  } else if (claim.status === "answered") {
    const value = claim.value;
    if (claim.purchase) {
      const p = claim.purchase;
      element("p", `最少买 ${p.minimum} ${p.sale_unit}。共 ${p.supplied} ${p.required_unit}，多 ${p.extra} ${p.required_unit}。`, row);
      element("p", `需求 ${p.required} ${p.required_unit}，每${p.sale_unit} ${p.per_sale} ${p.required_unit}。按整销售单位向上取整。`, row);
      const list = element("ul", "", row);
      for (const step of p.steps) {
        const original = step.originals.map(doc => doc.id + " " + doc.title + " · 原载 " + doc.count + " " + step.inner);
        element("li", step.field + "（" + original.join("；") + "）", list);
      }
    } else if (query.op === "space_fit") {
      element("p", value ? "按已知外廓尺寸，至少一个所选朝向满足空间条件。" : "所选朝向的外廓尺寸均超过空间条件。", row);
    } else if (typeof value === "boolean") {
      const fieldCheck = query.op === "match";
      element("p", fieldCheck ? (value ? "所选参数满足比较条件，兼容性需核对适用组合。" : "所选参数不满足比较条件。") : (value ? "满足所选条件" : "不满足所选条件"), row);
    } else {
      const item = query.inputs[0][0];
      const source = catalogue.find(doc => claim.citations.includes(doc.id) && doc.product === item.product &&
        doc.condition === item.condition && item.field in doc.fields);
      const unit = query.op === "capacity" ? " 台" : query.op === "multiply" ? " 件" :
        ({length: " 毫米", count: " " + (source?.fields[item.field]?.display_unit || "件")}[kind(source?.fields[item.field]?.unit)] || "");
      const named = query.op === "read" && query.inputs[0].length === 1 && item.source;
      element("p", named ? `按《${named}》核对：${value}${unit}` : `${value}${unit}`, row);
      if (query.op === "capacity") element("p", "数量按所选代号及用量估算。配件适用版本需单独核对。", row);
    }
  } else {
    const notices = {conflict: "现行资料互相冲突，暂不确认。", missing: "所选范围的资料不齐，暂不确认。",
      invalid: query.op === "space_fit" ? "请核对所选工况、三项净尺寸与每侧预留。" : "所选字段不能用于此计算，请检查量纲或调整字段。"};
    element("p", notices[claim.status], row);
  }
  if (claim.geometry) {
    const axis = {width: "宽", height: "高", depth: "深"};
    const states = {fits: "尺寸满足", blocked: "尺寸超限", unverified: "资料不足或冲突"};
    element("p", `每侧预留 ${claim.geometry.clearance_each_side_mm} 毫米。此处只核对摆放空间的外廓尺寸。门口、搬运转弯和安装条件需另行确认。`, row);
    for (const orientation of claim.geometry.orientations) {
      const label = orientation.orientation === "upright" ? "保持原朝向" : "保持直立并水平转向";
      element("h3", label + " · " + states[orientation.state], row);
      const list = element("ul", "", row);
      for (const item of orientation.measurements) {
        const original = claim.geometry.documents.filter(doc => item.citations.includes(doc.id) && doc.axes[item.product_axis])
          .map(doc => { const published = doc.axes[item.product_axis];
            return doc.id + " " + doc.title + " · " + published.field + " " + published.value + " " + published.unit;
          });
        const reference = original.length ? "（原载 " + original.join("；") + "）" : "";
        const message = item.state !== "answered" ? (item.state === "conflict" ? "原件存在冲突" : "缺少现行尺寸") :
          `商品${axis[item.product_axis]} ${item.product_mm} 毫米，${String(item.remaining_mm).startsWith("-") ? "超出 " + String(item.remaining_mm).slice(1) : "净余 " + item.remaining_mm} 毫米`;
        element("li", `空间${axis[item.space_axis]} ${item.opening_mm} 毫米：${message}${reference}`, list);
      }
    }
  }
  if (claim.citations.length && !claim.geometry && !claim.purchase && !claim.interface_check) {
    const list = element("ul", "", row);
    for (const id of claim.citations) {
      const doc = catalogue.find(item => item.id === id);
      if (!doc) { element("li", id, list); continue; }
      const details = element("details", "", element("li", "", list));
      element("summary", `${doc.title} · ${doc.product} · ${doc.condition}`, details);
      const values = Object.entries(doc.fields).map(([name, value]) =>
        `${name} ${value.value}${{count: " " + (value.display_unit || "件"), code: ""}[value.unit] ?? ` ${value.unit}`}`);
      element("p", `${id} · ${values.join("；")}`, details);
    }
  }
}

add.onclick = () => { addJob(); clear(); };
form.addEventListener("input", clear);
form.onsubmit = async (event) => {
  event.preventDefault();
  if (busy) return;
  clear();
  const controls = [...form.querySelectorAll("fieldset, button")].filter(item => !item.disabled);
  try {
    const request = [...jobs.children].map(row => row.readQuery());
    busy = true;
    controls.forEach(item => item.disabled = true);
    statusLine.textContent = "正在核对…";
    const response = await fetch("/api/commerce/comparison-details", {method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({jobs: request})});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error);
    data.claims.forEach((claim, i) => display(claim, request[i]));
    statusLine.textContent = `已核对 ${data.claims.length} 项。`;
  } catch (error) {
    statusLine.textContent = error.message || "核对失败，请重试。";
  } finally {
    busy = false;
    controls.forEach(item => item.disabled = false);
  }
};

(async () => {
  try {
    const data = await (window.shopfaqCompareData || fetch(endpoint).then(response => {
      if (!response.ok) throw new Error();
      return response.json();
    }));
    catalogue = data.documents;
    productNames = new Map(catalogue.filter(row => row.store?.original_name).map(row => [row.product, row.store.name]));
    addJob();
    run.disabled = false;
  } catch {
    statusLine.textContent = "商品资料暂不可用，请刷新重试。";
  }
})();
