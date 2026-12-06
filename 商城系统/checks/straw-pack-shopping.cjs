const assert = require("node:assert/strict");
const {chromium, firefox, webkit} = require("playwright");

const origin = new URL(process.argv[2] || "http://127.0.0.1:9031").origin;
const two = "RETAIL-gir-31226427768921";
const five = "RETAIL-gir-31226427867225";
const ten = "RETAIL-gir-31226427932761";
const packs = ["10 根装", "2 根装"];

async function verify(browserType, width) {
  const browser = await browserType.launch();
  try {
    const page = await browser.newPage({viewport:{width,height:850},reducedMotion:"reduce"});
    page.setDefaultTimeout(15000);
    const filter = new URLSearchParams({category:"随行吸管",axis:"尺寸",option:"2-Pack"});
    await page.goto(origin + "/?" + filter, {waitUntil:"domcontentloaded"});
    const hit = page.locator("#store-list .store-item").filter({hasText:"包装规格 2 根装"});
    await hit.waitFor();
    assert.equal(await page.locator("#store-axis option:checked").textContent(),"包装规格");
    assert.match(await page.locator("#store-option option:checked").textContent(),/^2 根装/);
    await hit.click();
    await page.waitForFunction(sku => location.hash.includes(sku),two);
    const group = page.getByRole("group",{name:"包装规格",exact:true});
    await group.getByRole("button",{name:"2 根装",exact:true}).waitFor();
    assert.equal(await group.getByRole("button",{name:/^5 根装/}).isDisabled(),true);
    await page.locator("#quantity-plus").click();
    assert.equal(await page.locator("#purchase-count").textContent(),"2 份 · 共 4 根");
    assert.equal(await page.locator("#quantity-label").textContent(),"选择份数");
    assert.equal(await page.locator("#product-price span").textContent(),"每份");
    const field = page.locator("#product-fields").getByRole("button",{name:"包装规格",exact:true});
    await field.click();
    await page.locator(".consult-pack-total").getByText("合计 4 根吸管",{exact:true}).waitFor();
    await page.locator("#save-selection").click();
    await page.locator("#variant-combinations summary").click();
    const combinations = page.locator("#exact-variant");
    await combinations.selectOption(five);
    await page.waitForFunction(sku => location.hash.includes(sku),five);
    assert.equal(await page.locator("#purchase-count").textContent(),"缺货");
    await combinations.selectOption(ten);
    await page.waitForFunction(sku => location.hash.includes(sku),ten);
    await page.locator("#save-selection").click();
    await page.locator("#open-selection").click();
    const rows = page.locator("#saved-items .saved-row");
    const twoRow = rows.filter({has:page.locator(`a[href*="${two}"]`)});
    await twoRow.getByText("2 份 · 共 4 根",{exact:true}).waitFor();
    await twoRow.locator("[data-quantity=minus]").click();
    await twoRow.getByText("1 份 · 共 2 根",{exact:true}).waitFor();
    await page.locator(".basket-total").getByText("已选 2 份",{exact:true}).waitFor();
    await twoRow.locator("[data-compare]").check();
    await rows.filter({has:page.locator(`a[href*="${ten}"]`)}).locator("[data-compare]").check();
    const packaging = table => table.getByRole("row").filter({
      has:page.getByRole("rowheader",{name:"包装规格",exact:true}),
    });
    const inline = packaging(page.locator(".basket-table"));
    assert.deepEqual((await inline.locator("td").allTextContents()).sort(),packs);
    await page.locator(".open-full-compare").click();
    const full = page.locator(".compare-table");
    await full.waitFor();
    assert.deepEqual(new URL(page.url()).searchParams.getAll("sku").sort(),[two,ten]);
    assert.deepEqual((await packaging(full).locator("td").allTextContents()).sort(),packs);
    assert.equal(await full.getByRole("rowheader",{name:"尺寸",exact:true}).count(),0);

    // The same raw axis/value on an unverified item keeps the ordinary unit.
    assert.deepEqual(await page.evaluate(async () => {
      const {packLabel,purchaseQuantityLabel} = await import("/store-locale.js");
      const other = {id:"ordinary",attributes:{"尺寸":"2-Pack"}};
      return [packLabel(other),purchaseQuantityLabel(other,2)];
    }),["","2 件"]);
    console.log(`${browserType.name()} ${width}px: verified straw filtering, proof, basket and comparison`);
  } finally {
    await browser.close();
  }
}

Promise.all([[chromium,390],[firefox,1280],[webkit,320]].map(([browser,width])=>verify(browser,width)))
  .catch(error => {
    console.error(error);
    process.exitCode = 1;
  });
