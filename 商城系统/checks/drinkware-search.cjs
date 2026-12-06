const assert = require("node:assert/strict");
const {chromium,firefox,webkit} = require("playwright");

const origin = new URL(process.argv[2] || "http://127.0.0.1:9041").origin;
const cases = [
  ["４７３ｍｌ咖啡杯",5,/473 毫升.*咖啡盖.*隔热保温/],
  ["0.473 L 咖啡盖",5,/473 毫升.*咖啡盖/],
  ["16 fl oz 咖啡盖",5,/473 毫升.*咖啡盖/],
  ["500毫升",0],
  ["2oz",0],
  ["450–550毫升 翻盖运动瓶盖",3,/(?:473|532) 毫升.*翻盖运动瓶盖/],
  ["约500毫升 翻盖运动瓶盖",3,/(?:473|532) 毫升.*翻盖运动瓶盖/],
  ["一升以上单层",3,/(?:1182|1900) 毫升.*单层壶身/],
  ["946毫升带吸管的保温杯",2,/946 毫升.*旋转吸管盖.*隔热保温/],
  ["1.9升提环盖",2,/1900 毫升.*提环盖/],
  ["768ml吸管杯",1,/768 毫升.*吸管盖/],
  ["1064ml吸管杯",1,/1064 毫升.*吸管盖.*真空隔热/],
  ["473毫升吸管杯",1,/473 毫升.*旋转吸管盖/],
  ["532毫升保温杯",0],
  ["随行吸管",0],
];

async function verify(engine,width) {
  const browser = await engine.launch();
  try {
    const page = await browser.newPage({viewport:{width,height:850},reducedMotion:"reduce"});
    page.setDefaultTimeout(20000);
    await page.route("**/*",route=>new URL(route.request().url()).origin === origin ? route.continue() : route.abort());
    const shop = new URL("/?category=" + encodeURIComponent("随行杯壶"),origin);
    await page.goto(shop.href,{waitUntil:"domcontentloaded"});
    await page.getByText("56 款商品，233 个规格",{exact:true}).waitFor();
    const search = page.locator("#store-query");
    const list = page.locator("#store-list .store-item");
    for (const label of ["墨镜鲨鱼","Sharks in Shades"]) {
      await search.fill(label);
      await search.press("Enter");
      await page.waitForURL(url=>url.searchParams.get("q") === label);
      assert.equal(await list.count(),1,label);
      await list.first().click();
      assert.equal(await page.locator("#exact-variant").inputValue(),"RETAIL-kleankanteen-51721133883764");
      assert.match(await page.locator('#variant-options button[data-value="Sharks in Shades"]').textContent(),/墨镜鲨鱼/);
      await page.goto(shop.href,{waitUntil:"domcontentloaded"});
      await list.first().waitFor();
    }
    for (const [query,count,pattern] of cases) {
      await search.fill(query);
      await search.press("Enter");
      await page.waitForURL(url=>url.searchParams.get("q") === query);
      const status = page.locator("#store-count");
      assert.match(await status.textContent(),count ? new RegExp(`^${count} 款商品`) : /没有符合条件/);
      assert.equal(await list.count(),count,query);
      if (count) for (const label of await list.locator(".item-match").allTextContents()) assert.match(label,pattern,query);
    }
    await search.fill("473毫升咖啡杯");
    await search.press("Enter");
    await list.first().click();
    await page.locator("#product-key-facts").getByText("473 毫升（16 液量盎司）",{exact:true}).waitFor();

    await page.goto(origin + "/compare",{waitUntil:"domcontentloaded"});
    const open = page.locator("#open-picker");
    await open.click();
    const picker = page.locator("#picker-query");
    const rows = page.locator(".picker-product");
    for (const [query,count,pattern] of cases.slice(0,-1)) {
      await picker.fill(query + " Klean Kanteen");
      const expected = count ? "找到 " + count + " 款商品" : "未找到商品，试试品牌、商品名或规格。";
      await page.locator("#picker-status").getByText(expected,{exact:true}).waitFor();
      assert.equal(await rows.count(),count,query);
      if (count) for (const label of await rows.locator("p.picker-quote").allTextContents()) assert.match(label,pattern,query);
    }
    await picker.fill("473毫升咖啡杯");
    await rows.first().getByRole("button",{name:"加入对比",exact:true}).click();
    await open.click();
    await picker.fill("532毫升单层翻盖运动瓶盖");
    await rows.first().getByRole("button",{name:"加入对比",exact:true}).click();
    const capacity = page.locator(".compare-table tr").filter({has:page.getByRole("rowheader",{name:"容量",exact:true})});
    assert.deepEqual((await capacity.locator("td").allTextContents()).sort(),
      ["473 毫升（16 液量盎司）","532 毫升（18 液量盎司）"]);
    const structure = page.locator(".compare-table tr").filter({has:page.getByRole("rowheader",{name:"杯壶结构",exact:true})});
    assert.deepEqual((await structure.locator("td").allTextContents()).sort(),["单层壶身","隔热保温"]);

    await page.route("**/store-bottle-specs.json",route=>route.abort());
    shop.searchParams.set("q","473ml 咖啡盖");
    await page.goto(shop.href,{waitUntil:"domcontentloaded"});
    await list.first().getByText("约 473 毫升（16 液量盎司） · 咖啡盖",{exact:true}).waitFor();
    assert.equal(await list.count(),5);
    console.log(`${engine.name()} ${width}px: storefront and compare picker capacities and lid/structure constraints`);
  } finally {
    await browser.close();
  }
}

(async()=>{
  for (const [engine,width] of [[chromium,390],[firefox,1280],[webkit,320]]) await verify(engine,width);
})().catch(error=>{
  console.error(error);
  process.exitCode=1;
});
