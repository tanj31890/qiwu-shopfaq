const assert = require("node:assert/strict");
const {createHash} = require("node:crypto");
const {get} = require("node:http");
const {gunzipSync} = require("node:zlib");
const {chromium, firefox, webkit} = require("playwright");

const origin = new URL(process.argv[2] || "http://127.0.0.1:8769").origin;
const skuPath = id => "/#product/" + encodeURIComponent(id);
const sourceName = url => new URL(url).pathname.split("/").at(-1);
const hash = bytes => createHash("sha256").update(bytes).digest("hex");
const byKey = ([a], [b]) => a.localeCompare(b);
const colourOf = sku => sku.attributes["颜色"];
const colours = item => [...new Set(item.variants.map(colourOf).filter(Boolean))];
const dress = "RETAIL-primary-7719293714491";
const shirt = "RETAIL-primary-7719294828603";
const swimTop = "RETAIL-primary-7513912344635";
const dressFiles = new Map([
  ["Kids-long-sleeve-popover-dress-in-plaid_lollipop-multi-plaid_P.jpg", "primary-plaid-dress-red"],
  ["Kids-long-sleeve-popover-dress-in-plaid_navy-forest-plaid_P.jpg", "primary-plaid-dress-navy"],
  ["Kids-long-sleeve-popover-dress-in-plaid_lollipop-multi-plaid_main.jpg", "primary-plaid-dress-front"],
  ["Kids-long-sleeve-popover-dress-in-plaid_lollipop-multi-plaid_alt.jpg", "primary-plaid-dress-detail"],
]);
const dressHashes = {
  "primary-plaid-dress-detail.webp": "461a357472dc7a3031c7a93e92238846dd873b9356446bb7ea7298f13c2895ec",
  "primary-plaid-dress-front.webp": "5df78ebc5ec68f8862207e92843e8b1c0c9cebfd4ca4b71515a4f4d6ed964215",
  "primary-plaid-dress-navy.webp": "52f35e6a6b55a15a752c36de200253f1be8190f025ae8e7443c3a72f0701bd05",
  "primary-plaid-dress-red.webp": "1db1519594ac60bdfc8548078fb6c9f5a9d2cfb8c235b487b6fcdd993d59a8d8",
};

function readCatalogue() {
  return new Promise((resolve, reject) => {
    get(origin + "/api/store/catalogue", {headers: {"Accept-Encoding": "identity"}}, response => {
      const chunks = [];
      response.on("data", chunk => chunks.push(chunk));
      response.on("error", reject);
      response.on("end", () => {
        try {
          assert.equal(response.statusCode, 200);
          const buffer = Buffer.concat(chunks);
          const body = response.headers["content-encoding"] === "gzip" ? gunzipSync(buffer) : buffer;
          resolve(JSON.parse(body).products);
        } catch (error) {
          reject(error);
        }
      });
    }).on("error", reject);
  });
}

function verifyCatalogue(items) {
  // Snapshot of the published catalogue taken before adding the local photos.
  // Account for every SKU, including the six sizes with no brand photo.
  const rows = items.map(item => [
    item.id, item.source_url, item.image, item.gallery,
    item.variants.map(sku => [sku.id, Object.entries(sku.attributes).sort(), sku.image || null]).sort(byKey),
  ]).sort(byKey);
  assert.equal(items.length, 29);
  assert.equal(items.reduce((sum, item) => sum + colours(item).length, 0), 130);
  assert.equal(hash(JSON.stringify(rows)), "d87a55c01548eb595c21111ee04e152711bec2821c063842cceb14c74af3d806",
    "Published apparel SKU, colour, size, source page or original photo changed");
}

function photoPath(item, url, manifest) {
  if (!url) return;
  if (item.id === dress && dressFiles.has(sourceName(url))) {
    return "/store-thumbs/" + dressFiles.get(sourceName(url)) + ".webp";
  }
  return manifest[url] ? "/catalogue-details/" + manifest[url] : undefined;
}

