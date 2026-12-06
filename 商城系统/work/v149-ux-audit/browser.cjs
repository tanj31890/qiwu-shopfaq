const fs=require('node:fs');
const path=require('node:path');
const assert=require('node:assert/strict');
const {chromium}=require(process.env.SHOPFAQ_PLAYWRIGHT);
const [origin,out]=process.argv.slice(2);
const cases=JSON.parse(fs.readFileSync(path.join(__dirname,'cases.json')));
const lock=JSON.parse(fs.readFileSync(path.join(__dirname,'lock.json')));
const reference=JSON.parse(fs.readFileSync(path.join(out,'http.json'))).filter(x=>x.route==='/api/chat');

async function visibleButtons(page) {
  const latest=page.locator('#chat-body article.assistant').last();
  return latest.locator('.followups button').evaluateAll(ns=>ns.map(n=>{
    const r=n.getBoundingClientRect();
    let top=0,bottom=window.innerHeight;
    for(let p=n.parentElement;p;p=p.parentElement) {
      if(/auto|scroll|hidden/.test(getComputedStyle(p).overflowY)) {
        const pr=p.getBoundingClientRect();top=Math.max(top,pr.top);bottom=Math.min(bottom,pr.bottom);
      }
    }
    return {label:(n.innerText||'').trim(),visible_without_scroll:r.height>0 && r.top>=top && r.bottom<=bottom};
  }));
}
async function valueSeen(w,s) {
  const rx={
    'tp-link-archer-ax21-v5-wifi_5ghz_speed':/1201\s*(?:Mbps|兆比特)/i,
    'canon-r50-body-only-white':/329\s*(?:g|克)/i,
    'delonghi-ecam29043sb-pump':/15\s*(?:bar|巴)|Pump Pressure \(bar\).{0,9}15/i,
    'makita-xph14z-length':/\b7\s*(?:in\.|英寸|[”″"]|inch)/i,
    'makita-xph14z-voltage':/18\s*(?:V|伏)/i
  };
  return Boolean(rx[w]?.test(s));
}

async function visit(browser,c,r) {
  const page=await browser.newPage({viewport:{width:1280,height:720}});
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  let signed=null;
  page.on('response',res=>{
    if(new URL(res.url()).pathname==='/api/public-page-selection') signed=res;
  });
  const row={case:c.key,steps:[],readers:[],passed_transport:false};
  try {
    await page.goto(origin+'/?public_sku='+encodeURIComponent(c.sku));
    let body;
    for(const [i,step] of r.steps.entries()) {
      let control;
      if(step.kind==='type') {
        await page.locator('#question').fill(step.input);
        control=page.locator('#send');
      } else {
        control=page.locator('#chat-body article.assistant').last().getByRole('button',{name:step.input,exact:true}).last();
        await control.waitFor({state:'visible',timeout:3500});
      }
      const [chat]=await Promise.all([page.waitForResponse(x=>new URL(x.url()).pathname==='/api/chat',{timeout:10000}),control.click()]);
      body=await chat.json();
      assert.equal(chat.status(),200);
      const request=chat.request().postDataJSON();
      if(i===0) {
        assert.ok(signed && signed.status()===200);
        assert.equal(signed.request().postDataJSON().public_sku,c.sku);
        assert.equal(request.page_selection,(await signed.json()).page_selection);
      } else assert.ok(!request.page_selection);
      await page.waitForFunction(n=>document.querySelectorAll('#chat-body article.assistant').length===n,i+1,{timeout:4500});
      const ui=await visibleButtons(page);
      const actual=(body.parts||[body]).flatMap(p=>(p.citations||[]).map(v=>v.id.replace(/^PUBLIC\//,'')));
      const same=JSON.stringify(actual)===JSON.stringify(step.verified);
      const fromServer=new Set((body.next_actions||[]).filter(a=>a.kind==='reply').map(a=>a.label));
      const tracked=ui.filter(x=>fromServer.has(x.label));
      row.steps.push({kind:step.kind,input:step.input,verified:actual,agrees_with_http:same,interactive_labels:tracked.map(x=>x.label),
        rendered_choices:tracked.length,currently_visible:tracked.filter(x=>x.visible_without_scroll).length,all_dom_buttons:ui.length});
      assert.ok(same);
    }
    row.passed_transport=true;
    const last=page.locator('#chat-body article.assistant').last();
    const chips=last.getByRole('button',{name:/^查看引用原文/});
    for(let i=0;i<await chips.count();i++) {
      const [res]=await Promise.all([page.waitForResponse(x=>new URL(x.url()).pathname==='/api/evidence',{timeout:5000}),chips.nth(i).click()]);
      const e=await res.json();const w=e.id.replace(/^PUBLIC\//,'');const f=lock.targets[w];
      assert.ok(f && c.targets.includes(w));
      await page.locator('#reader-content').waitFor({state:'visible',timeout:4000});
      await page.waitForFunction(p=>document.querySelector('#reader-content')?.innerText.includes(p),e.body.slice(0,Math.min(17,e.body.length)),{timeout:3000});
      const visible=await valueSeen(w,await page.locator('#reader-content').innerText());
      row.readers.push({id:w,correct:res.status()===200 && e.source_url===f.source_url && e.source_record.source_sha256===f.source_sha &&
        e.source_section===f.source_section && e.version==='public-spec-f391ae38d14f12c1' && visible});
      await page.locator('#close-reader').click();
    }
    row.all_targets_read=c.targets.length>0 && c.targets.every(w=>row.readers.some(x=>x.id===w && x.correct));
    row.no_page_errors=errors.length===0;
  } catch(e) {
    row.error=String(e.message).split('\n').slice(0,2).join(' ');
  } finally {await page.close();}
  return row;
}
async function main(){
  const browser=await chromium.launch({executablePath:process.env.SHOPFAQ_EDGE,headless:true});
  try {
    const results=[];
    for(const [i,c] of cases.entries())results.push(await visit(browser,c,reference[i]));
    fs.writeFileSync(path.join(out,'browser.json'),JSON.stringify(results,null,2)+'\n');
    console.log(results.map(r=>[r.case,r.passed_transport,r.readers.length,r.error||'']));
  } finally {await browser.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1});
