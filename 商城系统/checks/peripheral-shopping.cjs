const assert = require("node:assert/strict");
const {chromium, webkit, firefox} = require("playwright");

const origin = new URL(process.argv[2] || "http://127.0.0.1:8768").origin;
const searches = [
  ["日语键位键盘", 3, "日规"],
  ["德语键位 V5 8K 茶轴", 1, "ISO"],
  ["美规 V5 8K 茶轴", 1, "V5 8K"],
  ["法语键位 K4 Max 红轴", 1, "K4 Max"],
  ["J1 热插拔 茶轴", 1, "J1"],
  ["裸套件 V5 8K", 0],
  ["蓝牙 V5 8K", 0],
  ["蓝牙 K3 HE", 1, "K3 HE"],
];

async function verify(engine, width) {
  const browser = await engine.launch();
  const page = await browser.newPage({viewport: {width, height: 900}, reducedMotion: "reduce"});
  const errors = [];
  page.on("pageerror", error => errors.push(String(error)));
  await page.route(url => url.origin !== origin, route => route.abort());
  try {
    await page.goto(origin + "/?" + new URLSearchParams({dept: "tech", category: "电脑外设"}));
    const items = page.locator("#store-list .store-item");
    await items.first().waitFor();
    assert.match(await page.locator("#store-count").textContent(), /^67 款商品，230 个规格$/);
    await page.locator('#market-backdrop img[src="/store-mist-peripherals.webp"]').waitFor();
    for (const [query, count, text] of searches) {
      await page.locator("#store-query").fill(query);
      await page.locator("#store-query").press("Enter");
      await page.waitForURL(url => url.searchParams.get("q") === query);
      assert.equal(await items.count(), count, query);
      if (text) assert.ok((await items.first().textContent()).includes(text), query);
    }

    await page.goto(origin + "/compare");
    await page.locator("#open-picker").click();
    await page.locator("#picker-query").fill("德语键位 V5 8K 茶轴");
    const results = page.locator(".picker-product");
    await results.first().getByText(/V5 8K.*ISO/).waitFor();
    assert.equal(await results.count(), 1);

    const cases = [
      ["43028760559705", "这要自己买轴和键帽组装吗？", "是成品版，随键盘装好轴体和键帽"],
      ["47719961165913", "实体键位是德语的还是美式？", "所选规格的实体键位为 德语 ISO"],
      ["43185337401433", "这是 ANSI 键位吗？", "所选规格的实体键位为 德语 ISO"],
      ["43170640363609", "蓝牙的回报率有多少？", "蓝牙 125 Hz"],
      ["44568107417689", "蓝牙能到 8000Hz 吗？", "品牌这页没有给出蓝牙回报率"],
      ["42605881819225", "可以换轴吗？", "所选款标明支持热插拔"],
      ["42606929838169", "这个支持热插拔吗？", "当前所选规格未标注热插拔"],
    ];
    for (const [id, question, answer] of cases) {
      const sku = "RETAIL-keychron-" + id;
      await page.goto(origin + "/#product/" + sku, {waitUntil: "domcontentloaded"});
      await page.waitForFunction(sku => document.querySelector("#exact-variant")?.value === sku, sku);
      await page.locator("#product-question-input").fill(question);
      await page.locator('#product-question button[type="submit"]').click();
      await page.locator("#product-status").getByText(answer, {exact: false}).waitFor();
    }
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), width);
    assert.deepEqual(errors, []);
    console.log(engine.name(), width, "peripheral search, compare and selected-SKU answers passed");
  } finally {
    await browser.close();
  }
}

(async () => {
  for (const [engine, width] of [[webkit, 320], [chromium, 390], [firefox, 1440]]) {
    await verify(engine, width);
  }
})().catch(error => {console.error(error); process.exitCode = 1;});
