const assert = require("node:assert/strict");
const {randomUUID} = require("node:crypto");
const {mkdirSync} = require("node:fs");
const {get:httpGet} = require("node:http");
const {join} = require("node:path");
const {setTimeout:wait} = require("node:timers/promises");
const {gunzipSync} = require("node:zlib");
const {chromium} = require("playwright");
const {operatorShipment, receiveOrder} = require("./order-fixtures.cjs");

const origin = process.argv[2] || "http://127.0.0.1:8769";
const screenshots = process.argv[3];
const orders = "/api/store/demo-orders";
const detail = id => orders + "/detail?" + new URLSearchParams({id});
const skuPath = sku => "/#product/" + encodeURIComponent(sku);
const afterSalesPath = sku => "/after-sales?" + new URLSearchParams({sku});
const mockState = stage => ({order_id: stage.id, action: stage.action});
const expandedCategories = ["香薰蜡烛","拼图","骑行装备","电脑外设","宠物用品","随行杯壶","绘画文具"];

async function request(path, body, token) {
  const headers = {};
  // Browser requests still exercise gzip. Use identity for Node's fetch on this large response.
  if (path === "/api/store/catalogue") headers["Accept-Encoding"] = "identity";
  if (token) headers.Authorization = "Bearer " + token;
  if (body) headers["Content-Type"] = "application/json";
  return fetch(origin + path, body ? {method:"POST",headers,body:JSON.stringify(body)} : {headers});
}
async function open(browser, width, reducedMotion = "no-preference") {
  return browser.newPage({viewport:{width,height:900},hasTouch:width < 700,reducedMotion});
}
async function capture(page, name) {
  if (screenshots) await page.screenshot({path:join(screenshots,name + ".png"),animations:"disabled"});
}
async function settlePhotos(page) {
  if (!screenshots) return;
  await page.waitForFunction(() => [...document.querySelectorAll("#shop-collections img, #store-list > :nth-child(-n+4) .store-item img")]
    .every(img => img.complete && (img.naturalWidth > 0 || img.hidden)),null,{timeout:12000}).catch(() => {});
}
async function visitDirectoryAndCompare(page) {
  await page.goto(origin + "/?" + new URLSearchParams({category:"服饰",brand:"Primary",q:"格纹"}));
  await page.locator("#store-list a").first().waitFor();
  await page.locator("#open-directory").click();
  const directory = page.locator("#category-directory");
  await directory.getByRole("heading",{name:"全部购物类目"}).waitFor();
  assert.ok(await directory.locator(".directory-links button").count() >= 90);
  const findCategory = directory.getByRole("searchbox",{name:"搜索类目"});
  await findCategory.fill("无匹配类目00000");
  await directory.getByRole("status").getByText("没有相符的类目，请换个关键词。").waitFor();
  await findCategory.fill("书写文具");
  await directory.getByRole("status").getByText("找到 1 个类目").waitFor();
  await directory.getByRole("button",{name:/^书写文具 /}).click();
  assert.equal(await page.locator("#store-category").inputValue(),"书写文具");
  assert.equal(await page.locator("#store-query").inputValue(),"");
  const scope = page.locator("#scoped-brands");
  await scope.getByRole("button",{name:/Blackwing/}).waitFor();
  await scope.getByRole("button",{name:/Pentel/}).click();
  assert.equal(await page.locator("#store-brand").inputValue(),"Pentel");
  await page.locator(".quick-compare").first().click();
  await page.locator('#bench-count[aria-label="对比清单，已选 1 个规格"]').waitFor();
  await page.reload();
  await page.locator('#bench-count[aria-label="对比清单，已选 1 个规格"]').waitFor();
  await page.locator(".quick-compare").nth(1).click();
  await page.locator("#open-bench-compare").waitFor();
  const proposed = new URL(await page.locator("#open-bench-compare").getAttribute("href"),origin);
  assert.equal(proposed.searchParams.getAll("sku").length,2);
  await page.locator(".quick-compare").nth(2).click();
  await page.locator(".quick-compare").nth(3).click();
  await page.locator("#bench-limit").waitFor();
  assert.equal(await page.locator("#bench-items li").count(),3);
  await page.locator("#clear-bench").click();
  await page.locator("#compare-bench").waitFor({state:"hidden"});
  await page.goBack();
  await page.locator("#store-list a").first().waitFor();
  assert.equal(await page.locator("#store-category").inputValue(),"服饰");
}
async function noOverflow(page) {
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
}
async function signIn(page, n) {
  await page.getByRole("button",{name:"登录顾客" + n}).click();
  await page.locator("#customer").getByText("顾客" + n,{exact:false}).waitFor();
}
async function verifyScopedSearchRecovery(page) {
  const product = "RETAIL-primary-7513912344635";
  await page.goto(origin);
  const channel = page.getByRole("navigation",{name:"购物频道"});
  await channel.getByRole("link",{name:"食品饮品"}).click();
  assert.equal(new URL(page.url()).searchParams.get("dept"),"pantry");
  await page.locator("#store-query").fill(product + " 12");
  await page.locator("#store-count").getByText("没有符合条件的商品。").waitFor();
  await page.getByRole("button",{name:"在全部商品中搜索"}).click();
  const result = page.locator(`[data-product="${product}"]`);
  assert.match(await result.locator(".item-match").textContent(),/尺码 12/);
  assert.equal(new URL(page.url()).searchParams.get("q"),product + " 12");
  assert.equal(new URL(page.url()).searchParams.has("dept"),false);
  await page.goBack();
  await page.getByRole("button",{name:"在全部商品中搜索"}).waitFor();
  assert.equal(new URL(page.url()).searchParams.get("dept"),"pantry");
  const scoped = {dept:"home",category:"餐盘",q:"餐盘",brand:"Duckworth",view:"list",sort:"name"};
  await page.goto(origin + "/?" + new URLSearchParams(scoped));
  await page.locator("#store-count").getByText("没有符合条件的商品。").waitFor();
  await page.getByRole("button",{name:"清除条件，保留当前范围"}).click();
  await page.locator("#store-list .store-item").first().waitFor();
  const next = new URL(page.url()).searchParams;
  for (const name of ["dept","category","q","view","sort"]) assert.equal(next.get(name),scoped[name]);
  assert.equal(next.has("brand"),false);
  assert.equal(await page.locator("#store-count").evaluate(count => count === document.activeElement),true);
}
async function verifyNewBrandFacets(page, products) {
  for (const [department,category,brand] of [["pantry","乌龙茶","Rishi Tea & Botanicals"],
    ["studio","书签","Kikkerland Design"],["pets","猫咪玩具","Kikkerland Design"],
    ["pets","猫项圈","Wild One"],["pets","宠物救生衣","Ruffwear"],
    ["home","床单套装","Brooklinen"],["home","餐盘","East Fork"],["home","台灯","Pablo Designs"],
    ["home","家居收纳","Umbra"],["home","首饰收纳盒","Umbra"],["home","浴室收纳","Umbra"],
    ["home","浴室收纳","Yamazaki Home"],["home","窄缝收纳推车","Yamazaki Home"],
    ["wear","男装衬衫","Duckworth"],["wear","女士鞋靴","Nisolo"],["wear","双肩背包","ALPAKA"],
    ["wear","男装衬衫","Taylor Stitch"],["family","纸牌桌游","Mudpuppy"],["pets","猫窝","Tuft & Paw"],
    ["outdoor","骑行附件","Lezyne"],["jewelry","脚链","gorjana"]]) {
    const rows = products.filter(item => item.category === category && item.brand === brand);
    assert.ok(rows.length > 0 && rows.every(item => item.source_url && item.overview));
    await page.goto(origin + "?" + new URLSearchParams({dept:department,category,brand}),{waitUntil:"domcontentloaded"});
    await page.locator("#store-count").getByText(`${rows.length} 款商品，${rows.reduce((n,item) => n + item.variants.length,0)} 个规格`,{exact:true}).waitFor();
    assert.equal(new URL(page.url()).searchParams.get("dept"),department);
    assert.equal(await page.locator("#store-brand").inputValue(),brand);
    assert.ok((await page.locator("#store-list [data-product]").evaluateAll(links => links.map(link => link.dataset.product)))
      .every(id => rows.some(item => item.id === id)));
  }
}
async function verifyBrandRail(browser,width=390) {
  const page = await open(browser,width,"reduce");
  const rail = page.locator("#brand-rail");
  const selected = rail.locator('button[aria-pressed="true"]');
  const route = new URL("/",origin);
  route.search = new URLSearchParams({dept:"wear",category:"双肩背包",brand:"ALPAKA"});
  const checkVisible = async label => {
    await selected.filter({hasText:label}).waitFor();
    const [bounds,group,choice] = await Promise.all([
      rail.boundingBox(),page.locator("#scoped-brands-title").boundingBox(),selected.boundingBox()
    ]);
    assert.ok(choice.x >= bounds.x - 1 && choice.x + choice.width <= bounds.x + bounds.width + 1);
    assert.ok(group.x + group.width < bounds.x);
    assert.ok(choice.height >= (width < 680 ? 44 : 37));
  };
  try {
    await page.goto(route.href,{waitUntil:"domcontentloaded"});
    await checkVisible(/ALPAKA/);
    if (screenshots && width === 390) {
      await page.locator("#scoped-brands").screenshot({path:join(screenshots,"selected-brand-390.png"),animations:"disabled"});
    }
    await page.locator("#store-list .store-item").first().click();
    await page.locator("#selected-title").waitFor();
    await page.goBack({waitUntil:"domcontentloaded"});
    await checkVisible(/ALPAKA/);
    assert.equal(await page.locator("#store-brand").inputValue(),"ALPAKA");
    await rail.getByRole("button",{name:"不限",exact:true}).press("Enter");
    await checkVisible("不限");
    assert.equal(await page.locator("#store-brand").inputValue(),"");
    assert.ok(await selected.evaluate(control => control === document.activeElement));
    await noOverflow(page);
  } finally { await page.close(); }
}
async function verifySharedCategoryNavigation(browser,width=390) {
  const page = await open(browser,width,"reduce");
  page.setDefaultTimeout(12000);
  const rail = page.getByRole("navigation",{name:"频道类目"});
  const trail = page.locator("#store-trail");
  const channel = page.locator("#store-departments");
  const collection = new URLSearchParams({category:"乌龙茶",brand:"Rishi Tea & Botanicals",stock:"1",view:"list",sort:"price-up"});
  const shared = origin + "/?" + collection;
  try {
    await page.goto(shared);
    await page.locator("#store-list .store-item").first().waitFor();
    const checkShared = async () => {
      await rail.getByRole("button",{name:"乌龙茶",pressed:true,exact:true}).waitFor();
      if (width>=951) await page.locator("#home-categories").getByRole("link",{name:"食品饮品",exact:true,current:true}).waitFor();
      else await channel.getByRole("button",{name:"食品饮品",pressed:true,exact:true}).waitFor();
      await trail.getByRole("button",{name:"食品饮品",exact:true}).waitFor();
      assert.equal(page.url(),shared);
    };
    await checkShared();
    const count=await page.locator("#store-count").textContent();
    await page.locator("#open-directory").click();
    await page.locator('#category-directory [data-directory-department="pantry"][aria-current=true]').waitFor();
    await page.locator("#close-directory").click();
    await rail.getByRole("button",{name:"红茶",exact:true}).click();
    await rail.getByRole("button",{name:"红茶",exact:true,pressed:true}).waitFor();
    const next=new URL(page.url()).searchParams;
    assert.equal(next.get("dept"),"pantry");
    for (const [key,value] of collection) assert.equal(next.get(key),key==="category" ? "红茶" : value);
    await page.goBack();
    await checkShared();
    assert.equal(await page.locator("#store-count").textContent(),count);
    await noOverflow(page);
    if (screenshots && width===390) {
      await page.waitForFunction(()=>{
        const photo=document.querySelector("#market-backdrop img");
        return photo?.complete && photo.naturalWidth>300 && !photo.currentSrc.startsWith("data:");
      });
      await capture(page,"shared-category-mobile");
    }
    await trail.getByRole("button",{name:"食品饮品",exact:true}).click();
    assert.equal(new URL(page.url()).searchParams.has("category"),false);
    assert.equal(new URL(page.url()).searchParams.get("dept"),"pantry");
    assert.equal(await page.locator("#store-brand").inputValue(),collection.get("brand"));
    await page.goBack();
    await checkShared();
    await page.locator("#filter-chips").getByRole("button",{name:"移除：乌龙茶"}).click();
    if (width>=951) assert.equal(await page.locator("#home-categories a[aria-current=true]").count(),0);
    else await channel.getByRole("button",{name:"全部商品",exact:true,pressed:true}).waitFor();
    assert.equal(await rail.isVisible(),false);
    assert.equal(new URL(page.url()).searchParams.get("brand"),collection.get("brand"));
    await page.goto(origin+"/?category="+encodeURIComponent("不存在的类目一二三"));
    await page.locator("#store-list .store-item").first().waitFor();
    assert.equal(await trail.isVisible(),false);
  } finally { await page.close(); }
}
async function verifyCategoryRefinementContinuity(browser) {
  const page = await open(browser,390,"reduce");
  const rishi = "Rishi Tea & Botanicals";
  const rail = page.getByRole("navigation",{name:"频道类目"});
  const params = () => new URL(page.url()).searchParams;
  const selectedBrand = () => page.locator("#brand-rail button[aria-pressed=true]");
  const chooseLeaf = name => rail.getByRole("button",{name,exact:true}).tap();
  const enter = refinements => page.goto(origin + "/?" + new URLSearchParams(refinements));
  try {
    await enter({dept:"pantry",category:"乌龙茶",brand:rishi,stock:"1",source:"1",sort:"price-up",view:"list"});
    await page.locator("#store-list .store-item").first().waitFor();
    const original = page.url();
    const originalCount = await page.locator("#store-count").textContent();
    const historySize = await page.evaluate(() => history.length);
    await chooseLeaf("乌龙茶");
    assert.equal(page.url(),original);
    assert.equal(await page.locator("#store-count").textContent(),originalCount);
    assert.equal(await page.evaluate(() => history.length),historySize);

    await chooseLeaf("红茶");
    await selectedBrand().filter({hasText:rishi}).waitFor();
    for (const [param,value] of Object.entries({category:"红茶",brand:rishi,stock:"1",source:"1",sort:"price-up",view:"list"})) {
      assert.equal(params().get(param),value);
    }
    const redTea = page.url();
    await page.locator("#market-filter-toggle").tap();
    await page.locator("#store-category").selectOption("绿茶");
    assert.equal(params().get("category"),"绿茶");
    await page.goBack();
    assert.equal(page.url(),redTea);
    await page.locator("#market-filter-toggle").tap();
    await page.locator("#store-trail").getByRole("button",{name:"食品饮品",exact:true}).tap();
    assert.equal(params().has("category"),false);
    assert.equal(params().get("brand"),rishi);
    await page.goBack();
    assert.equal(page.url(),redTea);

    await chooseLeaf("调味酱");
    assert.equal(params().get("category"),"调味酱");
    assert.equal(params().has("brand"),false);
    assert.equal(params().get("stock"),"1");
    await selectedBrand().filter({hasText:"不限"}).waitFor();
    assert.equal(await page.locator("#store-brand option").filter({hasText:rishi}).count(),0);
    await page.goBack();
    assert.equal(page.url(),redTea);
    await page.goBack();
    assert.equal(page.url(),original);

    await enter({dept:"wear",category:"男装衬衫",brand:"Duckworth",axis:"颜色",option:"Duck Brown",
      axis2:"尺码",option2:"M",view:"list"});
    await page.locator("#store-list .store-item").first().waitFor();
    await page.locator("#open-directory").tap();
    const directory = page.locator("#category-directory");
    await directory.getByRole("searchbox",{name:"搜索类目"}).fill("男装外套");
    await directory.getByRole("button",{name:/^男装外套 /}).tap();
    assert.equal(params().get("category"),"男装外套");
    assert.equal(params().get("brand"),"Duckworth");
    assert.equal(params().get("axis"),"尺码");
    assert.equal(params().get("option"),"M");
    assert.equal(params().has("axis2"),false);
    await page.locator("#store-list .store-item").first().tap();
    await page.locator("#selected-title").waitFor();
    await page.getByRole("link",{name:/返回商品目录/}).tap();
    await page.locator("#store-list .store-item").first().waitFor();
    assert.equal(params().get("option"),"M");
    assert.equal(await page.locator("#store-brand").inputValue(),"Duckworth");
    await page.locator("#store-departments").getByRole("button",{name:"全部商品",exact:true}).tap();
    assert.deepEqual([...params()], [["view","list"]]);
    await noOverflow(page);
  } finally {
    await page.close();
  }
}
async function verifySwipeRailFocus(browser) {
  for (const [width,route,selector,label] of [
    [320,"/","#store-departments","珠宝配饰"],
    [390,"/?dept=pets&view=list","#brand-rail","Wild One，17 款"]
  ]) {
    const page = await open(browser,width,"reduce");
    try {
      await page.goto(origin+route,{waitUntil:"domcontentloaded"});
      const control=page.locator(selector).getByRole("button",{name:label,exact:true});
      await control.waitFor();
      for (let step=0;step<45 && !await control.evaluate(el=>el===document.activeElement);step++) {
        await page.keyboard.press("Tab");
      }
      await page.waitForFunction(el=>{
        const rail=el.parentElement.getBoundingClientRect(), bounds=el.getBoundingClientRect();
        const atPoint=document.elementFromPoint(bounds.left+bounds.width/2,bounds.top+bounds.height/2);
        return el===document.activeElement && bounds.left>=rail.left-1 && bounds.right<=rail.right+1 &&
          (atPoint===el || el.contains(atPoint));
      },await control.elementHandle());
    } finally { await page.close(); }
  }
}
async function verifyStorageVariantSelection(page,products) {
  const product = products.find(item => item.id === "RETAIL-umbra-7206379749512");
  assert.equal(product.variants.length,4);
  const first = product.variants.find(variant => variant.attributes["颜色"] === "White-Natural" && variant.attributes["尺寸"] === "Medium");
  const large = product.variants.find(variant => variant.attributes["颜色"] === "White-Natural" && variant.attributes["尺寸"] === "Large");
  await page.goto(origin + skuPath(first.id));
  await page.locator("#selected-title").getByText(product.name,{exact:true}).waitFor();
  const facts = page.locator("#product-key-facts");
  await facts.getByText(/27\.4.*16\.5.*12\.4/).waitFor();
  assert.doesNotMatch(await facts.textContent(),/34\.6/);
  const size = page.locator('#variant-options button[data-value="Large"]');
  assert.match(await size.textContent(),/^大号/);
  await size.click();
  assert.equal(new URL(page.url()).hash,"#product/" + encodeURIComponent(large.id));
  assert.match(await page.locator('#variant-options button[aria-pressed="true"][data-value="White-Natural"]').textContent(),/^白色／原木色/);
  await facts.getByText(/34\.6.*26\.4.*13\.2/).waitFor();
  assert.doesNotMatch(await facts.textContent(),/27\.4/);
  assert.equal(await page.locator("#exact-variant").inputValue(),large.id);
}
async function verifyLocalizedMarketOptions(browser,width=390) {
  const page = await open(browser,width,"reduce");
  const consult = page.getByRole("region",{name:"商品咨询"});
  const input = consult.getByRole("textbox",{name:"按问题找资料"});
  const combinations = page.locator("#exact-variant");
  const chip = (axis,value) => page.locator(`#variant-options button[data-axis="${axis}"][data-value="${value}"]`);
  try {
    await page.goto(origin+skuPath("RETAIL-brooklinen-43350555295834"),{waitUntil:"domcontentloaded"});
    await chip("尺寸","Twin").filter({hasText:"美式单人"}).waitFor();
    await chip("尺寸","Cali King").filter({hasText:"加州特大号"}).waitFor();
    assert.equal(await chip("尺寸","Cali King").locator("img").count(),0);
    await input.fill("白色加州特大号还有货吗？");
    await input.press("Enter");
    const change = consult.getByRole("button",{name:/切换到.*白色.*加州特大号.*继续核对/});
    await change.waitFor();
    assert.equal(await consult.locator("#consult-buying-facts").count(),0);
    await change.press("Enter");
    await consult.locator("#consult-buying-facts").getByText(/可选 .* 件/).waitFor();
    assert.equal(await combinations.inputValue(),"RETAIL-brooklinen-43350555459674");
    if (screenshots && width===390) {
      await consult.screenshot({path:join(screenshots,"bedding-chinese-scope.png"),animations:"disabled"});
    }

    await page.goto(origin+skuPath("RETAIL-pablo-53318191120664"),{waitUntil:"domcontentloaded"});
    await chip("木质灯柱","Oak").filter({hasText:"橡木"}).waitFor();
    await chip("灯罩饰面","Slate Blue").filter({hasText:"岩蓝色"}).waitFor();
    await chip("托盘饰面","Terracotta").filter({hasText:"陶土色"}).click();
    assert.equal(await combinations.inputValue(),"RETAIL-pablo-53318225232152");

    await page.goto(origin+skuPath("RETAIL-keychron-47719961133145"),{waitUntil:"domcontentloaded"});
    await chip("轴体选项","Keychron Super Red").filter({hasText:"Keychron Super 红轴"}).waitFor();
    await chip("轴体选项","Keychron Super Brown").filter({hasText:"Keychron Super 茶轴"}).click();
    assert.equal(await combinations.inputValue(),"RETAIL-keychron-47719961165913");

    await page.goto(origin+skuPath("RETAIL-ruffwear-45805702938707"),{waitUntil:"domcontentloaded"});
    await chip("颜色","Cedar Green (302)").filter({hasText:"雪松绿（302）"}).waitFor();
    await input.fill("雪松绿 M 还有货吗？");
    await input.press("Enter");
    const snowCedar = consult.getByRole("button",{name:/切换到.*雪松绿（302）.*继续核对/});
    await snowCedar.waitFor();
    assert.equal(await consult.locator("#consult-buying-facts").count(),0);
    await snowCedar.press("Enter");
    await consult.locator("#consult-buying-facts").getByText("当前缺货",{exact:true}).waitFor();
    assert.equal(await combinations.inputValue(),"RETAIL-ruffwear-45805703037011");
    const cedarSearch = origin+"/?"+new URLSearchParams({dept:"pets",q:"雪松绿M"});
    await page.goto(cedarSearch,{waitUntil:"domcontentloaded"});
    await page.locator('#store-list a[href="#product/RETAIL-ruffwear-45805703037011"]').waitFor();
    await page.goto(origin+skuPath("RETAIL-tenlittle-40598133276777"),{waitUntil:"domcontentloaded"});
    await chip("颜色","Blue Seersucker").filter({hasText:"蓝色泡泡纱"}).waitFor();
    await input.fill("蓝色泡泡纱44码有货吗？");
    await input.press("Enter");
    await consult.getByRole("status").getByText(/没有找到匹配的规格/).waitFor();
    assert.equal(await consult.locator("#consult-buying-facts").count(),0);
    await input.fill("蓝色泡泡纱4码的单价是多少？");
    await input.press("Enter");
    await consult.getByRole("button",{name:/切换到.*蓝色泡泡纱.*4.*继续核对/}).press("Enter");
    await consult.locator("#consult-buying-facts").getByText("单价",{exact:true}).waitFor();
    assert.equal(await combinations.inputValue(),"RETAIL-tenlittle-40598133833833");
    await noOverflow(page);
  } finally { await page.close(); }
}
async function verifyCompactCatalogueSearch(browser,width=390) {
  const page = await open(browser,width,"reduce");
  const results = page.locator("#store-list");
  const count = page.locator("#store-count");
  const testQuery = async query => {
    const url = new URL("/",origin);
    url.searchParams.set("q",query);
    await page.goto(url.href,{waitUntil:"domcontentloaded"});
  };
  const result = sku => results.locator(`a[href="${skuPath(sku).slice(1)}"]`);
  try {
    await testQuery("原木色大号收纳筐");
    await count.getByText("1 款商品，1 个规格",{exact:true}).waitFor();
    const large = result("RETAIL-umbra-42717586751624");
    await large.getByText(/颜色 .*原木色.*大号/).waitFor();
    await page.waitForFunction(() => document.querySelector(
      '#store-list a[href="#product/RETAIL-umbra-42717586751624"] img')?.naturalWidth > 0);
    await page.locator("#store-pagination").waitFor({state:"hidden"});
    if (width <= 480) {
      const [list, card, photo, copy] = await Promise.all([
        results.boundingBox(),large.boundingBox(),large.locator(".media").boundingBox(),
        large.locator(".item-copy").boundingBox()
      ]);
      assert.ok(Math.abs(list.width - card.width) <= 2);
      assert.ok(photo.x + photo.width <= copy.x + 1);
      const gridPhotoWidth = photo.width;
      await page.getByRole("button",{name:"列表",exact:true}).click();
      await page.locator('#store-list[data-view="list"]').waitFor();
      assert.ok((await large.locator(".media").boundingBox()).width < gridPhotoWidth);
      await page.getByRole("button",{name:"网格",exact:true}).click();
    }
    if (screenshots && width===390) await capture(page,"compact-cn-search");
    await testQuery("收纳筐中号");
    await result("RETAIL-umbra-40981337800840").getByText(/中号/).waitFor();
    await testQuery("儿童长袖防磨泳衣木槿红4码");
    await result("RETAIL-primary-45021913841723").getByText(/木槿红.*尺码 4/).waitFor();
    await testQuery("儿童玛丽珍鞋蓝色泡泡纱4码");
    await result("RETAIL-tenlittle-40598133833833").getByText(/蓝色泡泡纱.*尺码 4/).waitFor();
    await testQuery("一月石榴石");
    await result("RETAIL-gorjana-48231868006531").getByText(/一月\s+石榴石/).waitFor();
    for (const query of ["儿童长袖防磨泳衣木槿红12码","数学斜挎包"]) {
      await testQuery(query);
      await count.getByText("没有符合条件的商品。",{exact:true}).waitFor();
      await page.locator("#store-pagination").waitFor({state:"hidden"});
    }
    await testQuery("");
    await page.getByRole("navigation",{name:"商品列表分页"}).getByRole("button",{name:"下一页"}).waitFor();
    await page.goto(origin + "/compare",{waitUntil:"domcontentloaded"});
    await page.locator("#open-picker").click();
    await page.locator("#picker-query").fill("原木色大号收纳筐");
    const item = page.locator(".picker-product").filter({hasText:"Bellwood 可叠放收纳筐"});
    const select = item.locator("select");
    await select.waitFor();
    assert.equal(await select.inputValue(),"RETAIL-umbra-42717586751624");
    assert.deepEqual(await select.locator("option").allTextContents(),["白色／原木色 / 大号"]);
    await noOverflow(page);
  } finally { await page.close(); }
}
async function catalogueFacets(page, products) {
  const id = "RETAIL-primary-7513912344635";
  const example = products.find(product => product.id === id);
  assert.ok(example?.variants.some(v => v.attributes["颜色"] === "pink-hibiscus"));
  assert.ok(example.variants.some(v => v.attributes["尺码"] === "12"));
  assert.ok(!example.variants.some(v => v.attributes["颜色"] === "pink-hibiscus" && v.attributes["尺码"] === "12"));
  await page.goto(origin + "/?" + new URLSearchParams({category:"服饰",brand:"Our Place",sort:"options",source:"1"}));
  const selectBrand = page.locator("#store-brand");
  await page.locator("#store-count").getByText("没有符合条件的商品。").waitFor();
  assert.equal(await selectBrand.inputValue(),"Our Place");
  assert.equal(new URL(page.url()).searchParams.get("brand"),"Our Place");
  assert.equal(await selectBrand.locator('option[value="Our Place"]').evaluate(option => option.disabled),true);
  const listedBrands = await selectBrand.locator("option:not(:disabled)").evaluateAll(options => options.map(option => option.value).filter(Boolean));
  const knownBrands = [...new Set(products.filter(p => p.category === "服饰" && p.source_url && p.brand).map(p => p.brand))];
  assert.deepEqual(listedBrands.sort(),knownBrands.sort());
  const selectCategory = page.locator("#store-category");
  await selectBrand.selectOption(knownBrands[0]);
  await page.locator("#store-list a").first().waitFor();
  const channels = page.getByRole("navigation",{name:"购物频道"});
  await channels.getByRole("link",{name:"家居厨具",exact:true}).click();
  await selectBrand.selectOption("Our Place");
  const allowedLeaves = await selectCategory.locator("option").evaluateAll(options => options.map(option => option.value).filter(Boolean));
  assert.deepEqual(allowedLeaves.sort(),[...new Set(products.filter(p => p.brand === "Our Place").map(p => p.category))].sort());
  await channels.getByRole("link",{name:"服饰鞋包",exact:true}).click();
  assert.equal(await selectBrand.inputValue(),"");
  await page.locator("#clear-store-filters").click();
  const query = page.locator("#store-query");
  await query.fill(id + " 12");
  await page.locator('#store-list [data-product="' + id + '"]').waitFor();
  await page.locator("#spec-filters summary").click();
  await page.locator("#store-axis").selectOption("颜色");
  assert.equal(await page.locator('#store-option option[value="pink-hibiscus"]').count(),0);
  await query.fill(id + " pink-hibiscus 12");
  await page.locator("#store-count").getByText("没有符合条件的商品。").waitFor();
  await query.fill(id);
  await page.locator("#store-option").selectOption("pink-hibiscus");
  const expected = example.variants.filter(v => v.attributes["颜色"] === "pink-hibiscus");
  await page.locator("#store-count").getByText("1 款商品，" + expected.length + " 个规格",{exact:true}).waitFor();
  const chosen = expected.find(v => v.stock > 0) || expected[0];
  const link = page.locator('#store-list [data-product="' + id + '"]');
  assert.equal(await link.getAttribute("href"),"#product/" + chosen.id);
  await link.click();
  await page.locator("#selected-title").waitFor();
  assert.ok((await page.locator("#selected-scope").innerText()).includes("木槿红"));
  await page.goBack();
  await link.waitFor();
  assert.equal(await page.locator("#store-option").inputValue(),"pink-hibiscus");

  const requested = {q:id,axis:"颜色",option:"pink-hibiscus",axis2:"尺码"};
  await page.goto(origin + "/?" + new URLSearchParams({...requested,option2:"12"}));
  await page.locator("#store-count").getByText("没有符合条件的商品。").waitFor();
  assert.equal(await page.locator("#store-option-two").inputValue(),"12");
  assert.equal(await page.locator('#store-option-two option:checked').textContent(),"12（0 个规格）");
  const available = expected.find(v => v.stock > 0) || expected[0];
  await page.goto(origin + "/?" + new URLSearchParams({...requested,option2:available.attributes["尺码"]}));
  await link.waitFor();
  assert.equal(await link.getAttribute("href"),skuPath(available.id).slice(1));
  await link.click();
  await page.locator("#product-price").getByText("单价").waitFor();
  await query.fill("茶");
  await page.locator("#store-search").getByRole("button",{name:"搜索"}).click();
  await page.locator("#browse").waitFor();
  assert.ok(!new URL(page.url()).hash);
  assert.equal(await page.locator("#store-axis").inputValue(),"");
  await page.locator("#store-list a").first().waitFor();
}
async function priceFacets(page) {
  const goto = () => page.goto(origin + "/?price=under100&sort=price-up");
  await goto();
  await page.locator(".item-price").first().waitFor();
  assert.equal(await page.locator("#store-price").inputValue(),"under100");
  const prices = () => page.locator(".item-price").evaluateAll(items => items.map(item => Number(item.dataset.cents)));
  const ascending = await prices();
  assert.ok(ascending.length > 1 && ascending.every(price => price > 0 && price < 10000));
  assert.deepEqual(ascending,[...ascending].sort((a,b) => a-b));
  await page.locator("#store-sort").selectOption("price-down");
  const descending = await prices();
  assert.ok(descending.every(price => price > 0 && price < 10000));
  assert.deepEqual(descending,[...descending].sort((a,b) => b-a));
  await page.goto(origin + "/?" + new URLSearchParams({category:"药品标签"}));
  await page.locator("#store-list a").first().waitFor();
  assert.ok(await page.locator("#store-price").isDisabled());
  assert.equal(await page.locator("#store-price option[value]:not([value='']):disabled").count(),3);
}
async function verifySortToolbar(browser) {
  const page = await open(browser,320,"reduce");
  const sort = page.locator("#store-sort");
  const toggles = page.locator(".filter-toggles label");
  const prices = () => page.locator(".item-price").evaluateAll(items => items.map(item => Number(item.dataset.cents)));
  try {
    await page.goto(origin + "/?" + new URLSearchParams({dept:"pantry",category:"红茶",sort:"price-up",view:"list"}));
    await page.locator(".item-price").first().waitFor();
    const ascending = await prices();
    assert.ok(ascending.length > 1);
    assert.deepEqual(ascending,[...ascending].sort((a,b) => a-b));
    for (const width of [320,390,480,768]) {
      await page.setViewportSize({width,height:900});
      for (const scale of ["100%","200%"]) {
        await page.evaluate(size => { document.documentElement.style.fontSize = size; },scale);
        const size = await sort.evaluate(select => {
          const style = getComputedStyle(select);
          const canvas = document.createElement("canvas").getContext("2d");
          canvas.font = `${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
          const text = select.selectedOptions[0].textContent;
          const needed = canvas.measureText(text).width;
          const available = select.clientWidth - Number.parseFloat(style.paddingInlineStart) - Number.parseFloat(style.paddingInlineEnd);
          return {text,needed,available};
        });
        assert.equal(size.text,"价格从低到高");
        assert.ok(size.available >= size.needed - 1,`${width}px at ${scale}: ${JSON.stringify(size)}`);
        if (width <= 480) {
          assert.ok(await toggles.evaluateAll(labels => labels.every(label => label.getBoundingClientRect().height >= 43.9)));
        }
        await noOverflow(page);
      }
    }
    await page.setViewportSize({width:390,height:900});
    await page.evaluate(() => { document.documentElement.style.fontSize = ""; });
    await sort.press("Enter");
    const dialog = page.getByRole("dialog",{name:"选择排序"});
    await dialog.getByRole("button",{name:"价格从低到高",pressed:true}).waitFor();
    await page.keyboard.press("End");
    await page.keyboard.press("Enter");
    await dialog.waitFor({state:"hidden"});
    assert.equal(await sort.inputValue(),"price-down");
    assert.ok(await sort.evaluate(control => document.activeElement === control));
    const descending = await prices();
    assert.deepEqual(descending,[...descending].sort((a,b) => b-a));
    await toggles.filter({hasText:"仅看有货"}).tap();
    await toggles.filter({hasText:"有品牌资料"}).tap();
    const params = new URL(page.url()).searchParams;
    assert.deepEqual(["sort","stock","source"].map(key => params.get(key)),["price-down","1","1"]);
    assert.equal(await page.locator("#stock-only").isChecked(),true);
    assert.equal(await page.locator("#sourced-only").isChecked(),true);
    await noOverflow(page);
    if (screenshots) await page.locator(".shelf-head").screenshot({path:join(screenshots,"sort-filters-390.png")});
  } finally {
    await page.close();
  }
}
async function newBrandDetails(page, products) {
  for (const category of expandedCategories) {
    const product = products.find(item => item.category === category && item.source_url && item.overview && item.variants.some(line => line.stock > 0));
    const variant = product.variants.find(line => line.stock > 0);
    await page.goto(origin + skuPath(variant.id));
    await page.locator("#selected-title").getByText(product.name,{exact:true}).waitFor();
    assert.equal(await page.locator("#product-overview").textContent(),product.overview);
    assert.equal(await page.locator("#product-source").getAttribute("href"),product.source_url);
    await page.locator("#product-fields").getByRole("button",{name:"品牌",exact:true}).click();
    await page.locator("#product-answer .proof-value").getByText(product.brand,{exact:true}).waitFor();
  }
}
async function auditVariantGraph(products) {
  const code = await (await request("/store-taxonomy.js")).text();
  const {variantForAttribute} = await import("data:text/javascript;base64," + Buffer.from(code).toString("base64"));
  let examined = 0;
  let unavailable = 0;
  for (const {variants} of products) {
    const axes = [...new Set(variants.flatMap(variant => Object.keys(variant.attributes)))].sort();
    for (const axis of axes) {
      const remaining = axes.filter(key => key !== axis);
      const fixed = variant => JSON.stringify(remaining.map(key => variant.attributes[key] ?? null));
      const allValues = [...new Set(variants.map(variant => variant.attributes[axis]).filter(Boolean))];
      const groups = new Map();
      for (const sku of variants) {
        const signature = JSON.stringify([fixed(sku),sku.attributes[axis] ?? null]);
        const matches = groups.get(signature) || [];
        matches.push(sku);
        groups.set(signature,matches);
      }
      for (const current of variants) {
        for (const value of allValues) {
          const expected = groups.get(JSON.stringify([fixed(current),value])) || [];
          const actual = variantForAttribute(variants,current,axis,value);
          assert.equal(Boolean(actual),Boolean(expected.length),current.id + " " + axis);
          if (actual) {
            assert.ok(expected.includes(actual));
            if (current.attributes[axis] !== value && expected.some(line => line.stock > 0)) assert.ok(actual.stock > 0);
          } else unavailable++;
          examined++;
        }
      }
    }
  }
  assert.ok(examined > 9000 && unavailable > 0);
  console.log("Verified catalogue choice edges:",examined,"impossible choices blocked:",unavailable);
}
async function verifyHonestDetail(page, products) {
  const item = products.find(product => product.id === "RETAIL-primary-7513912344635");
  const initial = item.variants.find(sku => sku.attributes["尺码"] === "12");
  const alternate = item.variants.find(sku => sku.attributes["颜色"] === "pink-hibiscus");
  await page.goto(origin + skuPath(initial.id));
  await page.locator("#selected-title").waitFor();
  assert.ok(await page.locator('#variant-options button[data-axis="颜色"][data-value="pink-hibiscus"]').isDisabled());
  await page.getByRole("button",{name:"选择其他组合"}).click();
  assert.equal(await page.locator("#exact-variant").evaluate(node => node === document.activeElement),true);
  assert.deepEqual(await page.locator("#exact-variant option").evaluateAll(nodes => nodes.map(node => node.value)),item.variants.map(sku => sku.id));
  await page.locator("#exact-variant").selectOption(alternate.id);
  assert.equal(new URL(page.url()).hash,skuPath(alternate.id).slice(1));
  assert.equal(await page.locator('#variant-options button[aria-pressed=true][data-axis="尺码"]').getAttribute("data-value"),alternate.attributes["尺码"]);
  assert.match(await page.locator("#description-scope").textContent(),new RegExp(alternate.attributes["尺码"]));
  // This product's gallery is bundled with the storefront.
  await page.goto(origin + skuPath("RETAIL-duckworth-68137177481536"));
  await page.locator("#gallery-position").getByText(/^1 \//).waitFor();
  await page.getByRole("button",{name:"下一张商品图"}).click();
  await page.locator("#gallery-position").getByText(/^2 \//).waitFor();
  assert.equal(await page.getByRole("button",{name:"查看商品图 2"}).getAttribute("aria-pressed"),"true");
  await page.getByRole("button",{name:"上一张商品图"}).click();
  await page.locator("#gallery-position").getByText(/^1 \//).waitFor();
  const example = products.find(product => product.overview_kind === "simulated" && product.category !== "药品标签");
  await page.goto(origin + skuPath(example.variants[0].id));
  await page.locator("#product-origin").getByText("商品样例",{exact:true}).waitFor();
  assert.equal(await page.locator("#product-source").getAttribute("href"),null);
  const shoes = products.find(product => product.id === "RETAIL-tenlittle-14904666784113");
  const shoe = shoes.variants.find(sku => sku.attributes["颜色"] === "Mocha Brown" && sku.stock > 0);
  await page.goto(origin + skuPath(shoe.id));
  await page.locator("#selected-title").getByText(shoes.name,{exact:true}).waitFor();
  await page.locator("#variant-combinations summary").click();
  assert.deepEqual(await page.locator("#exact-variant option").evaluateAll(nodes => nodes.map(node => node.value)),shoes.variants.map(sku => sku.id));
  assert.match(await page.locator("#selected-scope").textContent(),/摩卡棕/);
  await page.goto(origin + "/compare");
  await page.locator("#open-picker").click();
  await page.locator("#picker-query").fill(item.id + " pink-hibiscus 12");
  await page.locator("#picker-status").getByText(/未找到商品/).waitFor();
  await page.locator("#picker-query").fill(alternate.id);
  assert.deepEqual(await page.locator(".picker-product select option").evaluateAll(nodes => nodes.map(node => node.value)),[alternate.id]);
}
async function verifyEditorialDetail(browser) {
  const page = await open(browser,390,"reduce");
  try {
    await page.goto(origin + skuPath("RETAIL-westpaw-44436245872838"));
    await page.getByRole("button",{name:"长春花蓝",exact:true}).waitFor();
    const images = await page.locator("#photo-gallery img").evaluateAll(async items => {
      await Promise.all(items.map(image => image.decode()));
      return items.map(image => [image.naturalWidth,new URL(image.src).origin === location.origin]);
    });
    assert.deepEqual(images,Array.from({length:4},()=>[1400,true]));
    const [title,photo,buy] = await Promise.all(["#selected-title","#product-photo","#buy-selected"]
      .map(selector=>page.locator(selector).boundingBox()));
    assert.ok(title.y < photo.y && buy.y > 0 && buy.y + buy.height <= 900);
    await page.getByRole("button",{name:"下一张商品图"}).click();
    await page.locator("#gallery-position").getByText("2 / 4",{exact:true}).waitFor();
    const zoom = page.getByRole("button",{name:"查看大图"});
    await zoom.click();
    const dialog = page.getByRole("dialog",{name:/Qwizl/});
    await dialog.waitFor();
    assert.match(await dialog.locator("img").getAttribute("src"),/qwizl-gallery-2\.webp$/);
    assert.equal(await dialog.evaluate(element=>element.getAnimations().length),0);
    await page.keyboard.press("Escape");
    await dialog.waitFor({state:"hidden"});
    await page.waitForFunction(() => document.activeElement.id === "open-product-photo");
    await page.locator('#variant-options button[data-axis="尺寸"][data-value="S"]').click();
    await page.locator("#stock-line").getByText("当前规格缺货，可继续咨询").waitFor();
    assert.ok(await page.locator("#buy-selected").isDisabled());
    assert.ok(await page.locator("#save-selection").isDisabled());
    assert.equal(new URL(page.url()).hash,skuPath("RETAIL-westpaw-44436245840070").slice(1));
    const withoutPhoto = "RETAIL-ruffwear-42348491702355";
    await page.goto(origin + skuPath(withoutPhoto));
    await page.locator("#photo-caption").getByText(/所选配色暂无专属图/).waitFor();
    const colour = page.locator('#variant-options [data-axis="颜色"][aria-pressed="true"]');
    assert.equal(await colour.locator("img").count(),0);
    await page.getByRole("button",{name:"查看大图"}).click();
    await page.locator("#photo-dialog-status").getByText(/所选配色暂无专属图/).waitFor();
    await page.keyboard.press("Escape");
    await page.locator("#variant-combinations summary").click();
    await page.locator("#exact-variant").press("Enter");
    const picker = page.getByRole("dialog",{name:"选择完整规格"});
    await picker.waitFor();
    assert.equal(await picker.locator(`[data-value="${withoutPhoto}"] img`).count(),0);
    await noOverflow(page);
  } finally {
    await page.close();
  }
}
async function verifyBrowsePresentation(browser, products) {
  const page = await open(browser,390,"reduce");
  try {
    await page.goto(origin);
    const scenes = page.getByRole("navigation",{name:"按场景选购"});
    await scenes.getByRole("link",{name:"浏览收纳用具",exact:true}).click();
    assert.equal(new URL(page.url()).searchParams.get("category"),"家居收纳");
    await page.goto(origin + "/?" + new URLSearchParams({dept:"home",category:"厨具",brand:"Our Place"}));
    await page.locator("#store-list .store-item").first().waitFor();
    const grid = page.getByRole("button",{name:"网格",exact:true});
    const listView = page.getByRole("button",{name:"列表",exact:true});
    const ids = () => page.locator("#store-list [data-product]").evaluateAll(links => links.map(link => link.dataset.product));
    const initial = await ids();
    await listView.click();
    assert.deepEqual(await ids(),initial);
    const first = products.find(p => p.id === initial[0]);
    assert.equal(await page.locator("#store-list .item-overview").first().textContent(),first.overview);
    assert.equal(new URL(page.url()).searchParams.get("view"),"list");
    await page.reload();
    await page.locator('#store-list[data-view="list"] .store-item').first().waitFor();
    assert.equal(await page.locator("#store-brand").inputValue(),"Our Place");
    await page.locator("#store-list .store-item").first().click();
    await page.locator("#selected-title").getByText(first.name,{exact:true}).waitFor();
    await page.goBack();
    await page.locator('#store-list[data-view="list"] .store-item').first().waitFor();
    await grid.click();
    assert.equal(await listView.getAttribute("aria-pressed"),"false");
    assert.deepEqual(await ids(),initial);
    await noOverflow(page);
  } finally {
    await page.close();
  }
}
async function verifyMarketScenes(browser) {
  const page = await open(browser,1440);
  let releaseImage;
  try {
    await page.addInitScript(() => {
      const animate = Element.prototype.animate;
      window.marketAnimations = [];
      Element.prototype.animate = function(frames,options) {
        if (this.parentElement?.id === "market-backdrop") window.marketAnimations.push(options.duration);
        return animate.call(this,frames,options);
      };
    });
    const shelf = origin + "/?" + new URLSearchParams({dept:"home",category:"家居收纳"});
    const image = name => page.locator('#market-backdrop img[src="/store-mist-' + name + '.webp"]');
    const assertPreview = async name => {
      await page.waitForFunction(async name => {
        const {scenePreviews} = await import("/store-scene-previews.js");
        const photo = document.querySelector("#market-backdrop img");
        return photo?.getAttribute("src") === scenePreviews["/store-mist-" + name + ".webp"] &&
          photo.naturalWidth > 0;
      },name);
      assert.equal(await page.locator("#market-backdrop img").count(),1);
    };
    await page.goto(shelf);
    await image("shelf").waitFor();
    await noOverflow(page);
    const group = page.getByRole("navigation",{name:"频道类目"});
    await group.getByRole("button",{name:"厨具",exact:true}).click();
    await image("cooking").waitFor();
    await image("shelf").waitFor({state:"detached"});
    assert.deepEqual(await page.evaluate(() => window.marketAnimations),[260,260]);
    await page.emulateMedia({reducedMotion:"reduce"});
    await group.getByRole("button",{name:"家居收纳",exact:true}).click();
    await image("shelf").waitFor();
    assert.equal(await page.locator("#market-backdrop img").count(),1);
    assert.deepEqual(await page.evaluate(() => window.marketAnimations),[260,260]);
    await page.goto(origin + "/?" + new URLSearchParams({dept:"home",category:"床单套装"}));
    await image("linen").waitFor();
    assert.ok(await image("linen").evaluate(photo => photo.naturalWidth > 0));
    await page.setViewportSize({width:390,height:900});
    await noOverflow(page);
    await page.emulateMedia({reducedMotion:"no-preference"});
    await page.goto(origin + "/?" + new URLSearchParams({dept:"pets",category:"猫爬架与抓板"}));
    const cover = image("cat-activity");
    await cover.waitFor();
    assert.equal(await cover.evaluate(photo => getComputedStyle(photo).animationName),"market-pan");
    const firstSource = await cover.getAttribute("src");
    const leafRail = page.getByRole("navigation",{name:"频道类目"});
    assert.equal(await leafRail.getByRole("button",{name:"猫爬架与抓板",exact:true,pressed:true}).locator("img").count(),1);
    assert.ok(await leafRail.locator("button img").count() > 0);
    await page.goto(origin + "/?" + new URLSearchParams({dept:"home",category:"餐盘"}));
    await image("plates").waitFor();
    assert.equal(await leafRail.getByRole("button",{name:"餐盘",exact:true,pressed:true}).locator("img").count(),1);
    await noOverflow(page);
    await page.setViewportSize({width:1440,height:900});
    await page.goto(origin + "/?dept=pets");
    const petArt = image("pets");
    await petArt.waitFor();
    assert.ok(await petArt.evaluate(photo => photo.naturalWidth > 0));
    assert.equal(await page.locator("#market-backdrop img").count(),1);
    assert.equal(await page.locator("#brand-rail img,#store-departments img").count(),0);
    await page.locator("#leaf-navigation button").first().waitFor();
    assert.equal(await page.locator("#leaf-navigation button").first().locator("img").count(),0);
    if (screenshots) await page.locator(".market-results").screenshot({path:join(screenshots,"pets-hero-desktop.png"),animations:"disabled"});
    await page.setViewportSize({width:390,height:900});
    await noOverflow(page);
    if (screenshots) await page.locator(".market-results").screenshot({path:join(screenshots,"pets-hero-mobile.png"),animations:"disabled"});
    await page.setViewportSize({width:1440,height:900});
    await page.locator("#store-category").selectOption("猫窝");
    await petArt.waitFor({state:"detached"});
    await image("cat-bed").waitFor();
    assert.equal(await leafRail.getByRole("button",{name:"猫窝",exact:true,pressed:true}).locator("img").count(),1);
    await page.locator("#store-category").selectOption("猫爬架与抓板");
    await cover.waitFor();
    assert.equal(await page.locator("#market-backdrop img").count(),1);
    assert.equal(await cover.getAttribute("src"),firstSource);
    await page.setViewportSize({width:390,height:900});
    await page.goto(origin + "/?dept=family");
    const familyArt = page.locator('[data-scene="family"] #market-backdrop img[src="/store-mist-family.webp"]');
    await familyArt.waitFor();
    assert.ok(await familyArt.evaluate(photo => photo.naturalWidth > 0 && getComputedStyle(photo).animationName === "market-pan"));
    assert.deepEqual(await page.locator('#store-list .store-item').evaluateAll(tiles=>tiles.slice(0,4).map(tile=>tile.dataset.product)),[
      "RETAIL-mushie-8082166218994","RETAIL-eeboo-8526216233158","RETAIL-mudpuppy-8218174259288","RETAIL-super7-7392420692101"
    ]);
    await noOverflow(page);
    await page.getByRole("navigation",{name:"频道类目"}).getByRole("button",{name:"拼图",exact:true}).click();
    await image("puzzle").waitFor();
    assert.equal(await leafRail.getByRole("button",{name:"拼图",exact:true,pressed:true}).locator("img").count(),1);
    assert.equal(new URL(page.url()).searchParams.get("category"),"拼图");
    const editorialScenes = [
      ["pantry","食品饮品"], ["studio","文具与爱好"], ["tech","数码家电"], ["jewelry","珠宝配饰"],
      ["daily","个护家清"], ["outdoor","运动户外"], ["hardware","家装五金"],
      ["labels","健康标签"], ["pets","宠物服饰","pet-wear"]
    ];
    for (const [department,name,leaf] of editorialScenes) {
      const params = new URLSearchParams({dept:department,...(leaf ? {category:name,view:"list"} : {})});
      await page.goto(origin + "/?" + params);
      const editorial = image(leaf || department);
      await editorial.waitFor();
      assert.equal(await page.locator("#store-heading").textContent(),name);
      assert.equal(await page.locator("#market-backdrop img").count(),1);
      assert.ok(await editorial.evaluate(photo => photo.naturalWidth > 0 && getComputedStyle(photo).animationName === "market-pan"));
      if (leaf) {
        assert.equal(await leafRail.getByRole("button",{name,exact:true,pressed:true}).locator("img").count(),1);
        assert.ok(await leafRail.locator("button img").count() > 0);
      }
      for (const width of [320,390,768,1440]) {
        await page.setViewportSize({width,height:900});
        await noOverflow(page);
        if (width <= 390) {
          assert.ok(await page.locator(".market-results[data-scene='editorial']").evaluate(header => {
            const photo = header.querySelector(".market-backdrop").getBoundingClientRect();
            const controls = header.querySelector(".market-actions").getBoundingClientRect();
            return controls.top >= photo.bottom - 1 && controls.bottom <= header.getBoundingClientRect().bottom;
          }));
        }
        if (screenshots && [390,1440].includes(width)) {
          await page.locator(".market-results").screenshot({path:join(screenshots,`${leaf || department}-scene-${width}.png`),animations:"disabled"});
        }
      }
    }
    await page.goto(origin + "/?" + new URLSearchParams({dept:"pets",category:"宠物玩具"}));
    await image("pet-toys").waitFor();
    assert.equal(await leafRail.getByRole("button",{name:"宠物玩具",exact:true,pressed:true}).locator("img").count(),1);
    for (const [department,leaf,scene] of [
      ["pantry","调味酱","condiments"],["pantry","调味料","peppercorns"],
      ["wear","女士鞋靴","footwear"],["home","落地灯","lighting"],
      ["home","花瓶","bud-vases"],["home","门垫","entry-mat"],
      ["home","浴室地垫","bath-mats"],["home","随行吸管","reusable-straws"],
      ["home","壁灯","wall-light"],["home","浴帘","bath-curtain"],["home","厨房收纳","kitchen-storage"],
      ["outdoor","旅行收纳","travel-organizers"],["outdoor","旅行鞋袋","travel-organizers"],
      ["tech","移动电源","charging-desk"],["tech","充电线","charging-desk"],
      ["studio","笔记本","stationery-desk"],["studio","便签","stationery-desk"],
      ["home","随行杯壶","drinkware"],
      ["wear","双肩背包","backpacks"],["wear","旅行背包","backpacks"],
      ["hardware","花盆","garden"],["outdoor","旅行颈枕","travel-rest"],["home","浴巾","bath-textiles"],
      ["family","婴儿软底鞋","baby-booties"],["family","婴儿服装","baby-clothing"],
      ["wear","儿童凉鞋","splash-sandals"],["wear","儿童雨靴","rain-boots"],
      ["home","香薰蜡烛","candles"],["studio","书写文具","writing"],
      ["outdoor","骑行装备","cycling"],["outdoor","骑行附件","cycling"],
      ["family","婴儿牙胶","teething"],["daily","个护梳具","grooming"],["tech","电脑外设","peripherals"]
    ]) {
      await page.goto(origin + "/?" + new URLSearchParams({dept:department,category:leaf}));
      await image(scene).waitFor();
      assert.equal(await page.locator("#store-heading").textContent(),leaf);
      for (const width of [320,390,768,1440]) {
        await page.setViewportSize({width,height:900});
        await noOverflow(page);
        if (screenshots && [390,1440].includes(width)) {
          await page.locator(".market-results").screenshot({path:join(screenshots,`${scene}-updated-${width}.png`),animations:"disabled"});
        }
      }
    }
    for (const [department,leaf,scene] of [
      ["wear","日常袜","socks"],["outdoor","跑步袜","socks"],["wear","服饰帽子","hats"],
      ["wear","拉杆箱","luggage"],["pets","宠物餐具","pet-feeding"],["pets","水族附件","aquatics"],
      ["home","锅铲","cooking"],["family","婴幼儿餐具","baby-feeding"],["pantry","气泡饮","cold-drinks"],
      ["pantry","常温烘焙","bakery"],["pantry","冷冻主食","frozen-food"],["studio","十字绣套件","handcraft"]
    ]) {
      await page.setViewportSize({width:390,height:900});
      await page.goto(origin + "/?" + new URLSearchParams({dept:department,category:leaf}));
      const art = image(scene);
      await art.waitFor();
      assert.equal(await page.locator("#store-heading").textContent(),leaf);
      assert.ok(await art.evaluate(photo => photo.naturalWidth > 0 && getComputedStyle(photo).animationName === "market-pan"));
      assert.equal(await leafRail.getByRole("button",{name:leaf,exact:true,pressed:true}).count(),1);
      const thumbnails = await leafRail.locator("button img").evaluateAll(images => images.map(image => image.src));
      assert.equal(thumbnails.length,new Set(thumbnails).size);
      assert.ok(!thumbnails.includes(await art.evaluate(photo=>photo.src)));
      for (const width of [390,1440]) {
        await page.setViewportSize({width,height:900});
        await noOverflow(page);
        if (screenshots) await page.locator(".market-results").screenshot({path:join(screenshots,`${scene}-${width}.png`),animations:"disabled"});
      }
    }
    await page.setViewportSize({width:390,height:900});
    await page.goto(origin + "/?dept=pantry");
    await image("pantry").waitFor();
    let markImageStarted;
    const imageStarted = new Promise(resolve => {markImageStarted = resolve;});
    const delayedImage = new Promise(resolve => {releaseImage = resolve;});
    await page.route("**/store-mist-jewelry.webp",async route => {
      markImageStarted();
      await delayedImage;
      await route.continue().catch(()=>{});
    });
    const channels = page.locator("#store-departments");
    await channels.getByRole("button",{name:"珠宝配饰",exact:true}).click();
    await imageStarted;
    await page.locator("#store-heading").getByText("珠宝配饰",{exact:true}).waitFor();
    await assertPreview("jewelry");
    await channels.getByRole("button",{name:"数码家电",exact:true}).click();
    await image("tech").waitFor();
    const lateResponse = page.waitForResponse(response => response.url().endsWith("/store-mist-jewelry.webp"));
    releaseImage();
    await (await lateResponse).finished();
    await page.waitForFunction(async () => {
      await new Promise(resolve => requestAnimationFrame(resolve));
      return document.querySelectorAll("#market-backdrop img").length === 1;
    });
    assert.equal(await image("jewelry").count(),0);
    await page.unroute("**/store-mist-jewelry.webp");
    await page.route("**/store-mist-jewelry.webp",route => route.abort());
    const failed = page.waitForEvent("requestfailed",request => request.url().endsWith("/store-mist-jewelry.webp"));
    await channels.getByRole("button",{name:"珠宝配饰",exact:true}).click();
    await failed;
    await page.locator("#store-list .store-item").first().waitFor();
    await assertPreview("jewelry");
    await noOverflow(page);
    await page.unroute("**/store-mist-jewelry.webp");
    await page.context().setOffline(true);
    await page.waitForFunction(() => !navigator.onLine);
    await page.context().setOffline(false);
    await image("jewelry").waitFor();

    await page.route("**/store-mist-pets.webp",route => route.abort(),{times:1});
    const transient = page.waitForEvent("requestfailed",request => request.url().endsWith("/store-mist-pets.webp"));
    await channels.getByRole("button",{name:"宠物用品",exact:true}).click();
    await transient;
    await assertPreview("pets");
    await image("pets").waitFor();
    await channels.getByRole("button",{name:"数码家电",exact:true}).click();
    await image("tech").waitFor();

    await page.route("**/store-mist-pets.webp",route => route.abort(),{times:1});
    const petFailed = page.waitForEvent("requestfailed",request => request.url().endsWith("/store-mist-pets.webp"));
    await channels.getByRole("button",{name:"宠物用品",exact:true}).click();
    await petFailed;
    await channels.getByRole("button",{name:"全部商品",exact:true}).click();
    await page.context().setOffline(true);
    await page.waitForFunction(() => !navigator.onLine);
    await page.context().setOffline(false);
    await page.waitForFunction(() => navigator.onLine && !document.querySelector(".market-results").dataset.scene);
    assert.equal(await image("pets").count(),0);
  } finally {
    releaseImage?.();
    await page.close();
  }
}
async function verifyMarketTitleResize(browser) {
  const page = await open(browser,320,"reduce");
  try {
    const cases = [
      {width:320,dept:"pets",category:"猫爬架与抓板"},
      {width:390,dept:"tech",category:"旅行电子配件包"},
      {width:768,dept:"home",category:"厨房旋转收纳盘"}
    ];
    for (const {width,dept,category} of cases) {
      await page.setViewportSize({width,height:900});
      await page.goto(origin + "/?" + new URLSearchParams({dept,category}));
      const cover = page.locator("#market-backdrop img");
      await cover.waitFor();
      await cover.evaluate(image => image.decode());
      await page.evaluate(() => { document.documentElement.style.fontSize = "200%"; });
      const bounds = await page.locator(".market-results").evaluate(header => {
        const rect = selector => {
          const {top,bottom,left,right} = header.querySelector(selector).getBoundingClientRect();
          return {top,bottom,left,right};
        };
        return {
          cover:rect(".market-backdrop"), trail:rect(".store-trail"), title:rect("h1"), actions:rect(".market-actions")
        };
      });
      assert.equal(await page.locator("#store-heading").textContent(),category);
      assert.ok(bounds.title.top >= bounds.trail.bottom - 1,`${width}px: trail overlaps title`);
      assert.ok(bounds.title.bottom <= bounds.cover.bottom + 1,`${width}px: title extends past the scene`);
      if (width <= 390) {
        assert.ok(bounds.actions.top >= bounds.cover.bottom - 1,`${width}px: controls overlap the scene`);
        const filter = page.locator("#market-filter-toggle");
        await filter.tap();
        assert.equal(await filter.getAttribute("aria-expanded"),"true");
        await page.locator("#store-category").waitFor({state:"visible"});
        await filter.tap();
        assert.equal(await filter.getAttribute("aria-expanded"),"false");
        if (dept === "pets") {
          const list = page.getByRole("button",{name:"列表",exact:true});
          await list.tap();
          assert.equal(await list.getAttribute("aria-pressed"),"true");
        }
      } else {
        assert.ok(bounds.title.right <= bounds.actions.left || bounds.title.bottom <= bounds.actions.top + 1,
          `${width}px: controls overlap the title`);
      }
      await noOverflow(page);
      if (screenshots) {
        await page.locator(".market-results").screenshot({path:join(screenshots,`scene-title-${width}-200.png`),animations:"disabled"});
      }
    }
  } finally {
    await page.close();
  }
}
async function verifyCatalogueRetry(browser) {
  const page = await open(browser,390,"reduce");
  const source=origin+"/?"+new URLSearchParams({dept:"pets",category:"宠物服饰",view:"list"});
  try {
    await page.route("**/api/store/catalogue",route=>route.abort(),{times:1});
    await page.goto(source,{waitUntil:"domcontentloaded"});
    const retry=page.getByRole("button",{name:"重试读取目录",exact:true});
    await retry.waitFor();
    assert.equal(await page.locator("#market-filter-toggle").isVisible(),false);
    assert.equal(await page.locator(".result-filters").isVisible(),false);
    await page.locator("#store-query").fill("雪松绿M");
    assert.equal(page.url(),source);
    await retry.tap();
    await page.locator('#store-list a[href="#product/RETAIL-ruffwear-45805703037011"]').waitFor();
    const params=new URL(page.url()).searchParams;
    assert.deepEqual([params.get("dept"),params.get("category"),params.get("view"),params.get("q")],
      ["pets","宠物服饰","list","雪松绿M"]);
    await retry.waitFor({state:"hidden"});
    assert.equal(await page.locator("#store-list").getAttribute("aria-busy"),null);

    await page.addInitScript(() => {
      localStorage.setItem("shopfaq:shopping:v1",JSON.stringify({favorites:[],saved:[{id:"RETAIL-ruffwear-45805703004243",count:2}]}));
    });
    await page.route("**/api/store/catalogue",route=>route.abort(),{times:1});
    const selectionReturn=source+"&selection=1";
    await page.goto(selectionReturn,{waitUntil:"domcontentloaded"});
    await retry.waitFor();
    assert.equal(page.url(),selectionReturn);
    await page.reload({waitUntil:"domcontentloaded"});
    const basket=page.getByRole("dialog",{name:"选购清单",exact:true});
    await basket.waitFor();
    assert.equal(await basket.locator("[data-line] input[type=number]").inputValue(),"2");
    assert.equal(page.url(),source);
  } finally { await page.close(); }
}
async function verifyDemoAccountRetry(browser) {
  const page=await open(browser,390,"reduce");
  try {
    await page.route("**/api/store/demo-accounts",route=>route.abort(),{times:1});
    await page.goto(origin+"/after-sales",{waitUntil:"domcontentloaded"});
    const retry=page.getByRole("button",{name:"重新读取账号",exact:true});
    await retry.waitFor();
    await page.locator("#demo-account-help").getByText(/暂时无法读取/).waitFor();
    await page.locator("#advanced-login summary").tap();
    const manual=page.locator("#token");
    await manual.fill("test-draft");
    await retry.press("Enter");
    const first=page.getByRole("button",{name:"登录顾客一",exact:true});
    await first.waitFor();
    await page.waitForFunction(()=>document.activeElement===document.querySelector("#demo-account-options button"));
    assert.equal(await manual.inputValue(),"test-draft");
    await retry.waitFor({state:"hidden"});
    await first.tap();
    await page.locator("#customer").getByText(/顾客一/).waitFor();
    await page.getByRole("button",{name:"退出登录",exact:true}).tap();
    await page.getByRole("button",{name:"登录顾客二",exact:true}).tap();
    await page.locator("#customer").getByText(/顾客二/).waitFor();
    await noOverflow(page);
  } finally { await page.close(); }
}
async function verifySearchSuggestions(browser) {
  const page = await open(browser,390,"reduce");
  try {
    await page.goto(origin);
    await page.locator("#store-list a").first().waitFor();
    const query = page.locator("#store-query");
    const suggestions = page.getByRole("listbox",{name:"搜索建议"});
    await query.fill("餐盘");
    const plates = suggestions.getByRole("option",{name:"餐盘 类目",exact:true});
    await plates.waitFor();
    assert.equal(await plates.locator("img").count(),0);
    await query.press("ArrowDown");
    assert.equal(await query.getAttribute("aria-activedescendant"),"store-suggestion-0");
    await query.press("Escape");
    await suggestions.waitFor({state:"hidden"});
    assert.equal(await query.inputValue(),"餐盘");
    await query.fill("花园动物");
    const product = suggestions.getByRole("option",{name:/花园动物.*商品/}).first();
    await product.waitFor();
    assert.equal(await product.locator("img").count(),1);
    await product.tap();
    await page.locator("#selected-title").getByText(/花园动物/).waitFor();
    const productUrl = page.url();
    await query.fill("餐盘");
    await suggestions.getByRole("option",{name:"餐盘 类目",exact:true}).tap();
    await page.locator("#store-heading").getByText("餐盘",{exact:true}).waitFor();
    await page.goBack();
    await page.locator("#selected-title").getByText(/花园动物/).waitFor();
    assert.equal(page.url(),productUrl);
    await page.goto(origin);
    await page.locator("#store-list a").first().waitFor();
    await query.fill("West Paw");
    const brandOption = suggestions.getByRole("option",{name:/^West Paw 品牌$/});
    await brandOption.waitFor();
    assert.equal(await brandOption.locator("img").count(),0);
    await query.press("ArrowDown");
    await query.press("Enter");
    assert.equal(new URL(page.url()).searchParams.get("brand"),"West Paw");

    await page.goto(origin + "/?dept=pantry&stock=1");
    await page.locator("#store-list a").first().waitFor();
    await query.fill("餐盘");
    await page.locator("#store-suggestion-scope").getByText(/食品饮品/).waitFor();
    assert.deepEqual(await suggestions.getByRole("option").allTextContents(),["在全部商品中搜索"]);
    await suggestions.getByRole("option",{name:"在全部商品中搜索"}).tap();
    await page.locator("#store-list a").first().waitFor();
    assert.equal(new URL(page.url()).searchParams.get("q"),"餐盘");
    assert.equal(new URL(page.url()).searchParams.has("dept"),false);
    await page.goBack();
    await page.locator("#store-count").getByText("没有符合条件的商品。").waitFor();
    assert.equal(new URL(page.url()).searchParams.get("stock"),"1");

    await page.goto(origin + "/?dept=home&stock=1&sort=name");
    await page.locator("#store-list a").first().waitFor();
    await query.fill("餐盘");
    await suggestions.getByRole("option",{name:"餐盘 类目",exact:true}).tap();
    const category = new URL(page.url()).searchParams;
    assert.equal(category.get("category"),"餐盘");
    assert.equal(category.get("stock"),"1");
    assert.equal(category.get("sort"),"name");

    const exactQuery = "RETAIL-primary-7513912344635 12";
    await page.goto(origin + "/?dept=wear");
    await page.locator("#store-list a").first().waitFor();
    await query.fill(exactQuery);
    await page.waitForFunction(value => new URL(location.href).searchParams.get("q") === value,exactQuery);
    const exact = await page.locator("#store-list a.store-item").first().getAttribute("href");
    await suggestions.getByRole("option",{name:/12 商品$/}).first().tap();
    await page.locator("#selected-scope").getByText(/12/).waitFor();
    assert.equal(new URL(page.url()).hash,exact);
    await query.fill("另一条搜索草稿");
    await page.getByRole("link",{name:/返回商品目录/}).tap();
    await page.waitForFunction(() => document.activeElement.id === "store-query");
    assert.equal(await query.inputValue(),exactQuery);
    await page.getByRole("button",{name:"清除关键词"}).tap();
    assert.equal(await query.inputValue(),"");
    assert.equal(new URL(page.url()).searchParams.get("dept"),"wear");

    await page.locator("#open-directory").tap();
    const directory = page.locator("#category-directory");
    await directory.locator("#directory-query").fill("无对应的类目123");
    await directory.locator("#directory-status").getByText(/没有相符/).waitFor();
    await directory.getByRole("button",{name:"清除类目搜索"}).tap();
    assert.equal(await directory.locator("#directory-query").inputValue(),"");
    assert.ok(await directory.locator(".directory-group:not([hidden])").count() > 1);
    const scenes = await directory.locator(".directory-channel img").evaluateAll(images => images.map(img => img.src));
    assert.ok(scenes.length >= 10 && scenes.length === new Set(scenes).size);
    assert.equal(await directory.locator(".directory-links img").count(),0);
    await directory.getByRole("searchbox").fill("狗狗 衣服");
    const apparel = directory.locator('.directory-links button[data-category="宠物服饰"]');
    await apparel.waitFor();
    assert.equal(await directory.locator(".directory-links button:visible").count(),1);
    await directory.getByRole("searchbox").press("Enter");
    await directory.waitFor({state:"hidden"});
    assert.equal(new URL(page.url()).searchParams.get("category"),"宠物服饰");
    await page.locator("#open-directory").tap();
    assert.equal(await apparel.getAttribute("aria-current"),"true");
    await page.keyboard.press("Escape");
    await page.goto(origin,{waitUntil:"domcontentloaded"});
    await page.locator("#store-list .store-item").first().waitFor();
    for (const [word,name] of [["猫碗","猫用餐具"],["充电宝","移动电源"],["门口地垫","门垫"],
      ["浴室脚垫","浴室地垫"],["狗狗 衣服","宠物服饰"]]) {
      await query.fill(word);
      await suggestions.getByRole("option",{name:name + " 类目",exact:true}).waitFor();
      await page.waitForFunction(expected => new URL(location.href).searchParams.get("q") === expected,word);
      assert.ok(await page.locator("#store-list .store-item").count()>0);
      if (word === "猫碗") assert.equal(await page.locator("#store-list").getByText(/防溢垫/).count(),0);
      if (word === "狗狗 衣服") assert.equal(await page.locator("#store-list").getByText(/犬靴|犬鞋/).count(),0);
    }
    await suggestions.getByRole("option",{name:"宠物服饰 类目",exact:true}).tap();
    assert.equal(new URL(page.url()).searchParams.get("category"),"宠物服饰");
    await page.goto(origin,{waitUntil:"domcontentloaded"});
    await page.locator("#store-list .store-item").first().waitFor();
    await query.fill("宠物用品");
    await suggestions.getByRole("option",{name:"其他宠物用品 类目",exact:true}).waitFor();
    await suggestions.getByRole("option",{name:"宠物用品 频道",exact:true}).tap();
    assert.equal(new URL(page.url()).searchParams.get("dept"),"pets");
    assert.equal(new URL(page.url()).searchParams.has("category"),false);
    const allPets = parseInt(await page.locator("#store-count").textContent(),10);
    const otherPets = page.locator("#leaf-navigation").getByRole("button",{name:"其他宠物用品",exact:true});
    assert.equal(await otherPets.locator("img").count(),0);
    await otherPets.tap();
    assert.equal(new URL(page.url()).searchParams.get("category"),"宠物用品");
    await page.getByRole("heading",{name:"其他宠物用品",exact:true}).waitFor();
    assert.ok(parseInt(await page.locator("#store-count").textContent(),10)<allPets);
    await page.locator("#store-trail").getByRole("button",{name:"宠物用品",exact:true}).tap();
    assert.equal(new URL(page.url()).searchParams.has("category"),false);
    assert.equal(parseInt(await page.locator("#store-count").textContent(),10),allPets);
    await page.goto(origin,{waitUntil:"domcontentloaded"});
    await page.locator("#store-list .store-item").first().waitFor();
    await query.fill("记事本");
    await page.locator("#store-list").getByText("白封面 A4 螺旋笔记本",{exact:true}).waitFor();
    assert.equal(await page.locator("#store-list").getByText(/笔记本电脑/).count(),0);
    await query.fill("儿童");
    await query.fill("一月石榴石");
    await query.press("Enter");
    await page.locator('#store-list a[href="#product/RETAIL-gorjana-48231868006531"]').waitFor();
    assert.equal(new URL(page.url()).searchParams.get("q"),"一月石榴石");
    await noOverflow(page);
    await page.setViewportSize({width:320,height:640});
    await page.goto(origin + "/?" + new URLSearchParams({dept:"pets",category:"宠物服饰"}));
    await page.locator("#store-list a.store-item").first().waitFor();
    const headerFits = () => page.evaluate(() => {
      const range = document.createRange();
      range.selectNodeContents(document.querySelector(".wordmark"));
      const wordmark = range.getBoundingClientRect();
      const actions = document.querySelector(".header-actions").getBoundingClientRect();
      const sharedRow = Math.min(wordmark.bottom,actions.bottom) > Math.max(wordmark.top,actions.top);
      return {
        sharedRow,
        separated: !sharedRow || wordmark.right <= actions.left + 1,
        navigationFits: [...document.querySelectorAll(".market-strip nav > *")].every(control =>
          control.getBoundingClientRect().right <= innerWidth + 1),
      };
    });
    assert.equal((await headerFits()).sharedRow,true);
    for (const percent of [125,150,200]) {
      await page.evaluate(value => {document.documentElement.style.fontSize=value+"%";},percent);
      await noOverflow(page);
      const header = await headerFits();
      assert.ok(header.separated && header.navigationFits);
    }
  } finally {
    await page.close();
  }
}
async function verifyPurchaseBar(browser,products) {
  const product = products.find(item => item.id === "RETAIL-westpaw-8457246441670");
  const variant = product.variants.find(item => item.stock >= 3);
  const page = await open(browser,320,"reduce");
  let release;
  try {
    await page.goto(origin + skuPath(variant.id));
    await page.locator('#purchase-count').getByText(/1 件/).waitFor();
    await page.evaluate(() => {document.documentElement.style.fontSize="200%";});
    assert.ok(await page.locator("#purchase-actions").evaluate(bar =>
      [...bar.querySelectorAll(".purchase-buttons > button:not([hidden]),#purchase-total")].every(control => {
        const rect=control.getBoundingClientRect();
        return rect.left>=0 && rect.right<=innerWidth+1 && rect.top>=0 && rect.bottom<=innerHeight+1;
      })));
    await page.evaluate(() => {document.documentElement.style.removeProperty("font-size");});
    await page.locator('#quantity-plus').tap();
    assert.equal(await page.locator('#product-quantity').inputValue(),"2");
    assert.equal(new URL(page.url()).hash,skuPath(variant.id).slice(1) + "?quantity=2");
    await page.reload();
    await page.locator('#purchase-count').getByText(/2 件/).waitFor();
    await page.locator('#save-selection').tap();
    const feedback = page.locator('#selection-status');
    await feedback.getByText(/已保存 2 件/).waitFor();
    assert.ok(await feedback.evaluate(el => el.getBoundingClientRect().bottom <= innerHeight));
    await page.locator('#view-saved-after-add').tap();
    await page.locator('#saved-dialog').waitFor();
    assert.equal(await page.locator('#saved-dialog [data-line] input[type=number]').inputValue(),"2");
    await page.locator('#close-saved').tap();

    let requested;
    const held = new Promise(resolve => { requested = resolve; });
    const response = new Promise(resolve => { release = resolve; });
    await page.route('**/api/store/availability',async route => {
      requested();
      await response;
      await route.continue();
    });
    const buy = page.locator('#buy-selected');
    await buy.tap();
    await held;
    assert.ok(await buy.isDisabled());
    await page.locator('#quantity-plus').tap();
    assert.ok(await buy.isEnabled());
    const returned = page.waitForResponse(reply => reply.url().endsWith('/api/store/availability'));
    release();
    await (await returned).finished();
    await page.waitForLoadState("networkidle");
    assert.equal(await page.locator('#product-quantity').inputValue(),"3");
    assert.equal(new URL(page.url()).pathname,"/");
    await noOverflow(page);
  } finally {
    release?.();
    await page.close();
  }
}
async function verifyConsultation(browser,products) {
  const product = products.find(item => item.id === "RETAIL-taylorstitch-7759504572493");
  const [first,second] = product.variants.filter(line => line.stock >= 2);
  const page = await open(browser,320,"reduce");
  let release;
  try {
    await page.goto(origin + skuPath(first.id));
    const consult = page.locator("#product-consult");
    const input = consult.locator("#product-question-input");
    const form = consult.locator("#product-question");
    const fields = consult.locator("#product-fields");
    const brand = fields.getByRole("button",{name:"品牌",exact:true});
    const proof = consult.locator("#product-answer");
    await brand.waitFor();
    assert.ok(await input.evaluate(element => element.offsetWidth >= 240));
    await page.route("**/api/store/proof",route => route.fulfill({status:503,json:{error:"暂时不可用"}}),{times:1});
    await brand.press("Enter");
    await proof.getByRole("button",{name:"重试核对"}).press("Enter");
    await proof.locator(".proof-value").getByText(product.brand,{exact:true}).waitFor();
    const brandPage = proof.locator(".proof-attribution").getByRole("link",{name:product.brand + " 商品页"});
    await brandPage.waitFor();
    assert.equal(await brandPage.getAttribute("href"),product.source_url);
    assert.equal(await brandPage.getAttribute("target"),"_blank");
    assert.match(await brandPage.getAttribute("rel"),/noopener/);
    assert.equal(await brand.getAttribute("aria-pressed"),"true");

    const send = async question => {
      await input.fill(question);
      await form.getByRole("button",{name:"查找资料"}).tap();
    };
    await page.route("**/api/store/consult",route => route.fulfill({status:200,json:{
      mode:"directory", fields:["品牌"], model_preparing:true,
      source:product.brand + " 商品页",
      message:"模型正在准备。可先点选想核对的资料，或稍后重新查找。"
    }}),{times:1});
    await send("怎么核对品牌？");
    await consult.locator("#product-status").getByText(/模型正在准备/).waitFor();
    assert.equal(await input.inputValue(),"怎么核对品牌？");
    assert.ok(await brand.isEnabled());
    await consult.locator("#consult-source-scope").getByText(product.brand,{exact:false}).waitFor();
    await page.route("**/api/store/consult",route => route.abort("failed"),{times:1});
    await consult.getByRole("button",{name:"继续查找",exact:true}).tap();
    await consult.locator("#retry-consult").waitFor();
    assert.equal(await input.inputValue(),"怎么核对品牌？");
    await consult.locator("#retry-consult").press("Enter");
    await page.waitForFunction(() => document.querySelector("#product-question-input").value === "");
    const follow = page.waitForRequest(request => request.url().endsWith("/api/store/consult"));
    await send("面料是什么？");
    assert.deepEqual((await follow).postDataJSON().history,["怎么核对品牌？"]);
    await page.waitForFunction(() => document.querySelector("#product-question-input").value === "");
    await send(`只用《${product.brand} 商品页》。`);
    await consult.locator("#consult-source-scope").getByText(product.brand,{exact:false}).waitFor();
    const limited = page.waitForRequest(request => request.url().endsWith("/api/store/proof"));
    await brand.tap();
    assert.equal((await limited).postDataJSON().source,`${product.brand} 商品页`);

    const responseHold = new Promise(resolve => { release = resolve; });
    await page.route("**/api/store/consult",async route => {
      await responseHold;
      await route.fulfill({status:200,json:{message:"过期的规格回答",fields:["品牌"]}}).catch(() => {});
    },{times:1});
    await send("核对旧规格");
    await consult.locator("#product-status").getByText("正在查找相关资料…",{exact:true}).waitFor();
    await input.fill("换个规格再看面料");
    await consult.locator("#consult-change-variant").tap();
    const picker = page.getByRole("dialog",{name:"选择完整规格"});
    await picker.locator(`[data-value="${second.id}"]`).tap();
    await picker.waitFor({state:"hidden"});
    assert.equal(new URL(page.url()).hash,skuPath(second.id).slice(1));
    await page.waitForFunction(() => document.activeElement.id === "consult-change-variant");
    assert.equal(await input.inputValue(),"换个规格再看面料");
    release();
    await brand.tap();
    await proof.locator(".proof-value").getByText(product.brand,{exact:true}).waitFor();
    assert.equal(await consult.locator("#product-status").textContent(),"");
    assert.equal(await consult.locator("#consult-question-record").isHidden(),true);
    const scopeChange = page.waitForRequest(request => request.url().endsWith("/api/store/consult"));
    await send("新规格的面料");
    const newRequest = (await scopeChange).postDataJSON();
    assert.equal(newRequest.sku,second.id);
    assert.deepEqual(newRequest.history,[]);
    await page.waitForFunction(() => document.querySelector("#product-question-input").value === "");
    await input.fill("两件的尺寸怎么核对？");
    await page.locator("#quantity-plus").tap();
    assert.match(await consult.locator("#selected-scope").textContent(),/2 件/);
    assert.equal(await input.inputValue(),"两件的尺寸怎么核对？");
    assert.equal(await consult.locator("#consult-question-record").isHidden(),true);
    assert.ok(await proof.isHidden());
    await send("怎么退货？");
    await consult.getByRole("link",{name:"前往我的订单与售后"}).waitFor();
    assert.equal(await consult.locator("#product-status").textContent(),"请在订单与售后中选择对应订单。");
    await send("我选的这个规格多少钱？");
    const buying=consult.locator("#consult-buying-facts");
    await buying.getByText("单价",{exact:true}).waitFor();
    assert.ok(await buying.locator("dd").isVisible());
    assert.equal(await consult.locator(".consult-suggestions").count(),0);
    await send("寄到合肥大概多久？");
    await buying.getByText(/暂无可核对的运费和预计送达时间/).waitFor();
    assert.ok(await buying.getByRole("link",{name:"查看已下单商品的配送进度"}).isVisible());
    await consult.getByRole("button",{name:"清空咨询"}).tap();
    assert.ok(await consult.locator("#consult-question-record").isHidden());
    await page.goto(origin + skuPath("SHOP-03-01-01"));
    await page.locator("#product-origin").getByText("商品样例",{exact:true}).waitFor();
    await fields.getByRole("button",{name:"过敏原提示",exact:true}).tap();
    await proof.locator(".proof-value").getByText("商品标签未列出过敏原，不能据此确认不含",{exact:true}).waitFor();
    const sampleSource = proof.locator(".proof-attribution");
    assert.equal(await sampleSource.getByRole("link").count(),0);
    const sampleTitle = await sampleSource.locator("span").textContent();
    assert.match(sampleTitle,/商品标签样例$/);
    await send("只用《" + sampleTitle + "》。");
    await consult.locator("#consult-source-scope").getByText("当前来源 · " + sampleTitle,{exact:true}).waitFor();
    await page.goto(origin + skuPath("SIM-PLUS-001"));
    await page.locator("#selected-title").getByText("映枫儿童雨衣",{exact:true}).waitFor();
    await send("只用《映枫儿童雨衣商城规格资料》。");
    await consult.locator("#consult-source-scope").getByText("当前来源 · 映枫儿童雨衣商城规格资料",{exact:true}).waitFor();
    await noOverflow(page);
  } finally {
    release?.();
    await page.close();
  }
}
async function verifyProductFieldRecommendations(browser,width=390,model=false) {
  const page = await open(browser,width,"reduce");
  const consult = page.locator("#product-consult");
  const input = consult.locator("#product-question-input");
  const suggestions = consult.locator(".consult-suggestions");
  const history = consult.locator("#consult-history-choices");
  const result = consult.locator("#product-answer");
  const reads = [];
  page.on("request",req => {
    if (new URL(req.url()).pathname === "/api/store/proof") reads.push(req.postDataJSON());
  });
  try {
    const product = async (sku,name) => {
      await page.goto(origin + skuPath(sku),{waitUntil:"domcontentloaded"});
      await page.locator("#selected-title").getByText(name,{exact:true}).waitFor();
    };
    await product("SIM-BAG-1","素原骑行包 K9");
    await consult.getByText(/素原骑行包 K9/).waitFor();
    const ask = async (question,wanted) => {
      await input.fill(question);
      await consult.getByRole("button",{name:"查找资料",exact:true}).click();
      await wanted.waitFor();
    };
    if (model) {
      const spoken = "背起来之后，从贴背那层到袋子最前面的鼓包算哪项？";
      await ask(spoken,suggestions.getByText("模型推荐核对",{exact:true}));
      await suggestions.getByRole("button",{name:"包深",exact:true}).waitFor();
      assert.equal(reads.length,0);
      assert.ok(await result.isHidden());
      await suggestions.getByRole("button",{name:"包深",exact:true}).click();
      await result.locator(".proof-attribution").waitFor();
      assert.equal(reads.length,1);
      assert.equal(reads[0].sku,"SIM-BAG-1");
      assert.equal(reads[0].field,"包深");
      if (screenshots && width===390) {
        await consult.screenshot({path:join(screenshots,"product-field-model.png"),animations:"disabled"});
      }
      await consult.getByRole("button",{name:"清空咨询"}).click();
    }

    await ask("包深是多少？",suggestions.getByRole("button",{name:"包深",exact:true}));
    await suggestions.getByText("按问法找到",{exact:true}).waitFor();
    await ask("包高是多少？",suggestions.getByRole("button",{name:"包高",exact:true}));
    await ask("按第九项",history.getByText("继续核对之前的问题",{exact:true}));
    await history.getByRole("button",{name:"包深是多少",exact:true}).click();
    await suggestions.getByRole("button",{name:"包深",exact:true}).waitFor();
    const before = reads.length;
    assert.ok(await result.isHidden());
    await suggestions.getByRole("button",{name:"包深",exact:true}).press("Enter");
    await result.locator(".proof-attribution").waitFor();
    assert.equal(reads.length,before+1);

    await product("SIM-LAMP-1","浅屿桌夹灯 S1");
    await ask("最大厚度是多少？",suggestions.getByRole("button",{name:"最大厚度",exact:true}));
    await suggestions.getByRole("button",{name:"最大厚度",exact:true}).click();
    await result.getByText(/现行资料存在冲突/).waitFor();
    assert.ok(await result.getByText("55 毫米",{exact:true}).isVisible());
    assert.ok(await result.getByText("52 毫米",{exact:true}).isVisible());
    await ask("换另一个商品再查吧。",consult.getByText(/重新选择商品和工况/));
    assert.equal(await suggestions.count(),0);
    assert.ok(await result.isHidden());

    await product("SIM-CHAIR-1","曲岛办公椅 C8");
    const measurements = suggestions.locator(".consult-measurements");
    const beforeMeasurements = reads.length;
    await ask("这把椅子的宽度怎么量？",measurements.getByRole("button",{name:"整椅外宽",exact:true}));
    assert.deepEqual(await measurements.locator("button").evaluateAll(nodes=>nodes.map(node=>node.dataset.field)),
      ["座面前宽","整椅外宽"]);
    assert.ok(await measurements.getByText("只量座面对应的位置",{exact:true}).isVisible());
    assert.ok(await measurements.getByText("按商品的整体外缘量",{exact:true}).isVisible());
    assert.equal(reads.length,beforeMeasurements);
    assert.ok(await result.isHidden());
    await measurements.getByRole("button",{name:"整椅外宽",exact:true}).press("Enter");
    await result.locator(".field-proof").getByRole("heading",{name:"整椅外宽",exact:true}).waitFor();
    await result.locator(".proof-attribution, .proof-sources").waitFor();
    assert.equal(reads.at(-1).sku,"SIM-CHAIR-1");
    assert.equal(reads.at(-1).field,"整椅外宽");
    await measurements.getByRole("button",{name:"座面前宽",exact:true}).click();
    await result.locator(".proof-value").nth(1).waitFor();
    assert.notEqual(await result.locator(".proof-value").nth(0).textContent(),
      await result.locator(".proof-value").nth(1).textContent());
    if (screenshots && width===390) {
      await consult.screenshot({path:join(screenshots,"measurement-boundaries.png"),animations:"disabled"});
    }
    if (model && width===390) {
      await ask("扶手也算进去，从最左到最右得留多少地方？",suggestions.getByText("模型推荐核对",{exact:true}));
      assert.equal(await measurements.locator("button").first().getAttribute("data-field"),"整椅外宽");
      assert.ok(await measurements.getByText("只量座面对应的位置",{exact:true}).isVisible());
      if (screenshots) await consult.screenshot({path:join(screenshots,"measurement-model.png"),animations:"disabled"});
    }

    await product("SIM-TOTE-1","晴屿折叠箱 45L");
    const rejected = reads.length;
    await ask("箱子内侧可用宽度是多少？",consult.getByText(/资料未明确列出这一测量范围/));
    assert.equal(await suggestions.count(),0);
    assert.ok(await result.isHidden());
    assert.equal(reads.length,rejected);
    await product("SIM-ROLL-1","霁木脚轮 R2");
    await ask("一共装了几个？",measurements.getByRole("button",{name:"每袋件数",exact:true}));
    assert.ok(await measurements.getByText("按每盒单独计数",{exact:true}).isVisible());
    assert.ok(await measurements.getByText("按每袋单独计数",{exact:true}).isVisible());
    await product("SIM-PLUS-005","青泠袖珍冲洗泵");
    await ask("这个口有多粗？",measurements.getByRole("button",{name:"出口软管内径",exact:true}));
    assert.ok(await measurements.getByText("量圆口的内侧直径",{exact:true}).isVisible());
    assert.ok(await measurements.getByRole("button",{name:"进水螺纹接口",exact:true}).isVisible());
    assert.equal(reads.length,rejected);
    if (model && width===390) {
      for (const [sku,name,question,field] of [
        ["RETAIL-duckworth-49883583873344","Sawtooth 男士格纹羊毛法兰绒衬衫","这件剪裁偏贴身还是给里面的衣服留空间？","版型"],
        ["RETAIL-gorjana-67988771209347","Icon 排镶锆石网球项链","接触皮肤的金属底子是啥？","金属材质"],
      ]) {
        await product(sku,name);
        await ask(question,suggestions.getByText("模型推荐核对",{exact:true}));
        assert.equal(await suggestions.locator("button").first().textContent(),field);
        assert.ok(await result.isHidden());
        await suggestions.getByRole("button",{name:field,exact:true}).click();
        await result.locator(".proof-attribution").getByText(/商品页/).waitFor();
        assert.equal(reads.at(-1).sku,sku);
      }
    }
    await noOverflow(page);
  } finally { await page.close(); }
}

async function verifyInlineProductChecks(browser,width=390) {
  const page=await open(browser,width,"reduce");
  const consult=page.locator("#product-consult");
  const calculator=consult.locator("#consult-calculation");
  const result=calculator.locator(".store-check-result");
  const requests=[];
  let unblock;
  page.on("request",req=>{
    if (new URL(req.url()).pathname==="/api/store/check") requests.push(req.postDataJSON());
  });
  try {
    const visit=async (sku,name)=>{
      await page.goto(origin+skuPath(sku),{waitUntil:"domcontentloaded"});
      await page.locator("#selected-title").getByText(name,{exact:true}).waitFor();
    };
    const ask=async question=>{
      await consult.locator("#product-question-input").fill(question);
      await consult.getByRole("button",{name:"查找资料",exact:true}).click();
    };
    await visit("SIM-TOTE-1","晴屿折叠箱 45L");
    await ask("柜格尺寸我还没量，能塞进去吗？");
    await calculator.getByRole("heading",{name:"核对摆放空间",exact:true}).waitFor();
    assert.ok(await calculator.getByLabel("净宽（毫米）").isVisible());
    await ask("柜格里面的净空我抄下来了，这只箱子摆进去会不会顶住边？");
    await calculator.getByRole("heading",{name:"模型识别 · 核对摆放空间",exact:true}).waitFor();
    assert.equal(requests.length,0);
    const submit=calculator.getByRole("button",{name:"核算摆放空间"});
    await submit.press("Enter");
    assert.equal(requests.length,0);
    assert.ok(await calculator.getByLabel("净宽（毫米）").evaluate(input=>input.validity.valueMissing));
    for (const [label,value] of [["净宽（毫米）","400"],["净高（毫米）","360"],["净深（毫米）","460"],["每侧预留（毫米）","5"]])
      await calculator.getByLabel(label,{exact:true}).fill(value);
    await page.route("**/api/store/check",route=>route.abort("failed"),{times:1});
    await submit.press("Enter");
    await result.getByText(/暂时无法核算/).waitFor();
    assert.equal(await calculator.getByLabel("净宽（毫米）").inputValue(),"400");
    await submit.press("Enter");
    await result.getByText("按所选朝向放不下",{exact:true}).waitFor();
    assert.ok(await result.getByText(/超出 20 毫米/).isVisible());
    await calculator.getByLabel("允许保持直立并水平转向").check();
    assert.ok(await result.isHidden());
    await submit.click();
    await result.getByText("保持直立，水平转向后可放下",{exact:true}).waitFor();
    await result.getByText("核对原始尺寸资料",{exact:true}).click();
    assert.ok(await result.getByText(/店铺尺寸表 · 外宽/).isVisible());
    assert.ok(await result.getByText(/包装标贴 · 外宽/).isVisible());
    assert.equal(requests.at(-1).sku,"SIM-TOTE-1");
    assert.equal(requests.at(-1).rotate,true);
    if (screenshots && width===390) {
      const viewport=page.viewportSize();
      await page.setViewportSize({width,height:1200});
      await calculator.screenshot({path:join(screenshots,"inline-space-check.png"),animations:"disabled"});
      await page.setViewportSize(viewport);
    }

    await visit("SIM-PLUS-071","熙浦除尘静电纸");
    await ask("我实际需要37张，按外面原封的整盒下单，拍几盒才够用？");
    await calculator.getByRole("heading",{name:"模型识别 · 算整包装数量",exact:true}).waitFor();
    const packaging=calculator.getByLabel("包装层级");
    await packaging.selectOption("1");
    await calculator.getByLabel("实际需要数量（张）").fill("37");
    await calculator.getByRole("button",{name:"核算最少购买量"}).click();
    await result.getByText("最少买 2 盒",{exact:true}).waitFor();
    assert.ok(await result.getByText("共 72 张，多 35 张。",{exact:true}).isVisible());
    await result.getByText("核对原始包装资料",{exact:true}).click();
    assert.ok(await result.getByText(/每袋纸张数 12 张/).isVisible());
    if (screenshots && width===390) await calculator.screenshot({path:join(screenshots,"inline-packaging-check.png"),animations:"disabled"});
    await packaging.selectOption("0");
    assert.ok(await result.isHidden());
    const bags=calculator.getByLabel("实际需要数量（袋）");
    assert.equal(await bags.inputValue(),"");
    await bags.fill("4");
    await calculator.getByRole("button",{name:"核算最少购买量"}).click();
    await result.getByText("共 6 袋，多 2 袋。",{exact:true}).waitFor();
    assert.equal(requests.at(-1).sku,"SIM-PLUS-071");
    assert.deepEqual([requests.at(-1).path,requests.at(-1).required_count],[0,4]);

    const held=new Promise(resolve=>{ unblock=resolve; });
    await page.route("**/api/store/check",async route=>{
      await held;
      await route.continue().catch(()=>{});
    },{times:1});
    await bags.fill("5");
    const sent=page.waitForRequest(request=>request.url().endsWith("/api/store/check"));
    await calculator.getByRole("button",{name:"核算最少购买量"}).click();
    await sent;
    await visit("SIM-LAMP-1","浅屿桌夹灯 S1");
    unblock();
    assert.equal(await calculator.count(),0);
    await ask("柜格净宽净高和净深都记了，我想核对这个物件占的位置。");
    await consult.getByText(/资料不齐/).waitFor();
    assert.equal(await calculator.count(),0);
    await noOverflow(page);
  } finally {
    unblock?.();
    await page.close();
  }
}

async function verifyInterfaceCheck(browser,width=390) {
  const page=await open(browser,width,"reduce");
  const consult=page.locator("#product-consult");
  const panel=consult.locator("#consult-calculation");
  const result=panel.locator(".store-check-result");
  const requests=[];
  page.on("request",request=>{
    if (new URL(request.url()).pathname==="/api/store/check") requests.push(request.postDataJSON());
  });
  try {
    const visit=async (sku,title)=>{
      await page.goto(origin+skuPath(sku),{waitUntil:"domcontentloaded"});
      await page.locator("#selected-title").getByText(title,{exact:true}).waitFor();
    };
    const ask=async question=>{
      await consult.locator("#product-question-input").fill(question);
      await consult.getByRole("button",{name:"查找资料",exact:true}).click();
    };
    await visit("SIM-PLUS-079","溪斛替换万向脚座");
    await ask("我不知道旧车的型号，这组万向脚座能直接装吗？");
    await consult.getByText(/铭牌上的型号/).waitFor();
    assert.equal(await panel.count(),0);
    await ask("给这台车另拿一组脚座，在原来的套座里能直接旋紧吗？");
    await panel.getByRole("heading",{name:"模型识别 · 核对配件兼容性",exact:true}).waitFor();
    const product=panel.getByLabel("主体商品",{exact:true});
    const version=panel.getByLabel("主体版本",{exact:true});
    const run=panel.getByRole("button",{name:"核对兼容性",exact:true});
    assert.ok(await version.isDisabled());
    await run.press("Enter");
    assert.equal(requests.length,0);
    await product.selectOption("溪斛工作推车");
    assert.equal(await version.inputValue(),"");
    await version.selectOption({label:"新座架 R2"});
    await page.route("**/api/store/check",route=>route.abort("failed"),{times:1});
    await run.press("Enter");
    await result.getByText(/暂时无法核算/).waitFor();
    assert.equal(await product.inputValue(),"溪斛工作推车");
    assert.equal(await version.locator("option:checked").textContent(),"新座架 R2");
    await run.press("Enter");
    await result.getByText("厂商原件确认适用",{exact:true}).waitFor();
    assert.ok(await result.getByText("标称直径 · 一致",{exact:true}).isVisible());
    assert.ok(await result.getByText(/套座内径 0.8 厘米/).isVisible());
    assert.ok(await result.getByText(/插杆直径 8 毫米/).isVisible());
    assert.ok(await result.getByText(/适用声明 · 溪斛替换万向脚座/).isVisible());
    assert.equal(requests.at(-1).sku,"SIM-PLUS-079");
    await result.getByText("查看接口原件",{exact:true}).click();
    assert.ok(await result.getByText("溪斛工作推车新座架 R2接口原件",{exact:true}).isVisible());
    if (screenshots && width===390) {
      const viewport=page.viewportSize();
      await page.setViewportSize({width,height:1160});
      await panel.screenshot({path:join(screenshots,"interface-confirmed.png"),animations:"disabled"});
      await page.setViewportSize(viewport);
    }

    await version.selectOption({label:"旧座架 R1"});
    assert.ok(await result.isHidden());
    await run.click();
    await result.getByText("所选版本的接口参数不符",{exact:true}).waitFor();
    const pitch=result.locator("[data-interface-state=different]").filter({hasText:"螺距"});
    assert.ok(await pitch.getByText(/螺距 1.25 毫米/).isVisible());
    assert.ok(await pitch.getByText(/内牙螺距 1 毫米/).isVisible());
    await product.selectOption("桐寮剪贴收纳底车");
    assert.equal(await version.locator("option:checked").textContent(),"盘座 P1");
    await run.click();
    await result.getByText("参数一致，尚缺厂商适用声明",{exact:true}).waitFor();
    assert.equal(await result.getByText(/适用声明 · /).count(),0);

    const previous=requests.length;
    await ask("这组脚座拿去给溪斛工作推车那款，能原位卡进去吗？");
    await panel.getByRole("heading",{name:"核对配件兼容性",exact:true}).waitFor();
    assert.equal(await product.inputValue(),"溪斛工作推车");
    assert.equal(await version.inputValue(),"");
    await ask("这个替换脚座拿去给溪斛工作推车的新座架 R2，能原位卡进去吗？");
    await version.locator("option:checked").getByText("新座架 R2",{exact:true}).waitFor({state:"attached"});
    assert.equal(requests.length,previous);
    assert.ok(await result.isHidden());
    await visit("SIM-PLUS-080","溪斛工作推车");
    assert.equal(await panel.count(),0);
    await ask("这台原来的架子和那组替换脚座能搭一起用吗？");
    await panel.getByRole("heading",{name:"模型识别 · 核对配件兼容性",exact:true}).waitFor();
    await panel.getByLabel("配件商品",{exact:true}).selectOption("溪斛替换万向脚座");
    await panel.getByRole("button",{name:"核对兼容性",exact:true}).click();
    await result.getByText("厂商原件确认适用",{exact:true}).waitFor();
    assert.equal(requests.at(-1).sku,"SIM-PLUS-080");
    await noOverflow(page);
  } finally { await page.close(); }
}

async function verifyMultiFieldConsultation(browser,width) {
  const page=await open(browser,width,"reduce");
  const consult=page.locator("#product-consult");
  const parts=consult.getByRole("list",{name:"分项核对"});
  const answer=consult.locator("#product-answer");
  const reads=[];
  page.on("request",request=>{
    if (new URL(request.url()).pathname==="/api/store/proof") reads.push(request.postDataJSON());
  });
  try {
    await page.goto(origin+skuPath("SIM-BAG-1"));
    await page.locator("#selected-title").getByText("素原骑行包 K9",{exact:true}).waitFor();
    const question=consult.locator("#product-question-input");
    await question.fill("这个包背上以后从后背到鼓出来的前面有多远？另外，提着它从下面到包顶算哪个尺寸？");
    await question.press("Enter");
    const rows=parts.getByRole("listitem");
    const first=rows.nth(0).getByRole("button",{name:"包深",exact:true});
    const second=rows.nth(1).getByRole("button",{name:"包高",exact:true});
    await first.waitFor();
    assert.equal(await rows.count(),2);
    assert.ok(await rows.nth(1).getByText("模型推荐",{exact:true}).isVisible());
    assert.equal(reads.length,0);
    await first.press("Enter");
    const depth=rows.nth(0).locator(".field-proof");
    await depth.locator(".proof-value").waitFor();
    assert.equal(await first.getAttribute("aria-pressed"),"true");
    await page.route("**/api/store/proof",route=>route.abort("failed"),{times:1});
    await second.click();
    const height=rows.nth(1).locator(".field-proof");
    const retry=height.getByRole("button",{name:"重试核对",exact:true});
    await retry.waitFor();
    assert.ok(await depth.locator(".proof-value").isVisible());
    await retry.click();
    await height.locator(".proof-value").waitFor();
    assert.deepEqual(reads.map(({sku,field})=>[sku,field]),[
      ["SIM-BAG-1","包深"],["SIM-BAG-1","包高"],["SIM-BAG-1","包高"]]);
    assert.ok(await depth.locator(".proof-attribution").isVisible());
    assert.ok(await height.locator(".proof-attribution").isVisible());
    assert.ok(await answer.isHidden());
    await consult.getByText("查看完整提问",{exact:true}).click();
    assert.ok(await consult.locator("#consult-full-question").getByText(/另外，提着它/).isVisible());
    await consult.getByText("查看完整提问",{exact:true}).click();
    await noOverflow(page);
    if (screenshots) {
      await consult.screenshot({path:join(screenshots,`multi-field-consult-${width}.png`),animations:"disabled"});
    }
    await consult.getByRole("button",{name:"清空咨询",exact:true}).click();
    assert.equal(await parts.count(),0);
    assert.ok(await answer.isHidden());
    assert.ok(await question.evaluate(element=>document.activeElement===element));
    await question.fill("它到底是包宽，还是包深？");
    await question.press("Enter");
    const alternative = consult.locator(".consult-measurements");
    await alternative.getByRole("button",{name:"包宽",exact:true}).waitFor();
    assert.equal(await alternative.getByRole("button").count(),2);
    assert.ok(await alternative.getByRole("button",{name:"包深",exact:true}).isVisible());
    assert.equal(await parts.count(),0);
  } finally { await page.close(); }
}

async function verifyProofPlacement(browser,width=390) {
  const page = await open(browser,width,"reduce");
  const consult = page.getByRole("region",{name:"商品咨询"});
  const parts = consult.getByRole("list",{name:"分项核对"});
  const catalogueAnswer = consult.locator("#product-answer");
  const catalogueControl = consult.locator("#product-fields").getByRole("button",{name:"包高",exact:true});
  const questionControl = parts.getByRole("button",{name:"包高",exact:true});
  const questionAnswer = parts.getByRole("listitem")
    .filter({has:page.getByRole("button",{name:"包高",exact:true})}).locator(".field-proof");
  const depthAnswer = parts.getByRole("listitem").filter({hasText:"往外鼓"}).locator(".field-proof");
  const activate = control => width < 700 ? control.tap() : control.click();
  try {
    await page.goto(origin+skuPath("SIM-BAG-1"));
    const question = consult.getByRole("textbox",{name:"按问题找资料"});
    await question.fill("背着的时候，后背到这个包往外鼓的地方隔多远？提起来它从最底下到顶端又有多高？");
    await question.press("Enter");
    await activate(parts.getByRole("button",{name:"包深",exact:true}));
    await depthAnswer.locator(".proof-value").getByText(/190/).waitFor();
    await activate(catalogueControl);
    const catalogueValue = catalogueAnswer.locator(".proof-value");
    await catalogueValue.waitFor();
    const height = await catalogueValue.innerText();
    assert.equal(await catalogueControl.getAttribute("aria-pressed"),"true");
    assert.equal(await questionControl.getAttribute("aria-pressed"),"false");
    await page.route("**/api/store/proof",route=>route.abort("failed"),{times:1});
    await activate(questionControl);
    assert.equal(await questionControl.getAttribute("aria-pressed"),"true");
    assert.equal(await catalogueControl.getAttribute("aria-pressed"),"false");
    await catalogueAnswer.waitFor({state:"hidden"});
    await questionAnswer.getByRole("button",{name:"重试核对"}).press("Enter");
    await questionAnswer.getByText(height,{exact:true}).waitFor();
    await questionAnswer.locator(".proof-attribution").waitFor();
    await catalogueAnswer.waitFor({state:"hidden"});
    assert.ok(await depthAnswer.locator(".proof-value").isVisible());
    if (screenshots) {
      await parts.screenshot({path:join(screenshots,`proof-placement-${width}.png`),animations:"disabled"});
    }
    await activate(catalogueControl);
    await catalogueAnswer.getByText(height,{exact:true}).waitFor();
    await questionAnswer.waitFor({state:"detached"});
    assert.ok(await depthAnswer.locator(".proof-value").isVisible());
    assert.equal(await questionControl.getAttribute("aria-pressed"),"false");
    assert.equal(await catalogueControl.getAttribute("aria-pressed"),"true");
    await noOverflow(page);
  } finally { await page.close(); }
}

async function verifyPartHistory(browser,width=390) {
  const page=await open(browser,width,"reduce");
  const consult=page.locator("#product-consult");
  const search=consult.getByRole("textbox",{name:"按问题找资料"});
  const ask=async question=>{
    await search.fill(question);
    await search.press("Enter");
  };
  try {
    await page.goto(origin+skuPath("SIM-BAG-1"));
    await page.locator("#selected-title").getByText("素原骑行包 K9",{exact:true}).waitFor();
    await ask("背着时从后背到鼓出的前边有多远顺便从包底到最高处算哪个尺寸");
    await consult.getByRole("list",{name:"分项核对"}).waitFor();
    await ask("刚才第三项能列出来吗？");
    const previous=consult.locator("#consult-history-choices");
    await previous.getByRole("button",{name:"从包底到最高处算哪个尺寸",exact:true}).waitFor();
    assert.equal(await previous.getByRole("button").count(),2);
    await ask("我刚才问的第一项再查一下。");
    const recovered=consult.locator("#consult-recovered-question");
    await recovered.getByText("背着时从后背到鼓出的前边有多远",{exact:true}).waitFor();
    await ask("上一轮的第 2 项呢？");
    await recovered.getByText("从包底到最高处算哪个尺寸",{exact:true}).waitFor();
    const recommendation=consult.locator(".consult-suggestions");
    await recommendation.getByText("模型推荐核对",{exact:true}).waitFor();
    await recommendation.getByRole("button",{name:"包高",exact:true}).press("Enter");
    await consult.locator("#product-answer .proof-value").getByText("48 厘米",{exact:true}).waitFor();
    if (screenshots) {
      await consult.screenshot({path:join(screenshots,`consult-part-history-${width}.png`),animations:"disabled"});
    }
    await ask("刚才那个呢？");
    await recommendation.getByText("继续核对上次资料",{exact:true}).waitFor();
    assert.equal(await recovered.count(),0);
    assert.equal(await recommendation.getByRole("button").first().textContent(),"包高");
    await consult.getByRole("button",{name:"清空咨询",exact:true}).click();
    await ask("刚才第二项怎么说？");
    await consult.locator("#product-status").getByText(/核对/).waitFor();
    assert.equal(await recovered.count(),0);
    await noOverflow(page);
  } finally { await page.close(); }
}

async function verifyConditionalMeasurements(browser,width=390) {
  const page=await open(browser,width,"reduce");
  const consult=page.getByRole("region",{name:"商品咨询"});
  const input=consult.getByRole("textbox",{name:"按问题找资料"});
  const parts=consult.getByRole("list",{name:"分项核对"});
  const question="人坐上去靠膝盖的那一边，横着到底多长？还有，如果从地上量到椅背最高的位置呢？";
  const ask=async text=>{
    const next=page.waitForResponse(response=>new URL(response.url()).pathname==="/api/store/consult",{timeout:50000});
    await input.fill(text);
    await input.press("Enter");
    const response=await next;
    assert.equal(response.status(),200);
    return response.json();
  };
  try {
    await page.goto(origin+skuPath("SIM-CHAIR-1"));
    const reply=await ask(question);
    assert.equal(reply.mode,"multiple_fields");
    assert.deepEqual(reply.questions.map(({basis,fields})=>[basis,...fields]),[
      ["model","座面前宽"],["model","整椅外高"]]);
    await parts.waitFor();
    assert.equal(await parts.getByRole("listitem").count(),2);
    for (const [index,field,value] of [[0,"座面前宽","495"],[1,"整椅外高","1040"]]) {
      const row=parts.getByRole("listitem").nth(index);
      await row.getByRole("button",{name:field,exact:true}).press("Enter");
      await row.locator(".proof-value").getByText(value+" 毫米",{exact:true}).waitFor();
      await row.locator(".proof-attribution").getByText(/装配手册/).waitFor();
    }
    if (screenshots) await parts.screenshot({path:join(screenshots,`conditional-measurements-${width}.png`)});
    const followup=await ask("上一轮的第 2 项呢？");
    assert.equal(followup.referenced_question,"如果从地上量到椅背最高的位置呢");
    assert.equal(followup.recommendation?.fields[0],"整椅外高");
    for (const control of [
      "座面前宽是多少？如果从地面量到靠背顶端超过一米，椅子能从车里竖着塞进去吗？",
      "座面前宽是多少？如果从地面量到椅背顶正好和桌子一样高呢？",
      "如果从地面量到椅背顶呢？还有，用那个高度去扣掉坐垫高度能得到什么？"
    ]) {
      assert.equal((await ask(control)).questions,undefined);
      await parts.waitFor({state:"detached"});
    }
    await noOverflow(page);
  } finally { await page.close(); }
}

async function verifyIndependentUseConditions(browser,width=320) {
  const page=await open(browser,width,"reduce");
  const consult=page.getByRole("region",{name:"商品咨询"});
  const input=consult.getByRole("textbox",{name:"按问题找资料"});
  const parts=consult.getByRole("list",{name:"分项核对"});
  const ask=async question=>{
    const pending=page.waitForResponse(response=>new URL(response.url()).pathname==="/api/store/consult",{timeout:55000});
    await input.fill(question);
    await input.press("Enter");
    const response=await pending;
    assert.equal(response.status(),200);
    return response.json();
  };
  try {
    for (const [sku,question,field,value,note] of [
      ["RETAIL-kleankanteen-54303866159476","喝水时嘴边那个盖子带管子吗？如果装满放包里横着晃，会从盖子漏水吗？",
        "盖型",/旋转吸管盖/,/无法确认你描述的使用情况/],
      ["RETAIL-kleankanteen-54303866159476","喝水碰到嘴的是什么盖子？要是装水放倒在书包里，往外渗水吗？",
        "盖型",/旋转吸管盖/,/无法确认你描述的使用情况/],
      ["RETAIL-umbra-34629636718728","最边上那一根单独挂东西，品牌标它最多能挂多重？如果换成磁铁固定，还能挂几磅？",
        "单钩承重",/5\s*磅/,/无法确认你描述的安装方式/],
      ["RETAIL-umbra-34629636718728","按原厂方式装好，每根钩子自己能挂多重？如果改用免钉胶粘瓷砖，整排能挂几斤？",
        "单钩承重",/5\s*磅/,/无法确认你描述的安装方式/]
    ]) {
      await page.goto(origin+skuPath(sku));
      await page.evaluate(() => { document.documentElement.style.fontSize = "200%"; });
      const result=await ask(question);
      assert.equal(result.mode,"multiple_fields");
      assert.deepEqual(result.questions.map(part=>part.fields),[[field],[]]);
      assert.equal(result.questions[0].basis,"model");
      const rows=parts.getByRole("listitem");
      await rows.nth(1).getByText(note).waitFor();
      assert.equal(await rows.nth(1).getByRole("button").count(),0);
      const proof=rows.first().locator(".field-proof");
      assert.equal(await proof.count(),0);
      await rows.first().getByRole("button",{name:field,exact:true}).press("Enter");
      await proof.locator(".proof-value").getByText(value).waitFor();
      await proof.locator(".proof-attribution").getByText(/商品页/).waitFor();
      await noOverflow(page);
      const followup=await ask("上一轮的第 2 项呢？");
      assert.equal(followup.referenced_question,result.questions[1].question);
      assert.equal(followup.recommendation,undefined);
      assert.match(followup.message,note);
    }
    const repeat=await ask("上一轮的第 1 项呢？");
    assert.equal(repeat.referenced_question,"按原厂方式装好，每根钩子自己能挂多重");
    assert.deepEqual(repeat.recommendation,{basis:"model",fields:["单钩承重"]});
    const choices=await ask("刚才第三项能列出来吗？");
    assert.deepEqual(choices.history_options,[
      "按原厂方式装好，每根钩子自己能挂多重？","如果改用免钉胶粘瓷砖，整排能挂几斤？"]);
    for (const changed of ["我拿免钉贴粘墙，不装螺丝，每根钩子自己能挂多重？",
      "我靠无痕贴贴在门板上，每一个钩能不能吊两公斤？"]) {
      const adhesive=await ask(changed);
      assert.equal(adhesive.recommendation,undefined);
      assert.match(adhesive.message,/无法确认你描述的安装方式/);
    }
    const derived=await ask("原配固定时一只钩能挂几斤？如果用这个数乘五，能当整排承重吗？");
    assert.equal(derived.questions,undefined);
    assert.equal(derived.recommendation,undefined);
    await consult.getByRole("status").getByText(/需要先核对计算依据/).waitFor();
    await page.goto(origin+skuPath("RETAIL-kleankanteen-54303866159476"));
    const label=await ask("如果出门担心盖子会漏水，嘴边这个是不是带吸管？");
    assert.deepEqual(label.recommendation,{basis:"model",fields:["盖型"]});
    await page.goto(origin+skuPath("RETAIL-keychron-44953191448665"));
    await page.evaluate(()=>{document.documentElement.style.fontSize="200%";});
    const keyboard=await ask("不用数据线跟电脑是怎么连在一起的？要是把背光亮着，电能连续撑几个小时？");
    assert.deepEqual(keyboard.questions.map(part=>[part.basis,...part.fields]),[["model","连接方式"],[""]]);
    await parts.getByText(/当前规格未列出续航时长/).waitFor();
    const again=await ask("刚才第二项呢？");
    assert.match(again.message,/未列出续航时长/);
    await page.goto(origin+skuPath("RETAIL-twelvesouth-46279494271033"));
    await ask("当前多少钱？充满电以后能连续播放多久？");
    await parts.getByText(/实际时长取决于使用条件/).waitFor();
    await parts.getByRole("button",{name:"标示电池续航",exact:true}).click();
    await parts.locator(".proof-value").getByText(/20\s*小时以上/).waitFor();
    const rated=await ask("标称续航是多少？");
    assert.deepEqual(rated.recommendation,{basis:"matched",fields:["标示电池续航"]});
    await page.goto(origin+skuPath("RETAIL-umbra-40981337800840"));
    const basket=await ask("筐身用的是什么料？拎着的提手是实木，还是塑料的？");
    assert.equal(basket.mode,"multiple_fields");
    assert.deepEqual(basket.questions.map(part=>part.fields),[["材质"],["材质"]]);
    const rows=parts.getByRole("listitem");
    await rows.first().getByText(/无法确定筐身/).waitFor();
    await rows.nth(1).getByText(/无法确定提手/).waitFor();
    await rows.nth(1).getByRole("button",{name:"材质"}).click();
    await rows.nth(1).locator(".proof-value").getByText("再生塑料、木材",{exact:true}).waitFor();
    await page.goto(origin+skuPath("RETAIL-taylorstitch-42836041891917"));
    const fabric=await ask("里布和外层分别是啥料？");
    assert.deepEqual(fabric.recommendation,{basis:"matched",fields:["面料内侧","面料外侧"]});
    await consult.locator(".consult-suggestions").getByRole("button",{name:"面料内侧"}).click();
    await consult.locator(".proof-value").getByText(/30% RWS 超细美利奴羊毛/).waitFor();
    await noOverflow(page);
  } finally { await page.close(); }
}

async function verifyMixedBuying(browser,width=390) {
  const page=await open(browser,width,"reduce");
  const consult=page.locator("#product-consult");
  const input=consult.getByRole("textbox",{name:"按问题找资料"});
  const ask=async question=>{await input.fill(question);await input.press("Enter");};
  const purchasing=consult.locator("#consult-buying-facts");
  const questions=consult.getByRole("list",{name:"分项核对"});
  try {
    await page.goto(origin+skuPath("SIM-BAG-1"));
    await page.locator("#selected-title").getByText("素原骑行包 K9",{exact:true}).waitFor();
    const buyingQuestion="背起来前后鼓出来有多远？我选的这款要多少钱？";
    await page.route("**/api/store/consult",async route=>{
      const response=await route.fetch();
      const result=await response.json();
      assert.equal(result.questions[0].fields[0],"包深");
      const pendingPart={...result.questions[0],basis:"",fields:[],message:"模型准备后可继续核对。"};
      await route.fulfill({response,json:{...result,questions:[pendingPart],model_preparing:true,
        message:"模型正在准备。可先点选想核对的资料，或稍后继续查找。"}});
    },{times:1});
    await ask(buyingQuestion);
    const continueSearch=consult.getByRole("button",{name:"继续查找",exact:true});
    await continueSearch.waitFor();
    await purchasing.getByText("¥142.00",{exact:true}).waitFor();
    assert.equal(await input.inputValue(),buyingQuestion);
    assert.equal(await questions.getByRole("button",{name:"包深",exact:true}).count(),0);
    assert.ok(await questions.getByText("模型准备后可继续核对。",{exact:true}).isVisible());
    await noOverflow(page);
    if (screenshots) await consult.screenshot({path:join(screenshots,`mixed-buying-preparing-${width}.png`)});
    const continuation=page.waitForRequest(request=>request.url().endsWith("/api/store/consult"));
    await continueSearch.press("Enter");
    assert.deepEqual((await continuation).postDataJSON().history,[]);
    await continueSearch.waitFor({state:"hidden"});
    const depth=questions.getByRole("button",{name:"包深",exact:true});
    await depth.waitFor();
    await purchasing.getByText("单价",{exact:true}).waitFor();
    assert.equal(await purchasing.evaluate(el=>el.previousElementSibling?.id),"consult-question-parts");
    assert.equal(await questions.locator(".field-proof").count(),0);
    await depth.press("Enter");
    await questions.getByText("190 毫米",{exact:true}).waitFor();
    assert.ok(await purchasing.getByText("¥142.00",{exact:true}).isVisible());
    if (screenshots && width===390) await consult.screenshot({path:join(screenshots,"mixed-buying-mobile.png"),animations:"disabled"});
    await ask("扩容版还有库存吗？背起来最前面和后背之间有多远？");
    await purchasing.getByText("库存",{exact:true}).waitFor();
    assert.equal(await purchasing.evaluate(el=>el.nextElementSibling?.id),"consult-question-parts");
    await ask("收拢版多少钱？背起来前后鼓出来有多远？");
    await consult.getByRole("status").getByText(/请先切换到你提到的规格/).waitFor();
    assert.equal(await purchasing.count(),0);
    assert.equal(await questions.count(),0);
    await ask("这款能开什么抬头的发票？包宽是多少？");
    await purchasing.getByText("当前结算没有开票入口。",{exact:true}).waitFor();
    await questions.getByRole("button",{name:"包宽",exact:true}).waitFor();
    await ask("这包的深度是多少？另外着急要，什么时候能发？");
    await purchasing.getByText(/暂无可核对/).waitFor();
    await questions.getByRole("button",{name:"包深",exact:true}).waitFor();
    assert.equal(await questions.locator(".consult-question-part").count(),1);
    await ask("有优惠券吗，下单能不能减十块？");
    await purchasing.getByText("当前结算未提供优惠券或满减。",{exact:true}).waitFor();
    assert.equal(await purchasing.getByText("单价",{exact:true}).count(),0);
    assert.equal(await consult.locator(".consult-suggestions").count(),0);
    assert.equal(await questions.count(),0);
    await ask("能用支付宝付款吗？");
    await purchasing.getByText("登录后核对商品和收货点，点「提交订单」即可。此订单不会扣款。",{exact:true}).waitFor();
    assert.equal(await consult.locator(".consult-suggestions").count(),0);
    await ask("这款多少钱，券后便宜多少？");
    await purchasing.getByText("¥142.00",{exact:true}).waitFor();
    await purchasing.getByText("当前结算未提供优惠券或满减。",{exact:true}).waitFor();
    if (screenshots && width===390) {
      await consult.screenshot({path:join(screenshots,"checkout-policy-consult.png"),animations:"disabled"});
    }
    await ask("这款多少钱？背起来从后背到前面鼓出去有多远？如果冒雨骑半小时，里面的东西会湿吗？");
    await purchasing.getByText("¥142.00",{exact:true}).waitFor();
    await questions.getByRole("button",{name:"包深",exact:true}).waitFor();
    await questions.getByText(/无法确认你描述的使用情况/).waitFor();
    assert.equal(await questions.getByRole("listitem").count(),2);
    await page.goto(origin+skuPath("RETAIL-umbra-34629636718728"));
    await ask("这款要多少钱？按原厂方式装好，每根钩子自己能挂多重？");
    await purchasing.getByText("单价",{exact:true}).waitFor();
    await questions.getByRole("button",{name:"单钩承重",exact:true}).waitFor();
    assert.equal(await questions.getByRole("listitem").count(),1);
    await noOverflow(page);
  } finally { await page.close(); }
}

async function verifyTeaFormConsult(browser,width=390) {
  const page=await open(browser,width,"reduce");
  const consult=page.getByRole("region",{name:"商品咨询"});
  const input=consult.locator("#product-question-input");
  const ask=async question=>{
    await input.fill(question);
    const pending=page.waitForResponse(response=>response.url().endsWith("/api/store/consult"));
    await input.press("Enter");
    return (await pending).json();
  };
  try {
    for (const [sku,question,form] of [
      ["RETAIL-rishi-47716193239290","这个是扔杯子里的小茶包，还是得自己拿滤网泡的那种呀？","散茶"],
      ["RETAIL-rishi-49964307677434","买回来是已经分成小包的，还是一大袋要自己分？","冷泡茶包"],
      ["RETAIL-rishi-48265760669946","打开是完整叶片还是已经磨成粉？","粉末"]
    ]) {
      await page.goto(origin+skuPath(sku));
      const reply=await ask(question);
      assert.deepEqual(reply.recommendation,{basis:"model",fields:["产品形态"]},question);
      await consult.locator(".consult-suggestions").getByRole("button",{name:"产品形态",exact:true}).click();
      await consult.locator(".proof-value").getByText(form,{exact:true}).waitFor();
      if (screenshots && width===390 && form==="散茶") await consult.screenshot({path:join(screenshots,"tea-form-mobile.png")});
    }
    await page.goto(origin+skuPath("RETAIL-rishi-47716193239290"));
    for (const question of ["这个下单会一起送滤网吗？","我想用滤网泡，具体要等几分钟捞出来？"]) {
      const reply=await ask(question);
      assert.equal(reply.recommendation,undefined,question);
    }
    await noOverflow(page);
  } finally { await page.close(); }
}
async function verifyTeaPackQuantity(browser,width=390) {
  const page=await open(browser,width,"reduce");
  const consult=page.getByRole("region",{name:"商品咨询"});
  const input=consult.locator("#product-question-input");
  const total=consult.locator(".consult-pack-total");
  const ask=async question=>{
    await input.fill(question);
    const pending=page.waitForResponse(r=>r.url().endsWith("/api/store/consult"));
    await input.press("Enter");
    return (await pending).json();
  };
  const readCount=async (question,quantity,pack)=>{
    const reply=await ask(question);
    assert.deepEqual(reply.recommendation?.fields,["包装规格"],question);
    assert.ok(["model","matched"].includes(reply.recommendation.basis));
    await consult.locator(".consult-suggestions").getByRole("button",{name:"包装规格",exact:true}).click();
    await total.getByText(`已选 ${quantity} 份 × 每份 ${pack} 包`,{exact:true}).waitFor();
    await total.getByText(`合计 ${quantity*pack} 个茶包`,{exact:true}).waitFor();
  };
  try {
    await page.goto(origin+skuPath("RETAIL-rishi-49964307677434")+"?quantity=2");
    await page.locator("#variant-options").getByRole("button",{name:"10 个茶包",exact:true}).waitFor();
    assert.equal(await page.locator("#purchase-count").textContent(),"2 份 · 共 20 包");
    await readCount("按现在选的数量，总共能拿到几小包？",2,10);
    if (screenshots && width===390) await consult.screenshot({path:join(screenshots,"tea-count-mobile.png"),animations:"disabled"});
    await readCount("给办公室备两盒，这样分到大家手上的小袋加起来有多少？",2,10);
    await readCount("这两盒合起来能拆出几袋呀？",2,10);
    const cups=await ask("十包是能冲十杯的意思吗？");
    assert.equal(cups.recommendation,undefined);
    assert.match(cups.message,/未列出可冲泡的杯数/);
    await page.goto(origin+skuPath("RETAIL-rishi-48188004466938")+"?quantity=2");
    await readCount("两份这样的茶到货有多少个茶包？",2,30);
    await page.locator("#variant-options").getByRole("button",{name:"15 个茶包",exact:true}).click();
    await total.waitFor({state:"detached"});
    await page.locator("#quantity-plus").click();
    const units=Number(await page.locator("#product-quantity").inputValue());
    await readCount("现在这一单茶包数量合起来是多少？",units,15);
    await page.locator("#save-selection").click();
    await page.locator("#open-selection").click();
    const row=page.locator("#saved-items .saved-row").first();
    await row.getByText(`${units} 份 · 共 ${units*15} 包`,{exact:true}).waitFor();
    await row.locator("[data-quantity=minus]").click();
    await row.getByText(`${units-1} 份 · 共 ${(units-1)*15} 包`,{exact:true}).waitFor();
    await page.locator("#close-saved").click();
    await page.goto(origin+skuPath("RETAIL-stashtea-17617888903237")+"?quantity=2");
    await readCount("买这两份，到手一共有多少个茶包？",2,18);
    await page.goto(origin+skuPath("RETAIL-rishi-47716193239290")+"?quantity=2");
    const loose=await ask("这一袋里面有几小包？");
    assert.equal(loose.recommendation,undefined);
    assert.match(loose.message,/没有标明每份有几个茶包/);
    assert.equal(await total.count(),0);
    await noOverflow(page);
  } finally { await page.close(); }
}
async function verifyTeaOrder(browser,place=false) {
  const page=await open(browser,390,"reduce");
  const sku="RETAIL-rishi-49964307677434";
  try {
    await page.goto(origin+skuPath(sku)+"?quantity=2");
    await page.locator("#save-selection").click();
    await page.locator("#open-selection").click();
    await page.locator("#begin-checkout").click();
    await signIn(page,"一");
    const text="包装规格 10 个茶包，2 份 · 共 20 包";
    await page.locator("#checkout-lines").getByText(text,{exact:true}).waitFor();
    if (place) {
      await page.locator("#checkout-destinations input").first().check();
      const created=page.waitForResponse(r=>new URL(r.url()).pathname===orders && r.request().method()==="POST");
      await page.locator("#submit-demo-order").click();
      const {order}=await (await created).json();
      assert.deepEqual(order.lines.map(line=>[line.sku,line.quantity,line.attributes]),[[sku,2,{"包装规格":"10 Count"}]]);
      await page.locator("[data-order-id=\""+order.id+"\"]").getByText(text,{exact:true}).waitFor();
    }
  } finally { await page.close(); }
}
async function verifyJarPackConsult(browser,width=390) {
  const page=await open(browser,width,"reduce");
  const consult=page.getByRole("region",{name:"商品咨询"});
  const input=consult.locator("#product-question-input");
  const summary=consult.locator(".consult-pack-total");
  const ask=async question=>{
    await input.fill(question);
    const pending=page.waitForResponse(r=>r.url().endsWith("/api/store/consult"));
    await input.press("Enter");
    return (await pending).json();
  };
  const read=async (question,field)=>{
    const result=await ask(question);
    assert.deepEqual(result.recommendation?.fields,[field]);
    await consult.locator(".consult-suggestions").getByRole("button",{name:field,exact:true}).click();
    await consult.locator(".proof-attribution").getByText(/商品页/).waitFor();
    return result.recommendation.basis;
  };
  try {
    await page.goto(origin+skuPath("RETAIL-flybyjing-41309175709754")+"?quantity=2");
    await read("这一单合起来多少盎司？","单罐标示重量");
    await summary.getByText(/每份 3 罐，每罐 6 盎司（约 170 克）/).waitFor();
    await summary.getByText(/所选 2 份共 6 罐，净含量合计 36 盎司（约 1,021 克）/).waitFor();
    await page.locator("#quantity-plus").click();
    await summary.waitFor({state:"detached"});
    await read("我这几份一共能收到几罐？","每份罐数");
    await summary.getByText(/所选 3 份共 9 罐，净含量合计 54 盎司/).waitFor();
    await page.getByRole("group",{name:"包装规格",exact:true})
      .getByRole("button",{name:"16 盎司单罐",exact:true}).click();
    await summary.waitFor({state:"detached"});
    assert.ok(page.url().includes("RETAIL-flybyjing-41309175775290"));
    await read("我选的大罐多重？","单罐标示重量");
    await summary.getByText(/每份 1 罐，每罐 16 盎司（约 454 克）/).waitFor();
    await noOverflow(page);
    if (screenshots) await consult.screenshot({path:join(screenshots,"jar-weight-"+width+".png"),animations:"disabled"});
    assert.equal(await read("吃起来偏甜还是偏咸？","风味"),"model");
    await consult.locator(".proof-value").getByText("甜辣带鲜",{exact:true}).waitFor();
    for (const [question,note] of [["整箱连快递盒子有多重？",/未提供.*毛重/],["这酱糖有多少克？",/营养成分含量/]]) {
      const reply=await ask(question);
      assert.equal(reply.recommendation,undefined);
      await consult.getByRole("status").getByText(note).waitFor();
      assert.equal(await summary.count(),0);
    }
    await page.goto(origin+skuPath("RETAIL-flybyjing-41358532116538"));
    await read("我喜欢蒜香，不太能吃辣，入口大概什么感觉？","风味");
    await consult.locator(".proof-value").getByText(/蒜香.*不辣/).waitFor();
  } finally { await page.close(); }
}

async function verifyJarShopping(browser,width=390) {
  const page=await open(browser,width,"reduce");
  page.setDefaultTimeout(12000);
  const triple="RETAIL-flybyjing-41309175709754";
  const large="RETAIL-flybyjing-41309175775290";
  const packRow=table=>table.getByRole("row").filter({has:page.getByRole("rowheader",{name:"包装规格",exact:true})});
  try {
    await page.goto(origin+"/?"+new URLSearchParams({dept:"pantry",category:"调味酱"}));
    const rail=page.getByRole("navigation",{name:"频道类目"});
    const tea=rail.getByRole("button",{name:"红茶",exact:true});
    const before=await tea.locator("img").getAttribute("src");
    const sauce=rail.getByRole("button",{name:"调味酱",pressed:true,exact:true});
    await sauce.scrollIntoViewIfNeeded();
    await page.waitForFunction(()=>document.querySelector("#leaf-navigation [aria-pressed=true] img")?.naturalWidth>0);
    const visiblePictures=await rail.locator("img").evaluateAll(images=>images.map(img=>img.src));
    assert.equal(new Set(visiblePictures).size,visiblePictures.length);
    assert.equal(await rail.getByRole("button",{name:"查看全部类目"}).locator("img").count(),0);
    if (width===390 && screenshots) await page.screenshot({path:join(screenshots,"sauce-navigation.png"),animations:"disabled"});
    await tea.click();
    assert.equal(await rail.getByRole("button",{name:"红茶",exact:true,pressed:true}).locator("img").getAttribute("src"),before);
    await page.goto(origin+"/?"+new URLSearchParams({category:"调味酱",axis:"尺寸",option:"3-Pack"}));
    await page.locator("#store-list a").first().waitFor();
    assert.equal(await page.locator("#store-axis option:checked").textContent(),"包装规格");
    assert.match(await page.locator("#store-option option:checked").textContent(),/3 罐装/);
    await page.goto(origin+"/?"+new URLSearchParams({q:"甜辣酱3罐装"}));
    await page.locator("#store-list a").first().waitFor();
    assert.equal(await page.locator("#store-list .store-item").count(),1);
    await page.locator("#store-list .store-item").click();
    await page.waitForFunction(sku=>location.hash.includes(sku),triple);
    await page.locator("#quantity-plus").click();
    assert.equal(await page.locator("#purchase-count").textContent(),"2 份 · 共 6 罐");
    await page.locator("#save-selection").click();
    await page.getByRole("group",{name:"包装规格",exact:true}).getByRole("button",{name:"16 盎司单罐",exact:true}).click();
    await page.locator("#save-selection").click();
    await page.locator("#open-selection").click();
    const rows=page.locator("#saved-items .saved-row");
    const tripleRow=rows.filter({has:page.locator("a[href*='"+triple+"']")});
    await tripleRow.getByText("2 份 · 共 6 罐",{exact:true}).waitFor();
    await tripleRow.locator("[data-quantity=minus]").click();
    await tripleRow.getByText("1 份 · 共 3 罐",{exact:true}).waitFor();
    await rows.nth(0).locator("[data-compare]").check();
    await rows.nth(1).locator("[data-compare]").check();
    const inline=packRow(page.locator(".basket-table"));
    assert.deepEqual((await inline.locator("td").allTextContents()).sort(),["16 盎司单罐","3 罐装"]);
    await page.locator(".open-full-compare").click();
    await page.locator(".compare-table").waitFor();
    assert.deepEqual(new URL(page.url()).searchParams.getAll("sku").sort(),[triple,large]);
    assert.deepEqual((await page.locator(".compare-table .compare-spec").allTextContents()).sort(),["16 盎司单罐","3 罐装"]);
    assert.deepEqual((await packRow(page.locator(".compare-table")).locator("td").allTextContents()).sort(),["16 盎司单罐","3 罐装"]);
    assert.equal(await page.getByRole("rowheader",{name:"尺寸",exact:true}).count(),0);
    await noOverflow(page);
    await capture(page,"jar-comparison-"+width);
  } finally { await page.close(); }
}

async function verifyOriginAndDispatch(browser,width=390) {
  const page=await open(browser,width,"reduce");
  const consult=page.getByRole("region",{name:"商品咨询"});
  const input=consult.getByRole("textbox",{name:"按问题找资料"});
  const facts=consult.locator("#consult-buying-facts");
  const ask=async question=>{
    await input.fill(question);
    const pending=page.waitForResponse(r=>r.url().endsWith("/api/store/consult"));
    await input.press("Enter");
    const reply=await pending;
    assert.equal(reply.status(),200);
    return reply.json();
  };
  try {
    const pepper="RETAIL-flybyjing-32155298824250";
    await page.goto(origin+skuPath(pepper)+"?quantity=2");
    for (const question of ["想找川西那边的，这袋是哪里长的？","我想买川西种的，这包是那里的吗？"]) {
      const reply=await ask(question);
      assert.deepEqual(reply.recommendation?.fields,["产地"]);
      await consult.locator(".consult-suggestions").getByRole("button",{name:"产地",exact:true}).click();
      await consult.locator(".proof-value").getByText("四川清溪",{exact:true}).waitFor();
      await consult.locator(".proof-attribution").getByText(/商品页/).waitFor();
    }
    const shipment=await ask("寄给我的快递从哪儿发出？");
    assert.equal(shipment.recommendation,undefined);
    await facts.getByText("当前商品资料未列出发货仓或寄出城市。",{exact:true}).waitFor();
    assert.equal(await facts.getByRole("link").getAttribute("href"),afterSalesPath(pepper)+"&quantity=2");
    for(const question of ["这袋花椒在哪里种的？下单从哪儿寄？","产地和发货地是同一个地方吗？"]) {
      await ask(question);
      const part=consult.getByRole("list",{name:"分项核对"});
      await part.getByRole("button",{name:/产地/}).click();
      await part.locator(".proof-value").getByText("四川清溪",{exact:true}).waitFor();
      await facts.getByText(/未列出发货仓/).waitFor();
    }
    if (screenshots) await consult.screenshot({path:join(screenshots,"origin-dispatch-"+width+".png"),animations:"disabled"});
    await noOverflow(page);
    const certificate=await ask("这包有产地证明文件吗？");
    assert.equal(certificate.recommendation,undefined);
    await consult.getByRole("status").getByText(/未提供可核对的产地证明文件/).waitFor();
    await page.goto(origin+skuPath("RETAIL-flybyjing-32155298889786"));
    const missing=await ask("想买本地种的，这袋是哪里长的？");
    assert.equal(missing.recommendation,undefined);
    await consult.getByRole("status").getByText(/未列出种植产地/).waitFor();
    await page.goto(origin+skuPath("RETAIL-flybyjing-41309385130042"));
    const ingredient=await ask("这罐辣油用的辣椒产地是哪里？");
    assert.equal(ingredient.recommendation,undefined);
    await consult.getByRole("status").getByText(/未单列这项配料的产地/).waitFor();
    const sauce=await ask("这罐辣油的产地是哪里？");
    assert.deepEqual(sauce.recommendation?.fields,["产地"]);
    await consult.locator(".consult-suggestions").getByRole("button",{name:"产地",exact:true}).click();
    await consult.locator(".proof-value").getByText("中国成都",{exact:true}).waitFor();
  } finally { await page.close(); }
}

async function verifyPurchasedItemRouting(browser,width=390) {
  const page=await open(browser,width,"reduce");
  const consult=page.getByRole("region",{name:"商品咨询"});
  const input=consult.getByRole("textbox",{name:"按问题找资料"});
  const ask=async text=>{await input.fill(text);await input.press("Enter");};
  const link=consult.getByRole("link",{name:"前往我的订单与售后"});
  try {
    await page.goto(origin+skuPath("SIM-CHAIR-1"));
    await page.locator("#selected-title").getByText("曲岛办公椅 C8",{exact:true}).waitFor();
    await ask("椅子送到了发现少一个脚轮");
    await consult.getByRole("status").getByText(/核对缺件、损坏或发错/).waitFor();
    assert.equal(await link.getAttribute("href"),afterSalesPath("SIM-CHAIR-1")+"&service=shortage");
    const learned="我昨天买的这款，快递给我分箱发了，这一件在哪个包裹的清单里？";
    await ask(learned);
    await consult.getByRole("status").getByText(/模型识别到配送进度咨询/).waitFor();
    assert.equal(await consult.locator(".consult-suggestions").count(),0);
    if (screenshots && width===390) await consult.screenshot({path:join(screenshots,"purchased-item-mobile.png"),animations:"disabled"});
    await ask("我打算买这把椅子，什么时候发货？");
    await consult.locator("#consult-buying-facts").getByText(/暂无可核对/).waitFor();
    assert.equal(await link.count(),0);
    await ask("整椅外宽是多少？");
    await consult.locator(".consult-suggestions").getByRole("button",{name:"整椅外宽",exact:true}).waitFor();
    assert.equal(await link.count(),0);

    await ask("这把椅子少了两颗螺丝，能给补吗？");
    await consult.getByRole("status").getByText(/核对缺件、损坏或发错/).waitFor();
    assert.equal(await link.getAttribute("href"),afterSalesPath("SIM-CHAIR-1")+"&service=shortage");
    assert.equal(await consult.locator(".consult-suggestions").count(),0);
    if (screenshots && width===390) await consult.screenshot({path:join(screenshots,"missing-parts-mobile.png"),animations:"disabled"});
    for (const question of ["万一装配时少了螺丝会补发吗？","我没下单，想问椅子的配件没给齐会怎么处理？"]) {
      await ask(question);
      await consult.getByRole("status").getByText(/收到商品后若发现缺件/).waitFor();
      assert.equal(await link.count(),0);
      assert.equal(await consult.locator(".consult-suggestions").count(),0);
    }
    await ask("每套附几个螺丝？");
    await consult.getByRole("status").getByText(/未列明螺丝的数量/).waitFor();
    assert.equal(await link.count(),0);
    assert.equal(await consult.locator(".consult-suggestions").count(),0);
    await ask("每套垫圈有几片？");
    await consult.locator(".consult-suggestions").getByRole("button",{name:"每套垫圈",exact:true}).click();
    await consult.locator("#product-answer .proof-value").filter({hasText:/\d/}).waitFor();

    await page.goto(origin+skuPath("RETAIL-rishi-44376704549114"));
    await page.locator("#selected-title").getByText("白色工夫茶杯",{exact:true}).waitFor();
    await ask("这杯口裂了，怎么处理？");
    await consult.getByRole("status").getByText(/核对缺件、损坏或发错/).waitFor();
    assert.equal(await link.getAttribute("href"),afterSalesPath("RETAIL-rishi-44376704549114")+"&service=damage");
    await noOverflow(page);
  } finally { await page.close(); }
}

async function verifyConsultOrderReturn(browser,width=390) {
  const page = await open(browser,width,"reduce");
  const input = page.locator("#product-question-input");
  const link = page.getByRole("link",{name:"返回商品咨询"});
  const sku = "SIM-BAG-1";
  const source = origin + "/?view=list#product/" + sku + "?quantity=2";
  try {
    await page.goto(source);
    const depth = page.locator('#product-fields button[data-field="包深"]');
    await depth.waitFor({state:"attached"});
    if (!await depth.isVisible()) await page.locator("#product-fields summary").click();
    await depth.click();
    await page.locator(".proof-value").getByText(/190/).waitFor();
    await input.fill("怎么退货？");
    await input.press("Enter");
    await page.locator("#question-order-link").click();
    await link.waitFor();
    assert.equal(new URL(page.url()).searchParams.get("quantity"),"2");
    await page.reload();
    await link.click();
    await page.waitForFunction(()=>document.activeElement?.id==="consult-title");
    assert.equal(page.url(),source);
    assert.equal(await page.locator("#product-quantity").inputValue(),"2");
    await page.getByRole("button",{name:"查看上次核对的包深"}).click();
    await page.locator(".proof-value").getByText(/190/).waitFor();

    await page.goto(origin+afterSalesPath(sku)+"&quantity=2");
    await link.click();
    await page.waitForFunction(()=>document.activeElement?.id==="consult-title");
    assert.equal(await page.locator("#product-quantity").inputValue(),"2");
    assert.equal(await page.getByRole("button",{name:"查看上次核对的包深"}).count(),0);
    await noOverflow(page);
    for (const path of ["/after-sales","/after-sales?checkout=1&sku="+sku]) {
      await page.goto(origin+path);
      assert.equal(await link.count(),0);
    }
  } finally { await page.close(); }
}

async function verifyScopedAfterSales(browser,width=390) {
  const page = await open(browser,width,"reduce");
  const {token} = await (await request("/api/store/demo-login",{account:"demo-01"})).json();
  const created = [];
  const first = "SIM-BAG-1";
  const other = "SIM-BAG-2";
  const scope = page.locator("#order-product-scope");
  const visibleOrder = id => page.locator("#demo-shop-order-list article").filter({hasText:id});
  try {
    for (const sku of [first,other]) {
      const response = await request(orders,{request:randomUUID(),lines:[{sku,quantity:1}]},token);
      assert.ok(response.ok);
      created.push((await response.json()).order.id);
    }
    await page.goto(origin+afterSalesPath(first),{waitUntil:"domcontentloaded"});
    assert.equal(await scope.isVisible(),false);
    await signIn(page,"一");
    await scope.getByText(/素原骑行包.*扩容/).waitFor();
    await visibleOrder(created[0]).waitFor();
    assert.equal(await visibleOrder(created[1]).count(),0);
    if (screenshots && width===390) await page.locator("#demo-shop-orders").screenshot({path:join(screenshots,"after-sales-selected-sku.png"),animations:"disabled"});
    await page.getByRole("button",{name:"查看全部订单",exact:true}).click();
    await visibleOrder(created[1]).waitFor();
    assert.equal(await scope.isVisible(),false);
    assert.equal(new URL(page.url()).searchParams.has("sku"),false);
    await page.goto(origin+afterSalesPath(first),{waitUntil:"domcontentloaded"});
    await signIn(page,"二");
    await scope.getByText("正在查看咨询时所选规格的订单",{exact:true}).waitFor();
    assert.equal(await visibleOrder(created[0]).count(),0);
    assert.equal(await visibleOrder(created[1]).count(),0);
    await noOverflow(page);
  } finally {
    await page.close();
    for (const order_id of created) assert.ok((await request(orders+"/cancel",{order_id},token)).ok);
  }
}

async function verifyScopedReturnSelection(browser) {
  const first = "SIM-BAG-1";
  const scoped = "SIM-BAG-2";
  const {token} = await (await request("/api/store/demo-login",{account:"demo-01"})).json();
  const response = await request(orders,{
    request:randomUUID(),lines:[{sku:first,quantity:1},{sku:scoped,quantity:2}],destination_id:"north-office"
  },token);
  assert.ok(response.ok);
  const {order:{id}} = await response.json();
  await receiveOrder(origin, id, token);
  const page = await open(browser,320,"reduce");
  const modal = page.locator("#demo-order-detail");
  const form = modal.locator(".demo-return-form");
  const choice = form.getByLabel("选择商品");
  const reason = form.getByLabel("退货原因");
  const quantity = form.getByLabel(/退货件数/);
  const preview = form.locator("#demo-return-selected-line");
  const submit = form.getByRole("button",{name:"提交退货申请",exact:true});
  const row = page.locator(`[data-order-id="${id}"]`);
  const visit = async sku => {
    await page.goto(origin + (sku ? afterSalesPath(sku) : "/after-sales"),{waitUntil:"domcontentloaded"});
    await signIn(page,"一");
  };
  const openReturn = async () => {
    await row.getByRole("button",{name:"退货服务",exact:true}).tap();
    await form.waitFor();
  };
  try {
    await visit(scoped);
    await openReturn();
    assert.equal(await choice.inputValue(),scoped);
    await preview.getByText(/规格 收拢，2 件/).waitFor();
    assert.equal(await quantity.getAttribute("max"),"2");
    await quantity.fill("2");
    await reason.fill("只处理收拢款。");
    await choice.selectOption(first);
    assert.equal(await reason.inputValue(),"");
    assert.equal(await quantity.getAttribute("max"),"1");
    await preview.getByText(/规格 扩容，1 件/).waitFor();
    await choice.selectOption(scoped);
    assert.equal(await reason.inputValue(),"只处理收拢款。");
    assert.equal(await quantity.inputValue(),"2");
    await page.evaluate(() => { document.documentElement.style.fontSize = "200%"; });
    assert.ok(await modal.locator(".sheet-scroll").evaluate(sheet => sheet.scrollWidth <= sheet.clientWidth + 1));

    await page.setViewportSize({width:390,height:900});
    await visit();
    await openReturn();
    assert.equal(await choice.inputValue(),"");
    assert.ok(await submit.isDisabled());
    assert.ok(await reason.isDisabled());
    await modal.getByRole("navigation").getByRole("button",{name:"订单商品",exact:true}).press("Enter");
    const chosenItem = modal.locator(".detail-items li").filter({hasText:/规格 收拢/});
    const entry = chosenItem.getByRole("button",{name:"退货这件",exact:true});
    await entry.press("Enter");
    assert.equal(await choice.inputValue(),scoped);
    await preview.getByText(/规格 收拢，2 件/).waitFor();
    await quantity.fill("2");
    await reason.fill("仅退收拢款两件。");
    if (screenshots) await form.screenshot({path:join(screenshots,"return-scoped-390.png")});
    const sent = page.waitForRequest(req => new URL(req.url()).pathname === orders+"/return");
    await submit.tap();
    const payload = (await sent).postDataJSON();
    assert.deepEqual([payload.order_id,payload.sku,payload.quantity],[id,scoped,2]);
    await modal.getByText("退货申请已登记。",{exact:true}).waitFor();
    const stored = await (await request(detail(id),null,token)).json();
    assert.deepEqual(stored.order.returns.map(record => [record.sku,record.quantity]),[[scoped,2]]);

    await visit(scoped);
    await openReturn();
    assert.equal(await choice.inputValue(),"");
    assert.ok(await submit.isDisabled());
    await modal.getByText("本单中这个规格已全部申请退货，可以另选商品。",{exact:true}).waitFor();
    assert.equal(await choice.locator("option").count(),2);
    await noOverflow(page);
  } finally { await page.close(); }
}
async function verifyPackReturnConsult(browser,width=390) {
  const tea="RETAIL-rishi-49964307677434";
  const page=await open(browser,width,"reduce");
  const ask=async question=>{
    const input=page.locator("#product-question-input");
    await input.fill(question);
    const pending=page.waitForResponse(r=>r.url().endsWith("/api/store/consult"));
    await input.press("Enter");
    return (await pending).json();
  };
  try {
    await page.goto(origin+skuPath(tea));
    assert.equal((await ask("我买了两盒这个，有一盒想退，要从哪儿办？")).after_sales,true);
    const partial=await ask("盒里有一个茶包破了，能不能只退这一小包？");
    assert.equal(partial.after_sales,true);
    assert.match(partial.after_sales_hint,/按购买份数填写.*无法确认能否拆开退/);
    assert.equal(await page.locator("#question-order-link").getAttribute("href"),afterSalesPath(tea));
    const before=await ask("还没买，如果拿到的茶包破了能不能只退一小包？");
    assert.equal(before.after_sales,undefined);
    const formQuestion="这个是扔杯子里的小茶包，还是得自己拿滤网泡的那种呀？";
    let form=await ask(formQuestion);
    const until=Date.now()+55000;
    while (form.model_preparing && Date.now()<until) {
      await wait(1500);
      form=await ask(formQuestion);
    }
    assert.deepEqual(form.recommendation,{basis:"model",fields:["产品形态"]},JSON.stringify(form));
    const single="RETAIL-flybyjing-41309175775290";
    await page.goto(origin+skuPath(single));
    const jar=await ask("刚收到的两罐，我只退其中一罐怎么申请？");
    assert.equal(jar.after_sales,true);
    assert.match(jar.after_sales_hint,/每份是一罐.*填 1 份/);
    assert.equal(await page.locator("#question-order-link").getAttribute("href"),afterSalesPath(single));
  } finally { await page.close(); }
}

async function verifyPackReturn(browser,width=390) {
  const tea="RETAIL-rishi-49964307677434",sauce="RETAIL-flybyjing-41309175709754";
  const {token}=await (await request("/api/store/demo-login",{account:"demo-01"})).json();
  const response=await request(orders,{request:randomUUID(),lines:[{sku:tea,quantity:2},{sku:sauce,quantity:1}],destination_id:"north-office"},token);
  assert.ok(response.ok,await response.clone().text());
  const {order:{id}}=await response.json();
  await receiveOrder(origin, id, token);
  const page=await open(browser,width,"reduce");
  page.setDefaultTimeout(12000);
  const modal=page.locator("#demo-order-detail"),form=modal.locator(".demo-return-form");
  const qty=form.getByRole("spinbutton"),amount=form.locator(".return-pack-amount");
  try {
    await page.goto(origin+afterSalesPath(tea));
    await signIn(page,"一");
    await page.locator('[data-order-id="'+id+'"]').getByRole("button",{name:"退货服务",exact:true}).click();
    await form.getByLabel("退货份数（最多 2 份）",{exact:true}).waitFor();
    const plus=form.getByRole("button",{name:"增加退货数量"});
    const minus=form.getByRole("button",{name:"减少退货数量"});
    assert.ok(await minus.isDisabled());
    await plus.click();
    assert.ok(await plus.isDisabled());
    await amount.getByText("本次退货 2 份 · 共 20 包",{exact:true}).waitFor();
    await form.getByLabel("选择商品").selectOption(sauce);
    await amount.getByText("本次退货 1 份 · 共 3 罐",{exact:true}).waitFor();
    await form.getByLabel("选择商品").selectOption(tea);
    assert.equal(await qty.inputValue(),"2");
    await minus.click();
    assert.equal(await qty.inputValue(),"1");
    await qty.fill("10");
    assert.equal(await qty.evaluate(input=>input.validity.rangeOverflow),true);
    await amount.getByText(/请输入 1 至 2/).waitFor();
    await qty.fill("1");
    await amount.getByText("本次退货 1 份 · 共 10 包",{exact:true}).waitFor();
    await form.getByLabel("退货原因").fill("其中一份外包装破损。");
    if (screenshots && width===390) await form.screenshot({path:join(screenshots,"pack-return-mobile.png")});
    await noOverflow(page);
    await form.getByRole("button",{name:"提交退货申请"}).click();
    const record=modal.locator(".return-record").filter({hasText:"退货 1 份 · 共 10 包"});
    await record.getByText("已提交",{exact:true}).waitFor();
    await modal.locator(".return-balance").getByText("还可申请 1 份 · 共 10 包",{exact:true}).waitFor();
    const remaining=async max=>{
      const entry=modal.locator(".return-entry");
      if (!(await entry.evaluate(node=>node.open))) await entry.locator("summary").click();
      await form.getByLabel(`退货份数（最多 ${max} 份）`,{exact:true}).waitFor();
      assert.equal(await qty.getAttribute("max"),String(max));
    };
    await remaining(1);
    await record.getByRole("button",{name:"撤回申请"}).click();
    await record.getByRole("button",{name:"确认撤回"}).click();
    await record.getByText("已撤回",{exact:true}).waitFor();
    await modal.locator(".return-balance").getByText("还可申请 2 份 · 共 20 包",{exact:true}).waitFor();
    await remaining(2);
    const order=(await (await request(detail(id),null,token)).json()).order;
    assert.deepEqual(order.returns.map(r=>[r.sku,r.quantity,r.status]),[[tea,1,"withdrawn"]]);
  } finally { await page.close(); }
}

async function verifyBatchReturn(browser,width=390) {
  const tea="RETAIL-rishi-49964307677434", sauce="RETAIL-flybyjing-41309175709754";
  const {token}=await (await request("/api/store/demo-login",{account:"demo-01"})).json();
  const created=await request(orders,{
    request:randomUUID(),lines:[{sku:tea,quantity:2},{sku:sauce,quantity:1}],destination_id:"north-office"
  },token);
  assert.ok(created.ok,await created.clone().text());
  const {order:{id}}=await created.json();
  await receiveOrder(origin, id, token);
  const read=async()=>(await (await request(detail(id),null,token)).json()).order.returns;
  const submit=body=>request(orders+"/return",{order_id:id,...body},token);
  const teaLine={sku:tea,quantity:1,reason:"两盒茶里只有一盒封口裂了。"};
  const sauceLine={sku:sauce,quantity:1,reason:"这组三罐的外箱被压扁了。"};
  const rejected=await submit({request:randomUUID(),lines:[teaLine,{...sauceLine,quantity:2}]});
  assert.equal(rejected.status,400);
  assert.deepEqual(await read(),[]);

  const page=await open(browser,width,"reduce");
  const modal=page.locator("#demo-order-detail"), form=modal.locator(".demo-return-form");
  const choice=form.getByLabel("选择商品");
  const qty=form.getByRole("spinbutton");
  const reason=form.getByLabel("退货原因");
  const add=form.getByRole("button",{name:"加入退货清单",exact:true});
  const review=form.getByRole("region",{name:"本次退货清单"});
  const fileName="batch-return-"+width+".png";
  try {
    await page.goto(origin+afterSalesPath(tea));
    await signIn(page,"一");
    await page.locator('[data-order-id="'+id+'"]').getByRole("button",{name:"退货服务",exact:true}).click();
    assert.equal(await choice.inputValue(),tea);
    await qty.fill("2");
    await reason.fill(teaLine.reason);
    await add.click();
    await review.getByText(/退货 2 份 · 共 20 包/).waitFor();
    await choice.selectOption(sauce);
    await reason.fill(sauceLine.reason);
    await add.click();
    await review.getByText(/退货 1 份 · 共 3 罐/).waitFor();
    await review.locator("li").filter({hasText:teaLine.reason}).getByRole("button",{name:/^修改 /}).click();
    assert.equal(await choice.inputValue(),tea);
    assert.equal(await reason.inputValue(),teaLine.reason);
    assert.equal(await qty.inputValue(),"2");
    await qty.fill("1");
    await add.click();
    await review.locator("li").filter({hasText:sauceLine.reason}).getByRole("button",{name:/^移出清单 /}).click();
    assert.equal(await review.locator("li").count(),1);
    await choice.selectOption(sauce);
    assert.equal(await reason.inputValue(),sauceLine.reason);
    await add.click();
    await review.getByText(/退货 1 份 · 共 10 包/).waitFor();
    await review.getByText(/退货 1 份 · 共 3 罐/).waitFor();
    assert.deepEqual(await read(),[]);
    if (screenshots) await review.screenshot({path:join(screenshots,fileName)});
    assert.ok(await modal.locator(".sheet-scroll").evaluate(sheet=>sheet.scrollWidth <= sheet.clientWidth + 1));

    // Simulate a response lost after the server committed both lines.
    let payload;
    await page.route("**"+orders+"/return",async route=>{
      payload=route.request().postDataJSON();
      const committed=await route.fetch();
      assert.ok(committed.ok(),await committed.text());
      await route.abort();
    },{times:1});
    await review.getByRole("button",{name:"提交清单（2 项）",exact:true}).click();
    await modal.getByText("2 项退货申请已登记。",{exact:true}).waitFor();
    assert.deepEqual(payload.lines,[sauceLine,teaLine]);
    const rows=await read();
    assert.equal(rows.length,2);
    assert.equal(rows.find(row=>row.sku===tea).quantity,1);
    assert.equal(rows.find(row=>row.sku===sauce).quantity,1);
    assert.ok((await submit({request:payload.request,lines:[teaLine,sauceLine]})).ok);
    assert.equal((await read()).length,2);
    assert.equal((await submit({request:payload.request,lines:[{...teaLine,quantity:2},sauceLine]})).status,409);
    const competing=await submit({request:randomUUID(),lines:[teaLine,sauceLine]});
    assert.equal(competing.status,409);
    assert.equal((await read()).length,2);

    const sauceRecord=modal.locator(".return-record").filter({hasText:sauceLine.reason});
    await sauceRecord.getByRole("button",{name:"撤回申请",exact:true}).click();
    await sauceRecord.getByRole("button",{name:"确认撤回",exact:true}).click();
    await sauceRecord.getByText("已撤回",{exact:true}).waitFor();
    const statuses=new Map((await read()).map(row=>[row.sku,row.status]));
    assert.equal(statuses.get(tea),"submitted");
    assert.equal(statuses.get(sauce),"withdrawn");
    const simultaneous=await Promise.all([1,2].map(()=>submit({request:randomUUID(),lines:[teaLine,sauceLine]})));
    assert.deepEqual(simultaneous.map(response=>response.status).sort(),[200,409]);
    const final=await read();
    assert.equal(final.length,4);
    assert.equal(final.filter(row=>row.sku===tea && row.status==="submitted").length,2);
    assert.equal(final.filter(row=>row.sku===sauce && row.status==="submitted").length,1);
  } finally { await page.close(); }
}

async function verifyScopedExchange(browser,width=390) {
  const sku="SIM-BAG-1", peer="SIM-BAG-2";
  const {token}=await (await request("/api/store/demo-login",{account:"demo-01"})).json();
  const makeOrder=async lines=>{
    const made=await request(orders,{request:randomUUID(),lines,destination_id:"north-office"},token);
    assert.ok(made.ok,await made.clone().text());
    return (await made.json()).order.id;
  };
  const pending=await makeOrder([{sku,quantity:1}]);
  const id=await makeOrder([{sku,quantity:2},{sku:peer,quantity:1}]);
  const send=(path,body)=>request(orders+path,body,token);
  const read=async()=>(await (await request(detail(id),null,token)).json()).order;
  const reason="收到后拉链头断了，两件里只换坏的一件。";
  const selection={request:randomUUID(),order_id:pending,sku,quantity:1,reason};
  assert.equal((await send("/exchange",selection)).status,409);
  await receiveOrder(origin, id, token);

  const page=await open(browser,width,"reduce");
  const question="刚收到这个包，拉链坏了，我想换一个同款。";
  const modal=page.locator("#demo-order-detail");
  const form=modal.locator(".demo-exchange-form");
  try {
    await page.goto(origin+skuPath(sku));
    const shop=page.getByRole("region",{name:"商品咨询"});
    await shop.locator("#product-question-input").fill(question);
    await shop.getByRole("button",{name:"查找资料"}).click();
    const entry=shop.getByRole("link",{name:"到订单中申请同款换货"});
    await entry.waitFor();
    const target=new URL(await entry.getAttribute("href"),origin);
    assert.equal(target.searchParams.get("sku"),sku);
    assert.equal(target.searchParams.get("service"),"exchange");
    await entry.click();
    await page.waitForURL("**/after-sales?**");
    await signIn(page,"一");
    const row=orderId=>page.locator('[data-order-id="'+orderId+'"]');
    await row(pending).waitFor();
    assert.equal(await row(pending).getByRole("button",{name:"换货服务"}).count(),0);
    await row(id).getByRole("button",{name:"换货服务",exact:true}).click();
    assert.equal(await form.getByLabel("选择商品").inputValue(),sku);
    await form.locator("#demo-exchange-selected-line").getByText(/规格 扩容，2 件/).waitFor();
    const quantity=form.getByLabel("换货件数（最多 2 件）");
    assert.equal(await quantity.inputValue(),"1");
    await form.getByLabel("换货原因").fill(reason);
    if (screenshots && width===390) await form.screenshot({path:join(screenshots,"exchange-form-390.png")});
    assert.ok(await modal.locator(".sheet-scroll").evaluate(sheet=>sheet.scrollWidth<=sheet.clientWidth+1));

    let payload;
    await page.route("**"+orders+"/exchange",async route=>{
      payload=route.request().postDataJSON();
      const response=await route.fetch();
      assert.ok(response.ok(),await response.text());
      await route.abort();
    },{times:1});
    await form.getByRole("button",{name:"提交换货申请",exact:true}).click();
    await modal.getByText("换货申请已登记。",{exact:true}).waitFor();
    assert.deepEqual([payload.order_id,payload.sku,payload.quantity,payload.reason],[id,sku,1,reason]);
    const record=modal.locator(".demo-exchanges .return-record");
    await record.getByText("待核实",{exact:true}).waitFor();
    if (screenshots && width===390) await record.screenshot({path:join(screenshots,"exchange-record-390.png")});
    let order=await read();
    assert.equal(order.exchanges.length,1);
    assert.deepEqual(order.returns,[]);
    assert.ok((await send("/exchange",payload)).ok);
    assert.equal((await send("/return",payload)).status,409);
    assert.equal((await send("/return",{...payload,request:randomUUID(),quantity:2})).status,409);

    await record.getByRole("button",{name:"撤回申请",exact:true}).click();
    await record.getByRole("button",{name:"确认撤回",exact:true}).click();
    await record.getByText("已撤回",{exact:true}).waitFor();
    await modal.locator(".demo-exchanges summary").click();
    await quantity.waitFor();
    assert.equal(await quantity.getAttribute("max"),"2");
    order=await read();
    assert.equal(order.exchanges.length,1);
    assert.equal(order.exchanges[0].status,"withdrawn");
  } finally { await page.close(); }
}

async function verifyDelayedOrderLocale(browser) {
  const page = await open(browser,390,"reduce");
  const {token} = await (await request("/api/store/demo-login",{account:"demo-01"})).json();
  const response = await request(orders,{
    request:randomUUID(),lines:[{sku:"RETAIL-darntough-50615358816442",quantity:1}],destination_id:"north-office"
  },token);
  assert.ok(response.ok);
  const {order} = await response.json();
  let release;
  try {
    const hold = new Promise(resolve => {release = resolve;});
    await page.route("**/store-locale.js",async route => {
      await hold;
      await route.continue().catch(()=>{});
    });
    await page.goto(origin + "/after-sales",{waitUntil:"domcontentloaded"});
    await signIn(page,"一");
    const row = page.locator(".demo-order").filter({hasText:order.id});
    const listLabel = row.locator(".order-card-lines p").first();
    await listLabel.getByText(/缓冲结构 Cushion/).waitFor();
    await row.getByRole("button",{name:"查看详情"}).click();
    const detail = page.locator("#demo-order-detail");
    const detailLabel = detail.locator(".detail-items li > p").first();
    await detailLabel.getByText(/缓冲结构 Cushion/).waitFor();
    release();
    await detailLabel.getByText(/缓冲结构 有缓冲/).waitFor();
    assert.match(await listLabel.textContent(),/缓冲结构 有缓冲/);
    assert.ok(await detail.isVisible());
    assert.equal(await page.locator("[data-order-locale]").count(),0);
    await noOverflow(page);
  } finally {
    release?.();
    await page.close();
    assert.ok((await request(orders + "/cancel",{order_id:order.id},token)).ok);
  }
}

async function verifyOfferSwitch(browser,width=390) {
  const page=await open(browser,width,"reduce");
  await page.route("https://**/*",route=>route.abort("failed"));
  const consult=page.getByRole("region",{name:"商品咨询"});
  const input=consult.getByRole("textbox",{name:"按问题找资料"});
  const ask=async text=>{await input.fill(text);await input.press("Enter");};
  const confirm=consult.locator("#consult-offer-switch");
  const facts=consult.locator("#consult-buying-facts");
  const requests=[];
  const writes=[];
  page.on("request",request=>{
    const path=new URL(request.url()).pathname;
    if (path==="/api/store/consult") requests.push(request.postDataJSON());
    if (request.method()==="POST" && path.startsWith("/api/store/demo-orders")) writes.push(path);
  });
  try {
    await page.goto(origin+skuPath("SIM-BAG-1"));
    await page.locator("#selected-title").getByText("素原骑行包 K9",{exact:true}).waitFor();
    const original="收拢那版多少钱？";
    await ask(original);
    await consult.getByRole("button",{name:/切换到.*收拢.*继续核对/}).waitFor();
    assert.equal(await facts.count(),0);
    assert.equal(requests.length,1);
    assert.ok(await confirm.locator("img").evaluate(image=>image.decode().then(()=>image.naturalWidth>0)));
    if (screenshots && width===390) await consult.screenshot({path:join(screenshots,"offer-switch-mobile.png"),animations:"disabled"});
    await confirm.press("Enter");
    await facts.getByText("单价",{exact:true}).waitFor();
    assert.equal(new URL(page.url()).hash,skuPath("SIM-BAG-2").slice(1));
    assert.deepEqual(requests.slice(0,2).map(({sku,question})=>[sku,question]),
      [["SIM-BAG-1",original],["SIM-BAG-2",original]]);

    await ask("扩容版还有库存吗？");
    await consult.getByRole("button",{name:/切换到.*扩容.*继续核对/}).waitFor();
    await input.fill("我想先看包宽");
    await confirm.press("Enter");
    assert.equal(new URL(page.url()).hash,skuPath("SIM-BAG-1").slice(1));
    assert.equal(await input.inputValue(),"我想先看包宽");
    assert.equal(requests.length,3);
    assert.equal(await facts.count(),0);
    await ask("扩容版和收拢版都有货吗？");
    const compare = consult.getByRole("link",{name:"对比这两个规格"});
    await compare.waitFor();
    const compareUrl = new URL(await compare.getAttribute("href"),origin);
    assert.deepEqual(compareUrl.searchParams.getAll("sku"),["SIM-BAG-1","SIM-BAG-2"]);
    assert.equal(compareUrl.searchParams.get("shop"),skuPath("SIM-BAG-1"));
    assert.equal(await confirm.count(),0);
    assert.equal(await facts.count(),0);
    if (screenshots && width===390) await consult.screenshot({path:join(screenshots,"two-spec-comparison.png"),animations:"disabled"});
    await compare.click();
    await page.getByRole("rowheader",{name:"可选数量",exact:true}).waitFor();
    await page.getByRole("link",{name:/返回原商品/}).click();
    await page.locator("#selected-title").getByText("素原骑行包 K9",{exact:true}).waitFor();
    assert.equal(new URL(page.url()).hash,skuPath("SIM-BAG-1").slice(1));
    await ask("这两种规格分别有货吗？");
    await consult.getByRole("status").getByText(/请说出要核对的两个具体规格/).waitFor();
    assert.equal(await compare.count(),0);
    assert.equal(await confirm.count(),0);
    assert.equal(await facts.count(),0);
    await ask("想买两个，这款还有货吗？");
    await facts.getByText(/可选 .* 件/).waitFor();
    assert.equal(await compare.count(),0);
    await ask("这款的单价和库存分别是多少？");
    await facts.getByText("单价",{exact:true}).waitFor();
    await facts.getByText("库存",{exact:true}).waitFor();
    assert.equal(await compare.count(),0);

    const large = "RETAIL-umbra-42717586751624";
    const medium = "RETAIL-umbra-40981337800840";
    const unavailable = "RETAIL-umbra-42839284056200";
    await page.goto(origin+skuPath(large));
    await page.locator('#variant-options button[aria-pressed="true"][data-value="Large"]').waitFor();
    const selectedScope = consult.locator("#selected-scope");
    await selectedScope.locator(".consult-scope-name").getByText("Bellwood 可叠放收纳筐",{exact:true}).waitFor();
    await selectedScope.locator(".consult-scope-variant").getByText(/白色.*原木色.*大号.*1 件/).waitFor();
    await ask("白色原木色中号多少钱？");
    await confirm.getByText(/白色／原木色.*中号/).waitFor();
    assert.equal(await facts.count(),0);
    assert.equal(await page.locator("#exact-variant").inputValue(),large);
    await page.waitForFunction(() => document.querySelector("#consult-offer-switch img")?.naturalWidth > 0);
    const mediumPhoto = await confirm.locator("img").getAttribute("src");
    assert.match(mediumPhoto,/\/catalogue-details\//);
    assert.notEqual(mediumPhoto,await selectedScope.locator("img").getAttribute("src"));
    if (screenshots && width===390) await consult.screenshot({path:join(screenshots,"translated-offer-mobile.png"),animations:"disabled"});
    await confirm.press("Enter");
    await facts.getByText("单价",{exact:true}).waitFor();
    assert.equal(await page.locator("#exact-variant").inputValue(),medium);
    await selectedScope.locator(".consult-scope-variant").getByText(/中号.*1 件/).waitFor();
    assert.equal(await selectedScope.locator("img").getAttribute("src"),mediumPhoto);
    await ask("白色 / 原木色中号还有货吗？");
    await facts.getByText(/可选 .* 件/).waitFor();
    assert.equal(await confirm.count(),0);

    await ask("黑色／胡桃木色中号还有货吗？");
    await confirm.getByText(/黑色／胡桃木色.*中号/).waitFor();
    assert.equal(await facts.count(),0);
    await confirm.press("Enter");
    await facts.getByText("当前缺货",{exact:true}).waitFor();
    assert.equal(await page.locator("#exact-variant").inputValue(),unavailable);
    assert.equal(requests.at(-1).quantity,0);
    await selectedScope.locator(".consult-scope-variant").getByText(/胡桃木色.*中号.*缺货/).waitFor();
    assert.equal(await page.locator("#buy-selected").isDisabled(),true);

    await page.goto(origin+skuPath("RETAIL-tenlittle-40598133276777"));
    await ask("蓝色泡泡纱4码和5码分别多少钱？");
    await compare.waitFor();
    assert.deepEqual(new URL(await compare.getAttribute("href"),origin).searchParams.getAll("sku"),
      ["RETAIL-tenlittle-40598133833833","RETAIL-tenlittle-40598133899369"]);
    await ask("4码和5码各自还有货吗？就按我现在选的颜色。");
    await compare.waitFor();
    assert.deepEqual(new URL(await compare.getAttribute("href"),origin).searchParams.getAll("sku"),
      ["RETAIL-tenlittle-40598133211241","RETAIL-tenlittle-40598133276777"]);
    await ask("蓝色泡泡纱4码和99码分别有货吗？");
    await consult.getByRole("status").getByText(/没有找到匹配的规格/).waitFor();
    assert.equal(await compare.count(),0);
    assert.equal(await facts.count(),0);
    await page.goto(origin+skuPath("RETAIL-duckworth-49883583906112"));
    await ask("鸭绒棕Ｓ码和XXL码多少钱？");
    await compare.waitFor();
    assert.deepEqual(new URL(await compare.getAttribute("href"),origin).searchParams.getAll("sku"),
      ["RETAIL-duckworth-49883583873344","RETAIL-duckworth-49883584004416"]);
    await ask("S 和 M 各自还有货吗？就按我现在选的颜色。");
    await compare.waitFor();
    assert.deepEqual(new URL(await compare.getAttribute("href"),origin).searchParams.getAll("sku"),
      ["RETAIL-duckworth-49883583873344","RETAIL-duckworth-49883583906112"]);
    await ask("鸭绒棕 S 和绿格纹 XXL 分别多少钱？");
    await consult.getByRole("status").getByText(/没有找到匹配的规格/).waitFor();
    assert.equal(await compare.count(),0);
    assert.deepEqual(writes,[]);
    await noOverflow(page);
  } finally { await page.close(); }
}

async function verifyConsultCorrections(browser,width=390,model=true) {
  const page = await open(browser,width,"reduce");
  const consult = page.getByRole("region",{name:"商品咨询"});
  const input = consult.getByRole("textbox",{name:"按问题找资料"});
  const suggestion = consult.locator(".consult-suggestions");
  const readings = [];
  page.on("request",request=>{
    if (new URL(request.url()).pathname === "/api/store/proof") readings.push(request.postDataJSON());
  });
  const ask = async question => {
    await input.fill(question);
    const response = page.waitForResponse(value=>new URL(value.url()).pathname === "/api/store/consult",{timeout:55000});
    await input.press("Enter");
    const answer = await response;
    assert.equal(answer.status(),200);
    return answer.json();
  };
  try {
    await page.goto(origin+skuPath("SIM-BAG-1"),{waitUntil:"domcontentloaded"});
    await page.locator("#selected-title").getByText("素原骑行包 K9",{exact:true}).waitFor();
    for (const [question,field] of [
      ["我不是问包宽，我问的是包深。","包深"],
      ["刚才说错了，我想问包高，不是包深。","包高"],
      ["不是包宽而是包深。","包深"]
    ]) {
      const response = await ask(question);
      assert.equal(response.revised_question,field);
      assert.deepEqual(response.recommendation.fields,[field]);
      await suggestion.getByRole("button",{name:field,exact:true}).waitFor();
      await consult.locator("#consult-recovered-question").getByText(field,{exact:true}).waitFor();
    }
    const follow = await ask("刚改问的那项是多少？");
    assert.deepEqual(follow.recommendation.fields,["包深"]);
    if (model) {
      const spoken = await ask("我不是问包宽，我问的是背起来之后，从贴背那层到袋子最前面的鼓包算哪项？");
      assert.deepEqual(spoken.recommendation,{basis:"model",fields:["包深"]});
      await suggestion.getByText("模型推荐核对",{exact:true}).waitFor();
      await suggestion.getByRole("button",{name:"包深",exact:true}).waitFor();
      if (screenshots && width===390) await consult.screenshot({path:join(screenshots,"consult-correction-model-390.png"),animations:"disabled"});
      assert.equal(readings.length,0);
      await suggestion.getByRole("button",{name:"包深",exact:true}).click();
      await consult.locator(".proof-attribution").waitFor();
      assert.deepEqual(readings.map(({sku,field})=>[sku,field]),[["SIM-BAG-1","包深"]]);
    }
    const list = await ask("包宽和包深都想知道。");
    assert.equal(list.mode,"multiple_fields");
    assert.deepEqual(list.questions.map(part=>part.fields),[["包宽"],["包深"]]);
    for (const question of ["不是要查包深了","我先不用查包深了","我不是要查价格了"]) {
      const cancelled = await ask(question);
      assert.equal(cancelled.mode,"directory");
      assert.equal(cancelled.recommendation,undefined);
      assert.equal(cancelled.buying,undefined);
    }
    await page.waitForFunction(()=>!document.querySelector("#product-status[data-searching]"));
    assert.equal(await suggestion.count(),0);
    await noOverflow(page);
    if (model) {
      const batterySku = "RETAIL-keychron-44777134293081";
      await page.goto(origin+skuPath(batterySku),{waitUntil:"domcontentloaded"});
      const result = await ask("不考虑能用几个小时，我想看内置的电池铭牌多少 mAh。");
      assert.deepEqual(result.recommendation,{basis:"model",fields:["电池容量"]});
      assert.equal(result.questions,undefined);
      await suggestion.getByRole("button",{name:"电池容量",exact:true}).click();
      await consult.locator("#product-answer").getByText("4000 mAh",{exact:true}).waitFor();
      assert.equal(readings.at(-1).sku,batterySku);
      assert.equal(readings.at(-1).field,"电池容量");
      const wireless = await ask("不用有线也能连吗？");
      assert.deepEqual(wireless.recommendation,{basis:"model",fields:["连接方式"]});
      await suggestion.getByRole("button",{name:"连接方式",exact:true}).click();
      await consult.locator("#product-answer").getByText("2.4 GHz、蓝牙、有线",{exact:true}).waitFor();
      assert.equal(readings.at(-1).field,"连接方式");
      const charging = await ask("可不可以不插线就给键盘充电？");
      assert.equal(charging.recommendation,undefined);
      await noOverflow(page);
    }
  } finally { await page.close(); }
}

async function verifyConsultProofResume(browser) {
  const page = await open(browser,390,"reduce");
  const consult = page.getByRole("region",{name:"商品咨询"});
  const record = consult.locator("#consult-question-record");
  const input = consult.getByRole("textbox",{name:"按问题找资料"});
  const source = origin+skuPath("SIM-BAG-1");
  const original = "请问包深是多少？";
  const followup = "刚才那项呢？";
  const ask = async question => {
    await input.fill(question);
    const pending = page.waitForResponse(response => new URL(response.url()).pathname === "/api/store/consult");
    await input.press("Enter");
    const response = await pending;
    assert.equal(response.status(),200);
    return {request:response.request().postDataJSON(),reply:await response.json()};
  };
  try {
    await page.goto(source,{waitUntil:"domcontentloaded"});
    await ask(original);
    await consult.locator(".consult-suggestions").getByRole("button",{name:"包深",exact:true}).tap();
    await consult.locator(".proof-value").getByText(/190/).waitFor();
    assert.ok(await page.evaluate(question => !JSON.stringify(history.state).includes(question),original));

    await page.reload({waitUntil:"domcontentloaded"});
    await record.getByText("上次核对",{exact:true}).waitFor();
    await record.getByText("包深",{exact:true}).waitFor();
    assert.equal(await consult.locator(".proof-value").count(),0);
    await record.getByRole("button",{name:"查看上次核对的包深"}).tap();
    await consult.locator(".proof-value").getByText(/190/).waitFor();
    const continued = await ask(followup);
    assert.deepEqual(continued.request.history,[]);
    assert.deepEqual(continued.reply.recommendation,{basis:"history",fields:["包深"]});
    await consult.locator(".consult-suggestions").getByRole("button",{name:"包深",exact:true}).waitFor();

    await page.goto(origin+skuPath("SIM-BAG-2"));
    await page.locator("#selected-scope").getByText(/收拢/).waitFor();
    await record.waitFor({state:"hidden"});
    const other = await ask(followup);
    assert.equal(other.request.confirmation,null);
    assert.equal(other.reply.mode,"reference_options");
    await page.goBack();
    await record.getByText("上次核对",{exact:true}).waitFor();
    await record.getByRole("button",{name:"清空咨询"}).tap();
    await page.reload({waitUntil:"domcontentloaded"});
    await input.waitFor();
    await record.waitFor({state:"hidden"});
    assert.equal((await ask(followup)).request.confirmation,null);
    await noOverflow(page);
  } finally { await page.close(); }
}

async function verifyGarmentConsult(browser,width=390) {
  const page=await open(browser,width,"reduce");
  const brandPage="https://www.primary.com/products/kids-long-sleeve-popover-dress-in-plaid";
  const consult=page.getByRole("region",{name:"商品咨询"});
  const input=consult.getByRole("textbox",{name:"按问题找资料"});
  const status=consult.getByRole("status").first();
  async function ask(question) {
    const pending=page.waitForResponse(r=>new URL(r.url()).pathname==="/api/store/consult");
    await input.fill(question);
    await input.press("Enter");
    const response=await pending;
    assert.equal(response.status(),200);
    return response.json();
  }
  try {
    await page.route("https://**/*",route=>route.abort());
    await page.goto(origin+"/?"+new URLSearchParams({q:"小孩穿的真丝格子裙"}));
    await page.locator("#no-results:not([hidden]) button").first().waitFor();
    await page.locator("#store-query").fill("小孩穿的格子裙6-7码");
    await page.locator("#store-query").press("Enter");
    await page.locator('#store-list [data-product="RETAIL-primary-7719293714491"]').click();
    await page.locator('#variant-options button[data-axis="尺码"][data-value="6-7"]').click();
    await page.waitForURL(url=>url.hash==="#product/RETAIL-primary-43821388038203");
    for (const [colour,photo] of [["navy-forest-plaid","navy"],["lollipop-multi-plaid","red"]]) {
      await page.locator('#variant-options button[data-axis="颜色"][data-value="'+colour+'"]').click();
      await consult.scrollIntoViewIfNeeded();
      const src="/store-thumbs/primary-plaid-dress-"+photo+".webp";
      for (const selector of ["#product-photo",".consult-scope-photo"]) {
        const image=page.locator(selector+' img[src$="'+src+'"]');
        await image.waitFor();
        assert.ok(await image.evaluate(async element=>{await element.decode();return element.naturalWidth>=800;}));
      }
    }
    for (const [question,answer] of [
      ["这条裙子从肩膀量到裙摆有几公分？",/没有列出裙长实测值/],
      ["娃一米一，穿上裙摆能过膝盖吗？",/无法确定裙摆穿起来是否过膝/],
      ["她想放手帕，裙子有兜吗？",/口袋开在裙身侧缝/],
      ["那放得下手机吗？",/没有给出口袋深度或开口尺寸/],
      ["扣子是什么材料做的？",/没有单列这个部位的材料/],
      ["这款从头套进去还是后面有扣子？",/后领开口用纽扣和扣袢固定/]
    ]) {
      const reply=await ask(question);
      assert.equal(reply.brand_reference,true,question);
      await status.getByText(answer).waitFor();
      assert.equal(await status.getByRole("link",{name:"Primary 商品页"}).getAttribute("href"),brandPage);
      await noOverflow(page);
    }
    if (screenshots) await consult.screenshot({path:join(screenshots,"dress-source-"+width+".png"),animations:"disabled"});
    if (width <= 390) {
      await page.evaluate(()=>{document.documentElement.style.fontSize="200%";});
      await noOverflow(page);
      assert.ok(await status.getByRole("link",{name:"Primary 商品页"}).isVisible());
      await page.evaluate(()=>{document.documentElement.style.removeProperty("font-size");});
    }
    let reply=await ask("这料子用的什么纤维？");
    const deadline=Date.now()+60000;
    while (reply.model_preparing && Date.now()<deadline) {
      await wait(1200);
      const pending=page.waitForResponse(r=>new URL(r.url()).pathname==="/api/store/consult");
      await consult.getByRole("button",{name:"继续查找"}).click();
      reply=await (await pending).json();
    }
    assert.deepEqual(reply.recommendation,{basis:"model",fields:["品牌页标示成分"]},JSON.stringify(reply));
    await consult.locator(".consult-suggestions").getByRole("button",{name:"品牌页标示成分"}).click();
    await consult.locator(".proof-value").getByText(/100%\s*棉/).waitFor();
    assert.equal(await status.getByRole("link").count(),0);
    await page.goto(origin+skuPath("RETAIL-everlane-50954063315030"));
    await page.locator("#selected-title").getByText(/茧形大衣/).waitFor();
    const closure=await ask("这件外套是拉链拉上还是系扣子的？");
    assert.deepEqual(closure.recommendation,{basis:"matched",fields:["门襟"]});
    await consult.locator(".consult-suggestions").getByRole("button",{name:"门襟"}).click();
    await consult.locator(".proof-value").getByText(/隐藏式拉链和按扣/).waitFor();
  } finally {await page.close();}
}

async function verifyRetailFieldRecommendations(browser,width=390) {
  const page = await open(browser,width,"reduce");
  const consult = page.getByRole("region",{name:"商品咨询"});
  const query = consult.getByRole("textbox",{name:"按问题找资料"});
  const suggestion = consult.locator(".consult-suggestions");
  const answer = consult.locator("#product-answer");
  const checks = [
    ["RETAIL-rishi-68217480249594","这袋茶里那个会让人提神的成分有没有标？","咖啡因标示"],
    ["RETAIL-eeboo-45853852205254","整幅做完得找多大的框？","拼成尺寸"],
    ["RETAIL-eeboo-45853851287750","这盒有几根可以拿出来画？","每套支数"],
    ["RETAIL-pablo-53318191120664","手摸到的那块托盘表面是什么样的？","托盘饰面"],
    ["RETAIL-keychron-47719961133145","不拆焊能拔下来换按键下面那东西吗？","轴体安装"],
    ["RETAIL-darntough-50615358816442","穿上以后袜口到脚踝还是会盖住一段小腿？","袜筒高度",/中筒/],
    ["RETAIL-darntough-50615358816442","贴皮肤的袜子材料叫啥？","纤维标示",/美利奴羊毛/],
    ["RETAIL-nisolo-44565143879861","后脚穿进去大概垫高多少公分？","鞋跟高度",/35\s*毫米/],
    ["RETAIL-nisolo-44565143879861","靴口顺着小腿从鞋底上去多高？","靴筒高度",/120\s*毫米/],
    ["RETAIL-nisolo-51554122891445","脚背上固定住怎么扣？","闭合",/可调搭扣/],
    ["RETAIL-brooklinen-42723524083802","这床芯是薄一些给夏天还是冬天比较厚暖那档？","厚暖程度",/轻薄款/],
    ["RETAIL-gorjana-67988771045507","戒面上小石头是圆溜溜的还是有角的？","镶石形状",/椭圆形/],
    ["RETAIL-gorjana-48231868006531","这颗是哪一个月份对应的什么石头？","诞生石",/一月.*石榴石/],
    ["RETAIL-eaglecreek-41274726187145","这只袋能装下多少升的东西？","品牌标示容量",/90\s*升/],
    ["RETAIL-blackwing-55288527716724","掀开封面里头写字的地方有横线还是白的？","内页版式",/空白/],
    ["RETAIL-blackwing-55288527716724","一整本翻完，把有字能写的面算上总共多少页呢？","内页页数",/160\s*页/],
    ["RETAIL-kleankanteen-54303866159476","喝水的时候嘴贴着的那个盖子是带管子的吗？","盖型",/旋转吸管盖/],
    ["RETAIL-kleankanteen-54303866159476","我想知道瓶壁是不是里外隔着两层，中间抽真空那种。","杯壶结构",/双层真空隔热/,"matched"],
    ["RETAIL-umbra-34629636718728","我只把东西挂在一根钩上，能吃住多重？","单钩承重",/5\s*磅/],
    ["RETAIL-umbra-34629636718728","我打算只挂到最边上那只钩，单独那只稳当挂多少重量？","单钩承重",/5\s*磅/],
    ["RETAIL-umbra-34629636718728","整排五个点都挂满以后，合到一起最多承受多少？","总承重",/25\s*磅/],
    ["RETAIL-keychron-44953191448665","不走线的话它和电脑之间是怎么连的？","连接方式",/2\.4\s*GHz.*蓝牙.*有线/],
    ["RETAIL-keychron-44953191448665","里面那块能充电的电芯标了多少毫安时？","电池容量",/2600\s*mAh/],
    ["RETAIL-primary-42500804083771","这一身带拉链的，贴身那块布的纤维各是什么比例？","品牌页标示成分",/91%\s*聚酯纤维.*9%\s*氨纶/],
    ["RETAIL-taylorstitch-42836033503309","洗这件时用凉水还是热水，品牌护理标签上怎么写？","护理",/冷水洗.*低温烘干/],
    ["RETAIL-duckworth-49902317076800","在这件棉服两层布之间塞进去的那些保暖絮是什么？","填充",/50%\s*美国羊毛/],
    ["RETAIL-keychron-43423533400153","要是没有 USB 口了，键盘还有别的接法吗？","连接方式",/2\.4\s*GHz.*蓝牙.*有线/],
    ["RETAIL-keychron-43466058661977","无线有哪几种连法？","连接方式",/2\.4\s*GHz.*蓝牙.*有线/],
    ["RETAIL-keychron-47719961133145","不用电烙铁能换键帽下面的小开关吗？","轴体安装",/支持热插拔/],
    ["RETAIL-umbra-31248991584392","篮子连挂钩整个是用啥做出来的？","材质",/金属篮、木质钩头/],
    ["RETAIL-gorjana-67988770586755","那个像祖母绿的石头到底是啥做的？","镶石",/立方氧化锆/],
    ["RETAIL-nisolo-51554122858677","鞋子贴脚背的那层是拿什么做的？","鞋面",/绒面皮/],
    ["RETAIL-flybyjing-32155298824250","这包花椒是哪个地方种出来的呀？","产地",/四川清溪/],
    ["RETAIL-flybyjing-32155298824250","打开是一粒一粒的，还是已经磨成粉了？","形态",/整粒/],
    ["RETAIL-flybyjing-32155298889786","买回家适合拿来做什么菜？","用途",/炒制或调味/]
  ];
  const controls = [
    ["RETAIL-flybyjing-32155298824250","寄给我的快递从哪儿发出？"],
    ["RETAIL-flybyjing-32155298889786","这个辣椒是哪个地方种出来的？"],
    ["RETAIL-flybyjing-32155298889786","这是整条还是打碎了？"],
    [checks[0][0],"每杯到底有多少毫克咖啡因？",/未列明.*具体含量/],
    ["RETAIL-rishi-68338173313274","这款有没有标喝了会提神的那个东西？"],
    [checks[1][0],"商品里有附送画框吗？"],
    [checks[3][0],"托盘那块表面会不会被钥匙划花？"],
    [checks[4][0],"这个键轴的触发力度是多少克重？"],
    [checks[5][0],"从脚踝往上这袜子有几厘米？",/未提供.*实测长度/],
    [checks[5][0],"羊毛百分之多少？",/未提供成分比例/],
    [checks[5][0],"开水洗会缩水吗？"],
    [checks[7][0],"平时我穿国内四十这双该怎么买？"],
    [checks[7][0],"雨天踩进水里能保证不进水吗？"],
    [checks[10][0],"室温只有六度晚上盖它会不会冷？"],
    [checks[10][0],"这床铺开以后准确长宽多少厘米？"],
    [checks[13][0],"能不能往里面平放一台十六寸笔记本？"],
    [checks[13][0],"塞到最满可以带上飞机不托运吗？"],
    ["RETAIL-blackwing-55288527716724","钢笔墨水深一点写到反面会透吗？"],
    ["RETAIL-kleankanteen-54303866159476","装着水横放在电脑包会不会从嘴那里漏？"],
    ["RETAIL-kleankanteen-56512347603316","早晨灌的热水到下班还能保持多少度？",/暂未定位到资料/],
    ["RETAIL-umbra-34629636718728","用两条无痕贴装到墙面还能挂原来那么重吗？",/无法确认你描述的安装方式/],
    ["RETAIL-umbra-34629636718728","如果改成双面胶粘墙，一个钩子最多能承住几斤？",/无法确认你描述的安装方式/],
    ["RETAIL-umbra-34629636718728","不想钻孔，直接粘墙上一整排能挂多重？",/无法确认你描述的安装方式/],
    ["RETAIL-keychron-44953191448665","不插线每天开灯用八小时，够用几天？"],
    ["RETAIL-wildone-45157231886531","首图里的格纹垫子算赠品吗？",/未列出包装内容/],
    ["RETAIL-wildone-45157231886531","材质",/没有公布所问材质/],
    ["RETAIL-wildone-45157231886531","这款的用料？",/没有公布所问材质/],
    ["RETAIL-eeboo-45853852205254","海报上摆着的画框拍下也带么？",/未列出包装内容/],
    ["RETAIL-primary-43821397540923","娃115厘米高、三十八斤，给他买哪个号才合身？",/缺少核对.*合身/],
    ["RETAIL-tenlittle-64561322787185","孩子现在国内穿29，换这双是选你们6码还是7码？",/缺少核对.*换算/],
    ["RETAIL-keychron-44953191448665","能换成别的品牌的磁轴吗，跟佳达隆磁白轴通用吗？"],
    ["RETAIL-umbra-34629636718728","这个五钩壁挂的主体用料品牌有写吗？",/没有公布所问材质/],
    ["RETAIL-wildone-45157231886531","窝里面贴着宠物的那一层是用啥做的？",/没有公布所问材质/],
    ["RETAIL-pablo-53318191120664","这个放东西的小托盘用什么做的？"]
  ];
  const ask = async (sku,question,continueCurrent=false) => {
    const target = origin+skuPath(sku);
    if (!continueCurrent) {
      if (page.url() === target) await page.reload({waitUntil:"domcontentloaded"});
      else await page.goto(target,{waitUntil:"domcontentloaded"});
    }
    await page.locator("#selected-title").filter({hasText:/\S/}).waitFor();
    await query.fill(question);
    const pending = page.waitForResponse(value=>new URL(value.url()).pathname === "/api/store/consult",{timeout:55000});
    await query.press("Enter");
    const response = await pending;
    assert.equal(response.status(),200);
    return response.json();
  };
  try {
    for (const [sku,question,field,value,basis="model"] of checks) {
      const result = await ask(sku,question);
      assert.deepEqual(result.recommendation,{basis,fields:[field]},question);
      await suggestion.getByText(basis==="model" ? "模型推荐核对" : "按问法找到",{exact:true}).waitFor();
      const read = page.waitForRequest(value=>new URL(value.url()).pathname === "/api/store/proof");
      assert.ok(await answer.isHidden());
      await suggestion.getByRole("button",{name:field,exact:true}).click();
      const scope = (await read).postDataJSON();
      assert.deepEqual([scope.sku,scope.field],[sku,field]);
      await answer.locator(".proof-attribution").getByText(/商品页/).waitFor();
      await answer.locator(".proof-value").filter({hasText:value || /\S/}).waitFor();
      if (screenshots && width===390 && field === "轴体安装") {
        await consult.screenshot({path:join(screenshots,"retail-model-proof-390.png"),animations:"disabled"});
      }
      if (screenshots && width===390 && field === "鞋跟高度") {
        await consult.screenshot({path:join(screenshots,"footwear-model-proof-390.png"),animations:"disabled"});
      }
    }
    await ask(checks[7][0],checks[7][1]);
    const changed = await ask(checks[8][0],checks[8][1],true);
    assert.deepEqual(changed.recommendation,{basis:"model",fields:["靴筒高度"]});
    const material = await ask("RETAIL-gorjana-67988770586755","写祖母绿形，那石头的材质是什么？");
    assert.deepEqual(material.recommendation,{basis:"matched",fields:["镶石"]});
    await suggestion.getByRole("button",{name:"镶石",exact:true}).click();
    await answer.locator(".proof-value").getByText("立方氧化锆",{exact:true}).waitFor();
    for (const [sku,question,message] of controls) {
      const result = await ask(sku,question);
      assert.equal(result.recommendation,undefined);
      if (message) await consult.getByRole("status").getByText(message).waitFor();
      await page.waitForFunction(()=>!document.querySelector("#product-status[data-searching]"));
      assert.equal(await suggestion.count(),0);
      assert.ok(await answer.isHidden());
    }
    const manual = await ask("RETAIL-kleankanteen-54303866159476","先把规格资料列出来，我自己选可以吗？");
    assert.equal(manual.mode,"directory");
    assert.equal(manual.message,undefined);
    assert.ok(manual.fields.includes("盖型"));
    const selectedShoe = await ask("RETAIL-tenlittle-64341553119601","页面点中的这双童鞋，这个鞋号品牌标的是多少？");
    assert.deepEqual(selectedShoe.recommendation,{basis:"matched",fields:["尺码"]});
    await suggestion.getByRole("button",{name:"尺码",exact:true}).click();
    await answer.locator(".proof-value").getByText("4",{exact:true}).waitFor();
    const partial = await ask("RETAIL-kleankanteen-54303866159476",
      "喝水时嘴边的盖子是否自带吸管？另外，装着水横放在电脑包会不会漏？");
    assert.equal(partial.mode,"multiple_fields");
    assert.deepEqual(partial.questions.map(part => [part.basis,part.fields]),[["matched",["盖型"]],["",[]]]);
    const parts = consult.locator(".consult-question-part");
    await parts.nth(1).getByText("现有资料未核实这款杯壶配原盖的防漏性能，无法确认装水后可倒放。",{exact:true}).waitFor();
    assert.equal(await parts.nth(1).locator("button").count(),0);
    assert.equal(await consult.locator(".proof-value").count(),0);
    await parts.first().getByRole("button",{name:"盖型",exact:true}).click();
    await parts.first().getByText("旋转吸管盖",{exact:true}).waitFor();
    assert.equal(await parts.nth(1).locator(".proof-value").count(),0);
    const showcase = await ask("RETAIL-wildone-45157231886531",
      "你们类目宣传照里猫窝旁边的紫毯会一起寄来吗？那这个链接的猫窝是什么材料做的？");
    assert.equal(showcase.mode,"multiple_fields");
    assert.deepEqual(showcase.questions.map(part => part.fields),[[],[]]);
    await parts.nth(0).getByText(/未列出包装内容/).waitFor();
    await parts.nth(1).getByText(/没有公布所问材质/).waitFor();
    assert.equal(await parts.locator("button,.proof-value").count(),0);
    const priceAndPackage = await ask("RETAIL-wildone-45157231886531",
      "这个猫窝卖多少钱？海报上的垫子包含在这个价格里吗？");
    assert.ok(Number.isInteger(priceAndPackage.buying?.unit_price_cents));
    assert.deepEqual(priceAndPackage.questions.map(part => part.fields),[[]]);
    await parts.first().getByText(/未列出包装内容/).waitFor();
    await noOverflow(page);
  } finally { await page.close(); }
}

async function verifyFavorites(browser,products) {
  const product = products.find(item => item.id === "RETAIL-taylorstitch-7759504572493");
  const legacy = products.find(item => item.id === "RETAIL-gorjana-15466151903363");
  const [,updated,preferred] = product.variants.filter(line => line.stock >= 3);
  const browserState = await browser.newContext({viewport:{width:320,height:740},hasTouch:true,reducedMotion:"reduce"});
  const page = await browserState.newPage();
  const other = await browserState.newPage();
  try {
    await browserState.addInitScript(id => {
      if (!localStorage.getItem("shopfaq:shopping:v1"))
        localStorage.setItem("shopfaq:shopping:v1",JSON.stringify({favorites:[id],saved:[]}));
    },legacy.id);
    await page.goto(origin + skuPath(preferred.id));
    await other.goto(origin + skuPath(updated.id));
    const star = page.locator("#save-favorite");
    const otherStar = other.locator("#save-favorite");
    await otherStar.waitFor();
    await star.tap();
    await other.locator('#save-favorite[aria-pressed="true"]').waitFor();
    await page.goto(origin);
    const show = page.locator("#open-favorites");
    await show.tap();
    const drawer = page.locator("#saved-dialog");
    const fav = drawer.locator(`[data-line="${product.id}"]`);
    const purchase = fav.locator(".favorite-continue");
    await purchase.waitFor();
    assert.equal(await purchase.getAttribute("href"),skuPath(preferred.id).slice(1));
    assert.equal(await drawer.locator(`[data-line="${legacy.id}"] .favorite-continue`).getAttribute("href"),skuPath(legacy.id).slice(1));
    const query = drawer.getByRole("searchbox",{name:"搜索收藏"});
    await query.fill("无法找到的收藏123");
    await drawer.getByText("没有匹配的收藏",{exact:true}).waitFor();
    await drawer.getByRole("button",{name:"清除搜索"}).press("Enter");
    assert.equal(await query.inputValue(),"");
    assert.equal(await query.evaluate(input => document.activeElement === input),true);
    await purchase.press("Enter");
    await drawer.waitFor({state:"hidden"});
    assert.equal(new URL(page.url()).hash,skuPath(preferred.id).slice(1));

    await show.tap();
    await other.locator("#save-favorite-variant").tap();
    await page.waitForFunction(id => [...document.querySelectorAll(".favorite-continue")]
      .some(link => link.hash === "#product/" + encodeURIComponent(id)),updated.id);
    await fav.getByRole("button",{name:/移除/}).press("Enter");
    await other.locator('#save-favorite[aria-pressed="false"]').waitFor();
    await drawer.locator("#undo-favorite").press("Enter");
    await other.locator('#save-favorite[aria-pressed="true"]').waitFor();
    assert.equal(await purchase.getAttribute("href"),skuPath(updated.id).slice(1));
    assert.equal(await drawer.locator(".saved-row").count(),2);

    await page.goto(origin);
    await page.route("**/api/store/availability",route => route.fulfill({status:200,json:{stock:{[updated.id]:0}}}),{times:1});
    await show.tap();
    await fav.getByText("该收藏规格暂缺",{exact:true}).waitFor();
    assert.equal(await purchase.getAttribute("href"),skuPath(updated.id).slice(1));
    await other.locator("#save-selection").tap();
    await other.locator("#open-selection").tap();
    await other.locator(`#saved-items [data-line="${updated.id}"]`).waitFor();
    assert.equal(await other.locator("#saved-items .saved-row").count(),1);
    await noOverflow(page);
  } finally { await browserState.close(); }
}
async function verifyLearnedServiceGuide(browser) {
  const page = await open(browser,390,"reduce");
  const questions = "#service-question";
  const status = page.locator("#service-guide-status");
  const results = page.locator("#line-service-result");
  const actions = page.locator("#service-guide-actions button");
  const reads = [];
  const writes = [];
  page.on("request",req => {
    const path = new URL(req.url()).pathname;
    if (path.includes("/after-sales/line-service/")) reads.push(path);
    if (req.method()==="POST" && /\/after-sales\/(?:claims|recover)|\/support\/order-line-tickets/.test(path)) writes.push(path);
  });
  try {
    await page.goto(origin + "/after-sales?view=service-records", {waitUntil:"domcontentloaded"});
    await signIn(page,"一");
    await page.locator("#orders").selectOption("CO-1101");
    assert.ok(await page.locator("#service-guide").isHidden());
    await page.locator("#lines").selectOption("L1");
    await page.locator("#service-guide > summary").tap();
    await page.locator("#service-guide-scope").getByText(/CO-1101 · 商品行 L1 · 炉屿燕麦脆饼/).waitFor();
    const ask = async (text,wanted) => {
      await page.locator(questions).fill(text);
      await page.locator("#service-suggest").tap();
      await status.getByText(wanted).waitFor();
    };
    const refund = "这单有一笔退回来的款，想看最后在单子上记了多少。";
    await page.route("**/after-sales/service-guide",route=>route.abort("failed"),{times:1});
    await ask(refund,/原问题已保留/);
    assert.equal(await page.locator(questions).inputValue(),refund);
    await page.locator("#service-suggest").tap();
    await status.getByText("模型识别 · 退款记录",{exact:true}).waitFor();
    assert.equal(await actions.count(),1);
    assert.deepEqual(reads,[]);
    await actions.first().tap();
    await results.getByText(/已记账退款 ¥\d+\.\d{2}/).waitFor();
    await results.getByText("支付渠道和银行的实际到账状态未核实。",{exact:true}).waitFor();
    await page.locator("#service-guide-memory").getByText("上次核对 · 退款记录",{exact:true}).waitFor();
    assert.equal(await page.locator("#opened").inputValue(),"");
    await capture(page,"service-guide-learned-mobile");

    await ask("现在有更新吗？",/沿用上次核对 · 退款记录/);
    assert.equal(reads.length,1);
    await actions.first().tap();
    await results.getByText(/已记账退款/).waitFor();
    assert.deepEqual(reads,Array(2).fill("/api/commerce/after-sales/line-service/CO-1101/L1/settlement"));
    await ask("我提交的退款申请还在排队吗，给我核对下走到哪一步了。",/模型识别 · 申请进度/);
    assert.equal(await actions.count(),1);
    await ask("包裹我没见着，快递记的收件人是谁来着？",/模型识别 · 包裹进度/);
    assert.equal(await actions.count(),1);
    await ask("看看退款到账了吗，另外核对这件商品的物流到哪了。",/按提问顺序/);
    assert.deepEqual(await actions.allTextContents(),["查看本商品行的退款","查看本商品行的包裹记录"]);
    await ask("能查下这件退了多少钱，顺手撤掉那张申请吗？",/同时包含查询和办理要求/);
    assert.equal(await actions.count(),0);
    await ask("我同事自己买的也退了，看看他拿回几块。",/与当前选择无法核对/);
    assert.equal(await actions.count(),0);
    for (const question of ["同事那张订单最后返给他几块？","能查我舍友那一笔单子退了多少吗？"]) {
      await ask(question,/请在当前账号里选定对应的订单和商品/);
      assert.equal(await actions.count(),0);
      assert.equal((await results.textContent()).trim(),"");
    }
    await ask("不查同事那张订单了，只想看我这件的退款记录。",/识别到 · 退款记录/);
    assert.deepEqual(await actions.allTextContents(),["查看本商品行的退款"]);
    await ask("如果申请通过，退回的款最后会记多少？",/你问的是之后可能退多少/);
    assert.deepEqual(await actions.allTextContents(),["去试算售后条件"]);
    await actions.first().tap();
    assert.ok(await page.locator("#kind").evaluate(el=>document.activeElement===el));
    assert.equal(await page.locator("#opened").inputValue(),"");
    assert.equal(reads.length,2);
    await ask("周末天气会放晴吗？",/无法确定你想查什么/);
    assert.equal(await actions.count(),4);
    await page.locator("#lines").selectOption("L2");
    assert.equal(await page.locator(questions).inputValue(),"");
    await page.locator("#service-guide > summary").tap();
    await page.locator("#service-guide-scope").getByText(/商品行 L2 · 闻滩晾衣翼架/).waitFor();
    await ask("现在有更新吗？",/无法确定你想查什么/);
    assert.equal(await reads.length,2);
    assert.deepEqual(writes,[]);
    await noOverflow(page);
  } finally { await page.close(); }
}

async function verifyMultiServiceCards(browser, width = 390) {
  const page = await open(browser,width,"reduce");
  const guide = page.locator("#service-guide");
  const cards = guide.locator(".service-task");
  const status = guide.locator("#service-guide-status");
  const reads = [];
  const quotes = [];
  const writes = [];
  page.on("request",req => {
    const path = new URL(req.url()).pathname;
    if (path.includes("/after-sales/line-service/")) reads.push(path.split("/line-service/").at(-1));
    if (path.endsWith("/after-sales/quote")) quotes.push(req.postDataJSON());
    if (req.method()==="POST" && /\/after-sales\/(?:claims|recover)|\/support\/order-line-tickets/.test(path)) writes.push(path);
  });
  try {
    await page.goto(origin + "/after-sales?view=service-records", {waitUntil:"domcontentloaded"});
    await signIn(page,"一");
    await page.locator("#orders").selectOption("CO-1101");
    await page.locator("#lines").selectOption("L1");
    await guide.locator(":scope > summary").click();
    const ask = async (text,wanted) => {
      await guide.locator("#service-question").fill(text);
      await guide.locator("#service-suggest").click();
      await status.getByText(wanted).waitFor();
    };
    await ask("请查新件快递哪一票以及仓库验件有没有回话",/模型按提问顺序拆出 2 项查询/);
    assert.deepEqual(await cards.locator("h3").allTextContents(),["换发包裹","申请进度"]);
    assert.deepEqual(await cards.locator(".service-task-scope").allTextContents(),Array(2).fill("CO-1101 · 商品行 L1"));
    assert.deepEqual(reads,[]);
    await cards.nth(1).getByRole("button",{name:"查看本商品行的申请进度"}).click();
    await cards.nth(1).getByText("已查询",{exact:true}).waitFor();
    const firstPath = "**/after-sales/line-service/CO-1101/L1/parcel";
    await page.route(firstPath,route=>route.abort("failed"),{times:1});
    await cards.first().getByRole("button",{name:"查看换发运单"}).click();
    await cards.first().getByText("读取失败",{exact:true}).waitFor();
    assert.ok(await cards.nth(1).locator(".service-task-answer").isVisible());
    await cards.first().getByRole("button",{name:"重试此项"}).press("Enter");
    const absent = cards.first().getByText("本商品行暂无换发运单记录。",{exact:true});
    await absent.waitFor();
    assert.equal(await cards.first().getByText(/DEMO-O1101-1/).count(),0);
    if (screenshots && width===390) {
      await guide.screenshot({path:join(screenshots,"service-neural-split.png"),animations:"disabled"});
    }
    assert.deepEqual(reads,["CO-1101/L1/claim","CO-1101/L1/parcel","CO-1101/L1/parcel"]);
    await page.route(firstPath,route=>route.abort("failed"),{times:1});
    await cards.first().getByRole("button",{name:"重新查询"}).click();
    await cards.first().getByText(/刷新失败 · 保留上次结果/).waitFor();
    assert.ok(await absent.isVisible());
    await ask("刚才那项呢？",/上一组有多项查询/);
    assert.equal(await cards.count(),2);
    assert.ok(await absent.isVisible());
    await ask("上面第二项现在有更新吗？",/续问第 2 项 · 申请进度/);
    assert.equal(await cards.nth(1).getAttribute("data-follow-up"),"");
    assert.ok(await cards.nth(1).getByRole("button",{name:"重新查询"}).evaluate(node=>node===document.activeElement));
    assert.ok(await absent.isVisible());
    await ask("刚才的换发运单呢？",/续问第 1 项 · 换发包裹/);
    assert.ok(await absent.isVisible());
    await ask("第四项呢？",/上一组共有 2 项查询/);
    assert.equal(reads.length,4);

    await ask("查 CO-1101 L2 的退换条件、CO-1103 L1 的申请进度、CO-1105 L2 的退款流水",/列出 3 项查询/);
    assert.deepEqual(await cards.locator(".service-task-scope").allTextContents(),
      ["CO-1101 · 商品行 L2","CO-1103 · 商品行 L1","CO-1105 · 商品行 L2"]);
    assert.equal(reads.length,4);
    await cards.last().getByRole("button",{name:"查看本商品行的退款"}).click();
    await cards.last().getByText(/CO-1105 · 商品行 L2 · 已记账退款/).waitFor();
    const mainQuote = await page.locator("#opened").inputValue();
    await cards.first().getByRole("button",{name:"核对退换条件"}).click();
    await cards.first().getByText("已打开试算",{exact:true}).waitFor();
    const opened=cards.first().getByLabel("拆封情况",{exact:true});
    const estimate=cards.first().getByRole("button",{name:"试算该商品"});
    const outcome=cards.first().locator(".quote-outcome");
    await opened.selectOption("false");
    await estimate.click();
    await outcome.getByText(/CO-1101.*商品行 L2/).waitFor();
    assert.ok(await outcome.getByText("当前可提交申请。",{exact:true}).isVisible());
    assert.ok(await outcome.locator(".quote-outcome-amount").getByText("¥119.00",{exact:true}).isVisible());
    assert.ok(await outcome.getByText("数量上限",{exact:true}).isVisible());
    assert.ok(await outcome.getByText(/妥投记录核算 1 架/).isVisible());
    if (screenshots && width===390) {
      await outcome.screenshot({path:join(screenshots,"return-quote-mobile.png"),animations:"disabled"});
    }
    assert.equal(await page.locator("#orders").inputValue(),"CO-1101");
    assert.equal(await page.locator("#lines").inputValue(),"L1");
    assert.equal(await page.locator("#opened").inputValue(),mainQuote);
    assert.ok(quotes.slice(-3).every(quote=>quote.order_id==="CO-1101" && quote.line_id==="L2"));
    assert.ok(await cards.last().getByText(/CO-1105 · 商品行 L2 · 已记账退款/).isVisible());
    let releaseQuote;
    const holdQuote=new Promise(resolve=>{releaseQuote=resolve;});
    await page.route("**/after-sales/quote",async route=>{
      await holdQuote;
      await route.abort("failed").catch(()=>{});
    },{times:1});
    await estimate.click();
    const quoteResult=cards.first().locator(".service-quote-result");
    await quoteResult.getByText("正在试算…",{exact:true}).waitFor();
    try {
      await opened.selectOption("true");
      assert.equal(await quoteResult.textContent(),"");
    } finally {releaseQuote();}
    await page.waitForFunction(()=>document.querySelector(".service-quote-submit")?.disabled===false);
    assert.equal(await quoteResult.textContent(),"");
    assert.ok(await cards.last().getByText(/CO-1105 · 商品行 L2 · 已记账退款/).isVisible());
    await estimate.click();
    await outcome.getByText("当前无法提交申请。",{exact:true}).waitFor();
    assert.equal(await outcome.locator(".quote-outcome-amount").count(),0);
    assert.ok(await outcome.getByText("已拆封",{exact:true}).isVisible());
    assert.deepEqual(writes,[]);
    await noOverflow(page);
    if (screenshots && width===390) {
      await cards.first().locator("..").screenshot({path:join(screenshots,"service-multiple-cards.png"),animations:"disabled"});
    }
    await ask("查 CO-1101 L1 的退款金额和 CO-1103 L2 的退款金额",/列出 2 项查询/);
    const beforeFollowUp = reads.length;
    await ask("刚才的退款呢？",/上一组有多项符合/);
    assert.equal(await guide.locator(".service-task[data-follow-up]").count(),0);
    await ask("最后一项重查一下",/续问第 2 项 · 退款记录/);
    assert.equal(reads.length,beforeFollowUp);
    assert.deepEqual(await cards.locator(".service-task-scope").allTextContents(),["CO-1101 · 商品行 L1","CO-1103 · 商品行 L2"]);
    await cards.last().getByRole("button",{name:"查看本商品行的退款"}).click();
    await cards.last().getByText(/CO-1103 · 商品行 L2 · 已记账退款/).waitFor();
    await status.getByText(/续问第 2 项 · 退款记录 · 已查询/).waitFor();
    assert.equal(reads.at(-1),"CO-1103/L2/settlement");
    if (screenshots && width===390) {
      await guide.screenshot({path:join(screenshots,"service-follow-up.png"),animations:"disabled"});
    }

    const revision = "先别查运单，麻烦显示这次退件售后申请的最终批示。";
    await page.route("**/after-sales/service-guide",route=>route.abort("failed"),{times:1});
    await ask(revision,/原问题已保留/);
    assert.equal(await cards.count(),2);
    assert.ok(await cards.last().getByText(/CO-1103 · 商品行 L2 · 已记账退款/).isVisible());
    await guide.locator("#service-suggest").click();
    await status.getByText("模型识别已改口 · 申请进度",{exact:true}).waitFor();
    assert.equal(await cards.count(),0);
    assert.equal(await guide.locator("#service-guide-actions button").count(),1);
    assert.equal(reads.length,beforeFollowUp+1);
    if (screenshots && width===390) {
      await guide.screenshot({path:join(screenshots,"service-model-correction.png"),animations:"disabled"});
    }
    await ask("查一下这件的退款金额和包裹到哪了",/列出 2 项查询/);
    await page.locator("#lines").selectOption("L2");
    assert.equal(await cards.count(),0);
    assert.equal(await guide.locator("#service-question").inputValue(),"");
    await guide.locator(":scope > summary").click();
    await ask("刚才那项呢？",/还无法确定你想查什么/);
    await ask("查 CO-1101 L1 的退款金额和 CO-1102 L2 的退款金额",/与当前选择无法核对/);
    assert.equal(await guide.locator("#service-guide-actions button").count(),0);
    await ask("查一下这件的退款金额和包裹到哪了",/列出 2 项查询/);
    await page.locator("#disconnect").click();
    assert.equal(await cards.count(),0);
    assert.equal(await guide.locator("#service-question").inputValue(),"");
    assert.deepEqual(writes,[]);
  } finally { await page.close(); }
}

async function verifyComparisonContinuity(browser) {
  const page = await open(browser,390,"reduce");
  const browsing = origin + "/?dept=family&view=list";
  try {
    await page.goto(browsing);
    const compare = page.locator(".quick-compare");
    await compare.nth(3).waitFor();
    const ids = await compare.evaluateAll(controls => controls.slice(0,4).map(button=>button.dataset.sku));
    await compare.nth(0).tap();
    await compare.nth(1).tap();
    await page.locator("#open-bench-compare").tap();
    await page.locator("#compare-count").getByText("已选 2 / 3 个规格").waitFor();
    await page.locator("#differences-only").check();
    await page.locator(".comparison-product h3 a").first().tap();
    await page.locator("#selected-title").waitFor();
    const detail = new URL(page.url());
    assert.equal(detail.searchParams.get("dept"),"family");
    assert.equal(detail.searchParams.get("view"),"list");
    assert.equal(detail.hash,skuPath(ids[0]).slice(1));
    await page.locator("#return-to-compare").tap();
    await page.locator("#compare-count").getByText("已选 2 / 3 个规格").waitFor();
    assert.deepEqual(new URL(page.url()).searchParams.getAll("sku"),ids.slice(0,2));
    assert.ok(await page.locator("#differences-only").isChecked());
    await page.locator("#compare-return").tap();
    await compare.nth(0).waitFor();
    assert.equal(page.url(),browsing);
    assert.equal(await compare.nth(1).getAttribute("aria-pressed"),"true");
    await compare.nth(2).tap();
    await page.locator("#store-list .store-item").nth(3).tap();
    await page.locator("#quantity-plus").tap();
    await page.locator("#compare-selected").tap();
    await page.locator("#compare-count").getByText("已选 3 / 3 个规格").waitFor();
    assert.deepEqual(new URL(page.url()).searchParams.getAll("sku"),ids.slice(0,3));
    const add = page.locator("#append-compare-candidate");
    assert.ok(await add.isDisabled());
    await capture(page,"comparison-pending-mobile");
    await page.locator(".comparison-product .quiet-remove").first().tap();
    await add.tap();
    assert.deepEqual(new URL(page.url()).searchParams.getAll("sku"),ids.slice(1,4));
    await page.locator("#compare-return").tap();
    await page.locator("#selected-title").waitFor();
    assert.equal(new URL(page.url()).hash,skuPath(ids[3]).slice(1) + "?quantity=2");
    assert.equal(await page.locator("#product-quantity").inputValue(),"2");
    assert.match(await page.locator("#bench-count").getAttribute("aria-label"),/已选 3 个规格/);
    await noOverflow(page);
  } finally { await page.close(); }
}
async function verifyComparisonConsultReturn(browser,width=390) {
  const page=await open(browser,width,"reduce");
  const catalogue=origin+"/?"+new URLSearchParams({q:"素原骑行包"});
  const consult=page.getByRole("region",{name:"商品咨询"});
  const input=consult.getByRole("textbox",{name:"按问题找资料"});
  const record=consult.locator("#consult-question-record");
  const returnLink=page.locator("#compare-return");
  const original="贴在背上到包最鼓的前边隔多远？";
  const unsent="这一行还没有发出";
  const activate=control=>width<700 ? control.tap() : control.click();
  const ask=async text=>{
    const pending=page.waitForResponse(response=>new URL(response.url()).pathname==="/api/store/consult");
    await input.fill(text);
    await input.press("Enter");
    const response=await pending;
    assert.equal(response.status(),200);
    return [response.request().postDataJSON(),await response.json()];
  };
  try {
    await page.goto(catalogue);
    const card=page.locator('#store-list a[data-product]').filter({hasText:"素原骑行包 K9"}).first();
    await activate(card);
    await page.locator("#selected-title").getByText("素原骑行包 K9",{exact:true}).waitFor();
    assert.equal(new URL(page.url()).hash,skuPath("SIM-BAG-1").slice(1));
    await activate(page.locator("#quantity-plus"));
    const scope=page.url();
    const [,recommendation]=await ask(original);
    assert.equal(recommendation.recommendation?.fields[0],"包深");
    await activate(consult.locator(".consult-suggestions").getByRole("button",{name:"包深",exact:true}));
    await consult.locator(".proof-value").getByText("190 毫米",{exact:true}).waitFor();
    await input.fill(unsent);
    await activate(page.locator("#compare-selected"));
    await returnLink.waitFor();
    const anchor=await page.evaluate(()=>sessionStorage.getItem("shopfaq:compare-return:v1"));
    assert.ok(anchor && !anchor.includes(original) && !anchor.includes(unsent));
    await activate(returnLink);
    await record.getByText("上次核对",{exact:true}).waitFor();
    await record.getByText("包深",{exact:true}).waitFor();
    assert.equal(page.url(),scope);
    assert.equal(await page.locator("#product-quantity").inputValue(),"2");
    assert.equal(await input.inputValue(),"");
    assert.equal(await page.evaluate(()=>sessionStorage.getItem("shopfaq:compare-return:v1")),null);
    const [request,continued]=await ask("刚才那项呢？");
    assert.equal(request.sku,"SIM-BAG-1");
    assert.equal(request.quantity,2);
    assert.deepEqual(request.confirmation,{field:"包深",source:null,after:0});
    assert.deepEqual(request.history,[]);
    assert.deepEqual(continued.recommendation,{basis:"history",fields:["包深"]});
    await activate(consult.locator(".consult-suggestions").getByRole("button",{name:"包深",exact:true}));
    await consult.locator(".proof-value").getByText("190 毫米",{exact:true}).waitFor();

    const [,options]=await ask("扩容版和收拢版分别多少钱？");
    assert.deepEqual(options.offer_compare,["SIM-BAG-1","SIM-BAG-2"]);
    await activate(consult.getByRole("link",{name:"对比这两个规格"}));
    await returnLink.waitFor();
    await activate(returnLink);
    await page.waitForFunction(()=>document.activeElement?.id==="consult-title");
    assert.equal(page.url(),scope);
    assert.ok(await page.locator("#consult-title").evaluate(heading=>{
      const rect=heading.getBoundingClientRect();
      return rect.top>=0 && rect.bottom<=innerHeight;
    }));
    await activate(page.locator(".product-breadcrumb .back-link"));
    await card.waitFor();
    assert.equal(page.url(),catalogue);
    const product=await card.getAttribute("data-product");
    await page.waitForFunction(id=>document.activeElement?.dataset.product===id,product);
    await noOverflow(page);
  } finally { await page.close(); }
}

async function verifyComparisonBench(browser) {
  const page = await browser.newPage({viewport:{width:320,height:720},hasTouch:true,reducedMotion:"reduce"});
  const source = origin + "/?dept=family&view=list&page=2";
  const focusIs = selector => page.waitForFunction(value => document.activeElement?.matches(value),selector);
  try {
    await page.goto(source);
    const cards = page.locator(".quick-compare");
    const picks = [4,6,8];
    for (const index of picks) await cards.nth(index).press("Enter");
    const count = page.locator("#bench-count");
    await count.press("Enter");
    const bench = page.locator("#compare-bench");
    const remove = bench.locator("li button");
    assert.equal(await bench.locator("li img").count(),3);
    assert.ok(await bench.evaluate(panel => panel.getBoundingClientRect().height < innerHeight / 2));
    const sku = await remove.nth(2).getAttribute("data-sku");
    await remove.nth(1).press("Enter");
    await focusIs('#bench-items button[data-sku="' + sku + '"]');
    const last = cards.nth(picks.at(-1));
    const top = await last.evaluate(element => element.getBoundingClientRect().top);
    await page.locator("#open-bench-compare").press("Enter");
    await page.locator("#compare-count").getByText("已选 2 / 3 个规格").waitFor();
    await page.reload();
    const back = page.locator("#compare-return");
    await back.waitFor();
    await back.press("Enter");
    await focusIs('.quick-compare[data-sku="' + sku + '"]');
    assert.equal(page.url(),source);
    assert.ok(Math.abs(await last.evaluate(el => el.getBoundingClientRect().top) - top) < 3);
    await page.locator("#open-bench-compare").press("Enter");
    await page.locator("#compare-count").getByText("已选 2 / 3 个规格").waitFor();
    await page.goBack();
    await focusIs('.quick-compare[data-sku="' + sku + '"]');
    await count.press("Enter");
    await remove.first().press("Enter");
    await focusIs('#bench-items button[data-sku="' + sku + '"]');
    await remove.first().press("Enter");
    await bench.waitFor({state:"hidden"});
    await focusIs('.quick-compare[data-sku="' + sku + '"]');
    assert.equal(await page.locator("#bench-feedback").textContent(),"已移出对比清单。");
    await noOverflow(page);

    const variants = ["RETAIL-ruffwear-45805703135315","RETAIL-ruffwear-45805703102547","RETAIL-ruffwear-45805702938707"];
    await page.route(url => url.origin !== origin,route => route.abort());
    await page.evaluate(ids => sessionStorage.setItem("shopfaq:compare-bench:v1",JSON.stringify(ids)),variants);
    await page.goto(origin + "/?dept=pets",{waitUntil:"domcontentloaded"});
    await count.waitFor();
    await count.press("Enter");
    await page.waitForFunction(() => {
      const art=document.querySelectorAll("#bench-items img");
      return art.length === 1 && art[0].complete && art[0].naturalWidth > 0;
    });
    assert.deepEqual(await remove.evaluateAll(buttons => buttons.map(button => button.dataset.sku)),variants);
    await remove.first().press("Enter");
    await focusIs('#bench-items button[data-sku="' + variants[1] + '"]');
    await bench.locator("li").first().locator("img").waitFor();
  } finally { await page.close(); }
}
async function verifyCatalogueResume(browser,products) {
  const page = await open(browser,390,"reduce");
  const entry = origin + "/?dept=family&view=list&page=2";
  try {
    await page.goto(entry);
    const cards = page.locator("#store-list .store-item");
    const link = cards.nth(7);
    await link.waitFor();
    const productId = await link.getAttribute("data-product");
    const item = products.find(product => product.id === productId);
    const variant = item.variants.find(line => line.stock > 0) || item.variants[0];
    const updated = Math.max(1,variant.stock + 1);
    const original = await link.elementHandle();
    await link.evaluate(el => el.scrollIntoView({block:"center"}));
    const top = await link.evaluate(el => el.getBoundingClientRect().top);
    await page.route("**/api/store/availability",route => route.fulfill({status:200,json:{stock:{[variant.id]:updated}}}),{times:1});
    await link.tap();
    await page.locator("#selected-title").waitFor();
    await page.waitForFunction(el => !el.isConnected,original);
    if (updated >= 2) await page.locator("#quantity-plus").tap();
    await page.reload();
    await page.locator("#selected-title").waitFor();
    await page.getByRole("link",{name:/返回商品目录/}).tap();
    const resumed = page.locator('#store-list .store-item[data-product="' + productId + '"]');
    const atOriginalCard = element => document.activeElement === element &&
      Math.abs(element.getBoundingClientRect().top - Number(element.dataset.testTop)) < 3;
    await resumed.evaluate((element,value) => { element.dataset.testTop = String(value); },top);
    await page.waitForFunction(atOriginalCard,await resumed.elementHandle());
    assert.equal(page.url(),entry);
    assert.ok(await cards.evaluateAll(links => links.every(link =>
      link.querySelector(".media").getBoundingClientRect().right <= link.querySelector(".item-copy").getBoundingClientRect().left + 1)));
    await capture(page,"catalogue-resumed-mobile");
    await resumed.tap();
    await page.locator("#selected-title").waitFor();
    await page.goBack();
    await resumed.waitFor();
    await page.waitForFunction(element => document.activeElement === element,await resumed.elementHandle());
    await resumed.tap();
    const related = page.locator("#related-list a").first();
    const destination = await page.locator("#browse-related").getAttribute("href");
    assert.equal(new URL(destination,origin).href,await page.locator("#product-category-link").evaluate(el=>el.href));
    assert.deepEqual(Object.fromEntries(new URL(destination,origin).searchParams),
      {dept:"family",category:item.category,view:"list"});
    const relatedHref = await related.getAttribute("href");
    const sibling = products.find(product => skuPath(product.id).slice(1) === relatedHref);
    const prices = sibling.variants.filter(sku => sku.stock > 0 && Number.isInteger(sku.price_cents)).map(sku=>sku.price_cents);
    assert.equal(await related.locator(".item-price").getAttribute("data-cents"),String(Math.min(...prices)));
    assert.equal((await related.locator(".item-price").textContent()).endsWith("起"),new Set(prices).size > 1);
    await page.locator("#browse-related").tap();
    await page.locator("#leaf-navigation").waitFor();
    assert.equal(await page.locator("#store-category").inputValue(),item.category);
    assert.equal(await page.locator("#store-list").getAttribute("data-view"),"list");
    await page.goBack();
    await page.locator("#selected-title").waitFor();
    const firstTitle = await page.locator("#selected-title").textContent();
    await related.tap();
    await page.waitForFunction(title => document.querySelector("#selected-title").textContent !== title,firstTitle);
    await page.reload();
    await page.locator("#selected-title").waitFor();
    await page.getByRole("link",{name:/返回商品目录/}).tap();
    await resumed.waitFor();
    await page.waitForFunction(element => document.activeElement === element,await resumed.elementHandle());
    assert.equal(page.url(),entry);
    await noOverflow(page);
  } finally { await page.close(); }
}
async function verifyBasketThumbnailRoles(browser) {
  const page = await open(browser,390,"reduce");
  const ids = ["RETAIL-ruffwear-45805703135315","RETAIL-ruffwear-45805703102547",
    "RETAIL-ruffwear-45805703004243","RETAIL-ruffwear-45805702938707"];
  try {
    await page.addInitScript(offers => {
      localStorage.setItem("shopfaq:shopping:v1",JSON.stringify({favorites:[],saved:offers.map(id=>({id,count:1}))}));
    },ids);
    await page.route(url=>url.origin!==origin,route=>route.abort());
    await page.goto(origin,{waitUntil:"domcontentloaded"});
    await page.locator("#open-selection").tap();
    const rows=page.locator("#saved-items .saved-row");
    await rows.nth(3).waitFor();
    assert.deepEqual(await rows.locator("select").evaluateAll(selects=>selects.map(select=>select.value)),ids);
    assert.equal(await rows.locator(".visual-select-preview img").count(),0);
    await page.waitForFunction(()=>document.querySelectorAll("#saved-items .basket-photo:not([hidden])").length===1);
    await rows.first().locator(".basket-remove").tap();
    assert.equal(await rows.count(),3);
    assert.equal(await rows.first().getAttribute("data-line"),ids[1]);
    assert.ok(await rows.first().locator(".basket-photo").isVisible());
    assert.equal(await rows.locator("input[type=number]").count(),3);
  } finally { await page.close(); }
}
async function verifyCheckoutRecovery(browser,products) {
  const product = products.find(item => item.id === "RETAIL-mushie-8082166218994");
  const variant = product.variants.find(item => item.stock > 0);
  const page = await open(browser,390,"reduce");
  const source = origin + "/?dept=family&view=list" + skuPath(variant.id).slice(1);
  try {
    await page.goto(source);
    await page.locator("#save-selection").tap();
    await page.locator("#open-selection").tap();
    await page.locator("#begin-checkout").tap();
    await page.route("**/api/store/demo-orders/quote",route => route.fulfill({status:503,
      json:{error:"暂时无法核对订单。"}}),{times:1});
    await signIn(page,"一");
    await page.locator("#checkout-status").getByText("暂时无法核对订单。",{exact:true}).waitFor();
    assert.ok(await page.locator("#submit-demo-order").isDisabled());
    await capture(page,"checkout-retry");
    await page.locator("#retry-checkout-quote").tap();
    await page.locator("#checkout-lines").getByText(product.name,{exact:true}).waitFor();
    await page.locator("#checkout-return").tap();
    await page.locator("#saved-dialog").waitFor();
    assert.equal(page.url(),source);
    assert.equal(await page.locator("#saved-items .saved-row").count(),1);
    await page.locator("#begin-checkout").tap();
    await signIn(page,"一");
    await page.locator("#checkout-lines").getByText(product.name,{exact:true}).waitFor();
    await page.route("**/api/store/demo-orders",async route => {
      if (route.request().method() !== "POST") return route.continue();
      const response = await route.fetch();
      assert.ok(response.ok());
      await route.abort("failed");
    });
    await page.locator("#submit-demo-order").tap();
    await page.locator("#shop-orders-status").getByText(/订单已提交/).waitFor();
    const id = (await page.locator("#shop-orders-status").textContent()).match(/MO-[0-9A-F]+/)[0];
    await page.locator("#order-query").fill("找不到的订单编号");
    const receipt = page.locator("#open-submitted-order");
    await capture(page,"checkout-receipt");
    await receipt.tap();
    const panel = page.locator("#demo-order-detail");
    await panel.getByText(id,{exact:true}).waitFor();
    await capture(page,"submitted-order-detail");
    await page.locator("#close-demo-detail").tap();
    assert.ok(await receipt.evaluate(button => button === document.activeElement));
    await noOverflow(page);
  } finally {
    await page.close();
  }
}
async function verifyBasketEditing(browser,products) {
  const product = products.find(item => item.id === "RETAIL-taylorstitch-7759504572493");
  const [old,duplicate,target,unavailable] = product.variants.filter(sku => sku.stock >= 4);
  const page = await open(browser,320,"reduce");
  try {
    await page.addInitScript(initial => {
      if (!localStorage.getItem("shopfaq:shopping:v1")) localStorage.setItem("shopfaq:shopping:v1",JSON.stringify(initial));
    },{favorites:[],saved:[{id:old.id,count:2},{id:duplicate.id,count:1}]});
    await page.goto(origin + skuPath(old.id));
    const openBasket = page.locator("#open-selection");
    const bulk = page.locator("#saved-select-all");
    const row = id => page.locator(`#saved-items [data-line="${id}"]`);
    const first = row(old.id), other = row(duplicate.id);
    const checkout = page.locator("#begin-checkout");
    await openBasket.tap();
    await checkout.waitFor();
    await first.locator("[data-checkout]").uncheck();
    assert.equal(await bulk.evaluate(input => input.indeterminate),true);
    await page.locator("#close-saved").tap();
    await page.reload();
    await openBasket.tap();
    assert.equal(await first.locator("[data-checkout]").isChecked(),false);
    assert.equal(await other.locator("[data-checkout]").isChecked(),true);
    await first.locator('[data-quantity="plus"]').press("Enter");
    assert.equal(await first.locator('input[type="number"]').inputValue(),"3");
    assert.match(await first.locator(".basket-line-total").textContent(),new RegExp(String(3 * old.price_cents / 100)));
    assert.match(await page.locator(".basket-total").textContent(),/已选 1 件/);

    const picker = page.locator("#image-choices");
    const option = id => picker.locator(`button[data-value="${id}"]`);
    await first.locator("[data-variant]").press("Enter");
    await picker.waitFor();
    assert.ok(await option(duplicate.id).isDisabled());
    assert.match(await option(duplicate.id).textContent(),/已在清单/);
    assert.ok(await option(target.id).isEnabled());
    await option(target.id).tap();
    const updated = row(target.id);
    await updated.waitFor();
    assert.equal(await first.count(),0);
    assert.equal(await updated.locator('input[type="number"]').inputValue(),"3");
    assert.equal(await updated.locator("[data-checkout]").isChecked(),false);

    await checkout.waitFor({state:"visible"});
    await page.waitForFunction(() => !document.querySelector("#begin-checkout").disabled);
    await page.route("**/api/store/availability",route => route.fulfill({status:200,json:{stock:{[unavailable.id]:1}}}),{times:1});
    await updated.locator("[data-variant]").press("Enter");
    await option(unavailable.id).tap();
    await page.locator("#saved-checkout-error").getByText(/新规格库存不足/).waitFor();
    assert.equal(await row(unavailable.id).count(),0);
    assert.equal(await updated.locator('[data-variant]').inputValue(),target.id);

    await bulk.check();
    assert.equal(await updated.locator("[data-checkout]").isChecked(),true);
    assert.match(await page.locator(".basket-total").textContent(),/已选 4 件/);
    await bulk.uncheck();
    assert.ok(await checkout.isDisabled());
    await other.locator("[data-checkout]").check();
    await checkout.tap();
    await page.waitForURL("**/after-sales?checkout=1");
    const draft = await page.evaluate(() => JSON.parse(sessionStorage.getItem("shopfaq:checkout:v1")));
    assert.deepEqual(draft.lines,[{sku:duplicate.id,quantity:1}]);
    await page.locator("#checkout-status").getByText("登录后可核对价格、库存和收货点。",{exact:true}).waitFor();
    assert.ok(await page.locator("#submit-demo-order").isHidden());
    await page.locator("#checkout-return").tap();
    await updated.waitFor();
    assert.equal(await updated.locator("[data-checkout]").isChecked(),false);
    await noOverflow(page);
  } finally { await page.close(); }
}
async function verifyWardrobeAndZoom(browser,products) {
  const shirt = products.find(item => item.id === "RETAIL-duckworth-4330296279100");
  const listed = "#store-list [data-product=\"" + shirt.id + "\"]";
  for (const [width,motion] of [[1440,"no-preference"],[390,"reduce"]]) {
    const page = await open(browser,width,motion);
    try {
      await page.route("https://**/*",route => route.abort());
      await page.goto(origin + "/?dept=wear");
      await page.locator('#market-backdrop img[src="/store-wardrobe-window.webp"]').waitFor();
      await page.waitForFunction(() => document.querySelector(".wardrobe-blue img").naturalWidth > 0 &&
        document.querySelector(".wardrobe-dress img").naturalWidth / document.querySelector(".wardrobe-dress img").naturalHeight > .60);
      if (motion === "reduce") {
        const mounts = await page.evaluate(() => {
          const backdrop = document.querySelector("#market-backdrop");
          const art = backdrop.querySelector("img").getBoundingClientRect();
          const rail = {x:art.left + art.width * .50,y:art.top + art.height * 119 / 571};
          const hooks = [...document.querySelectorAll(".wardrobe-garment")].map(garment => {
            const bounds = garment.getBoundingClientRect();
            const [x,y] = getComputedStyle(garment).transformOrigin.split(" ").map(parseFloat);
            return {x:bounds.left + x,y:bounds.top + y};
          });
          const dress=document.querySelector(".wardrobe-dress").getBoundingClientRect();
          const shirt=document.querySelector(".wardrobe-blue").getBoundingClientRect();
          return {rail,hooks,dress:dress.toJSON(),shirt:shirt.toJSON(),artEnd:backdrop.getBoundingClientRect().bottom,
            controlsStart:document.querySelector(".market-actions").getBoundingClientRect().top};
        });
        assert.equal(mounts.hooks.length,5);
        assert.ok(mounts.hooks.every(hook => hook.x > mounts.rail.x && Math.abs(hook.y - mounts.rail.y) < 1),
          JSON.stringify(mounts));
        assert.ok(mounts.controlsStart >= mounts.artEnd - 1);
        assert.ok(mounts.dress.height >= mounts.shirt.height * 1.60);
        assert.ok(mounts.dress.bottom - mounts.shirt.bottom > 40 && mounts.dress.bottom <= mounts.artEnd+1);
        await page.evaluate(() => { document.documentElement.style.fontSize="200%"; });
        assert.ok(await page.locator("#store-trail").evaluate(trail =>
          trail.getBoundingClientRect().top >= document.querySelector("#market-backdrop").getBoundingClientRect().bottom));
        await noOverflow(page);
        await page.evaluate(() => { document.documentElement.style.removeProperty("font-size"); });
      }
      await noOverflow(page);
      assert.equal(await page.getByText("逛衬衫",{exact:true}).count(),0);
      await page.locator("#open-directory").click();
      await page.locator("#directory-query").fill("男装衬衫");
      await page.locator('#category-directory [data-category="男装衬衫"]:visible').click();
      assert.equal(new URL(page.url()).searchParams.get("category"),"男装衬衫");
      await page.locator(listed).click();
      await page.locator("#selected-title").getByText(shirt.name,{exact:true}).waitFor();
      await page.locator("#product-key-facts").getByText(/100% 美利奴羊毛/).waitFor();
      const openPhoto = page.getByRole("button",{name:"查看大图"});
      await openPhoto.click();
      const frame = page.locator("#product-photo-large");
      const image = frame.locator("img");
      const transform = () => image.evaluate(photo => photo.style.transform);
      const toggle = page.getByRole("button",{name:"放大细节"});
      await toggle.click();
      const centered = await transform();
      assert.match(centered,/scale\(2\)/);
      assert.match(await image.getAttribute("src"),/\/catalogue-details\//);
      if (motion === "reduce") {
        assert.equal(await image.evaluate(photo => getComputedStyle(photo).transitionDuration),"0s");
        const bounds = await frame.boundingBox();
        const touch = await page.context().newCDPSession(page);
        const x = Math.round(bounds.x + bounds.width / 2);
        const y = Math.round(bounds.y + bounds.height / 2);
        await touch.send("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[{x,y}]});
        await touch.send("Input.dispatchTouchEvent",{type:"touchMove",touchPoints:[{x,y:y-100}]});
        await touch.send("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
      } else {
        const bounds = await frame.boundingBox();
        const x = bounds.x + bounds.width / 2;
        const y = bounds.y + bounds.height / 2;
        await page.mouse.move(x,y);
        await page.mouse.down();
        await page.mouse.move(x,y-100,{steps:5});
        await page.mouse.up();
      }
      assert.notEqual(await transform(),centered);
      await page.getByRole("button",{name:"还原大小"}).click();
      await toggle.focus();
      await toggle.press("Enter");
      await frame.focus();
      await frame.press("ArrowDown");
      assert.notEqual(await transform(),centered);
      await page.keyboard.press("Escape");
      await page.locator("#product-photo-dialog").waitFor({state:"hidden"});
      await openPhoto.click();
      await toggle.waitFor();
      assert.equal(await toggle.getAttribute("aria-pressed"),"false");
    } finally {
      await page.close();
    }
  }
}
async function verifyAmbientShowroom(browser) {
  for (const width of [1440,320]) {
    const page = await open(browser,width);
    try {
      const homePhotos = new Set(["/store-mist-desk.webp","/store-mist-tea.webp","/store-mist-shelf.webp"]);
      const requested = [];
      if (width === 320) {
        await page.addInitScript(() => {
          // Deliver hidden and visible states together, as can happen while the category header opens.
          const NativeObserver = window.IntersectionObserver;
          window.IntersectionObserver = class extends NativeObserver {
            constructor(callback, options) {
              super((entries, observer) => {
                const last = entries.at(-1);
                if (last?.target.id === "market-wardrobe" && last.isIntersecting) {
                  callback([{target:last.target,isIntersecting:false}, ...entries], observer);
                } else callback(entries, observer);
              }, options);
            }
          };
        });
      }
      page.on("request",request => {
        const path = new URL(request.url()).pathname;
        if (homePhotos.has(path)) requested.push(path);
      });
      await page.goto(origin + "/?dept=wear",{waitUntil:"domcontentloaded"});
      await page.locator('#market-backdrop img[src="/store-wardrobe-window.webp"]').waitFor();
      await page.waitForFunction(() => document.querySelector("#wardrobe-curtain").naturalWidth > 0);
      const layers = ".ambient-branch";
      const fabric = page.locator(".fabric-moving canvas");
      await page.waitForFunction(() => document.querySelectorAll(".fabric-moving canvas").length === 4);
      const voile = page.locator(".wardrobe-voile canvas");
      const firstFrame = await voile.evaluate(canvas => canvas.toDataURL());
      await page.waitForFunction(first => document.querySelector(".wardrobe-voile canvas").toDataURL() !== first,firstFrame);
      assert.equal(await page.locator(layers).count(),4);
      const poses = await page.locator(layers).evaluateAll(images => images.map(image => getComputedStyle(image).transform));
      await page.waitForFunction(([selector,origins]) => [...document.querySelectorAll(selector)]
        .every((image,index) => getComputedStyle(image).transform !== origins[index]),[layers,poses]);
      assert.equal(await page.locator("#ambient-toggle").count(),0);
      assert.equal(await page.locator(".wordmark").evaluate(mark => getComputedStyle(mark,"::before").content),"none");
      const firstMedia = page.locator("#store-list .store-card .media").first();
      await firstMedia.evaluate(frame => frame.scrollIntoView({block:"center",behavior:"instant"}));
      await page.waitForFunction(() => {
        const pictures = [...document.querySelectorAll("#store-list .store-card .media img")];
        return getComputedStyle(pictures[0]).animationPlayState==="running" &&
          pictures.some(picture => picture.getBoundingClientRect().top>innerHeight &&
                                    getComputedStyle(picture).animationPlayState==="paused");
      });
      await page.evaluate(()=>window.scrollBy({top:825,behavior:"instant"}));
      await page.waitForFunction(() => {
        const first = document.querySelector("#store-list .store-card .media img");
        return first.getBoundingClientRect().bottom<0 && getComputedStyle(first).animationPlayState==="paused" &&
          Boolean(document.querySelector("#store-list img[data-photo-in-view]"));
      });
      await page.evaluate(()=>window.scrollTo({top:0,behavior:"instant"}));
      await page.emulateMedia({reducedMotion:"reduce"});
      await page.waitForFunction(() => !document.querySelector(".fabric-moving"));
      assert.equal(await fabric.count(),0);
      assert.equal(await page.locator("#wardrobe-curtain").evaluate(image => getComputedStyle(image).visibility),"visible");
      assert.deepEqual(await page.locator(layers).evaluateAll(images =>
        images.map(image => getComputedStyle(image).animationName)),["none","none","none","none"]);
      await page.locator("#market-filters:not([inert])").waitFor({state:"attached"});
      if (width < 700) await page.getByRole("button",{name:"筛选商品"}).click();
      const filterControls = page.locator("#store-category,#store-brand,#store-price,#store-sort,#spec-filters summary");
      assert.deepEqual(await filterControls.evaluateAll(controls =>
        [...new Set(controls.map(control => getComputedStyle(control).borderRadius))]),["5px"]);
      const summary = page.locator("#spec-filters summary");
      await summary.press("Enter");
      await page.locator("#store-axis").waitFor();
      await page.locator("#store-axis").selectOption("颜色");
      await page.locator("#store-option").waitFor();
      assert.ok(await page.locator("#store-option option").count() > 1);
      await noOverflow(page);
      assert.ok(await page.locator(".market-strip").evaluate(strip => strip.scrollWidth <= strip.clientWidth));
      assert.deepEqual(requested,[]);
    } finally {
      await page.close();
    }
  }
}
async function verifyGalleryNavigation(browser,products) {
  const product = products.find(item => item.id === "RETAIL-gorjana-15466151903363");
  const sku = product.variants.find(line => line.stock > 0);
  const available = [...new Set([sku.image || product.image,...product.gallery])];
  const page = await open(browser,320,"reduce");
  const image = Buffer.from(await (await request("/store-thumbs/pendant-necklace.webp")).arrayBuffer());
  let releaseSlow, releaseLarge, markSlow;
  try {
    const slow = new Promise(resolve => { releaseSlow = resolve; });
    const large = new Promise(resolve => { releaseLarge = resolve; });
    const requested = new Promise(resolve => { markSlow = resolve; });
    const secondPath = new URL(available[1]).pathname;
    await page.route("https://cdn.shopify.com/**",async route => {
      const url = new URL(route.request().url());
      if (url.pathname === secondPath && url.searchParams.get("width") === "900") { markSlow(); await slow; }
      if (url.searchParams.get("width") === "1600") await large;
      await route.fulfill({status:200,contentType:"image/webp",body:image}).catch(() => {});
    });
    await page.goto(origin + skuPath(sku.id));
    const opener = page.getByRole("button",{name:"查看大图"});
    await opener.tap();
    const dialog = page.locator("#product-photo-dialog");
    const position = dialog.locator("#photo-dialog-position");
    await position.getByText(`1 / ${available.length}`,{exact:true}).waitFor();
    const picture = dialog.locator("#product-photo-large img");
    assert.ok(await picture.evaluate(photo => photo.naturalWidth > 0));
    const next = dialog.getByRole("button",{name:"下一张大图"});
    await next.tap();
    await requested;
    await dialog.locator("#photo-dialog-status").getByText(/正在加载第 2 张/).waitFor();
    await next.press("ArrowRight");
    await position.getByText(`3 / ${available.length}`,{exact:true}).waitFor();
    releaseSlow();
    releaseLarge();

    await dialog.getByRole("button",{name:"放大细节"}).tap();
    await next.tap();
    await position.getByText(`4 / ${available.length}`,{exact:true}).waitFor();
    assert.equal(await dialog.getByRole("button",{name:"放大细节"}).getAttribute("aria-pressed"),"false");
    const swipe = async element => {
      const bounds = await element.boundingBox();
      const touch = await page.context().newCDPSession(page);
      const x = Math.round(bounds.x + bounds.width * .72), y = Math.round(bounds.y + bounds.height / 2);
      await touch.send("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[{x,y}]});
      await touch.send("Input.dispatchTouchEvent",{type:"touchMove",touchPoints:[{x:x-85,y}]});
      await touch.send("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
      await touch.detach();
    };
    await swipe(dialog.locator("#product-photo-large"));
    await position.getByText(`5 / ${available.length}`,{exact:true}).waitFor();
    await page.keyboard.press("Escape");
    await dialog.waitFor({state:"hidden"});
    await page.waitForFunction(() => document.activeElement.id === "open-product-photo");
    const stage = page.locator("#product-photo");
    await stage.scrollIntoViewIfNeeded();
    await swipe(stage);
    await page.locator("#gallery-position").getByText(`6 / ${available.length}`,{exact:true}).waitFor();
    assert.equal(new URL(page.url()).hash,skuPath(sku.id).slice(1));

    await noOverflow(page);
  } finally {
    releaseSlow?.();
    releaseLarge?.();
    await page.close();
  }
  const offline = await open(browser,320,"reduce");
  try {
    await offline.route("https://cdn.shopify.com/**",route => route.abort());
    await offline.goto(origin + skuPath(sku.id));
    await offline.getByRole("button",{name:"查看大图"}).waitFor();
    await offline.locator("#photo-gallery").waitFor({state:"hidden"});
    assert.ok(await offline.locator("#photo-gallery img:not([hidden])").count() <= 1);
    await offline.getByRole("button",{name:"下一张商品图"}).tap();
    await offline.locator("#photo-caption").getByText(/该角度暂不可用/).waitFor();
    await offline.locator("#gallery-position").getByText(`2 / ${available.length}`,{exact:true}).waitFor();
  } finally {
    await offline.close();
  }
}
async function verifyReadyGalleryThumbnails(browser,products,width=390) {
  const product=products.find(item=>item.id==="RETAIL-duckworth-4330296279100");
  const sku=product.variants.find(line=>line.id==="RETAIL-duckworth-49883583873344");
  const paths=product.gallery.map(url=>product.detail_images[url]);
  const page=await open(browser,width,"reduce");
  const gallery=page.locator("#photo-gallery");
  const position=page.locator("#gallery-position");
  const ready=()=>gallery.getByRole("button").evaluateAll(buttons=>buttons.map(button=>{
    const image=button.querySelector("img");
    return [button.getAttribute("aria-label"),image?.naturalWidth>0];
  }));
  let releaseSecond,releaseThird;
  const second=new Promise(resolve=>{releaseSecond=resolve;});
  const third=new Promise(resolve=>{releaseThird=resolve;});
  try {
    for (const [index,path] of paths.entries()) {
      if (index===0) continue;
      await page.route(origin+path,async route=>{
        if (index===1 || index===2) {
          await (index===1 ? second : third);
          await route.continue().catch(()=>{});
        } else await route.abort();
      });
    }
    await page.goto(origin+skuPath(sku.id),{waitUntil:"domcontentloaded"});
    await position.getByText(/^1 \//).waitFor();
    const next=page.getByRole("button",{name:"下一张商品图"});
    await next.waitFor();
    assert.ok(await gallery.isHidden());
    assert.deepEqual(await ready(),[]);
    releaseThird();
    const thirdControl=gallery.getByRole("button",{name:"查看商品图 3",exact:true});
    await thirdControl.waitFor();
    assert.deepEqual(await ready(),[["查看商品图 1",true],["查看商品图 3",true]]);
    await thirdControl.focus();
    releaseSecond();
    await gallery.getByRole("button",{name:"查看商品图 2",exact:true}).waitFor();
    assert.deepEqual(await ready(),[["查看商品图 1",true],["查看商品图 2",true],["查看商品图 3",true]]);
    assert.ok(await thirdControl.evaluate(control=>control===document.activeElement));
    await next.press("Enter");
    await position.getByText(/^2 \//).waitFor();
    assert.equal(await gallery.getByRole("button",{name:"查看商品图 2",exact:true}).getAttribute("aria-pressed"),"true");
    await thirdControl.press("Enter");
    await position.getByText(/^3 \//).waitFor();
    if (screenshots) await page.locator(".gallery-body").screenshot({path:join(screenshots,`gallery-ready-thumbnails-${width}.png`)});
    await noOverflow(page);
  } finally {
    releaseSecond();
    releaseThird();
    await page.close();
  }
}

async function verifyGalleryVariantLoad(browser,products,width=390) {
  const product=products.find(item=>item.id==="RETAIL-duckworth-4330296279100");
  const original=product.variants.find(line=>line.id==="RETAIL-duckworth-49883583873344");
  const alternate=product.variants.find(line=>line.id==="RETAIL-duckworth-49883584037184");
  const delayedPath=product.detail_images[alternate.image];
  const page=await open(browser,width,"reduce");
  const activate=control=>width<700 ? control.tap() : control.click();
  let release;
  const gate=new Promise(resolve=>{release=resolve;});
  try {
    await page.route(origin+delayedPath,async route=>{
      await gate;
      await route.continue().catch(()=>{});
    });
    await page.goto(origin+skuPath(original.id),{waitUntil:"domcontentloaded"});
    const position=page.locator("#gallery-position");
    const loading=page.locator("#gallery-loading");
    const caption=page.locator("#photo-caption");
    const picture=page.locator("#product-photo img");
    const next=page.getByRole("button",{name:"下一张商品图"});
    const prev=page.getByRole("button",{name:"上一张商品图"});
    const opener=page.getByRole("button",{name:"查看大图"});
    await position.getByText(/^1 \//).waitFor();
    await activate(next);
    await position.getByText(/^2 \//).waitFor();
    await activate(page.locator('#variant-options button[data-axis="颜色"][data-value="Coffee"]'));
    assert.equal(new URL(page.url()).hash,skuPath(alternate.id).slice(1));
    await loading.getByText("正在加载第 1 张商品图",{exact:true}).waitFor();
    assert.ok(await position.isHidden());
    assert.ok(await opener.isHidden());
    if (screenshots) {
      await page.locator(".gallery-body").screenshot({path:join(screenshots,`gallery-variant-loading-${width}.png`)});
    }
    await caption.getByText("所选规格图暂不可用，显示商品主图",{exact:true}).waitFor({timeout:12000});
    assert.equal(await picture.evaluate(image=>new URL(image.currentSrc).pathname),product.cover);
    assert.ok(await loading.isHidden());
    await position.getByText(/^1 \//).waitFor();
    await opener.waitFor();
    release();
    await activate(next);
    await position.getByText(/^2 \//).waitFor();
    await activate(prev);
    await caption.getByText("所选规格商品图",{exact:true}).waitFor();
    assert.equal(await picture.evaluate(image=>new URL(image.currentSrc).pathname),delayedPath);
    await position.getByText(/^1 \//).waitFor();
    await noOverflow(page);
  } finally {
    release();
    await page.close();
  }
}
async function verifyImageAfterLeavingProduct(browser,products) {
  const page = await open(browser,1100,"reduce");
  const product = products.find(item => item.id === "RETAIL-duckworth-4330296279100");
  const chosen = product.variants.find(line => line.stock > 0);
  const imagePath = product.detail_images[chosen.image || product.image];
  const errors = [];
  page.on("pageerror",error => errors.push(error.stack));
  let release, captured;
  const gate = new Promise(resolve => { release = resolve; });
  const requested = new Promise(resolve => { captured = resolve; });
  try {
    await page.route(origin + imagePath, async route => {
      captured();
      await gate;
      await route.continue();
    });
    await page.goto(origin + skuPath(chosen.id),{waitUntil:"domcontentloaded"});
    await page.locator("#selected-title").getByText(product.name,{exact:true}).waitFor();
    await Promise.race([requested,wait(6000).then(() => { throw new Error("Expected a gallery image request"); })]);
    await page.getByRole("link",{name:/返回商品目录/}).click();
    await page.locator("#browse").waitFor();
    release();
    await page.waitForFunction(() => document.querySelector("#product-photo img")?.naturalWidth > 0);
    assert.deepEqual(errors,[]);
    assert.equal(await page.locator("#open-product-photo").evaluate(control => control.hidden),true);
  } finally {
    release();
    await page.close();
  }
}
async function verifyChoicesWithPictures(browser,products) {
  const page = await open(browser,1440);
  try {
    await page.route("https://**/*",route => route.abort());
    await page.goto(origin,{waitUntil:"domcontentloaded"});
    await page.locator("#store-list .store-item").first().waitFor();
    await page.getByRole("button",{name:"筛选商品"}).click();
    const categories = page.locator("#store-category");
    await categories.press("Enter");
    const dialog = page.getByRole("dialog",{name:"选择商品类目"});
    await dialog.waitFor();
    const images = dialog.locator("#image-choices-list button img");
    const choices = dialog.locator("#image-choices-list button");
    await images.first().waitFor();
    assert.ok(await images.first().evaluate(image => image.offsetHeight <= image.parentElement.clientHeight));
    assert.equal(await choices.count(),30);
    assert.equal(await choices.first().locator("img").count(),0);
    await dialog.getByRole("searchbox").press("ArrowDown");
    assert.ok(await choices.first().evaluate(option => option===document.activeElement));
    await choices.first().press("ArrowDown");
    assert.ok(await choices.nth(2).evaluate(option => option===document.activeElement));
    await choices.nth(2).press("End");
    await choices.last().press("ArrowDown");
    const more=dialog.getByRole("button",{name:"显示更多"});
    assert.ok(await more.evaluate(control => control===document.activeElement));
    await more.press("Enter");
    assert.equal(await choices.count(),60);
    assert.ok(await images.evaluateAll(photos => new Set(photos.map(photo=>photo.src)).size === photos.length));
    assert.ok(await dialog.evaluate(panel => {
      const scroll = panel.querySelector(".sheet-scroll").getBoundingClientRect();
      const focused = document.activeElement;
      const rect = focused.getBoundingClientRect();
      return focused.matches(".image-choice") && rect.top >= scroll.top && rect.bottom <= scroll.bottom && rect.bottom <= innerHeight;
    }));
    await dialog.getByRole("searchbox").fill("餐盘");
    const plate = dialog.getByRole("button",{name:/^餐盘（/});
    await plate.waitFor();
    const platePicture = await plate.locator("img").getAttribute("src");
    assert.match(platePicture,/\/catalogue-images\//);
    await plate.press("Enter");
    await dialog.waitFor({state:"hidden"});
    assert.equal(new URL(page.url()).searchParams.get("category"),"餐盘");
    assert.equal(await categories.inputValue(),"餐盘");
    await categories.press("Enter");
    assert.equal(await plate.getAttribute("aria-pressed"),"true");
    await page.keyboard.press("Escape");
    assert.equal(await categories.evaluate(control => control === document.activeElement),true);
    await page.locator("#store-brand").click();
    const brands = page.getByRole("dialog",{name:"选择品牌"});
    const eastFork = brands.getByRole("button",{name:/^East Fork/});
    await eastFork.waitFor();
    assert.equal(await brands.locator("#image-choices-list img").count(),0);
    await eastFork.click();
    assert.equal(await page.locator("#store-brand").inputValue(),"East Fork");
    const filterOption = page.locator("#store-option");
    const openFilterOption = async () => {
      if (!(await filterOption.isVisible())) await page.locator("#market-filter-toggle").click();
      await filterOption.press("Enter");
    };
    await page.goto(origin + "/?" + new URLSearchParams({dept:"wear",axis:"尺码"}),{waitUntil:"domcontentloaded"});
    await page.locator("#store-list .store-item").first().waitFor();
    await openFilterOption();
    const sizes = page.getByRole("dialog",{name:"选择尺码"});
    const halfSize = sizes.getByRole("button",{name:/^3\.5（/});
    await halfSize.waitFor();
    assert.equal(await sizes.locator("#image-choices-list img").count(),0);
    assert.equal(await sizes.getByRole("button",{name:/^\$[0-9]/}).count(),0);
    await halfSize.press("Enter");
    assert.equal(new URL(page.url()).searchParams.get("option"),"3.5");
    await page.goto(origin + "/?" + new URLSearchParams({dept:"wear",axis:"颜色"}),{waitUntil:"domcontentloaded"});
    await page.locator("#store-list .store-item").first().waitFor();
    await openFilterOption();
    const colours = page.getByRole("dialog",{name:"选择颜色"});
    await colours.locator("#image-choices-list img").first().waitFor();
    assert.equal(await colours.locator("#image-choices-list button").first().locator("img").count(),0);
    assert.ok(await colours.locator("#image-choices-list img").evaluateAll(photos =>
      new Set(photos.map(photo=>photo.src)).size === photos.length));
    await page.goto(origin + "/?" + new URLSearchParams({dept:"wear",axis:"尺码",option:"$25"}),{waitUntil:"domcontentloaded"});
    const gift = page.locator("#store-list a.store-item");
    await gift.first().waitFor();
    assert.equal(await page.locator("#store-axis").inputValue(),"面额");
    assert.equal(await filterOption.inputValue(),"$25");
    assert.equal(await gift.count(),1);
    assert.equal(new URL(await gift.getAttribute("href"),origin).hash,skuPath("RETAIL-allbirds-40967048134736").slice(1));
    await gift.click();
    await page.locator("#variant-options").getByText("面额",{exact:true}).waitFor();
    const article = products.find(item => item.id === "RETAIL-duckworth-4330296279100");
    await page.goto(origin + skuPath(article.id),{waitUntil:"domcontentloaded"});
    const chips = page.locator("#variant-options button");
    await chips.first().waitFor();
    assert.ok(await chips.count() > 1);
    assert.equal(await page.locator("#variant-options button[data-axis*='尺码'] img").count(),0);
    await page.locator("#variant-combinations summary").click();
    await page.locator("#exact-variant").press("Enter");
    const variants = page.getByRole("dialog",{name:"选择完整规格"});
    await variants.waitFor();
    assert.equal(await variants.locator("#image-choices-list button").count(),Math.min(30,article.variants.length));
    assert.ok(await variants.locator("#image-choices-list img").evaluateAll(photos =>
      new Set(photos.map(photo=>photo.src)).size === photos.length));
    const candidate = variants.locator('#image-choices-list button:not([aria-pressed="true"])').first();
    const sku = await candidate.getAttribute("data-value");
    await candidate.click();
    assert.equal(new URL(page.url()).hash,"#product/" + encodeURIComponent(sku));
    await page.goto(origin + "/?dept=wear",{waitUntil:"domcontentloaded"});
    const garments = page.locator(".wardrobe-garment");
    await garments.first().waitFor();
    assert.equal(await garments.count(),5);
    const offsets = await garments.evaluateAll(layers => layers.map(layer => getComputedStyle(layer).animationDelay));
    assert.equal(new Set(offsets).size,5);
    assert.ok(await page.locator(".ambient-branch-left").evaluate(image => image.offsetWidth >= innerWidth / 2));
    assert.equal(await page.locator("#store-list img").first().evaluate(image => getComputedStyle(image).animationName),"photo-drift");
    await page.emulateMedia({reducedMotion:"reduce"});
    assert.equal(await page.locator("#store-list img").first().evaluate(image => getComputedStyle(image).animationName),"none");
    await page.route(platePicture,route => route.abort());
    await page.goto(origin,{waitUntil:"domcontentloaded"});
    await page.locator("#store-list .store-item").first().waitFor();
    await page.getByRole("button",{name:"筛选商品"}).click();
    await categories.press("Enter");
    await dialog.getByRole("searchbox").fill("餐盘");
    await plate.waitFor();
    await plate.locator(".option-picture").waitFor({state:"detached"});
    await plate.click();
    assert.equal(new URL(page.url()).searchParams.get("category"),"餐盘");
  } finally {
    await page.close();
  }
  const phone = await open(browser,390,"reduce");
  try {
    await phone.goto(origin + "/?" + new URLSearchParams({dept:"home",category:"餐盘"}),{waitUntil:"domcontentloaded"});
    await phone.locator("#store-list .store-item").first().waitFor();
    await phone.getByRole("button",{name:"筛选商品"}).tap();
    await phone.locator("#store-price").tap();
    const picker = phone.getByRole("dialog",{name:"选择价格范围"});
    await picker.waitFor();
    assert.ok(await picker.locator("button[data-value]").count() >= 4);
    assert.equal(await picker.locator("button[data-value] img").count(),0);
    await phone.keyboard.press("Escape");
    await picker.waitFor({state:"hidden"});
    await phone.locator("#store-category").tap();
    const categoryPicker = phone.getByRole("dialog",{name:"选择商品类目"});
    await categoryPicker.waitFor();
    const sheet = await categoryPicker.evaluate(dialog => {
      const search = dialog.querySelector("#image-choices-search");
      const scroll = dialog.querySelector(".sheet-scroll");
      const before = search.getBoundingClientRect().top;
      scroll.scrollTop = 220;
      return {scroll:scroll.scrollTop,bottom:dialog.getBoundingClientRect().bottom,viewport:innerHeight,
        searchShift:search.getBoundingClientRect().top - before};
    });
    assert.ok(sheet.scroll > 0 && sheet.searchShift === 0 && Math.abs(sheet.bottom - sheet.viewport) < 1);
    await phone.keyboard.press("Escape");
    await phone.locator("#stock-only").check();
    const count = phone.locator("#store-count");
    const [shown] = (await count.textContent()).match(/^\d+/);
    await phone.getByRole("button",{name:`查看 ${shown} 款商品`}).tap();
    assert.equal(await phone.locator("#market-filter-toggle").getAttribute("aria-expanded"),"false");
    assert.equal(await count.evaluate(element => element === document.activeElement && element.getBoundingClientRect().top >= 0),true);
    assert.equal(new URL(phone.url()).searchParams.get("stock"),"1");
    await noOverflow(phone);
  } finally {
    await phone.close();
  }
}
async function verifyVariantFocusDuringStockRefresh(browser) {
  const sku = "RETAIL-tenlittle-40598133276777";
  const page = await open(browser,390,"reduce");
  let release;
  const delayed = new Promise(resolve => { release = resolve; });
  try {
    await page.route("**/api/store/availability",async route => {
      await delayed;
      await route.fulfill({json:{stock:{[sku]:0}}});
    });
    await page.goto(origin + skuPath(sku) + "?quantity=4");
    const colour = page.locator('#variant-options button[data-axis="颜色"][aria-pressed="true"]');
    await colour.focus();
    await colour.evaluate(button => button.scrollIntoView({block:"center"}));
    const scroll = await page.evaluate(() => scrollY);
    release();
    await page.locator("#stock-line").getByText(/缺货/).waitFor();
    assert.match(await colour.textContent(),/暂缺/);
    assert.ok(await colour.evaluate(button => button === document.activeElement));
    assert.ok(Math.abs(await page.evaluate(() => scrollY) - scroll) <= 1);
    assert.equal(await page.locator("#selected-scope").getAttribute("data-sku"),sku);
    assert.equal(new URL(page.url()).hash,skuPath(sku).slice(1));
  } finally {
    release();
    await page.close();
  }
}
async function verifyStockQuantityLinks(browser) {
  const sku = "RETAIL-tenlittle-40598133276777";
  const path = skuPath(sku);
  const page = await open(browser,390,"reduce");
  let release;
  const delayed = new Promise(resolve => { release = resolve; });
  try {
    await page.route("**/api/store/availability",async route => {
      await delayed;
      await route.fulfill({json:{stock:{[sku]:2}}});
    },{times:1});
    await page.goto(origin + path + "?quantity=4");
    const count = page.locator("#purchase-count");
    await count.getByText("4 件",{exact:true}).waitFor();
    const historyLength = await page.evaluate(() => history.length);
    const verifyLinks = async expected => {
      assert.equal(new URL(page.url()).hash,expected.slice(1));
      const compare = new URL(await page.locator("#compare-selected").getAttribute("href"),origin);
      assert.equal(compare.searchParams.get("shop"),expected);
    };
    release();
    await count.getByText("2 件",{exact:true}).waitFor();
    assert.equal(await page.locator("#product-quantity").inputValue(),"2");
    assert.equal(await page.locator("#purchase-total").textContent(),"合计 ¥220.00");
    await verifyLinks(path + "?quantity=2");
    assert.equal(await page.evaluate(() => history.length),historyLength);

    await page.route("**/api/store/consult",async route => {
      const input = route.request().postDataJSON();
      assert.deepEqual([input.sku,input.quantity],[sku,2]);
      const result = await (await route.fetch()).json();
      assert.equal(result.buying.sku,sku);
      await route.fulfill({json:{...result,buying:{...result.buying,stock:1}}});
    },{times:1});
    const question = page.locator("#product-question-input");
    await question.fill("现在有货吗？");
    await question.press("Enter");
    await count.getByText("1 件",{exact:true}).waitFor();
    assert.equal(await page.locator("#purchase-total").textContent(),"合计 ¥110.00");
    await verifyLinks(path);
    assert.equal(await page.evaluate(() => history.length),historyLength);

    await page.goto(origin + path + "?quantity=9999");
    await page.waitForURL(origin + path);
    assert.equal(await page.locator("#product-quantity").inputValue(),"1");
    await verifyLinks(path);
  } finally {
    release();
    await page.close();
  }
}
async function verifyStockRefresh(browser, item, variant) {
  const page = await open(browser,1100);
  const token = (await (await request("/api/store/demo-login",{account:"demo-02"})).json()).token;
  const catalogueStock = async (accept,encoding) => {
    const {status,headers,body}=await new Promise((resolve,reject)=>{
      const req=httpGet(origin+"/api/store/catalogue",{headers:{"Accept-Encoding":accept}},response=>{
        const chunks=[];
        response.on("data",chunk=>chunks.push(chunk));
        response.on("error",reject);
        response.on("end",()=>resolve({
          status:response.statusCode,headers:response.headers,body:Buffer.concat(chunks)
        }));
      });
      req.on("error",reject);
      req.setTimeout(10000,()=>req.destroy(new Error("Catalogue response timed out")));
    });
    assert.equal(status,200);
    assert.equal(headers["content-encoding"] ?? null,encoding);
    assert.equal(headers.vary,"Accept-Encoding");
    assert.equal(headers["cache-control"],"no-store");
    assert.equal(Number(headers["content-length"]),body.length);
    const {products}=JSON.parse(encoding === "gzip" ? gunzipSync(body) : body);
    return products.find(product=>product.id===item.id).variants.find(entry=>entry.id===variant.id).stock;
  };
  let reserved;
  try {
    assert.equal(await catalogueStock("gzip","gzip"),variant.stock);
    await page.goto(origin + skuPath(variant.id));
    await page.locator("#selected-title").waitFor();
    await page.locator("#save-selection").click();
    const response = await request(orders,{request:randomUUID(),lines:[{sku:variant.id,quantity:variant.stock}]},token);
    assert.ok(response.ok);
    reserved = (await response.json()).order;
    assert.equal(await catalogueStock("gzip","gzip"),0);
    assert.equal(await catalogueStock("gzip;q=0, identity",null),0);
    await page.locator("#open-selection").click();
    const soldOut = page.locator("#saved-items .saved-row").filter({hasText:item.name}).locator(".basket-stock");
    await soldOut.getByText(/^缺货/).waitFor();
    assert.ok(await page.locator("#begin-checkout").isDisabled());
    await page.locator("#close-saved").click();
    await page.locator("#stock-line").getByText(/缺货/).waitFor();
    assert.ok(await page.locator("#buy-selected").isDisabled());
    await page.locator("#product-fields").getByRole("button",{name:"品牌",exact:true}).click();
    await page.locator("#product-answer .proof-value").waitFor();
    assert.equal(new URL(page.url()).hash,skuPath(variant.id).slice(1));
    assert.ok((await request(orders + "/cancel",{order_id:reserved.id},token)).ok);
    reserved = null;
    assert.equal(await catalogueStock("gzip","gzip"),variant.stock);
    await page.locator("#open-selection").click();
    await page.locator("#begin-checkout").getByText(/核对 1 个规格/).waitFor();
    await page.waitForFunction(() => !document.getElementById("begin-checkout").disabled);
  } finally {
    if (reserved) await request(orders + "/cancel",{order_id:reserved.id},token);
    await page.close();
  }
}
async function run() {
  if (screenshots) mkdirSync(screenshots,{recursive:true});
  const catalogue = async () => (await (await request("/api/store/catalogue")).json()).products;
  let products;
  for (let retry = 0; retry < 40 && !products; retry++) {
    try { products = await catalogue(); }
    catch (error) {
      if (retry === 39) throw error;
      await wait(500);
    }
  }
  const sourced = products.filter(item => item.source_url);
  assert.ok(products.length >= 700 && sourced.length >= 420);
  assert.ok(sourced.every(item => /[\u3400-\u9fff]/.test(item.name)));
  assert.ok(products.every(item => item.overview && ["brand","catalogue","simulated"].includes(item.overview_kind)));
  assert.ok(sourced.filter(item => item.overview).length >= 12);
  const expanded = process.argv.includes("--expanded");
  const boutique = process.argv.includes("--boutique");
  const assortment = process.argv.includes("--assortment");
  const audit = process.argv.includes("--catalogue-audit") || process.argv.includes("--rose");
  if (expanded) {
    assert.ok(sourced.length >= 760);
    for (const category of expandedCategories) {
      const rows = sourced.filter(item => item.category === category && item.image && item.overview);
      assert.ok(rows.length >= 8,category + " 在售资料较少");
    }
  }
  if (boutique) {
    assert.ok(sourced.length >= 960);
    assert.ok(sourced.filter(item => item.overview).length >= 550);
  }
  if (assortment) {
    assert.ok(sourced.length >= 1250);
    for (const [category,count] of [["斜挎包",8],["项链",14],["婴幼儿餐具",12],["宠物牵引绳",6],["充电器",13]]) {
      assert.ok(sourced.filter(item => item.category === category && item.overview).length >= count,category);
    }
  }
  if (audit) {
    assert.ok(sourced.length >= 1370);
    assert.ok(products.every(item => (item.cover || item.image)?.startsWith(item.source_url ? "/catalogue-images/" : "/sample-images/")));
    for (const category of ["日常袜","工作袜","滑雪袜","跑步袜","徒步袜"])
      assert.ok(sourced.some(item => item.category === category && item.overview && item.variants.some(sku => sku.attributes["缓冲结构"])));
    await auditVariantGraph(products);
  }
  const samples = ["Our Place","Yamazaki Home"].map(brand =>
    products.find(item => item.brand === brand && item.overview && item.variants.some(v => v.stock > 1)));
  assert.ok(samples.every(Boolean));
  const selections = samples.map(item => item.variants.find(v => v.stock > 1));
  const currentStock = async id => (await catalogue()).flatMap(item => item.variants).find(line => line.id === id).stock;
  const login = async account => (await (await request("/api/store/demo-login",{account})).json()).token;
  const browser = await chromium.launch();
  try {
    const page = await open(browser,1440);
    const errors = [];
    page.on("pageerror", error => errors.push(error.stack));
    if (audit) {
      await verifyScopedSearchRecovery(page);
      await verifyHonestDetail(page,products);
      await verifyVariantFocusDuringStockRefresh(browser);
      await verifyStockQuantityLinks(browser);
      await verifyStockRefresh(browser,samples[0],selections[0]);
      await verifyNewBrandFacets(page,products);
      await verifyBrandRail(browser);
      await verifySharedCategoryNavigation(browser);
      await verifyCategoryRefinementContinuity(browser);
      await verifySortToolbar(browser);
      await verifySwipeRailFocus(browser);
      await verifyStorageVariantSelection(page,products);
      await verifyLocalizedMarketOptions(browser);
      await verifyEditorialDetail(browser);
      await verifyBrowsePresentation(browser,products);
      await verifyMarketScenes(browser);
      await verifyMarketTitleResize(browser);
      await verifyCatalogueRetry(browser);
      await verifyDemoAccountRetry(browser);
      await verifySearchSuggestions(browser);
      await verifyCompactCatalogueSearch(browser);
      await verifyConsultation(browser,products);
      await verifyProductFieldRecommendations(browser,390,process.argv.includes("--consult-model"));
      await verifyInlineProductChecks(browser);
      await verifyInterfaceCheck(browser);
      await verifyPurchasedItemRouting(browser);
      await verifyOriginAndDispatch(browser);
      await verifyConsultOrderReturn(browser);
      await verifyScopedAfterSales(browser);
      await verifyScopedReturnSelection(browser);
      await verifyPackReturn(browser);
      await verifyBatchReturn(browser);
      await verifyScopedExchange(browser);
      await verifyDelayedOrderLocale(browser);
      await verifyOfferSwitch(browser);
      await verifyConsultCorrections(browser,390,process.argv.includes("--consult-model"));
      await verifyConsultProofResume(browser);
      if (process.argv.includes("--consult-model")) {
        await verifyPackReturnConsult(browser);
        await verifyGarmentConsult(browser);
        await verifyRetailFieldRecommendations(browser);
        await verifyTeaFormConsult(browser);
        await verifyTeaPackQuantity(browser);
        await verifyTeaOrder(browser,true);
        await verifyJarPackConsult(browser);
        await verifyJarShopping(browser);
        await verifyMultiFieldConsultation(browser,390);
        await verifyMultiFieldConsultation(browser,1440);
        await verifyProofPlacement(browser);
        await verifyPartHistory(browser);
        await verifyConditionalMeasurements(browser);
        await verifyIndependentUseConditions(browser);
        await verifyMixedBuying(browser);
      }
      await verifyLearnedServiceGuide(browser);
      await verifyMultiServiceCards(browser);
      await verifyFavorites(browser,products);
      await verifyPurchaseBar(browser,products);
      await verifyComparisonContinuity(browser);
      await verifyComparisonConsultReturn(browser);
      await verifyComparisonBench(browser);
      await verifyCatalogueResume(browser,products);
      await verifyCheckoutRecovery(browser,products);
      await verifyBasketThumbnailRoles(browser);
      await verifyBasketEditing(browser,products);
      await verifyWardrobeAndZoom(browser,products);
      await verifyGalleryNavigation(browser,products);
      await verifyReadyGalleryThumbnails(browser,products);
      await verifyGalleryVariantLoad(browser,products);
      await verifyAmbientShowroom(browser);
      await verifyImageAfterLeavingProduct(browser,products);
      await verifyChoicesWithPictures(browser,products);
    }
    await visitDirectoryAndCompare(page);
    if (assortment) {
      await page.goto(origin + "/?" + new URLSearchParams({category:"项链",source:"1"}));
      await page.locator("#store-list a").first().waitFor();
      assert.equal(new URL(page.url()).searchParams.has("dept"),false);
      const band = page.locator("#scoped-brands");
      await band.getByRole("button",{name:/gorjana/i}).waitFor();
      await band.getByRole("button",{name:/Pura Vida/}).waitFor();
      await page.locator("#open-directory").click();
      await page.locator("#category-directory").getByRole("button",{name:/^婴幼儿餐具 /}).click();
      assert.equal(new URL(page.url()).searchParams.get("dept"),"family");
      assert.equal(await page.locator("#store-category").inputValue(),"婴幼儿餐具");
    }
    await catalogueFacets(page,products);
    await priceFacets(page);
    if (expanded) await newBrandDetails(page,products);
    if (boutique) {
      await page.goto(origin + "/?" + new URLSearchParams({category:"书写文具",source:"1"}));
      await page.locator("#store-list a").first().waitFor();
      const facetBrands = await page.locator("#store-brand option").evaluateAll(rows => rows.map(row => row.value));
      assert.ok(facetBrands.includes("Blackwing") && facetBrands.includes("Pentel") && !facetBrands.includes("Denman"));
      await page.locator("#store-brand").selectOption("Pentel");
      await page.locator("#store-list a").first().click();
      await page.locator("#product-overview").waitFor();
      assert.ok((await page.locator("#product-overview").textContent()).length > 20);
    }
    await page.goto(origin);
    await page.locator("#shop-collections a").first().waitFor();
    assert.doesNotMatch(await page.locator("body").innerText(),/模拟/);
    const firstTile = await page.locator("#store-list .store-card").first().boundingBox();
    const feature = await page.locator(".hero-story").boundingBox();
    assert.ok(firstTile.y < 420 && firstTile.y < feature.y,"Catalogue must appear before editorial content on desktop");
    if (boutique) await page.waitForFunction(() => document.querySelector(".story-photos img")?.naturalWidth
      && [...document.querySelectorAll("#store-list > :nth-child(-n+8) .store-item img")]
      .every(image => image.complete && image.naturalWidth && new URL(image.src).origin === location.origin));
    await settlePhotos(page);
    await capture(page,"store-desktop");
    await page.getByRole("link",{name:"厨房好物"}).click();
    assert.equal(new URL(page.url()).searchParams.get("category"),"厨具");
    await page.locator("#store-brand").selectOption("Our Place");
    await page.reload();
    await page.locator("#store-list a").first().waitFor();
    assert.equal(await page.locator("#store-category").inputValue(),"厨具");
    assert.equal(await page.locator("#store-brand").inputValue(),"Our Place");
    await page.locator("#store-list a").first().click();
    await page.locator("#selected-title").waitFor();
    await page.goBack();
    await page.locator("#store-list a").first().waitFor();
    assert.equal(await page.locator("#store-brand").inputValue(),"Our Place");
    await page.locator("#clear-store-filters").click();
    await page.locator("#store-next").click();
    assert.equal(new URL(page.url()).searchParams.get("page"),"2");
    assert.equal(await page.locator("#store-count").evaluate(count => count === document.activeElement),true);
    await page.reload();
    await page.locator("#store-page").getByText(/^2 \/ /).waitFor();
    await page.locator("#store-query").fill("无匹配项00000");
    await page.locator("#store-count").getByText("没有符合条件的商品。").waitFor();
    await page.locator("#clear-store-filters").click();
    for (let i = 0; i < samples.length; i++) {
      await page.goto(origin + skuPath(selections[i].id));
      await page.locator("#selected-title").getByText(samples[i].name,{exact:true}).waitFor();
      assert.equal(await page.locator("#product-overview").textContent(),samples[i].overview);
      assert.ok(await page.locator("#related-list a").count() > 0);
      await page.locator("#save-selection").click();
    }
    await page.locator("#open-selection").click();
    const spared = page.locator("#saved-items .saved-row").filter({hasText:samples[1].name});
    await spared.getByLabel("本次下单").uncheck();
    assert.ok(!(await spared.getByLabel("对比").isChecked()));
    await page.locator("#begin-checkout").click();
    await signIn(page,"一");
    await page.locator("#checkout-lines").getByText(samples[0].name,{exact:true}).waitFor();
    assert.equal(await page.locator("#checkout-lines li").count(),1);
    await page.locator("#checkout-lines").getByText(/合计/).waitFor();
    await page.getByText("此订单不会扣款。",{exact:true}).waitFor();
    assert.doesNotMatch(await page.locator("body").innerText(),/模拟/);
    const northOffice = page.locator('#checkout-destinations input[value="north-office"]');
    await northOffice.check();
    await page.reload();
    await signIn(page,"二");
    const southOffice = page.locator('#checkout-destinations input[value="south-office"]');
    await southOffice.check();
    assert.equal(await northOffice.count(),0);
    await page.locator("#disconnect").click();
    await signIn(page,"一");
    await northOffice.waitFor();
    assert.equal(await northOffice.isChecked(),true,"Reloading or switching accounts must preserve the owner's delivery choice");
    await capture(page,"checkout");
    await page.locator("#submit-demo-order").click();
    const notice = page.locator("#shop-orders-status");
    await notice.getByText(/订单已提交/).waitFor();
    const id = (await notice.textContent()).match(/MO-[0-9A-F]+/)[0];
    const [owner,other] = await Promise.all([login("demo-01"),login("demo-02")]);
    const record = (await (await request(detail(id),null,owner)).json()).order;
    assert.equal(record.total_cents,selections[0].price_cents);
    assert.equal(record.delivery.id,"north-office");
    const replay = {request:record.request,lines:record.lines.map(({sku,quantity}) => ({sku,quantity})),destination_id:"north-office"};
    assert.equal((await (await request(orders,replay,owner)).json()).order.id,id);
    assert.equal((await request(orders,{...replay,destination_id:"north-home"},owner)).status,409);
    assert.equal((await request(orders,{...replay,request:randomUUID()},other)).status,400);
    assert.equal(record.lines[0].subtotal_cents,record.total_cents);
    const quote = (await (await request(orders + "/quote",{lines:[{sku:selections[1].id,quantity:2}]},owner)).json());
    assert.equal(quote.total_cents,2 * selections[1].price_cents);
    assert.equal((await request(detail(id),null)).status,401);
    assert.equal((await request(detail(id),null,other)).status,404);
    assert.equal((await request(orders + "/advance",mockState({id,action:"ship"}),other)).status,404);
    assert.equal((await request(orders + "/advance",mockState({id,action:"receive"}),owner)).status,409);
    const validReturn = {order_id:id,request:randomUUID(),sku:selections[0].id,quantity:1,reason:"验收退货"};
    assert.equal((await request(orders + "/return",validReturn,owner)).status,409);
    assert.equal(await currentStock(selections[0].id),selections[0].stock-1);
    assert.equal(await currentStock(selections[1].id),selections[1].stock);
    const row = page.locator(".demo-order").filter({hasText:id});
    await page.route(/\/api\/store\/demo-orders\/detail\?/,route=>route.fulfill({status:503,
      json:{error:"暂时无法读取订单详情。"}}),{times:1});
    await row.getByRole("button",{name:"查看详情"}).click();
    const modal = page.locator("#demo-order-detail");
    const retryDetail = modal.getByRole("button",{name:"重新读取订单详情"});
    await retryDetail.waitFor();
    assert.ok(await retryDetail.evaluate(button => button === document.activeElement));
    await retryDetail.press("Enter");
    await modal.locator(".order-delivery > p").filter({hasText:"北区·办公楼服务台"}).waitFor();
    await modal.getByRole("tab",{name:"订单与物流",selected:true}).waitFor();
    assert.equal(await modal.getByRole("tab").count(),2);
    const boughtProduct = modal.getByRole("link",{name:/的原规格/});
    assert.equal(await boughtProduct.getAttribute("href"),skuPath(selections[0].id));
    const productTab = page.waitForEvent("popup");
    await boughtProduct.click();
    const boughtPage = await productTab;
    try {
      await boughtPage.locator("#selected-title").getByText(samples[0].name,{exact:true}).waitFor();
      assert.equal(new URL(boughtPage.url()).hash,skuPath(selections[0].id).slice(1));
      assert.equal(await boughtPage.evaluate(()=>window.opener),null);
      await boughtPage.goto(origin + skuPath("SHOP-TEST-NOT-LISTED"));
      await boughtPage.locator("#catalogue-product-unavailable").waitFor();
      await boughtPage.locator("#store-list .store-item").first().waitFor();
      await boughtPage.goto(origin + skuPath(selections[0].id));
      await boughtPage.locator("#selected-title").getByText(samples[0].name,{exact:true}).waitFor();
      assert.ok(await boughtPage.locator("#catalogue-product-unavailable").isHidden());
    } finally {
      await boughtPage.close();
    }
    assert.ok(await modal.isVisible());
    assert.equal(await row.locator(".open-demo-return").count(),0);
    await modal.getByText("提交订单",{exact:true}).waitFor();
    const changeDelivery = {order_id:id,destination_id:"north-home",previous_destination_id:"north-office"};
    assert.equal((await request(orders + "/delivery",changeDelivery,other)).status,404);
    assert.equal((await request(orders + "/delivery",{...changeDelivery,destination_id:"south-home"},owner)).status,400);
    await modal.getByText("更改收货点",{exact:true}).click();
    const change = modal.getByLabel("选择新的收货点");
    assert.deepEqual(await change.locator("option").evaluateAll(options => options.map(option => option.value)),["north-home","north-office"]);
    assert.ok(await modal.getByRole("button",{name:"保存收货点"}).isDisabled());
    await change.selectOption("north-home");
    await modal.getByRole("button",{name:"保存收货点"}).click();
    await modal.locator(".order-delivery > p").filter({hasText:"北区·楼下前台"}).waitFor();
    assert.equal((await (await request(orders,replay,owner)).json()).order.delivery.id,"north-home");
    assert.equal((await request(orders + "/delivery",{...changeDelivery,destination_id:"north-office"},owner)).status,409);
    await capture(page,"store-edit-delivery");
    assert.equal(await modal.getByRole("button",{name:"发货",exact:true}).count(),0);
    await operatorShipment(origin, id, "ship");
    const refreshOrderDetail = async () => {
      await modal.locator("#close-demo-detail").click();
      await row.getByRole("button",{name:"查看详情"}).click();
    };
    await refreshOrderDetail();
    await modal.getByText("已发货",{exact:true}).first().waitFor();
    assert.equal(await modal.getByText("更改收货点",{exact:true}).count(),0);
    assert.equal((await request(orders + "/delivery",changeDelivery,owner)).status,409);
    const tracking = await modal.locator(".order-tracking").textContent();
    assert.ok(tracking.includes("TEST-" + id));
    const repeated = await Promise.all(Array.from({length:8},() =>
      request(orders + "/advance",mockState({id,action:"ship"}),owner)));
    for (const response of repeated) assert.equal(response.status,409);
    assert.equal((await (await request(detail(id),null,owner)).json()).order.timeline.length,2);
    assert.equal((await request(orders + "/cancel",{order_id:id},owner)).status,409);
    assert.equal(await modal.getByRole("button",{name:"派送",exact:true}).count(),0);
    await operatorShipment(origin, id, "out_for_delivery");
    await refreshOrderDetail();
    await modal.getByRole("button",{name:"确认收货"}).click();
    await modal.getByRole("tab",{name:"商品咨询",selected:true}).waitFor();
    await modal.getByRole("tab",{name:"订单与物流"}).click();
    await modal.getByText("已收货",{exact:true}).first().waitFor();
    assert.equal(await modal.locator(".order-timeline li").count(),4);
    assert.equal(await modal.locator(".order-tracking").textContent(),tracking);
    await capture(page,"store-delivery");
    assert.equal((await request(orders + "/return",validReturn,other)).status,404);
    await modal.getByRole("tab",{name:"商品咨询"}).click();
    await modal.getByRole("button",{name:"申请退货",exact:true}).click();
    await modal.locator("#demo-return-selected-line").getByText(samples[0].name,{exact:true}).waitFor();
    await modal.getByLabel("退货原因").fill("规格和原先需求不符");
    await page.route("**/api/store/demo-orders/return",route=>route.abort("failed"),{times:1});
    await modal.getByRole("button",{name:"提交退货申请"}).click();
    await modal.locator(".return-entry .detail-inline-status").getByText("暂时无法确认操作结果，可在这里重试。",{exact:true}).waitFor();
    assert.equal(await modal.getByLabel("退货原因").inputValue(),"规格和原先需求不符");
    let interruptedChecks = 0;
    await page.route(url=>url.pathname===orders+"/detail" && url.searchParams.has("check"),async route=>{
      if (++interruptedChecks === 1) await route.fulfill({status:503,json:{error:"确认记录暂不可用。"}});
      else await route.abort("timedout");
    },{times:2});
    await page.route("**/api/store/demo-orders/return",async route=>{
      assert.ok((await route.fetch()).ok());
      await route.abort("failed");
    },{times:1});
    await modal.getByRole("button",{name:"提交退货申请"}).click();
    await modal.getByText("退货申请已登记。").waitFor();
    assert.equal(interruptedChecks,2);
    await modal.getByText("本单商品已全部申请退货。",{exact:true}).waitFor();
    await capture(page,"store-return-recovered");
    assert.equal((await request(orders + "/return",validReturn,owner)).status,409);
    const [{id:returnId}] = (await (await request(detail(id),null,owner)).json()).order.returns;
    assert.equal((await request(orders + "/withdraw-return",{order_id:id,return_id:returnId},other)).status,404);
    await modal.getByRole("button",{name:"撤回申请"}).click();
    await page.route("**/api/store/demo-orders/withdraw-return",async route=>{
      assert.ok((await route.fetch()).ok());
      await route.abort("failed");
    },{times:1});
    await modal.getByRole("button",{name:"确认撤回"}).click();
    await modal.getByText("退货申请已撤回。").waitFor();
    assert.equal(await currentStock(selections[0].id),selections[0].stock-1);
    const race = await Promise.all(Array.from({length:6},() => request(orders + "/return",validReturn,owner)));
    assert.ok(race.every(response => response.status === 200));
    const entries = (await (await request(detail(id),null,owner)).json()).order.returns;
    assert.equal(entries.filter(record => record.status === "submitted").length,1);
    await page.keyboard.press("Escape");
    await modal.waitFor({state:"hidden"});
    await page.locator("#order-stage").selectOption("cancelled");
    assert.equal(await row.count(),0);
    await page.locator("#order-stage").selectOption("received");
    await row.waitFor();
    const returnEntry = row.getByRole("button",{name:"退货服务"});
    await returnEntry.press("Enter");
    await page.waitForFunction(() => document.activeElement.id === "demo-returns-heading");
    await modal.getByRole("tab",{name:"订单与物流"}).press("Enter");
    await modal.getByRole("tab",{name:"订单与物流",selected:true}).waitFor();
    await modal.getByRole("heading",{name:"订单商品"}).waitFor();
    await page.keyboard.press("Escape");
    await modal.waitFor({state:"hidden"});
    await page.waitForFunction(() => document.activeElement.matches(".open-demo-return"));
    await page.locator("#order-query").fill("无匹配");
    await page.getByText("没有符合条件的订单。").waitFor();
    await page.locator("#clear-order-filters").press("Enter");
    await row.waitFor();
    assert.equal(await page.locator("#order-stage").inputValue(),"");
    assert.equal(await page.locator("#order-query").inputValue(),"");
    assert.equal(await page.evaluate(() => document.activeElement.id),"order-query");
    await page.locator("#disconnect").click();
    await signIn(page,"二");
    assert.equal(await page.locator("#order-query").inputValue(),"");
    assert.equal(await page.locator("#order-stage").inputValue(),"");
    assert.equal(await row.count(),0);
    await page.goto(origin);
    await page.locator("#open-selection").click();
    await page.locator("#saved-items").getByText(samples[1].name,{exact:true}).waitFor();
    assert.equal(await page.locator("#saved-items .saved-row").count(),1);
    await page.locator("#saved-items").getByRole("link",{name:samples[1].name,exact:true}).click();
    await page.getByRole("button",{name:"立即下单"}).click();
    await signIn(page,"二");
    await page.locator("#checkout-lines").getByText(samples[1].name,{exact:true}).waitFor();
    await page.locator("#submit-demo-order").click();
    await page.locator("#shop-orders-status").getByText(/订单已提交/).waitFor();
    const direct = page.locator(".demo-order").filter({hasText:samples[1].name}).first();
    await direct.getByRole("button",{name:"取消整单",exact:true}).click();
    await direct.getByRole("button",{name:"确认取消整单",exact:true}).click();
    await direct.getByText("已取消",{exact:true}).waitFor();
    await page.goto(origin);
    await page.locator("#open-selection").click();
    await page.locator("#saved-items").getByText(samples[1].name,{exact:true}).waitFor();
    assert.deepEqual(errors,[]);

    for (const width of [320,390,768]) {
      const mobile = await open(browser,width,"reduce");
      await mobile.goto(origin);
      await mobile.locator("#shop-collections a").first().waitFor();
      await noOverflow(mobile);
      const firstProduct = await mobile.locator("#store-list .store-card").first().boundingBox();
      const mobileFeature = await mobile.locator(".hero-story").boundingBox();
      assert.ok(firstProduct.y < 420 && firstProduct.y < mobileFeature.y,"Catalogue must appear before editorial content on mobile");
      await mobile.locator('[data-story="1"]').click();
      await mobile.locator("#story-heading").getByText("茶席与厨房").waitFor();
      assert.equal(await mobile.locator(".story-photos img:not([hidden])")
        .evaluate(el => el.getAnimations().length),0);
      await mobile.locator('[data-story="0"]').click();
      if (width < 680) {
        const toggle = mobile.locator("#market-filter-toggle");
        assert.ok(!(await mobile.locator("#store-brand").isVisible()));
        await toggle.click();
        await mobile.locator("#store-price").selectOption("under100");
        await toggle.click();
        assert.ok(!(await mobile.locator("#store-brand").isVisible()));
        await mobile.locator("#filter-chips").getByRole("button",{name:/100 元以下/}).waitFor();
        await mobile.locator("#clear-store-filters").click();
      }
      if (width === 390) {
        await settlePhotos(mobile);
        await capture(mobile,"store-mobile");
      }
      await mobile.goto(origin + skuPath(selections[1].id));
      await mobile.locator("#selected-title").waitFor();
      await mobile.locator("#save-selection").click();
      assert.equal(await mobile.locator("#open-selection").evaluate(el => el.getAnimations().length),0);
      await mobile.locator("#open-selection").click();
      assert.ok(await mobile.locator("#saved-dialog").evaluate(el => el.scrollWidth <= el.clientWidth));
      if (width === 320 || width === 768) {
        const comparison = new URLSearchParams(selections.slice(0,2).map(item=>["sku",item.id]));
        await mobile.goto(origin + "/compare?" + comparison);
        await mobile.getByRole("rowheader",{name:"可选数量",exact:true}).waitFor();
        await mobile.evaluate(() => {document.documentElement.style.fontSize="200%";});
        await noOverflow(mobile);
        await Promise.all([
          mobile.waitForURL(url=>url.pathname==="/after-sales"),
          mobile.getByRole("navigation",{name:"主导航"}).getByRole("link",{name:"我的订单与售后",exact:true}).click()
        ]);
        await mobile.evaluate(() => {document.documentElement.style.fontSize="200%";});
        await noOverflow(mobile);
        await mobile.evaluate(() => {document.documentElement.style.removeProperty("font-size");});
      } else {
        await mobile.goto(origin + "/after-sales");
      }
      await signIn(mobile,"一");
      await mobile.locator(".demo-order").filter({hasText:id}).getByRole("button",{name:"查看详情"}).click();
      await mobile.locator("#demo-order-detail").getByText("已收货",{exact:true}).first().waitFor();
      assert.ok(await mobile.locator("#demo-order-detail").evaluate(el => el.scrollWidth <= el.clientWidth));
      await noOverflow(mobile);
      if (width === 390) await capture(mobile,"store-delivery-mobile");
      await mobile.close();
    }
    const payload = {request:randomUUID(),lines:[{sku:selections[1].id,quantity:1}]};
    const created = await request(orders,payload,owner);
    const order = (await created.json()).order;
    assert.equal((await request(orders + "/cancel",{order_id:order.id},owner)).status,200);
    assert.equal(await currentStock(selections[1].id),selections[1].stock);
    assert.equal((await request(orders + "/advance",mockState({id:order.id,action:"ship"}),owner)).status,409);
    console.log("PASS catalogue, filters and links; partial checkout; delivery, returns, account isolation, retries, motion and responsive layouts.");
  } finally {
    await browser.close();
  }
}

run().catch(error => { console.error(error); process.exitCode = 1; });