async function verifyAssets(page, items, manifest) {
  const verifiedSources = new Map();
  const localPaths = new Set();
  for (const item of items) {
    const sources = new Set([item.image, ...item.gallery, ...item.variants.map(sku => sku.image)].filter(Boolean));
    for (const source of sources) {
      const path = photoPath(item, source, manifest);
      assert.ok(path, `${item.id}: no local asset for ${source}`);
      if (item.id !== dress) verifiedSources.set(source, manifest[source]);
      localPaths.add(path);
    }
  }
  // Independent snapshot of the audited Primary source URLs and their encoded WebP contents.
  assert.equal(verifiedSources.size, 154);
  assert.equal(hash(JSON.stringify([...verifiedSources].sort(byKey))),
    "ff2b94613d48a56abb39f28184898e9fdc09d160b7f7f78bc01266f014992542",
    "An original brand photo no longer maps to the audited local bytes");
  const paths = [...localPaths];
  for (let offset = 0; offset < paths.length; offset += 12) {
    await Promise.all(paths.slice(offset, offset + 12).map(async path => {
      await page.evaluate(async path => {
        const image = new Image();
        image.src = path;
        await image.decode();
        if (Math.min(image.naturalWidth, image.naturalHeight) < 160) throw Error("Undersized image " + path);
      }, path);
      const response = await page.request.get(origin + path);
      assert.equal(response.status(), 200, path);
      assert.match(response.headers()["content-type"], /^image\/webp\b/, path);
      const file = path.split("/").at(-1);
      assert.equal(hash(await response.body()), dressHashes[file] || file.replace(/\.webp$/, ""), path);
      await response.dispose();
    }));
  }
  return paths.length;
}

function option(page, axis, value) {
  return page.locator(`#variant-options button[data-axis=${JSON.stringify(axis)}][data-value=${JSON.stringify(value)}]`);
}

async function expectPhoto(container, expected, label) {
  const image = container.locator("img:visible").first();
  const page = image.page();
  let loaded;
  try {
    await image.scrollIntoViewIfNeeded();
    const element = await image.elementHandle();
    await page.waitForFunction(img => img.complete && img.naturalWidth > 0, element, {timeout: 8000});
    loaded = await image.evaluate(async element => {
      await element.decode();
      return [element.currentSrc, element.naturalWidth, element.naturalHeight];
    });
  } catch (error) {
    throw new Error(label + " failed to load " + expected, {cause: error});
  }
  assert.equal(loaded[0], origin + expected, label);
  assert.ok(Math.min(loaded[1], loaded[2]) >= 160, label);
}

async function selectColour(page, item, colour) {
  const control = option(page, "颜色", colour);
  await control.waitFor();
  if (await control.isDisabled()) {
    // Change to a size common to the two colours where the current pair is unavailable.
    const from = item.variants.find(sku => sku.id === selectedSkuId(page));
    const matching = item.variants.find(sku => colourOf(sku) === colour &&
      item.variants.some(other => colourOf(other) === colourOf(from) && other.attributes["尺码"] === sku.attributes["尺码"]));
    if (matching) {
      await option(page, "尺码", matching.attributes["尺码"]).click();
    }
  }
  assert.ok(await control.isEnabled(), `${item.id}: colour ${colour} cannot be selected from this size`);
  const previous = item.variants.find(sku => sku.id === selectedSkuId(page));
  await control.click();
  assert.equal(await control.getAttribute("aria-pressed"), "true");
  const sku = item.variants.find(sku => sku.id === selectedSkuId(page));
  assert.deepEqual(sku?.attributes, {...previous.attributes, "颜色": colour});
  assert.equal(new URL(page.url()).hash.split("?")[0], skuPath(sku.id).slice(1));
  assert.equal(await page.locator("#exact-variant").inputValue(), sku.id);
  return sku;
}

