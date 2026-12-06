"""Check by keyboard that comparison removal and enlarged photos retain context."""
import argparse
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

from playwright.sync_api import expect, sync_playwright


SKUS = ['SHOP-04-01-01', 'SHOP-04-02-01', 'SHOP-04-03-01']
DOORMAT = 'RETAIL-kikkerland-8204129435705'


def comparison(page, base):
    query = urlencode({'sku': SKUS, 'column': SKUS[-1], 'diff': '1'}, doseq=True)
    page.goto(f'{base}/compare?{query}', wait_until='networkidle')
    count = page.locator('#compare-count')
    expect(count).to_have_text('已选 3 / 3 个规格')
    page.get_by_role('button', name='移除：苹果汁 180毫升').press('Enter')
    expect(count).to_have_text('已选 2 / 3 个规格')
    expect(page.locator('#differences-only')).to_be_checked()
    expect(page.get_by_role('link', name='柚子气泡水', exact=True)).to_be_focused()
    params = parse_qs(urlsplit(page.url).query)
    assert params['sku'] == SKUS[:2]
    assert params['column'] == [SKUS[1]]
    if page.locator('.compare-column-nav').count():
        expect(page.get_by_role('button', name='第 2 列：柚子气泡水 330毫升')).to_have_attribute('aria-pressed', 'true')


def gallery(page, base):
    page.goto(f'{base}/#product/{DOORMAT}', wait_until='networkidle')
    opener = page.locator('#open-product-photo')
    zoom = page.locator('#product-photo-zoom')
    large = page.locator('#product-photo-large')
    figure = page.locator('#product-photo-large img')
    opener.press('Enter')
    expect(page.locator('#photo-dialog-status')).to_have_text('品牌目录 · 门垫全貌')
    zoom.press('Enter')
    expect(large).to_be_focused()
    expect(zoom).to_have_attribute('aria-pressed', 'true')
    expect(large).to_have_accessible_name('放大商品图，可拖动或按方向键移动')
    original_transform = figure.evaluate('image => image.style.transform')
    page.keyboard.press('ArrowLeft')
    page.keyboard.press('ArrowUp')
    assert figure.evaluate('image => image.style.transform') != original_transform
    expect(page.locator('#photo-dialog-position')).to_have_text('1 / 3')
    assert page.locator('#product-photo-dialog').evaluate('d => d.scrollHeight <= d.clientHeight')


def verify(page, base, snapshots):
    comparison(page, base)
    label = f'{page.context.browser.browser_type.name}-{page.viewport_size["width"]}'
    if snapshots:
        page.screenshot(path=snapshots / f'after-compare-{label}.png')
    page.get_by_role('button', name='移除：无糖乌龙茶 180毫升').press('Enter')
    expect(page.get_by_role('link', name='柚子气泡水', exact=True)).to_be_focused()
    expect(page.locator('#compare-count')).to_have_text('已选 1 / 3 个规格')
    page.get_by_role('button', name='移除：柚子气泡水 330毫升').press('Enter')
    expect(page.locator('#open-picker')).to_be_focused()
    expect(page.locator('#compare-count')).to_have_text('还未选择商品')

    gallery(page, base)
    if snapshots:
        page.screenshot(path=snapshots / f'after-photo-{label}.png')
    page.keyboard.press('Escape')
    expect(page.locator('#open-product-photo')).to_be_focused()
    assert page.evaluate('document.documentElement.scrollWidth <= document.documentElement.clientWidth')
    print(label, 'compare focus and selected column, keyboard zoom and pan, photo caption and return focus', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('base')
    parser.add_argument('--snapshots', type=Path)
    args = parser.parse_args()
    if args.snapshots:
        args.snapshots.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        for engine, width, height in [('webkit', 320, 640), ('chromium', 768, 420), ('firefox', 1440, 900)]:
            with getattr(playwright, engine).launch() as browser:
                page = browser.new_page(viewport={'width': width, 'height': height}, reduced_motion='reduce')
                verify(page, args.base.rstrip('/'), args.snapshots)
