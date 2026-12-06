const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {chromium} = require(process.env.SHOPFAQ_PLAYWRIGHT);

async function main() {
  const [origin, out] = process.argv.slice(2);
  const cases = JSON.parse(fs.readFileSync(path.join(out, 'browser-paths.json')));
  const browser = await chromium.launch({executablePath: process.env.SHOPFAQ_EDGE, headless: true});
  const records = [];
  try {
    for (const row of cases) {
      const page = await browser.newPage();
      const errors = [];
      page.on('pageerror', e => errors.push(e.message));
      await page.goto(origin);
      let reply;
      for (const [i, name] of ['选择商品，查厂商资料', ...row.labels].entries()) {
        const button = i === 0 ? page.locator('button.suggestion').filter({hasText:name}).last()
          : page.locator('#chat-body .followups button').filter({hasText:name}).last();
        try {
          await button.waitFor({state:'visible',timeout:7000});
        } catch (error) {
          fs.writeFileSync(path.join(out,'browser-block.json'),JSON.stringify({ref:row.ref,index:i,name,
            url:page.url(),visible_buttons:await page.getByRole('button').allTextContents(),body:(await page.locator('body').innerText()).slice(0,3000)},null,2));
          throw error;
        }
        const [response] = await Promise.all([page.waitForResponse(r => new URL(r.url()).pathname === '/api/chat'),button.click()]);
        assert.equal(response.status(), 200);
        reply = await response.json();
      }
      const citation = reply.citations[0];
      assert.equal(citation.id, 'PUBLIC/' + row.ref);
      const [source] = await Promise.all([page.waitForResponse(r => new URL(r.url()).pathname === '/api/evidence'),
        page.locator('#chat-body').getByRole('button',{name:/^查看引用原文/}).last().click()]);
      const evidence = await source.json();
      assert.equal(source.status(),200);
      assert.equal(evidence.id,citation.id);
      assert.equal(evidence.version,citation.version);
      await page.locator('#reader-content').waitFor({state:'visible'});
      assert.ok((await page.locator('#reader-content').innerText()).includes(row.value));
      assert.deepEqual(errors,[]);
      records.push({ref:row.ref,labels:row.labels,source_sha256:evidence.source_record.source_sha256,reader_visible:true});
      await page.close();
    }
  } finally { await browser.close(); }
  fs.writeFileSync(path.join(out,'rendered-browser.json'),JSON.stringify(records,null,2));
  console.log('Rendered evidence for',records.length,'distinct fields');
}
main().catch(e => {console.error(e);process.exitCode=1;});
