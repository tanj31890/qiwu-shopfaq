// Use an isolated local state directory started with --demo-login and --operator-ui.
const assert = require("node:assert/strict");
const {randomUUID} = require("node:crypto");
const {readFileSync} = require("node:fs");
const {join} = require("node:path");
const {chromium, firefox, webkit} = require("playwright");
const {receiveOrder} = require("./order-fixtures.cjs");

const [target,keyPath,screenshots] = process.argv.slice(2);
const origin = new URL(target).origin;
const key = readFileSync(keyPath,"utf8").trim();
const orders = "/api/store/demo-orders";
const queue = "/api/operator/store-exchanges";
const sku = "SIM-BAG-1";

function request(path, body, headers={}) {
  return fetch(origin+path, body ? {method:"POST",headers:{"Content-Type":"application/json",...headers},
    body:JSON.stringify(body)} : {headers});
}
async function payload(response) {
  const body = await response.json();
  assert.ok(response.ok,JSON.stringify(body));
  return body;
}
async function account(n) {
  const {token} = await payload(await request("/api/store/demo-login",{account:"demo-0"+n}));
  return {Authorization:"Bearer "+token};
}
async function openBuyer(page,id) {
  await page.goto(origin+"/after-sales?sku="+sku+"&service=exchange");
  await page.getByRole("button",{name:"登录顾客一",exact:true}).click();
  await page.locator('[data-order-id="'+id+'"]').getByRole("button",{name:"换货服务",exact:true}).click();
  await page.locator(".demo-exchanges .return-record").first().waitFor();
}
async function setup() {
  const buyer=await account(1), foreign=await account(2);
  const {order}=await payload(await request(orders,{
    request:randomUUID(),lines:[{sku,quantity:2}],destination_id:"north-office"
  },buyer));
  await receiveOrder(origin, order.id, buyer, key);
  const detail=orders+"/detail?"+new URLSearchParams({id:order.id});
  assert.equal((await request(detail,null,foreign)).status,404);
  const result=await payload(await request(orders+"/exchange",{
    order_id:order.id,request:randomUUID(),sku,quantity:2,reason:"收到两件扩容包，其中一件拉链开裂。"
  },buyer));
  return {id:order.id,buyer,foreign,claimId:result.order.exchanges[0].id,detail};
}

