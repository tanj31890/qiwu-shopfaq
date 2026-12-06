const assert = require("node:assert/strict");
const {randomUUID} = require("node:crypto");
const {chromium, firefox, webkit} = require("playwright");
const {receiveOrder} = require("./order-fixtures.cjs");

const origin = process.argv[2];
assert.ok(origin && /^http:\/\/127\.0\.0\.1:\d+$/.test(origin) && !origin.endsWith(":8768"),
  "Supply the origin of a disposable local demo-login instance.");
const orders = "/api/store/demo-orders";
const tea = "RETAIL-rishi-49964307677434";
const sauce = "RETAIL-flybyjing-41309175709754";
const lines = [{sku:tea, quantity:2}, {sku:sauce, quantity:1}];

async function request(path, body, token, status = 200) {
  const headers = {};
  if (token) headers.Authorization = "Bearer " + token;
  if (body) headers["Content-Type"] = "application/json";
  const response = await fetch(origin + path, body ? {method:"POST", headers, body:JSON.stringify(body)} : {headers});
  const result = await response.json();
  assert.equal(response.status, status, JSON.stringify(result));
  return result;
}

async function login(account) {
  return (await request("/api/store/demo-login", {account})).token;
}

async function availability() {
  return (await request("/api/store/availability", {ids:[tea,sauce]})).stock;
}

async function checkTransactions(owner, other) {
  const baseline = await availability();
  const newOrder = {request:randomUUID(), lines, destination_id:"north-home"};
  const {order} = await request(orders,newOrder,owner);
  const order_id = order.id;
  const path = orders + "/cancel-line";
  const detail = orders + "/detail?" + new URLSearchParams({id:order_id});
  const cancel = {order_id,sku:tea,request:randomUUID(),quantity:1,expected:2};
  await request(path,cancel,undefined,401);
  await request(path,cancel,other,404);
  await request(detail,null,other,404);
  await request(path,{...cancel,quantity:true},owner,400);
  assert.deepEqual(await availability(),{[tea]:baseline[tea]-2,[sauce]:baseline[sauce]-1});

  const [first, retry] = await Promise.all([request(path,cancel,owner),request(path,cancel,owner)]);
  assert.deepEqual(first,retry);
  const after = first.order;
  assert.equal(after.stage,"pending");
  assert.equal(after.total_cents,order.total_cents-order.lines[0].unit_price_cents);
  assert.deepEqual(after.lines.map(line=>line.quantity),[1,1]);
  assert.equal(after.lines[0].placed_quantity,2);
  assert.equal(after.line_cancellations.length,1);
  assert.deepEqual(await availability(),{[tea]:baseline[tea]-1,[sauce]:baseline[sauce]-1});
  assert.deepEqual((await request(orders,newOrder,owner)).order,after);
  await request(path,{...cancel,expected:1},owner,409);
  await request(path,{...cancel,request:randomUUID()},owner,409);

  const removeLine = {order_id,sku:sauce,request:randomUUID(),quantity:1,expected:1};
  const {order: oneLeft} = await request(path,removeLine,owner);
  assert.deepEqual(oneLeft.lines.map(line=>line.quantity),[1,0]);
  assert.equal(oneLeft.total_cents,order.lines[0].unit_price_cents);
  await request(path,{...cancel,request:randomUUID(),expected:1},owner,409);
  assert.deepEqual(await availability(),{[tea]:baseline[tea]-1,[sauce]:baseline[sauce]});
  await receiveOrder(origin, order_id, owner);
  await request(path,{...cancel,request:randomUUID(),expected:1},owner,409);
  await request(orders + "/cancel",{order_id},owner,409);
  const returnBody = {order_id,sku:tea,request:randomUUID(),quantity:2,reason:"留存的一份需要退货"};
  await request(orders + "/return",returnBody,owner,400);
  await request(orders + "/return",{...returnBody,sku:sauce,quantity:1},owner,400);
  const {order: returned} = await request(orders + "/return",{...returnBody,quantity:1},owner);
  await request(orders + "/withdraw-return",{order_id,return_id:returned.returns[0].id},owner);

  const single = (await request(orders,{...newOrder,request:randomUUID(),lines:[lines[0]]},owner)).order;
  await request(path,{...cancel,order_id:single.id},owner);
  await request(orders + "/cancel",{order_id:single.id},owner);
  assert.equal((await availability())[tea],baseline[tea]-1);
  assert.equal((await request(path,{...cancel,order_id:single.id},owner)).order.stage,"cancelled");
  console.log("PASS transactions, account isolation, concurrent replay, stale quantities, inventory, totals and returns");
}

