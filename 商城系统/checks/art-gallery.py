"""Verify local photos and variant galleries for products with a stationery brand sheet."""

import argparse
import hashlib
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote

from playwright.sync_api import expect, sync_playwright


def verify(origin, engine, width, partition, supplies):
    with sync_playwright() as playwright, getattr(playwright, engine).launch() as browser:
        page = browser.new_page(viewport={"width":width, "height":844}, reduced_motion="reduce")
        page.route("https://**/*", lambda route: route.abort())
        sheet = page.request.get(f"{origin}/store-{supplies}-supply-specs.json").json()
        items = [p for p in page.request.get(origin+"/api/store/catalogue").json()["products"]
                 if p["source_url"] in sheet]
        assert items
        page.goto(origin+"/#product/"+items[0]["variants"][0]["id"])
        urls = {u for p in items for u in [p["image"],p["cover_source"],*p["gallery"],
                *(v["image"] for v in p["variants"])] if u}
        photos = page.evaluate("""async urls => {
          const {default: photos} = await import('/store-local-photos.js');
          return Object.fromEntries(urls.map(u=>[u,photos[u] || null]));
        }""", sorted(urls))
        assert all(photos.values()), [url for url, name in photos.items() if not name]
        files = sorted(set(photos.values()))[partition::3]
        for name in files:
            path = "/catalogue-details/"+name
            response = page.request.get(origin+path)
            assert response.ok and response.headers["content-type"] == "image/webp"
            assert hashlib.sha256(response.body()).hexdigest()+".webp" == name
            response.dispose()
            assert page.evaluate("""async path=>{
                const image = new Image(); image.src=path; await image.decode();
                return Math.min(image.naturalWidth,image.naturalHeight) >= 160;
            }""", path)
        seen = 0
        for item in items[partition::3]:
            for sku in item["variants"]:
                page.evaluate("(hash)=>{location.hash=hash}", "product/"+quote(sku["id"],safe=""))
                expect(page.locator("#selected-title")).to_have_text(item["name"])
                if len(item["variants"]) > 1:
                    expect(page.locator("#exact-variant")).to_have_value(sku["id"])
                lead = sku["image"] or item["image"]
                local = origin+"/catalogue-details/"+photos[lead]
                page.wait_for_function("""url=>{
                    const img=document.querySelector('#product-photo img');
                    return img && img.currentSrc===url && img.complete && img.naturalWidth>0;
                }""", arg=local, timeout=10000)
                excluded = {v["image"] for v in item["variants"] if v["image"] and v["image"] != lead}
                images = list(dict.fromkeys(photos[u] for u in [lead,*item["gallery"]] if u not in excluded))
                if len(images) > 1:
                    thumbs = page.locator("#photo-gallery button:visible img")
                    expect(thumbs).to_have_count(len(images))
                    assert thumbs.evaluate_all("(imgs)=>imgs.map(i=>i.src.split('/').at(-1))") == images
                else:
                    expect(page.locator("#gallery-controls")).to_be_hidden()
                if sku["image"] and any(v["id"] != sku["id"] and v["image"] == sku["image"] for v in item["variants"]):
                    expect(page.locator("#photo-caption")).to_contain_text("共用商品图")
                seen += 1
        print(f"{engine} {width}px: {seen} variants, {len(files)} hash-verified, decoded local photos")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--supplies", choices=("art","writing"), default="art")
    args = parser.parse_args()
    with ThreadPoolExecutor(max_workers=3) as workers:
        checks = [workers.submit(verify, args.origin.rstrip("/"), engine, width, i, args.supplies) for i,(engine,width)
                  in enumerate((("webkit",320),("chromium",390),("firefox",1440)))]
        for check in checks:
            check.result()