async function exercise() {
  const {id,buyer,foreign,claimId,detail}=await setup();
  const operator={"X-ShopFAQ-Operator":key};
  const path=queue+"/"+claimId;
  const tracking="MX-"+randomUUID().replace(/-/g,"").slice(0,18).toUpperCase();
  const read=async()=> (await payload(await request(path,null,operator))).claim;
  const update=body=>request(path+"/transition",body,operator);
  const handoffPath=orders+"/exchange-handoff";
  const handoffBody={order_id:id,claim_id:claimId,mode:"counter",request:randomUUID(),expected_revision:1};
  const handoff=(body,headers=buyer)=>request(handoffPath,body,headers);
  const proposal=(action,extra={},revision=1)=>({action,note:"已当面核对标签和件数。",expected_revision:revision,
    request_id:randomUUID(),...extra});
  assert.equal((await request(queue,null,buyer)).status,403);
  assert.equal((await request(path+"/transition",proposal("approve",{quality_verified:true}),buyer)).status,403);
  assert.equal((await handoff(handoffBody,foreign)).status,404);
  assert.equal((await handoff(handoffBody)).status,409);
  assert.equal((await update(proposal("dispatch_replacement",{carrier:"课堂物流",tracking}))).status,409);
  assert.equal((await update(proposal("approve",{quality_verified:false}))).status,400);
  const stock=async()=>{
    const {stock}=await payload(await request("/api/store/availability",{ids:[sku]}));
    return stock[sku];
  };
  const before=await stock();
  const browser=await chromium.launch();
  const shopper=await browser.newPage({viewport:{width:390,height:890},reducedMotion:"reduce"});
  const staff=await browser.newPage({viewport:{width:1190,height:920},reducedMotion:"reduce"});
  try {
    await openBuyer(shopper,id);
    const record=shopper.locator(".demo-exchanges .return-record");
    await record.getByText("待核实",{exact:true}).waitFor();
    const refresh=async message=>{
      await shopper.getByRole("button",{name:"刷新换货进度"}).click();
      await record.locator(".return-state").getByText(message,{exact:true}).waitFor();
    };
    await staff.goto(origin+"/operator");
    await staff.locator("#operator-key").fill(key);
    await staff.locator("#operator-unlock").click();
    const claims = staff.getByRole("tabpanel", {name:"退换申请"});
    await claims.getByRole("button", {name:"新下订单",exact:true}).click();
    const entry=staff.locator('[data-claim-id="'+claimId+'"]');
    await entry.getByRole("button",{name:"查看退换申请"}).click();
    const editor=staff.locator("#claim-editor");
    await editor.locator(".operator-product-detail").getByText(`${id} · 商品行 ${sku}`, {exact:true}).waitFor();
    async function action(name,note,fields={}) {
      const expected=(await read()).revision;
      await editor.locator("#claim-action").selectOption(name);
      for (const [selector,value] of Object.entries(fields)) {
        const field=editor.locator(selector);
        if (typeof value==="boolean") await field.setChecked(value);
        else await field.fill(value);
      }
      await editor.locator("#claim-note").fill(note);
      const pending=staff.waitForRequest(req=>req.url().endsWith(path+"/transition"));
      await editor.locator("#claim-submit").click();
      const submitted=(await pending).postDataJSON();
      assert.equal(submitted.expected_revision,expected);
      await editor.getByText("已更新申请，顾客可在售后页查看。",{exact:true}).waitFor();
      assert.equal((await read()).revision,expected+1);
      return submitted;
    }
    const approval=await action("approve","已核实原订单中的扩容款及拉链损坏。",{"#claim-quality":true});
    assert.equal((await payload(await update(approval))).claim.revision,2);
    await refresh("待退回");
    assert.equal(await record.getByRole("button",{name:"撤回申请"}).count(),0);
    assert.equal((await request(orders+"/withdraw-return",{order_id:id,return_id:claimId},buyer)).status,409);

    const entryForm=record.locator(".exchange-handoff");
    const mode=entryForm.getByLabel("交接方式");
    await entryForm.getByText("登记退件交接",{exact:true}).click();
    await mode.selectOption("counter");
    assert.ok(await entryForm.getByLabel("退件运单号").isHidden());
    await entryForm.getByRole("button",{name:"保存交接登记"}).click();
    await record.getByText("顾客交接登记 · 当面交回",{exact:true}).waitFor();
    await entryForm.getByText("更正退件交接",{exact:true}).click();
    await mode.selectOption("courier");
    await entryForm.getByLabel("承运商").fill("课堂物流");
    await entryForm.getByLabel("退件运单号").fill("TMP-WRONG");
    let stored;
    await shopper.route("**"+handoffPath,async route=>{
      stored=route.request().postDataJSON();
      const result=await route.fetch();
      assert.ok(result.ok(),await result.text());
      await route.abort();
    },{times:1});
    await entryForm.getByRole("button",{name:"保存更正"}).click();
    await record.getByText(/退件运单 TMP-WRONG/).filter({visible:true}).waitFor();
    const firstCourier=await read();
    assert.equal(firstCourier.received_quantity,0);
    assert.equal(firstCourier.status,"approved");
    assert.equal(firstCourier.return_handoff.tracking,"TMP-WRONG");
    assert.equal((await handoff(stored)).status,200);
    assert.equal((await read()).revision,firstCourier.revision);
    assert.equal((await handoff({...stored,request:randomUUID(),tracking:"TMP-STALE"})).status,409);

    await entryForm.getByText("更正退件交接",{exact:true}).click();
    assert.equal(await entryForm.getByLabel("退件运单号").inputValue(),"TMP-WRONG");
    await shopper.setViewportSize({width:320,height:890});
    await entryForm.scrollIntoViewIfNeeded();
    assert.ok(await shopper.locator("#demo-order-detail .sheet-scroll").evaluate(sheet=>sheet.scrollWidth<=sheet.clientWidth+1));
    if(screenshots) await entryForm.screenshot({path:join(screenshots,"exchange-handoff-edit-320.png")});
    await shopper.setViewportSize({width:390,height:890});
    await entryForm.getByLabel("退件运单号").fill("RETURN-1234");
    await entryForm.getByRole("button",{name:"保存更正"}).click();
    await record.locator(".exchange-handoff-record").getByText(/RETURN-1234/).waitFor();
    await record.locator(".return-state").getByText("等待仓库核对",{exact:true}).waitFor();
    if(screenshots) await record.screenshot({path:join(screenshots,"exchange-handoff-390.png")});
    await editor.getByRole("button",{name:"关闭",exact:true}).click();
    await claims.getByRole("button", {name:"已批准",exact:true}).click();
    await entry.getByRole("button",{name:"查看退换申请"}).click();
    await editor.getByText(/顾客登记交接：课堂物流 · RETURN-1234/).waitFor();

    await action("receive","仓库本次实收一件。",{"#claim-receipt":"1"});
    await refresh("部分实收");
    await record.getByText("仓库实收 1 件，申请 2 件",{exact:true}).waitFor();
    const received=await read();
    assert.equal(await entryForm.count(),0);
    assert.equal((await handoff({...stored,request:randomUUID(),expected_revision:received.revision,tracking:"RETURN-5555"})).status,409);
    assert.equal((await update(proposal("receive",{quantity_received:2},received.revision))).status,400);
    await action("finalize_receipt","已确认余下一件由顾客保留。",{"#claim-remaining":true});
    assert.equal((await read()).reserved_quantity,1);
    await action("flag_dispute","拉链需复查后再换发。");
    await refresh("质检待复核");
    assert.equal((await update(proposal("dispatch_replacement",{carrier:"课堂物流",tracking},(await read()).revision))).status,409);
    await action("clear_dispute","复核完成，可以换发同规格。");
    assert.equal((await update(proposal("dispatch_replacement",
      {carrier:"课堂物流",tracking:"RETURN-1234"},(await read()).revision))).status,400);
    await action("dispatch_replacement","已登记一件扩容款换发。",{"#claim-carrier":"课堂物流","#claim-tracking":tracking});
    await refresh("换发在途");
    await record.getByText("同规格换发 1 件",{exact:true}).waitFor();
    assert.equal(await stock(),before-1);
    if(screenshots) await record.screenshot({path:join(screenshots,"exchange-shipped-390.png")});
    assert.equal((await update(proposal("confirm_replacement_delivery",{delivery_confirmed:false},(await read()).revision))).status,400);
    await action("confirm_replacement_delivery","已核对换发包裹签收凭据。",{"#claim-delivery":true});
    await refresh("已签收");
    await record.locator("summary").click();
    await record.getByText("已核对换发包裹签收凭据。",{exact:true}).waitFor();
    assert.equal(await record.locator(".exchange-timeline li").count(),10);
    const {order}=await payload(await request(detail,null,buyer));
    const complete=order.exchanges[0];
    assert.deepEqual([complete.status,complete.replacement_shipment.quantity,complete.replacement_shipment.tracking],
      ["completed",1,tracking]);
    assert.ok(complete.replacement_shipment.delivered_at);
    assert.equal(complete.reserved_quantity,1);
    assert.equal((await request(orders+"/return",{order_id:id,request:randomUUID(),sku,quantity:2,reason:"退两件"},buyer)).status,409);
  } finally { await browser.close(); }

  for (const [engine,width] of [[webkit,320],[firefox,1440]]) {
    const browser=await engine.launch();
    try {
      const page=await browser.newPage({viewport:{width,height:840},reducedMotion:"reduce"});
      await openBuyer(page,id);
      const modal=page.locator("#demo-order-detail");
      await modal.locator(".demo-exchanges .return-state").getByText("已签收",{exact:true}).waitFor();
      await modal.getByText("课堂物流 · 运单 "+tracking,{exact:true}).waitFor();
      assert.ok(await modal.locator(".sheet-scroll").evaluate(sheet=>sheet.scrollWidth<=sheet.clientWidth+1));
      if(screenshots) await modal.locator(".demo-exchanges .return-record").screenshot({path:join(screenshots,"exchange-complete-"+width+".png")});
      console.log(engine.name(),width,"customer tracking passed");
    } finally { await browser.close(); }
  }
  console.log("Chromium staff workflow, permissions, partial receipt, replacement stock and signing passed");
}

exercise().catch(error=>{console.error(error);process.exitCode=1});
