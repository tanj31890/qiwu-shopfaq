const axes = {width:"宽", height:"高", depth:"深"};
const units = {mm:" 毫米", cm:" 厘米", m:" 米"};

function append(parent, tag, text = "", className = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = className;
  parent.append(node);
  return node;
}

function number(parent, label, {min, max, step, value = ""}) {
  const input = append(append(parent,"label",label),"input");
  Object.assign(input,{type:"number", min, max, step, value, required:true,
    inputMode:step === "1" ? "numeric" : "decimal"});
  return input;
}

function spaceForm(form) {
  append(form,"p","填写摆放位置的三边净尺寸。搬运路径和安装条件需另行核对。","store-check-copy");
  const measures=append(form,"div","","store-check-inputs");
  const lengths={min:"0.000001",max:"999999999",step:"0.000001"};
  const fields=Object.entries(axes).map(([key,title])=>[key,number(measures,"净"+title+"（毫米）",lengths)]);
  const clearance=number(measures,"每侧预留（毫米）",{...lengths,min:"0",value:"0"});
  const label=append(form,"label","","store-check-toggle");
  const rotate=append(label,"input");
  rotate.type="checkbox";
  label.append("允许保持直立并水平转向");
  return ()=>({kind:"space",limits:Object.fromEntries(fields.map(([axis,input])=>[axis,input.value])),
    clearance:clearance.value,rotate:rotate.checked});
}

function purchaseForm(form, paths) {
  const label=append(form,"label","包装层级");
  const select=append(label,"select");
  select.required=true;
  if (paths.length>1) select.append(new Option("请选择包装层级",""));
  paths.forEach((path,index)=>select.append(new Option("按"+path.sale_unit+"购买 · 需求按"+path.required_unit+"计",String(index))));
  const row=append(form,"div","","store-check-inputs");
  const actual=number(row,"实际需要数量",{min:"1",max:"1000000000",step:"1"});
  const caption=actual.parentElement.firstChild;
  const update=()=>{
    const path=select.value==="" ? null : paths[Number(select.value)];
    caption.textContent=path ? "实际需要数量（"+path.required_unit+"）" : "实际需要数量";
    actual.disabled=!path;
    actual.value="";
  };
  update();
  select.addEventListener("change",update);
  return ()=>({kind:"purchase",path:Number(select.value),required_count:actual.valueAsNumber});
}

function interfaceForm(form, check) {
  const other=check.role==="part" ? "主体" : "配件";
  append(form,"p","当前规格已锁定。请选择"+other+"和对应版本。","store-check-copy");
  const inputs=append(form,"div","","store-check-inputs");
  const product=append(append(inputs,"label",other+"商品"),"select");
  const version=append(append(inputs,"label",other+"版本"),"select");
  product.setAttribute("aria-label",other+"商品");
  version.setAttribute("aria-label",other+"版本");
  product.required=version.required=true;
  const groups=new Map();
  for (const [index,option] of check.options.entries()) {
    if (!groups.has(option.product)) groups.set(option.product,[]);
    groups.get(option.product).push([option.condition,index]);
  }
  product.append(new Option("请选择"+other,""),...[...groups.keys()].map(name=>new Option(name,name)));
  const updateVersions=()=>{
    const versions=groups.get(product.value) || [];
    version.replaceChildren(new Option("请选择版本",""),...versions.map(([name,index])=>new Option(name,String(index))));
    version.disabled=!versions.length;
    if (versions.length===1) version.value=String(versions[0][1]);
  };
  if (groups.has(check.preferred?.product)) product.value=check.preferred.product;
  updateVersions();
  if (check.preferred?.condition) {
    const option=groups.get(product.value)?.find(([name])=>name===check.preferred.condition);
    if (option) version.value=String(option[1]);
  }
  product.addEventListener("change",updateVersions);
  return ()=>({kind:"interface",counterpart:Number(version.value)});
}

function appendSources(parent, name, lines) {
  if (!lines.length) return;
  const details=append(parent,"details");
  append(details,"summary",name);
  const list=append(details,"ul");
  for (const line of lines) append(list,"li",line);
}

function showInterface(reply,parent) {
  const detail=reply.result.interface_check;
  const verdicts={
    published_pair:"厂商原件确认适用", published_exclusion:"厂商原件明确排除",
    different_axis:"所选版本的接口参数不符", different_interface_family:"两者属于不同接口系列",
    missing_declaration:"参数一致，尚缺厂商适用声明", missing_profile:"当前版本的接口资料不足",
    profile_conflict:"现行接口资料有冲突", declaration_conflict:"适用声明和接口参数有冲突",
    invalid_profile:"接口资料量纲有误，暂无法核对"
  };
  append(parent,"strong",verdicts[detail.verdict]);
  const sides=append(parent,"dl","","store-check-pair");
  for (const [label,selection] of [["配件",detail.part],["主体",detail.target]]) {
    append(sides,"dt",label);
    append(sides,"dd",selection.product+" · "+selection.condition);
  }
  const states={equal:"一致",within:"符合尺寸上限",different:"不符",missing:"缺资料",conflict:"资料冲突"};
  const format=entries=>entries.map(item=>item.field+" "+item.value+(units[item.unit] || "")).join("、");
  for (const check of detail.checks) {
    const group=append(parent,"section","","store-check-orientation");
    group.dataset.interfaceState=check.state;
    append(group,"h4",check.axis+" · "+states[check.state]);
    if (check.part.length) append(group,"p","配件 · "+format(check.part));
    if (check.target.length) append(group,"p","主体 · "+format(check.target));
  }
  for (const name of reply.declaration_sources || []) append(parent,"p","适用声明 · "+name);
  for (const name of reply.rejection_sources || []) append(parent,"p","排除声明 · "+name);
  appendSources(parent,"查看接口原件",reply.sources);
}