function selectedSkuId(page) {
  return decodeURIComponent(new URL(page.url()).hash.split("?")[0].replace(/^#product\//, ""));
}

async function expectZoom(page, expected, label) {
  await page.locator("#open-product-photo").click();
  await expectPhoto(page.locator("#product-photo-large"), expected, label + " large photo");
  const zoom = page.locator("#product-photo-zoom");
  await zoom.click();
  assert.equal(await zoom.getAttribute("aria-pressed"), "true");
  await expectPhoto(page.locator("#product-photo-large"), expected, label + " zoomed photo");
  await page.getByRole("button", {name: "关闭大图"}).click();
}

async function verifyColour(page, item, sku, manifest) {
  const label = item.id + " " + colourOf(sku) + " " + sku.id;
  await page.locator("#gallery-loading").waitFor({state: "hidden"});
  const caption = page.locator("#photo-caption");
  const scope = page.locator(".consult-scope-photo");
  if (!sku.image) {
    assert.equal(item.id, swimTop);
    assert.equal(colourOf(sku), "pink-hibiscus");
    assert.match(await caption.textContent(), /所选配色暂无专属图/, label);
    assert.equal(await scope.locator("img").count(), 0, label);
    assert.equal(await option(page, "颜色", colourOf(sku)).locator("img").count(), 0, label);
    await page.locator("#open-product-photo").click();
    assert.match(await page.locator("#photo-dialog-status").textContent(), /所选配色暂无专属图/, label);
    await page.getByRole("button", {name: "关闭大图"}).click();
    return;
  }
  const expected = photoPath(item, sku.image, manifest);
  assert.ok(expected, `${label}: no local mapping for ${sourceName(sku.image)}`);
  assert.doesNotMatch(await caption.textContent(), /暂无专属图|暂不可用/, label);
  await expectPhoto(page.locator("#product-photo"), expected, label + " main photo");
  await expectPhoto(scope, expected, label + " consultation");
  await expectPhoto(option(page, "颜色", colourOf(sku)), expected, label + " colour option");
  await expectZoom(page, expected, label);
}

async function verifyStyle(page, item, manifest) {
  const start = item.variants.find(sku => sku.image);
  await page.goto(origin + skuPath(start.id), {waitUntil: "domcontentloaded"});
  await page.locator("#selected-title").getByText(item.name, {exact: true}).waitFor();
  assert.equal(await page.locator("#product-source").getAttribute("href"), item.source_url);
  for (const colour of [...colours(item), colourOf(start)]) {
    const sku = await selectColour(page, item, colour);
    await verifyColour(page, item, sku, manifest);
  }
  const withOtherSize = item.variants.find(sku => colourOf(sku) === colourOf(start) &&
    sku.attributes["尺码"] !== start.attributes["尺码"]);
  if (withOtherSize) {
    await option(page, "尺码", withOtherSize.attributes["尺码"]).click();
    assert.equal(await page.locator("#exact-variant").inputValue(), withOtherSize.id);
    await verifyColour(page, item, withOtherSize, manifest);
  }
  const angle = item.gallery.find(url => photoPath(item, url, manifest) !== photoPath(item, start.image, manifest));
  if (angle) {
    await page.locator("#gallery-next").click();
    await page.locator("#gallery-loading").waitFor({state: "hidden"});
    await expectPhoto(page.locator("#product-photo"), photoPath(item, angle, manifest), item.id + " next angle");
    assert.match(await page.locator("#photo-caption").textContent(), /品牌商品图/);
    await page.locator("#gallery-prev").click();
    await page.locator("#gallery-loading").waitFor({state: "hidden"});
    await expectPhoto(page.locator("#product-photo"), photoPath(item, start.image, manifest), item.id + " first angle restored");
  }
}

async function verifyOtherPages(page, items, manifest) {
  const samples = [
    [shirt, "RETAIL-primary-43821397835835", "navy-forest-plaid", "Kids-long-sleeve-button-down-shirt-in-plaid_navy-forest-plaid_P.jpg"],
    ["RETAIL-primary-7939613261883", "RETAIL-primary-44334995800123", "strawberry-elmo", "bundles-kids-sesame-beanie-mitten-set_strawberry-elmo_P.jpg"],
  ].map(([id, skuId, colour, source]) => {
    const item = items.find(item => item.id === id);
    const sku = item.variants.find(sku => sku.id === skuId);
    assert.equal(colourOf(sku), colour);
    assert.equal(sourceName(sku.image), source);
    return {item, sku};
  });
  const query = new URLSearchParams(samples.map(({sku}) => ["sku", sku.id]));
  await page.goto(origin + "/compare?" + query, {waitUntil: "domcontentloaded"});
  const products = page.locator(".comparison-product");
  for (const [index, {item, sku}] of samples.entries()) {
    const card = products.nth(index);
    await card.locator("h3 a").waitFor();
    const href = new URL(await card.locator("h3 a").getAttribute("href"), origin);
    assert.equal(href.hash, skuPath(sku.id).slice(1));
    await expectPhoto(card.locator(".compare-photo"), photoPath(item, sku.image, manifest), sku.id + " comparison photo");
  }
  await products.first().locator("h3 a").click();
  const [{item, sku}] = samples;
  await page.locator("#selected-title").getByText(item.name, {exact: true}).waitFor();
  assert.equal(await page.locator("#exact-variant").inputValue(), sku.id);
  await verifyColour(page, item, sku, manifest);

  const filters = new URLSearchParams({q: item.id, axis: "颜色", option: colourOf(sku)});
  await page.goto(origin + "/?" + filters, {waitUntil: "domcontentloaded"});
  const link = page.locator(`#store-list [data-product=${JSON.stringify(item.id)}]`);
  await link.waitFor();
  const href = await link.getAttribute("href");
  const listedSku = item.variants.find(variant => skuPath(variant.id).slice(1) === href);
  assert.equal(colourOf(listedSku), colourOf(sku));
  await expectPhoto(link.locator(".media"), photoPath(item, sku.image, manifest), sku.id + " matching listing photo");
  await link.click();
  assert.equal(await page.locator("#exact-variant").inputValue(), listedSku.id);
  await verifyColour(page, item, listedSku, manifest);
}

async function verifyMissingColourAcrossPages(page, items, manifest) {
  const item = items.find(item => item.id === swimTop);
  const missing = item.variants.find(sku => colourOf(sku) === "pink-hibiscus");
  const pictured = item.variants.find(sku => sku.image && sku.attributes["尺码"] === missing.attributes["尺码"]);
  const filters = new URLSearchParams({q: item.id, axis: "颜色", option: colourOf(missing)});
  await page.goto(origin + "/?" + filters, {waitUntil: "domcontentloaded"});
  const listing = page.locator(`#store-list [data-product=${JSON.stringify(item.id)}] .media`);
  await listing.getByText("所选配色暂无实拍").waitFor();
  assert.equal(await listing.locator("img").count(), 0);

  // An already saved line can survive a stock change. Seed that state without placing an order.
  await page.evaluate(ids => {
    localStorage.setItem("shopfaq:shopping:v1", JSON.stringify({
      favorites: [], saved: ids.map(id => ({id, count: 1})),
    }));
  }, [missing.id, pictured.id]);
  await page.reload({waitUntil: "domcontentloaded"});
  await page.locator("#open-selection").click();
  const basket = page.locator("#saved-items");
  const row = id => basket.locator(`.saved-row[data-line=${JSON.stringify(id)}]`);
  const missingRow = row(missing.id);
  await missingRow.getByText("所选配色暂无实拍").waitFor();
  assert.equal(await missingRow.locator("img").count(), 0);
  await expectPhoto(row(pictured.id).locator(".basket-photo"), photoPath(item, pictured.image, manifest), pictured.id + " saved photo");
  await page.locator("#close-saved").click();

  const comparison = new URLSearchParams([["sku", missing.id], ["sku", pictured.id]]);
  await page.goto(origin + "/compare?" + comparison, {waitUntil: "domcontentloaded"});
  const card = id => page.locator(".comparison-product").filter({
    has: page.locator(`h3 a[href$=${JSON.stringify(skuPath(id).slice(1))}]`),
  }).locator(":scope > .compare-photo");
  const missingCard = card(missing.id);
  await missingCard.getByText("暂无配色图").waitFor();
  assert.equal(await missingCard.locator("img").count(), 0);
  await expectPhoto(card(pictured.id), photoPath(item, pictured.image, manifest), pictured.id + " comparison photo");
}

async function run(engine, width, items, allItems, assets) {
  const browser = await engine.launch();
  try {
    const context = await browser.newContext({viewport: {width, height: 900}, hasTouch: width < 700, reducedMotion: "reduce"});
    const page = await context.newPage();
    page.setDefaultTimeout(8000);
    await context.route("**/*", route => {
      const request = route.request();
      return request.resourceType() === "image" && new URL(request.url()).origin !== origin ? route.abort() : route.continue();
    });
    await page.goto(origin + skuPath(items[0].variants[0].id), {waitUntil: "domcontentloaded"});
    const manifest = await page.evaluate(() => import("/store-local-photos.js").then(module => module.default, () => ({})));
    for (const item of items) await verifyStyle(page, item, manifest);
    await verifyOtherPages(page, allItems, manifest);
    await verifyMissingColourAcrossPages(page, allItems, manifest);
    if (assets) console.log("Decoded and matched audited asset bytes:", await verifyAssets(page, allItems, manifest));
    console.log(engine.name(), width, "verified styles:", items.length);
  } finally {
    await browser.close();
  }
}

async function main() {
  const items = (await readCatalogue()).filter(item =>
    item.category === "服饰" && item.brand === "Primary" && item.source_url && colours(item).length > 1);
  verifyCatalogue(items);
  const configurations = [[chromium, 390], [webkit, 320], [firefox, 1280]];
  const results = await Promise.allSettled(configurations.map(([engine, width], partition) =>
    run(engine, width, items.filter((_, index) => index % configurations.length === partition), items, partition === 0)));
  for (const result of results) {
    if (result.status === "rejected") console.error(result.reason);
  }
  assert.ok(results.every(result => result.status === "fulfilled"), "Apparel photo regression");
}

main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