async function checkMobile(engine, width, owner, consult) {
  const browser = await engine.launch();
  const page = await browser.newPage({viewport:{width,height:900},hasTouch:true,reducedMotion:"reduce"});
  try {
    const {order} = await request(orders,{request:randomUUID(),lines,destination_id:"north-home"},owner);
    if (consult) {
      await page.goto(origin + "/#product/" + tea);
      const input = page.locator("#product-question-input");
      const ask = async question => {
        await input.fill(question);
        const response = page.waitForResponse(reply=>reply.url().endsWith("/api/store/consult"));
        await input.press("Enter");
        return (await response).json();
      };
      const cases = [
        ["我刚下了单还没寄出，两盒想留一盒，能取消其中一盒吗？","取消此商品"],
        ["我不要整单取消只取消一盒","取消此商品"],
        ["我不想撤掉订单，现在寄到哪儿了？","配送进度"],
        ["不要取消订单，我只是想查一下退款到哪儿了","退款记录"],
        ["我已经撤销了这单，退回的钱什么时候到账？","退款记录"],
        ["我刚下单了，这订单能取消吗，我先问下退款进度","退款记录"]
      ];
      for (const [question, wanted] of cases) {
        const answer = await ask(question);
        assert.equal(answer.after_sales,true,question + " " + JSON.stringify(answer));
        assert.ok(answer.after_sales_hint?.includes(wanted),question + " " + JSON.stringify(answer));
      }
      const before = await ask("还没下单，如果买两盒能取消一盒吗？");
      assert.ok(!before.after_sales_hint?.includes("取消此商品"),JSON.stringify(before));
      await ask(cases[0][0]);
      await page.locator("#question-order-link").click();
      assert.equal(new URL(page.url()).searchParams.get("sku"),tea);
    } else {
      await page.goto(origin + "/after-sales?" + new URLSearchParams({sku:tea}));
    }
    await page.getByRole("button",{name:"登录顾客一"}).click();
    const row = page.locator(`[data-order-id="${order.id}"]`);
    await row.getByRole("button",{name:"查看详情"}).click();
    const modal = page.locator("#demo-order-detail");
    const first = modal.locator(".cancel-line").first();
    await first.locator("summary").tap();
    const quantity = first.getByLabel("取消数量");
    const submit = first.getByRole("button",{name:"确认取消所选数量"});
    await quantity.fill("3");
    assert.ok(await submit.isDisabled());
    await quantity.fill("1");
    await first.getByText(/本次取消 1 份.*10.*此规格保留 1 份.*10/).waitFor();
    await page.evaluate(()=>{document.documentElement.style.fontSize = "200%";});
    assert.ok(await modal.locator(".sheet-scroll").evaluate(sheet=>sheet.scrollWidth <= sheet.clientWidth + 1));
    if (consult) {
      await page.route("**/demo-orders/cancel-line",async route=>{
        const response = await route.fetch();
        assert.equal(response.status(),200);
        await route.abort();
      },{times:1});
    }
    await submit.tap();
    await modal.getByText("所选数量已取消。",{exact:true}).waitFor();
    await modal.getByText(/已取消 1 份.*10/).waitFor();
    assert.equal(await page.evaluate(()=>document.activeElement.id),"demo-goods-heading");
    await modal.getByRole("button",{name:"关闭",exact:false}).first().click();
    await modal.waitFor({state:"hidden"});
    await page.locator("#order-query").fill("没有匹配的订单");
    await page.locator("#clear-order-filters").press("Enter");
    await page.waitForFunction(()=>document.activeElement.id === "order-query");
    await row.getByRole("button",{name:"取消整单",exact:true}).click();
    await row.getByText("将取消以下全部商品").waitFor();
    await row.getByRole("button",{name:"保留订单",exact:true}).click();
    await request(orders + "/cancel",{order_id:order.id},owner);
    console.log(`PASS ${engine.name()} ${width}px, 200% text, pack preview and confirmation${consult ? ", consultation and lost-response recovery" : ""}`);
  } finally {
    await browser.close();
  }
}

async function run() {
  const [owner,other] = await Promise.all([login("demo-01"),login("demo-02")]);
  await checkTransactions(owner,other);
  for (const [engine,width,consult] of [[chromium,390,true],[webkit,320,false],[firefox,320,false]]) {
    await checkMobile(engine,width,owner,consult);
  }
}

run().catch(error=>{console.error(error); process.exitCode = 1;});