function resultText(reply, parent) {
  const {result,sources}=reply;
  if (result.interface_check) {
    showInterface(reply,parent);
    return;
  }
  const messages={missing:"当前规格的资料不齐，暂无法核算。", conflict:"现行资料有冲突，暂无法确认结果。",
    invalid:"请检查输入的单位、数值和包装层级。"};
  if (result.status!=="answered") append(parent,"strong",messages[result.status] || "暂无法核算。");
  if (result.geometry) {
    const geometry=result.geometry;
    const orientations=geometry.orientations;
    if (result.status==="answered") {
      const text=!result.value ? "按所选朝向放不下" :
        orientations[0].state==="fits" ? "按原朝向可放下" : "保持直立，水平转向后可放下";
      append(parent,"strong",text);
    }
    append(parent,"p","每侧预留 "+geometry.clearance_each_side_mm+" 毫米。");
    for (const orientation of orientations) {
      const descriptions={fits:"尺寸满足",blocked:"尺寸超限",unverified:"资料待确认"};
      const title=orientation.orientation==="upright" ? "原朝向" : "水平转向";
      const group=append(parent,"div","","store-check-orientation");
      append(group,"h4",title+" · "+descriptions[orientation.state]);
      const list=append(group,"ul");
      for (const row of orientation.measurements) {
        const margin=String(row.remaining_mm);
        const summary=row.remaining_mm==null ? "尺寸待核对" :
          (margin.startsWith("-") ? "超出 "+margin.slice(1) : "净余 "+margin)+" 毫米";
        const size=row.product_mm==null ? "" : " · 商品"+axes[row.product_axis]+" "+row.product_mm+" 毫米";
        append(list,"li","空间净"+axes[row.space_axis]+" "+row.opening_mm+" 毫米"+size+" · "+summary);
      }
    }
    appendSources(parent,"核对原始尺寸资料",geometry.documents.map(doc=>doc.title+" · "+
      Object.values(doc.axes).map(axis=>axis.field+" "+axis.value+(units[axis.unit] || "")).join("、")));
  } else if (result.purchase) {
    const p=result.purchase;
    append(parent,"strong","最少买 "+p.minimum+" "+p.sale_unit);
    append(parent,"p","共 "+p.supplied+" "+p.required_unit+"，多 "+p.extra+" "+p.required_unit+"。");
    append(parent,"p","每"+p.sale_unit+"有 "+p.per_sale+" "+p.required_unit+"，按整包装计算。");
    appendSources(parent,"核对原始包装资料",p.steps.flatMap(step=>step.originals.map(doc=>
      doc.title+" · "+step.field+" "+doc.count+" "+step.inner)));
  } else {
    appendSources(parent,"查看相关资料",sources);
  }
}

export function attachProductCheck(anchor, check, verify) {
  const panel=document.createElement("section");
  panel.className="store-consult-check";
  panel.id="consult-calculation";
  anchor.after(panel);
  const labels={space:["核对摆放空间","核算摆放空间"],purchase:["算整包装数量","核算最少购买量"],
    interface:["核对配件兼容性","核对兼容性"]};
  const [title,action]=labels[check.kind];
  const heading=append(panel,"h3",check.basis==="model" ? "模型识别 · "+title : title);
  heading.id="consult-calculation-heading";
  panel.setAttribute("aria-labelledby",heading.id);
  const form=append(panel,"form");
  const values=check.kind==="space" ? spaceForm(form) :
    check.kind==="interface" ? interfaceForm(form,check) : purchaseForm(form,check.paths);
  const submit=append(form,"button",action,"primary");
  submit.type="submit";
  const result=append(panel,"div","","store-check-result");
  result.setAttribute("role","status");
  result.tabIndex=-1;
  result.hidden=true;
  let latest;
  form.addEventListener("input",()=>{
    latest?.abort();
    result.hidden=true;
    submit.disabled=false;
  });
  form.onsubmit=async event=>{
    event.preventDefault();
    latest?.abort();
    const controller=new AbortController();
    latest=controller;
    submit.disabled=true;
    result.hidden=false;
    result.textContent="正在核算…";
    try {
      const reply=await verify(values(),controller.signal);
      if (controller.signal.aborted) return;
      result.replaceChildren();
      resultText(reply,result);
      result.focus();
    } catch {
      if (!controller.signal.aborted) result.textContent="暂时无法核算，请保留输入并点击重试。";
    } finally {
      if (latest===controller) submit.disabled=false;
    }
  };
  return ()=>{ latest?.abort(); panel.remove(); };
}
