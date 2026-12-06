const assert = require("node:assert/strict");
const {chromium, webkit, firefox} = require("playwright");

const origin = new URL(process.argv[2] || "http://127.0.0.1:8768").origin;
const pixo = "RETAIL-pablo-52169701359896";
const hardwiredPixo = "RETAIL-pablo-52169701392664";
const metal = "RETAIL-pablo-52297805201688";
const glass = "RETAIL-pablo-52384673988888";
const glassKit = "RETAIL-pablo-52684877332760";
const choices = [
  ["插电壁灯", 4, 58],
  ["硬接线壁灯", 5, 194],
  ["不用预留线的壁灯 Ciro", 1, 3],
  ["Pixo 硬接线版", 1, 1],
  ["Pantaya 插电壁灯", 0, 0],
];

async function verify(engine, width) {
  const browser = await engine.launch();
  const page = await browser.newPage({viewport:{width, height:850}, reducedMotion:"reduce"});
  await page.route(url => url.origin !== origin, route => route.abort());
  const errors = [];
  page.on("pageerror", error => errors.push(String(error)));
  const proof = process.env.SHOPFAQ_WALL_LIGHT_PROOF;
  try {
    const browse = origin + "/?" + new URLSearchParams({dept:"home", category:"壁灯"});
    const search = page.locator("#store-query");
    const status = page.locator("#store-count");
    const list = page.locator("#store-list .store-item");
    await page.goto(browse);
    await list.first().waitFor();
    assert.equal(await status.textContent(), "6 款商品，252 个规格");
    for (const [query, products, skus] of choices) {
      await search.fill(query);
      await search.press("Enter");
      await page.waitForURL(url => url.searchParams.get("q") === query);
      assert.equal(await status.textContent(), products ?
        `${products} 款商品，${skus} 个规格` : "没有符合条件的商品。", query);
      assert.equal(await list.count(), products, query);
    }

    const exact = page.locator("#exact-variant");
    const details = page.locator("#product-key-facts");
    const photo = page.locator("#product-photo img");
    async function selected(sku) {
      await page.waitForFunction(sku => document.querySelector("#exact-variant")?.value === sku, sku);
    }
    async function ask(question, needle) {
      await page.locator("#product-question-input").fill(question);
      await page.locator('#product-question button[type="submit"]').click();
      await page.locator("#product-status").getByText(needle,{exact:false}).waitFor();
      const link = page.locator("#product-status a");
      assert.match(await link.getAttribute("href"), /^https:\/\/(?:www\.)?pablodesigns\.com\//);
    }
    await page.goto(origin + "/#product/" + pixo);
    await selected(pixo);
    await details.getByText("182 厘米",{exact:true}).waitFor();
    await page.locator("#photo-caption").getByText("品牌商品图，安装版本共用外观图",{exact:true}).waitFor();
    const mountedImage = await photo.getAttribute("src");
    await ask("我家没留接线盒，接床头插座可以吗？", "当前是插电壁挂版");
    const hardwired = page.locator('#variant-options button[data-axis="型号"][data-value="Hard-wired"]');
    assert.match(await hardwired.textContent(), /硬接线版/);
    await hardwired.click();
    await selected(hardwiredPixo);
    await details.getByText("硬接线",{exact:true}).waitFor();
    assert.equal(await details.getByText("182 厘米",{exact:true}).count(), 0);
    assert.equal(await photo.getAttribute("src"), mountedImage);
    await ask("那这款能直接接插座吗？", "当前是硬接线版");

    await page.goto(origin + "/#product/" + glass);
    await selected(glass);
    await ask("这个选项含插头套件吗？", "当前选择未加插电壁挂套件");
    await page.locator('#variant-options button[data-axis="壁挂配件"][data-value="Black"]').click();
    await selected(glassKit);
    await details.getByText("插电壁挂",{exact:true}).waitFor();
    await ask("选黑色以后还用开墙接线吗？", "当前规格含黑色插电壁挂套件");
    if (proof && width === 390) await page.locator("#product-consult").screenshot({path:proof + "/consult-390.png"});

    await page.goto(origin + "/#product/" + metal);
    await selected(metal);
    await details.getByText("32 厘米",{exact:true}).waitFor();
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), width);

    await page.goto(origin + "/compare");
    const open = page.locator("#open-picker");
    const picker = page.locator("#picker-query");
    const rows = page.locator(".picker-product");
    for (const [query, name] of [["Pixo 硬接线", /Pixo/], ["Ciro 插电", /Ciro/]]) {
      await open.click();
      await picker.fill(query);
      await rows.first().getByText(name).waitFor();
      assert.equal(await rows.count(), 1);
      await rows.first().getByRole("button",{name:"加入对比",exact:true}).click();
    }
    const mount = page.locator(".compare-table tr").filter({has:page.getByRole("rowheader",{name:"安装方式",exact:true})});
    assert.deepEqual((await mount.locator("td").allTextContents()).sort(), ["插电壁挂","硬接线"].sort());
    assert.deepEqual(errors, []);
    console.log(engine.name(), width, "wall light fixture selection, compare and mobile consultation verified");
  } finally {
    await browser.close();
  }
}

(async () => {
  for (const [browser, width] of [[webkit, 320], [chromium, 390], [firefox, 1440]]) await verify(browser, width);
})().catch(error => {console.error(error); process.exitCode = 1;});
