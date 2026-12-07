const assert = require('node:assert/strict');
const { chromium } = require(process.env.SHOPFAQ_PLAYWRIGHT);

async function main() {
  const browser = await chromium.launch({executablePath: process.env.SHOPFAQ_EDGE, headless: true});
  try {
    const page = await browser.newPage();
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.goto(process.argv[2]);
    async function ask(text) {
      const [response] = await Promise.all([
        page.waitForResponse(r => new URL(r.url()).pathname === '/api/chat' && r.request().method() === 'POST'),
        (async () => {
          await page.locator('#question').fill(text);
          await page.locator('#send').click();
        })(),
      ]);
      assert.equal(response.status(), 200);
      return response.json();
    }
    await ask('我买的是 Osprey Daylite Plus 20L，包裹已经到了。');
    const reply = await ask('按官网配置，侧边网袋是放水瓶的吗？我这一单实际附没附水袋？');
    assert.equal(reply.parts.length, 2);
    assert.equal(reply.parts[0].citations[0].id, 'PUBLIC/osprey-daylite-plus-20l-water_bottle_pockets');
    assert.ok(reply.parts[1].missing.includes('authorization'));
    assert.equal(reply.parts[1].citations.length, 0);
    await page.locator('#chat-body').getByText(/选择本人订单和对应商品/).last().waitFor();
    const [evidence] = await Promise.all([
      page.waitForResponse(r => new URL(r.url()).pathname === '/api/evidence'),
      page.locator('#chat-body').getByRole('button', {name: /查看引用原文：Osprey Daylite Plus 20L Water bottle pockets/}).click(),
    ]);
    assert.equal(evidence.status(), 200);
    assert.ok((await evidence.json()).source_record.source_sha256);
    await page.locator('#reader-content').getByText(/Dual water bottle side mesh pockets/).first().waitFor();
    assert.deepEqual(errors, []);
    console.log('Browser confirmed both parts and opened the cited source.');
  } finally {
    await browser.close();
  }
}
main().catch(error => { console.error(error); process.exitCode = 1; });
