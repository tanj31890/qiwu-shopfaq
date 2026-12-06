
const assert = require("node:assert/strict");
const {writeFileSync} = require("node:fs");
const {chromium} = require("playwright");

const root = process.argv[2] || "http://127.0.0.1:8767";
const target = process.argv[3] || "compare-review.json";
const screenshots = process.argv[4];
const widths = [320,390,768,1024,1440];
const categories = ["饮品","服饰","家居收纳","食品","玩具"];
const cases = ["空态与键盘选品","原链接与同类推荐","双列商品资料与横向滚动","三列上限与移除","同款更换规格",
  "失效与重复链接","只看差异","缺货规格和原始资料","搜索零结果、重置与加载更多","高级核验与旧接口"];

const pathFor = entries => "/compare?" + entries.map(id=>"sku=" + encodeURIComponent(id)).join("&");
const ids = group => group.variants.map(v=>v.id);
const open = (page,path) => page.goto(root + path,{waitUntil:"domcontentloaded"});
async function count(page,expected) {
  await page.locator("#compare-count").getByText(expected,{exact:true}).waitFor();
}
async function fieldsetReady(page) {
  await page.locator('#jobs fieldset').first().waitFor();
  await page.locator('#field-help-submit:not(:disabled)').waitFor();
}
async function verifyMixedEvidence(page) {
  const skus=["RETAIL-umbra-42839284056200","RETAIL-umbra-31248991584392","RETAIL-umbra-34629636718728"];
  await open(page,pathFor(skus)+"&diff=1");
  await count(page,"已选 3 / 3 个规格");
  const table=page.locator("#compare-table-scroll");
  const material=table.getByRole("row").filter({has:page.getByRole("rowheader",{name:"材质",exact:true})});
  const values=material.getByRole("cell");
  assert.deepEqual(await values.allTextContents(),["再生塑料、木材","金属篮、木质钩头","资料未列明"]);
  assert.deepEqual(await material.evaluate(row=>[...row.querySelectorAll("td")].map(
    cell=>getComputedStyle(cell).backgroundColor===getComputedStyle(row.cells[1]).backgroundColor
  )),[true,true,false]);
  const columns=page.getByRole("group",{name:"定位商品列"});
  if (await columns.isVisible()) await columns.getByRole("button",{name:/第 3 列/}).press("Enter");
  const offset=await table.evaluate(element=>element.scrollLeft);
  const toggle=page.getByRole("button",{name:/查看待核对资料/});
  await toggle.press("Enter");
  await page.waitForFunction(()=>{
    const label=document.activeElement;
    if (!label?.matches(".compare-table tbody th[scope=row]") || label.closest(".row-different")) return false;
    const rect=label.getBoundingClientRect();
    const navigation=document.querySelector(".compare-column-nav");
    const navigationBottom=navigation?.getBoundingClientRect().bottom || 0;
    return rect.top>=Math.max(0,navigationBottom)-1 && rect.bottom<=innerHeight;
  });
  assert.equal(await table.evaluate(element=>element.scrollLeft),offset);
  assert.equal(await page.getByRole("button",{name:/收起待核对资料/}).getAttribute("aria-expanded"),"true");
}
async function layout(page) {
  assert.equal(await page.getByRole("heading",{level:1}).count(),1);
  assert.equal(await page.locator('nav a[aria-current="page"]').textContent(),"商品对比");
  assert.equal(await page.locator(".compare-toolbar").isVisible(),true);
  const metrics=await page.evaluate(()=>({width:innerWidth,scroll:document.documentElement.scrollWidth,
    scale:parseFloat(getComputedStyle(document.querySelector(".compare-toolbar")).fontSize),
    font:getComputedStyle(document.querySelector("h1")).fontFamily}));
  assert.ok(metrics.scroll<=metrics.width+1,JSON.stringify(metrics));
  assert.ok(metrics.scale>=16);
  assert.match(metrics.font,/Songti|Serif|SimSun|serif/);
}
async function main() {
  let catalogue;
  for (let tries=0;tries<50;tries++) {
    try {
      // Keep the Node setup request uncompressed. Browsers exercise gzip in the scenarios below.
      const response=await fetch(root+"/api/store/catalogue",{headers:{"Accept-Encoding":"identity"}});
      if (response.ok) { catalogue=await response.json(); break; }
    } catch {}
    await new Promise(resolve=>setTimeout(resolve,500));
  }
  assert.ok(catalogue, "本地商品目录未就绪。");
  const data=catalogue.products;
  const skuIndex=new Map(data.flatMap(product=>product.variants.map(variant=>[variant.id,variant])));
  const currency=new Intl.NumberFormat("zh-CN",{style:"currency",currency:"CNY",maximumFractionDigits:2});
  const empress=data.find(p=>p.original_name==="Empress Grey");
  const tea=data.find(p=>p.original_name==="Orange Spice");
  const multi=data.find(p=>p.brand==="Primary" && p.variants.filter(v=>v.stock).length>=3);
  const noStock=data.find(p=>p.source_url && p.variants.some(v=>v.stock===0));
  const off=noStock.variants.find(v=>v.stock===0);
  const browser=await chromium.launch({headless:true});
  const runs=widths.flatMap((width,i)=>cases.map((name,j)=>({round:i*cases.length+j+1,width,category:categories[i],name,index:j})));
  const outcomes=[];
  async function run(runInfo) {
    const {width,index,category}=runInfo;
    const cohort=data.filter(product=>product.category===category);
    const [p1,p2,p3,p4]=cohort;
    const keys=[p1,p2,p3,p4].map(group=>group.variants.find(v=>v.stock)?.id||ids(group)[0]);
    const live=index===1 || (width===1440 && index===2);
    const reduced=index===0 || index===7;
    const page=await browser.newPage({
      viewport:{width,height:width<500?844:900}, hasTouch:width<500,
      isMobile:width<500,reducedMotion:reduced?"reduce":"no-preference"
    });
    page.setDefaultTimeout(12000);
    const errors=[];
    const hits={expert:0};
    page.on("pageerror",error=>errors.push(error.message));
    page.on("request",req=> {
      if(new URL(req.url()).pathname==="/api/commerce/comparison") hits.expert++;
    });
    if (!live) await page.route("https://cdn.shopify.com/**",route=>route.abort());
    try {
      if(index===0){
        await open(page,"/compare");
        await count(page,"还未选择商品");
        assert.equal(await page.locator("#compare-content p").count(),1);
        const stocked=new Set(data.filter(product=>product.variants.some(variant=>variant.stock>0)).map(product=>product.id));
        const pairs=[["RETAIL-yamazaki-7879285899351","RETAIL-yamazaki-7763158171735"],
          ["RETAIL-keychron-9679400239193","RETAIL-keychron-8113885184089"]];
        assert.equal(await page.locator(".pair-choice").count(),pairs.filter(ids=>ids.every(id=>stocked.has(id))).length);
        for (const starter of await page.locator(".pair-choice").all()) {
          const pictures=starter.locator("img");
          assert.equal(await pictures.count(),2);
          assert.ok(await pictures.evaluateAll(images=>images.every(image=>new URL(image.src).pathname.startsWith("/store-thumbs/"))));
          await starter.click();
          await count(page,"已选 2 / 3 个规格");
          const chosen=new URL(page.url()).searchParams.getAll("sku").map(id=>skuIndex.get(id));
          assert.equal(chosen.length,2);
          assert.ok(chosen.every(variant=>variant?.stock>0));
          const prices=chosen.map(variant=>variant.price_cents);
          const gap=page.getByRole("row").filter({has:page.getByRole("rowheader",{name:"与最低单价相差",exact:true})});
          const minimum=Math.min(...prices);
          const equal=prices.every(price=>price===minimum);
          assert.deepEqual(await gap.locator("td").allTextContents(),
            prices.map(price=>equal ? "同价" : price===minimum ? "最低价" : "+"+currency.format((price-minimum)/100)));
          await page.locator("#differences-only").check();
          assert.equal(await gap.count(),equal ? 0 : 1);
          const quantity=page.getByRole("rowheader",{name:"可选数量",exact:true});
          assert.equal(await quantity.count(),new Set(chosen.map(variant=>variant.stock)).size>1 ? 1 : 0);
          await page.locator("#clear-comparison").click();
        }
        await page.locator("#open-picker").focus();
        await page.keyboard.press("Enter");
        await page.locator("#compare-picker[open]").waitFor();
        assert.equal(await page.locator("#picker-query").evaluate(el=>el===document.activeElement),true);
        assert.equal(await page.locator("#compare-picker").evaluate(el=>getComputedStyle(el).animationName),"none");
        await page.keyboard.press("Escape");
        await page.locator("#compare-picker[open]").waitFor({state:"hidden"});
        assert.equal(await page.locator("#open-picker").evaluate(el=>el===document.activeElement),true);
        await page.locator("#open-picker").click();
        await page.locator("#picker-query").fill(p1.name);
        const firstChoice=page.locator(".picker-product").filter({hasText:p1.name}).first();
        const variant=skuIndex.get(await firstChoice.locator("select").inputValue());
        const price=Number.isInteger(variant.price_cents) ? currency.format(variant.price_cents/100) : "";
        assert.equal(await firstChoice.locator("output").textContent(),
          [price, variant.stock ? "可选 " + variant.stock + " 件" : "缺货"].filter(Boolean).join(" · "));
        await firstChoice.getByRole("button",{name:"加入对比"}).click();
        await count(page,"已选 1 / 3 个规格");
      } else if(index===1){
        await open(page,"/compare?product=Empress+Grey&condition=100+g+loose");
        await count(page,"已选 1 / 3 个规格");
        await page.locator(".compare-single").getByText(empress.name,{exact:true}).waitFor();
        assert.match(await page.locator(".compare-single").innerText(),/100 克 散装茶/);
        assert.equal(await page.locator("#advanced").getAttribute("open"),null);
        assert.equal(hits.expert,0);
        const hint=page.locator(".suggestion-row").first();
        assert.match(await hint.getAttribute("aria-label"),/将.+加入对比/);
        await hint.click();
        await page.locator(".picker-product").first().getByRole("button",{name:"加入对比"}).click();
        await count(page,"已选 2 / 3 个规格");
        assert.equal(await page.locator(".compare-table thead th").count(),3);
        if(width<=390) {
          assert.ok(await page.locator(".compare-table-scroll").evaluate(el=>el.scrollWidth<=el.clientWidth+1));
          assert.equal(await page.getByText("横向滑动可查看其余规格。",{exact:true}).count(),0);
        }
        if (screenshots && (width===390 || width===1440)) {
          await page.waitForFunction(()=>[...document.querySelectorAll(".compare-table img")].every(img=>img.complete));
          assert.ok(await page.locator(".compare-table img").first().evaluate(el=>el.naturalWidth>0));
          await page.screenshot({path:screenshots + (width===390?"/compare-mobile.png":"/compare-desktop.png"),animations:"disabled"});
        }
      } else if(index===2){
        await open(page,pathFor(keys.slice(0,2)));
        await count(page,"已选 2 / 3 个规格");
        assert.equal(await page.locator(".comparison-product h3 a").count(),2);
        const prices=keys.slice(0,2).map((id,i)=>cohort[i].variants.find(variant=>variant.id===id).price_cents);
        assert.deepEqual(await page.locator(".comparison-product .compare-price strong").allTextContents(),
          prices.filter(Number.isInteger).map(cents=>currency.format(cents/100)));
        const labels=await page.locator(".compare-table tbody th").allTextContents();
        assert.ok(labels.includes("资料来源") && labels.includes("可选数量"));
        const scroll=page.locator(".compare-table-scroll");
        if(await scroll.evaluate(el=>el.scrollWidth>el.clientWidth)){
          assert.ok(await page.getByText("横向滑动可查看其余规格。",{exact:true}).isVisible());
          await scroll.focus();
          await page.keyboard.press("ArrowRight");
          await page.waitForFunction(()=>document.querySelector(".compare-table-scroll").scrollLeft>0);
        }
      } else if(index===3){
        await open(page,pathFor(keys.slice(0,3)));
        await count(page,"已选 3 / 3 个规格");
        assert.ok(await page.locator("#open-picker").isDisabled());
        assert.equal(await page.locator(".suggestion-row:not(:disabled)").count(),0);
        const scroll=page.locator("#compare-table-scroll");
        const columns=page.getByRole("group",{name:"定位商品列"});
        if (width<=390) {
          const third=columns.getByRole("button",{name:/第 3 列/});
          await third.tap();
          const offset=await scroll.evaluate(el=>el.scrollWidth-el.clientWidth);
          assert.ok(offset>0);
          assert.equal(await scroll.evaluate(el=>el.scrollLeft),offset);
          assert.equal(await third.getAttribute("aria-pressed"),"true");
          assert.equal(await page.locator(".compare-column-current strong").textContent(),p3.name);
          const diff=page.locator("#differences-only");
          await diff.check();
          assert.equal(await scroll.evaluate(el=>el.scrollLeft),offset);
          assert.equal(await third.getAttribute("aria-pressed"),"true");
          await diff.uncheck();
          assert.equal(await scroll.evaluate(el=>el.scrollLeft),offset);
          if (width===390) {
            await diff.check();
            await page.locator(".comparison-product h3 a").last().tap();
            await page.locator("#selected-title").waitFor();
            assert.equal(new URL(page.url()).hash,"#product/" + encodeURIComponent(keys[2]));
            await page.locator("#return-to-compare").tap();
            await count(page,"已选 3 / 3 个规格");
            assert.ok(await diff.isChecked());
            assert.equal(await third.getAttribute("aria-pressed"),"true");
            await page.locator(".comparison-product h3 a").last().tap();
            await page.locator("#selected-title").waitFor();
            await page.goBack({waitUntil:"domcontentloaded"});
            await count(page,"已选 3 / 3 个规格");
            assert.ok(await diff.isChecked());
            assert.equal(await third.getAttribute("aria-pressed"),"true");
            await diff.uncheck();
          }
          const second=columns.getByRole("button",{name:/第 2 列/});
          await second.focus();
          await page.keyboard.press("Enter");
          const middle=await scroll.evaluate(el=>el.scrollLeft);
          assert.ok(middle>0 && middle<offset);
          assert.equal(await second.getAttribute("aria-pressed"),"true");
          assert.ok(await page.locator(".compare-table thead").evaluate(thead=>{
            const [label,,selected]=thead.rows[0].cells;
            const frame=document.querySelector("#compare-table-scroll").getBoundingClientRect();
            return Math.abs(label.getBoundingClientRect().right-selected.getBoundingClientRect().left)<2 &&
              Math.abs(selected.getBoundingClientRect().right-frame.right)<2;
          }));
          const label=page.getByRole("rowheader",{name:"可选数量",exact:true});
          await label.scrollIntoViewIfNeeded();
          assert.ok(await columns.evaluate(el=>el.getBoundingClientRect().top>=0));
          assert.ok(await label.evaluate(el=>Math.abs(el.getBoundingClientRect().left-
            document.querySelector("#compare-table-scroll").getBoundingClientRect().left)<1));
          if (screenshots && width===390) {
            await page.screenshot({path:screenshots+"/compare-three-mobile.png",animations:"disabled"});
          }
          await page.setViewportSize({width:844,height:390});
          await columns.waitFor({state:"hidden"});
          assert.equal(await scroll.evaluate(el=>el.scrollLeft),0);
          await page.setViewportSize({width,height:844});
          await columns.waitFor();
        } else {
          await columns.waitFor({state:"hidden"});
        }
        await page.locator(".comparison-product button[aria-label^=移除]").last().click();
        await count(page,"已选 2 / 3 个规格");
        assert.equal(new URL(page.url()).searchParams.getAll("sku").length,2);
        assert.ok(await page.locator("#open-picker").isEnabled());
      } else if(index===4){
        const two=multi.variants.filter(v=>v.stock).slice(0,2).map(v=>v.id);
        const sibling=keys.find(k=>!two.includes(k));
        await open(page,pathFor([two[0],sibling]));
        await count(page,"已选 2 / 3 个规格");
        await page.locator(".comparison-product button[aria-label^=更换]").first().click();
        const row=page.locator(".picker-product").filter({hasText:multi.name}).first();
        await row.locator("select").selectOption(two[1]);
        await row.getByRole("button",{name:"应用",exact:true}).click();
        await page.locator(".comparison-product h3 a").first().waitFor();
        assert.equal(new URL(page.url()).searchParams.getAll("sku")[0],two[1]);
        await page.reload({waitUntil:"domcontentloaded"});
        await count(page,"已选 2 / 3 个规格");
        assert.ok((await page.locator(".comparison-product h3 a").first().getAttribute("href")).includes(two[1]));
        if (width===390) {
          const swimsuit=["RETAIL-primary-43082122100795","RETAIL-primary-43082122133563","RETAIL-primary-43082122166331"];
          await open(page,pathFor(swimsuit));
          await count(page,"已选 3 / 3 个规格");
          const columns=page.getByRole("group",{name:"定位商品列"});
          await columns.waitFor();
          assert.deepEqual(await columns.getByRole("button").allTextContents(),["2码","3码","4码"]);
          assert.equal(await columns.locator("img").count(),0);
          const size=columns.getByRole("button",{name:/第 2 列/});
          await size.click();
          assert.equal(await size.getAttribute("aria-pressed"),"true");
          assert.match(await page.locator(".compare-column-current span").textContent(),/\/ 3$/);

          const colors=["RETAIL-ruffwear-45805703135315","RETAIL-ruffwear-45805702938707","RETAIL-ruffwear-45805703331923"];
          await page.route(url=>url.origin!==root,route=>route.abort());
          await open(page,pathFor(colors));
          await count(page,"已选 3 / 3 个规格");
          const labels=columns.locator(".compare-column-option");
          await page.waitForFunction(()=>document.querySelectorAll(".compare-column-option").length===2);
          assert.equal(await columns.locator("img").count(),1);
          assert.deepEqual(await labels.allTextContents(),["棕熊色","紫褐色"]);
        }
      } else if(index===5){
        await open(page,pathFor([keys[0],"MISSING-SKU",keys[0],...keys.slice(1)]));
        await count(page,"已选 3 / 3 个规格");
        assert.match(await page.locator("#compare-route-status").innerText(),/部分链接规格已不可用/);
        assert.equal(await page.locator(".comparison-product h3").count(),3);
        await page.locator("#clear-comparison").click();
        await count(page,"还未选择商品");
        assert.equal(new URL(page.url()).searchParams.has("sku"),false);
        assert.equal(await page.locator("#compare-route-status").isVisible(),false);
        if (width===390) {
          const selected=keys.slice(0,2);
          const address=pathFor(selected)+"&"+new URLSearchParams({shop:"/?dept=home",diff:"1",column:selected[1]});
          await page.route("**/api/store/catalogue",route=>route.fulfill({status:503,json:{error:"暂不可用"}}),{times:1});
          await open(page,address);
          await count(page,"已选 2 / 3 个规格");
          assert.ok(await page.locator("#differences-only").isChecked());
          await page.route("**/api/store/catalogue",route=>route.abort("failed"),{times:2});
          await open(page,address);
          const retry=page.getByRole("button",{name:"重新载入"});
          await retry.waitFor();
          assert.equal(await page.locator("#compare-return").getAttribute("href"),"/?dept=home");
          await retry.click();
          await count(page,"已选 2 / 3 个规格");
          assert.deepEqual(new URL(page.url()).searchParams.getAll("sku"),selected);
          assert.ok(await page.locator("#differences-only").isChecked());
          assert.equal(await page.locator("#compare-workbench").evaluate(el=>el===document.activeElement),true);
        }
      } else if(index===6){
        await open(page,pathFor(keys.slice(0,2)));
        await count(page,"已选 2 / 3 个规格");
        const old=await page.locator(".compare-table tbody tr").count();
        await page.locator("#differences-only").check();
        assert.equal(await page.locator(".comparison-product h3").count(),2);
        const body=page.locator(".compare-table tbody");
        assert.ok(await body.locator("tr").count()<=old);
        assert.equal(await body.getByText("资料来源",{exact:true}).count(),0);
        assert.ok(await body.locator(".row-different").count() || (await body.innerText()).includes("可确认的差异"));
        await page.locator("#differences-only").uncheck();
        assert.equal(await body.locator("tr").count(),old);
        const noPrice=[...skuIndex.values()].find(variant=>variant.price_cents==null && variant.id!=="SIM-LAMP-1");
        await open(page,pathFor(["SIM-LAMP-1",noPrice.id]));
        await count(page,"已选 2 / 3 个规格");
        await page.getByText("暂无单价",{exact:true}).waitFor();
        assert.equal(await page.getByRole("rowheader",{name:"与最低单价相差"}).count(),0);
        await page.locator("#differences-only").check();
        const unverified=page.getByRole("button",{name:/查看待核对资料/});
        const conflict=body.getByRole("row").filter({has:page.getByRole("rowheader",{name:"最大厚度",exact:true})});
        await unverified.click();
        assert.equal(await conflict.getByText("资料有不同记载").count(),1);
        assert.equal(await conflict.getByText("资料未列明").count(),1);
        await conflict.getByText("查看记载",{exact:true}).click();
        assert.ok(await conflict.getByText("55 毫米",{exact:true}).isVisible());
        assert.ok(await conflict.getByText("52 毫米",{exact:true}).isVisible());
        await page.getByRole("button",{name:/收起待核对资料/}).click();
        assert.equal(await conflict.count(),0);
        await verifyMixedEvidence(page);
      } else if(index===7){
        await open(page,pathFor([off.id,ids(tea)[0]]));
        await count(page,"已选 2 / 3 个规格");
        const row=page.locator(".compare-table tbody tr").filter({hasText:"可选数量"});
        assert.equal(await row.locator("td").first().textContent(),"缺货");
        const source=page.locator(".compare-table tbody tr").filter({hasText:"资料来源"});
        const url=await source.locator("a").first().getAttribute("href");
        assert.ok(url.startsWith("https://"));
      } else if(index===8){
        await open(page,"/compare");
        await count(page,"还未选择商品");
        await page.locator("#open-picker").click();
        for (const [word,title] of [["入户脚垫","鱼形椰棕门垫"],["小孩穿的格子裙","儿童格纹法兰绒长袖连衣裙"]]) {
          await page.locator("#picker-query").fill(word);
          await page.locator("#picker-results .picker-product").filter({hasText:title}).first().waitFor();
        }
        await page.locator("#picker-query").fill("不可能找到的型号_Q123456");
        await page.locator("#picker-status").getByText(/未找到商品/).waitFor();
        await page.locator("#reset-picker").click();
        assert.equal(await page.locator("#picker-query").inputValue(),"");
        const before=await page.locator(".picker-product").count();
        await page.getByRole("button",{name:"显示更多商品"}).click();
        assert.ok(await page.locator(".picker-product").count()>before);
        await page.locator("#close-picker").click();
        await count(page,"还未选择商品");
      } else {
        await open(page,"/compare?product="+encodeURIComponent("浅屿桌夹灯 S1")+"&condition="+encodeURIComponent("夹具张开")+"#advanced");
        await fieldsetReady(page);
        assert.equal(await page.locator("#field-help-product").inputValue(),"浅屿桌夹灯 S1");
        assert.equal(await page.locator("#field-help-condition").inputValue(),"夹具张开");
        assert.equal(hits.expert,1);
        await page.locator("#field-help-question").fill("夹具最大厚度是多少？");
        await page.locator("#field-help-submit").click();
        await page.locator("#field-help-options").getByRole("button",{name:"最大厚度",exact:true}).click();
        await page.locator("#field-help-answer").getByText(/现行资料互相冲突/).waitFor();
        await page.locator("#field-help-answer").getByText(/原载 55 毫米/).waitFor();
        await page.locator("#field-help-answer").getByText(/原载 52 毫米/).waitFor();
        await page.locator("#field-help-source-picker").click();
        await page.locator("#field-help-earlier").getByRole("button",{name:"只查《安装图》",exact:true}).click();
        await page.locator("#field-help-options").getByRole("button",{name:"最大厚度",exact:true}).click();
        await page.locator("#field-help-answer").getByText("最大厚度 52 毫米",{exact:true}).waitFor();
        await page.locator("#jobs fieldset").first().getByLabel("要核对什么").selectOption("read");
        assert.ok(await page.locator("#jobs fieldset").first().getByLabel("商品",{exact:true}).isVisible());
        await page.locator("#add-job").click();
        assert.equal(await page.locator("#jobs fieldset").count(),2);
        await page.locator("#jobs fieldset").last().getByRole("button",{name:"移除此项"}).click();
        assert.equal(await page.locator("#jobs fieldset").count(),1);
      }
      await layout(page);
      assert.deepEqual(errors,[]);
      return {...runInfo,images:live?"原图":"断网回退",result:"pass"};
    } catch (err) {
      if (screenshots) await page.screenshot({path:screenshots+"/compare-failed-"+runInfo.round+".png",animations:"disabled"}).catch(()=>{});
      return {...runInfo,images:live?"原图":"断网回退",result:"fail",error:err.message};
    } finally {
      await page.close();
    }
  }
  try {
    const only=Number(process.env.SHOPFAQ_COMPARE_ROUND||0);
    const planned=only ? runs.filter(run=>run.round===only) : runs;
    for (let n=0;n<planned.length;n+=4) {
      const batch=await Promise.all(planned.slice(n,n+4).map(run));
      outcomes.push(...batch);
      writeFileSync(target,JSON.stringify(outcomes,null,2)+"\n");
      for (const item of batch) console.log(item.round,item.width,item.name,item.result,item.error||"");
    }
    assert.ok(outcomes.length && outcomes.every(item=>item.result==="pass"),
      outcomes.filter(item=>item.result==="fail").map(item=>item.round).join(","));
  } finally { await browser.close(); }
}
main().catch(error=>{console.error(error);process.exitCode=1;});
