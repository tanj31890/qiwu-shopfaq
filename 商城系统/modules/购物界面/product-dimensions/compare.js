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
  match: ["配件接口是否匹配", ["配件接口", "商品接口"]],
  fit: ["检查接口和最小尺寸", ["配件接口", "支座接口", "配件尺寸", "支座最低要求"]],
  multiply: ["多个销售单位的总件数", ["每个销售单位含几件"]],
  pack: ["箱、袋多级包装总件数", ["每盒含几袋", "每袋含几件"]],
  capacity: ["配件能装满几台商品", ["每包件数", "每台用量", "配件接口", "商品接口"]],
  nested: ["多级包装能装满几台商品", ["每盒含几袋", "每袋含几件", "每台用量", "配件接口", "商品接口"]]
};
const exact = {at_most: ["length"], match: ["code", "code"], fit: ["code", "code", "length", "length"],
               multiply: ["count"], pack: ["count", "count"], capacity: ["count", "count", "code", "code"],
               nested: ["count", "count", "count", "code", "code"]};
let catalogue = [];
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
  options(control, [...new Set(values)].map(value => [value, value]));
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
  let readers = [], number, readSpace;
  operation.onchange = () => {
    const op = operation.value;
    fields.replaceChildren();
    extra.replaceChildren();
    number = undefined;
    readSpace = undefined;
    if (!op) return;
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
  if (claim.status === "answered") {
    const value = claim.value;
    if (query.op === "space_fit") {
      element("p", value ? "按所选外廓尺寸和摆放条件可放入。" : "按所选外廓尺寸和摆放条件无法放入。", row);
    } else if (typeof value === "boolean") {
      element("p", value ? "满足所选条件" : "不满足所选条件", row);
    } else {
      const item = query.inputs[0][0];
      const source = catalogue.find(doc => claim.citations.includes(doc.id) && doc.product === item.product &&
        doc.condition === item.condition && item.field in doc.fields);
      const unit = query.op === "capacity" ? " 台" : query.op === "multiply" ? " 件" :
        ({length: " 毫米", count: " 件"}[kind(source?.fields[item.field]?.unit)] || "");
      element("p", `${value}${unit}`, row);
    }
  } else {
    const notices = {conflict: "现行资料互相冲突，暂不确认。", missing: "所选范围的资料不齐，暂不确认。",
      invalid: query.op === "space_fit" ? "请核对所选工况、三项净尺寸与每侧预留。" : "所选字段不能用于此计算，请检查量纲或调整字段。"};
    element("p", notices[claim.status], row);
  }
  if (claim.citations.length) {
    const list = element("ul", "", row);
    for (const id of claim.citations) {
      const doc = catalogue.find(item => item.id === id);
      const details = element("details", "", element("li", "", list));
      element("summary", `${doc.title} · ${doc.product} · ${doc.condition}`, details);
      const values = Object.entries(doc.fields).map(([name, value]) =>
        `${name} ${value.value}${{count: " 件", code: ""}[value.unit] ?? ` ${value.unit}`}`);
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
    const response = await fetch(endpoint, {method: "POST", headers: {"Content-Type": "application/json"},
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
    const response = await fetch(endpoint);
    if (!response.ok) throw new Error();
    catalogue = (await response.json()).documents;
    addJob();
    run.disabled = false;
  } catch {
    statusLine.textContent = "模拟资料目录暂不可用，请刷新重试。";
  }
})();
