const assert = require("node:assert/strict");
const {chromium, webkit, firefox} = require("playwright");

const origin = new URL(process.argv[2] || "http://127.0.0.1:9079").origin;
const setSku = "RETAIL-eaglecreek-48360523399305";
const slimSku = "RETAIL-eaglecreek-42545709514889";
const proof = process.env.SHOPFAQ_TRAVEL_PROOF;

async function verify(engine, width) {
  const browser = await engine.launch();
  const page = await browser.newPage({viewport:{width,height:850}, reducedMotion:"reduce"});
  await page.route(url=>url.origin !== origin,route=>route.abort());
  const errors = [];
  page.on("pageerror",error=>errors.push(String(error)));
  try {
    const browse = origin + "/?" + new URLSearchParams({dept:"outdoor",category:"旅行收纳包"});
    await page.goto(browse);
    const search = page.locator("#store-query");
    const list = page.locator("#store-list .store-item");
    await list.first().waitFor();
    for (const [query, names] of [
      ["两件套 压缩拉链",[/S\/M/]],
      ["两件套压缩包",[/S\/M/]],
      ["三件套",[/窄型整理包三件组/,/Starter/,/XS\/S\/M/]],
      ["扩容拉链",[/扩容/]]
    ]) {
      await search.fill(query);
      await search.press("Enter");
      await page.waitForURL(url=>url.searchParams.get("q") === query);
      const results = await list.allTextContents();
      for (const name of names) assert.ok(results.some(value=>name.test(value)),query);
      if (query.includes("压缩拉链")) assert.equal(results.length,1);
    }

    await page.goto(origin + "/#product/" + setSku);
    const keyFacts = page.locator("#product-key-facts");
    const specs = page.locator("#product-specs");
    await keyFacts.getByText("2 个压缩整理包，S 号、M 号各 1 个",{exact:true}).waitFor();
    await specs.getByText(/36 × 25 × 8 厘米/).waitFor();
    assert.equal(await specs.locator(".dimension-part").count(),3);
    assert.match(await specs.innerText(),/使用压缩拉链/);
    assert.match(await page.locator("#product-question-input").getAttribute("placeholder"),/外部尺寸/);
    const image = page.locator("#product-photo img");
    const green = page.locator('#variant-options button[data-value="Willow Green"]');
    await green.getByText("柳叶绿",{exact:false}).waitFor();
    await green.click();
    await page.waitForFunction(()=>document.querySelector("#product-photo img")?.naturalWidth > 0);
    await page.locator("#photo-gallery button:not([hidden])").nth(2).waitFor();
    const greenImage = await image.getAttribute("src");
    await page.locator("#gallery-next").click();
    await page.locator("#photo-caption").getByText("所选配色细节图",{exact:true}).waitFor();
    assert.notEqual(await image.getAttribute("src"),greenImage);
    await page.locator('#variant-options button[data-value="Citrus Orange"]').click();
    await page.waitForFunction(()=>document.querySelector("#product-photo img")?.naturalWidth > 0);
    assert.equal(await page.locator("#gallery-controls").isHidden(),true);
    assert.notEqual(await image.getAttribute("src"),greenImage);
    const included = page.locator("#product-bundle-total");
    const quantity = page.locator("#product-quantity");
    assert.equal(await included.isHidden(),true);
    await page.locator("#quantity-plus").click();
    await included.getByText("本次选购 2 份，共含4 个压缩整理包（S 号、M 号各 2 个）",{exact:true}).waitFor();
    await quantity.fill("3");
    await included.getByText(/共含6 个压缩整理包（S 号、M 号各 3 个）/).waitFor();
    await page.reload();
    await included.getByText(/共含6 个压缩整理包/).waitFor();
    await page.locator("#quantity-minus").click();
    await included.getByText(/共含4 个压缩整理包/).waitFor();
    if (proof && width === 390) await page.locator(".product-summary").screenshot({path:proof + "/selection-390.png"});
    await page.locator("#quantity-minus").click();
    assert.equal(await included.isHidden(),true);

    await page.goto(origin + "/#product/RETAIL-kikkerland-44878911963193?quantity=2");
    await included.getByText("本次选购 2 份，共含8 只记忆泡棉耳塞、2 个旅行收纳盒",{exact:true}).waitFor();
    await page.goto(origin + "/#product/RETAIL-eaglecreek-45004461539465?quantity=2");
    await keyFacts.getByText("1 个洗漱包",{exact:true}).waitFor();
    assert.equal(await included.isHidden(),true);

    await page.goto(origin + "/#product/" + slimSku);
    await keyFacts.getByText("3 个 M 号窄型整理包",{exact:true}).waitFor();
    assert.doesNotMatch(await specs.innerText(),/S 号、M 号各 1 个/);
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width);

    await page.goto(origin + "/compare");
    const picker = page.locator("#picker-query");
    for (const [query,sku] of [["两件套 压缩拉链",setSku],["三件套 窄型",slimSku]]) {
      await page.locator("#open-picker").click();
      await picker.fill(query);
      const row = page.locator(".picker-product").filter({has:page.locator('option[value="' + sku + '"]')});
      await row.locator("select").selectOption(sku);
      await row.getByRole("button",{name:"加入对比",exact:true}).click();
    }
    const table = page.locator(".compare-table");
    const row = field=>table.getByRole("row").filter({has:page.getByRole("rowheader",{name:field,exact:true})});
    assert.deepEqual(await row("内含物品").locator("td").allTextContents(),["2 个压缩整理包，S 号、M 号各 1 个","3 个 M 号窄型整理包"]);
    assert.match(await row("收纳方式").innerText(),/未标注专用压缩拉链/);
    assert.match(await row("外部尺寸").innerText(),/36 × 13 × 4 厘米/);
    assert.equal(await row("外部尺寸").locator("td").first().locator(".dimension-part").count(),3);
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width);
    if (proof && width === 390) await row("外部尺寸").screenshot({path:proof + "/comparison-390.png"});
    if (width === 390) {
      const [catalogue,facts] = await Promise.all(["/api/store/catalogue","/store-travel-organizer-specs.json"].map(async path=>{
        const response = await page.request.get(origin + path);
        assert.ok(response.ok());
        return response.json();
      }));
      const products = catalogue.products.filter(product=>Object.hasOwn(facts,product.source_url));
      assert.equal(products.length,Object.keys(facts).length,"every fact sheet must resolve to a product");
      for (const product of products) {
        await page.goto(origin + "/#product/" + product.variants[0].id);
        await keyFacts.getByText(facts[product.source_url]["内含物品"],{exact:true}).waitFor();
        const flatten = text=>text.replace(/[，。\s]/gu,"");
        for (const [field,expected] of Object.entries(facts[product.source_url])) {
          const value = specs.getByText(field,{exact:true}).locator("xpath=following-sibling::dd[1]");
          assert.equal(flatten(await value.innerText()),flatten(expected),product.id + " " + field);
        }
      }
      console.log("validated all",products.length,"source-matched product specifications on the mobile storefront");
      const sample = products.find(product=>product.variants.some(variant=>variant.id === setSku));
      await page.goto(origin + "/#product/" + setSku);
      const consultation = page.getByRole("region",{name:"商品咨询"});
      const question = consultation.getByRole("textbox",{name:"按问题找资料"});
      await question.fill("出门还得带抽气泵才能把它压紧吗？");
      await question.press("Enter");
      const status = consultation.locator("#product-status");
      await status.getByText(/无需抽气泵/).waitFor({timeout:60000});
      assert.equal(await status.getByRole("link").getAttribute("href"),sample.source_url);
      const proofResponse = page.waitForResponse(response=>response.url().endsWith("/api/store/proof"));
      await consultation.locator(".consult-suggestions").getByRole("button",{name:"收纳方式",exact:true}).click();
      const evidence = await (await proofResponse).json();
      assert.deepEqual(evidence.claim.citations,[setSku]);
      assert.equal(evidence.claim.value,facts[sample.source_url]["收纳方式"]);
      for (const [slug,expected] of [
        ["pack-it-reveal-compression-cube-set-sm","4 个压缩整理包（S 号、M 号各 2 个）"],
        ["pack-it-reveal-cube-set-xssm","6 个整理包（XS 号、S 号、M 号各 2 个）"],
        ["pack-it-reveal-slim-cube-set-mmm","6 个 M 号窄型整理包"],
        ["pack-it-starter-set","4 个 Isolate 整理包（S 号、M 号各 2 个）、2 个附折衣板的 L 号折衣夹"],
        ["pack-it-travel-compression-sack-bags","4 个排气压缩袋（中号、大号各 2 个）"],
        ["cloud-packing-cubes","6 个整理包（大号、中号、小号各 2 个）"],
        ["cloud-earplugs","8 只记忆泡棉耳塞、2 个旅行收纳盒"],
        ["inkerie-perfume-atomizer","2 个香水分装喷瓶、2 个漏斗"]
      ]) {
        const product = products.find(item=>item.source_url.endsWith("/" + slug));
        const sku = product.variants.find(offer=>offer.stock >= 2);
        await page.goto(origin + "/#product/" + sku.id);
        await keyFacts.getByText(facts[product.source_url]["内含物品"],{exact:true}).waitFor();
        assert.equal(await included.isHidden(),true);
        await page.locator("#quantity-plus").click();
        await included.waitFor();
        assert.equal((await included.textContent()).replace(/\s/g,""),("本次选购 2 份，共含" + expected).replace(/\s/g,""),slug);
      }
      console.log("verified physical totals on all 8 multi-part purchases without ordering");
    }
    assert.deepEqual(errors,[]);
    console.log(engine.name(),width,"travel bundle search, colour-specific gallery, contents, dimensions and comparison passed");
  } finally {
    await browser.close();
  }
}

Promise.all([[webkit,320],[chromium,390],[firefox,1440]].map(([engine,width])=>verify(engine,width)))
  .catch(error=>{console.error(error);process.exitCode=1;});
