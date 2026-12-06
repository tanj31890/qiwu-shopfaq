const assert=require("node:assert/strict");
const {chromium,webkit,firefox}=require("playwright");

const origin=new URL(process.argv[2] || "http://127.0.0.1:8768").origin;
const disc="RETAIL-pablo-52349900095768";
const moss="RETAIL-pablo-52349900194072";
const set="RETAIL-pablo-52817946509592";
const missing="RETAIL-pablo-52124458090776";
const searches=[
  ["圆盘81厘米 吊灯",1, /Bola Disc/],
  ["圆环50–60cm 吊灯",1, /Bola Halo/],
  ["24英寸 吊灯",6],
  ["约60厘米 吊灯",6],
  ["灯罩不超过60厘米 吊灯",4],
  ["圆盘61厘米 吊灯",0],
  ["吊线 61厘米",0],
];

async function verify(engine,width) {
  const browser=await engine.launch();
  const page=await browser.newPage({viewport:{width,height:900},reducedMotion:"reduce"});
  const errors=[];
  page.on("pageerror",error=>errors.push(String(error)));
  await page.route(url=>url.origin!==origin,route=>route.abort());
  try {
    await page.goto(origin+"/?"+new URLSearchParams({dept:"home",category:"吊灯"}));
    await page.locator('#market-backdrop img[src="/store-mist-pendants.webp"]').waitFor();
    const items=page.locator("#store-list .store-item");
    await items.first().waitFor();
    assert.equal(await items.count(),15);
    if(process.env.SHOPFAQ_PENDANT_PROOF)
      await page.locator(".market-results").screenshot({path:process.env.SHOPFAQ_PENDANT_PROOF+"/banner-"+width+".png"});
    for(const [q,count,title] of searches) {
      await page.locator("#store-query").fill(q);
      await page.locator("#store-query").press("Enter");
      await page.waitForURL(url=>url.searchParams.get("q")===q);
      assert.equal(await items.count(),count,q);
      if(title) assert.match(await items.first().textContent(),title);
    }

    await page.goto(origin+"/compare");
    await page.locator("#open-picker").click();
    await page.locator("#picker-query").fill("圆环50–60cm 吊灯");
    const results=page.locator(".picker-product");
    await results.first().getByText(/Bola Halo/).waitFor();
    assert.equal(await results.count(),1);

    async function openSku(sku) {
      await page.goto(origin+"/#product/"+sku,{waitUntil:"domcontentloaded"});
      await page.waitForFunction(sku=>document.querySelector("#exact-variant")?.value===sku,sku);
    }
    async function ask(text,expected) {
      const input=page.locator("#product-question-input");
      await input.fill(text);
      await page.locator('#product-question button[type="submit"]').click();
      await page.locator("#product-status").getByText(expected,{exact:false}).waitFor();
    }
    await openSku(disc);
    const picture=page.locator("#product-photo img");
    await picture.evaluate(i=>i.decode());
    const before=await picture.getAttribute("src");
    const finish=page.locator('#variant-options button[data-axis="圆盘饰面"][data-value="Moss"]');
    await finish.click();
    await page.waitForFunction(sku=>document.querySelector("#exact-variant").value===sku,moss);
    await page.waitForFunction(before=>{
      const image=document.querySelector("#product-photo img");
      return image?.currentSrc.includes("/catalogue-details/") && image.getAttribute("src")!==before && image.naturalWidth;
    },before);
    assert.match(await page.locator('#variant-options button[data-axis="圆盘尺寸（英寸）"][aria-pressed=true]').textContent(),/32 英寸（约 81 厘米）/);
    await ask("圆盘横着最宽算成厘米是多少？","圆盘标称 32 英寸，换算约 81.28 厘米");
    const proof=page.locator('#product-fields button[data-field="圆盘尺寸（英寸）"]');
    await proof.waitFor();
    if(process.env.SHOPFAQ_PENDANT_PROOF && width===390)
      await page.locator("#product-consult").screenshot({path:process.env.SHOPFAQ_PENDANT_PROOF+"/consult-390.png"});
    await ask("装好以后离桌面多高？","当前规格资料未列出装好后的垂吊高度");

    await openSku(set);
    assert.match(await page.locator('#variant-options button[data-axis="灯球组合"][aria-pressed=true]').textContent(),/12 球/);
    await ask("我点的这个一共几个球？","所选组合是 12 个灯球");
    await openSku(missing);
    await page.locator("#photo-caption").getByText("品牌商品主图，所选规格暂无独立图",{exact:true}).waitFor();
    assert.equal(await page.locator(".consult-scope-photo img").count(),0);
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width);
    assert.deepEqual(errors,[]);
    console.log(engine.name(),width,"pendant size search, variant photos and scoped answers passed");
  } finally {await browser.close();}
}

(async()=>{
  for(const [engine,width] of [[webkit,320],[chromium,390],[firefox,1440]]) await verify(engine,width);
})().catch(error=>{console.error(error);process.exitCode=1});
