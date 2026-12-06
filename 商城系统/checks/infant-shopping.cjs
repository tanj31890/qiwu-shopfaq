const assert = require("node:assert/strict");
const {chromium, firefox, webkit} = require("playwright");

const origin = new URL(process.argv[2] || "http://127.0.0.1:8768").origin;
const sizeSearches = [
  ["半岁宝宝软底鞋",2],
  ["一岁半 宝宝软底鞋",2],
  ["7个月 花瓣粉 宝宝软底鞋",1],
  ["三个月婴儿服装",2],
  ["八个月 婴儿衣服",2],
  ["十个月 婴儿服装",0],
];

async function verify(engine,width) {
  const browser = await engine.launch();
  try {
    const page = await browser.newPage({viewport:{width,height:900},reducedMotion:"reduce"});
    await page.route(url=>url.origin!==origin,route=>route.abort());
    await page.goto(origin,{waitUntil:"domcontentloaded"});
    const products = page.locator("#store-list .store-item");
    await products.first().waitFor();
    for (const [query,count] of sizeSearches) {
      await page.locator("#store-query").fill(query);
      await page.locator("#store-query").press("Enter");
      await page.waitForURL(url=>url.searchParams.get("q")===query);
      assert.equal(await products.count(),count,query);
    }

    await page.goto(origin+"/compare",{waitUntil:"domcontentloaded"});
    await page.locator("#open-picker").click();
    await page.locator("#picker-query").fill("6个月宝宝软底鞋");
    await page.locator("#picker-status").getByText("找到 2 款商品",{exact:true}).waitFor();
    assert.equal(await page.locator(".picker-product").count(),2);

    async function openSku(sku) {
      await page.goto(origin+"/#product/RETAIL-"+sku,{waitUntil:"domcontentloaded"});
      await page.waitForFunction(sku=>document.querySelector("#exact-variant").value==="RETAIL-"+sku,sku);
    }
    async function ask(question,answer) {
      await page.locator("#product-question-input").fill(question);
      await page.locator("#product-question button[type=submit]").click();
      await page.locator("#product-status").getByText(answer,{exact:false}).waitFor();
    }
    const change = page.locator("#consult-offer-switch");
    await openSku("tenlittle-39665339564137");
    await ask("怎么量脚长？","两只脚量完取较长的实测值");
    await ask("九点八公分呢？","实测脚长 9.8 厘米");
    await change.click();
    await page.waitForFunction(()=>document.querySelector("#exact-variant").value==="RETAIL-tenlittle-39665339629673");
    await page.locator("#product-status").getByText(/实测脚长 9.8 厘米/).waitFor();
    assert.equal(await change.count(),0);

    await openSku("tenlittle-63705071944049");
    await ask("宝宝脚长10.6厘米，这双能穿吗？","当前颜色的对应尺码暂无库存");
    assert.equal(await change.count(),0);
    await openSku("mushie-51761759879533");
    await ask("孩子刚满三个月选哪一档？","两个档在这个月龄交界");
    assert.equal(await change.count(),0);
    await ask("五个月宝宝买哪档？","3–6 月龄档");
    await change.click();
    await page.waitForFunction(()=>document.querySelector("#exact-variant").value==="RETAIL-mushie-51761759912301");
    await page.locator("#product-status").getByText(/3–6 月龄档/).waitFor();
    assert.equal(await change.count(),0);

    await openSku("tenlittle-52191122129265");
    await ask("脚长11.8厘米该选几码？","核对该品牌的 5 码");
    await change.click();
    await page.waitForFunction(()=>document.querySelector("#exact-variant").value==="RETAIL-tenlittle-40986942636137");
    await page.locator("#product-status").getByText(/核对该品牌的 5 码/).waitFor();
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width);
    if (width===390 && process.env.SHOPFAQ_INFANT_SCREENSHOT)
      await page.locator("#product-consult").screenshot({path:process.env.SHOPFAQ_INFANT_SCREENSHOT});
    console.log(engine.name(),width,"age search, compare, scoped sizing, same-colour switches");
  } finally {
    await browser.close();
  }
}

(async()=>{
  for (const [engine,width] of [[webkit,320],[chromium,390],[firefox,1440]]) await verify(engine,width);
})().catch(error=>{
  console.error(error);
  process.exitCode=1;
});
