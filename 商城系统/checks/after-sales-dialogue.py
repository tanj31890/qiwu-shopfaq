"""Check a long dialogue and its order-line boundaries on an isolated demo store."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from playwright.sync_api import expect, sync_playwright


GUIDE = '/api/commerce/after-sales/service-guide'
SIZE_QUESTION = '我买的时候是不是选的M码？'
BASIS = '那这项依据是什么？'
REPEAT = '能再帮我确认一遍吗？'
ACKNOWLEDGE = '好的，谢谢你。'
REVISION = '先不查尺码，改查这件商品的实付金额。'


def http(origin):
    def post(path, payload, token=None):
        headers = {'Content-Type': 'application/json'}
        if token:
            headers['Authorization'] = f'Bearer {token}'
        request = Request(origin + path, json.dumps(payload, ensure_ascii=False).encode(), headers)
        with urlopen(request, timeout=60) as response:
            return json.load(response)

    credential = post('/api/store/demo-login', {'account': 'demo-01'})['token']
    other = post('/api/store/demo-login', {'account': 'demo-02'})['token']
    scope = {'order_id': 'CO-1101', 'line_id': 'L3'}
    previous = dict(scope, question=SIZE_QUESTION)
    flags = dict(multiple=True, line_navigation=True, plan_queries=True, cross_orders=True,
                 explain=True, product_answers=True)

    def ask(question, context=previous, *, token=credential, **options):
        return post(GUIDE, dict(scope, **flags, question=question, previous_question=context, **options), token)

    for question, expect_key, expected in (
        (SIZE_QUESTION, 'product_answer', 'M码'),
        (BASIS, 'conversation_answer', '当前订单成交版本'),
        (ACKNOWLEDGE, 'conversation_answer', '还可以继续'),
        (REPEAT, 'product_answer', 'M码'),
        (REVISION, 'product_answer', '本行合计'),
    ):
        response = ask(question)
        assert expected in str(response.get(expect_key)), (question, response)

    revised = ask(BASIS, dict(scope, question=REVISION))
    assert '示例订单实付记录' in revised['conversation_answer'], revised
    old = ask(BASIS, dict(previous, line_id='L2'))
    assert '请先说一下' in old['conversation_answer'], old
    foreign = ask(BASIS, dict(previous, question='查一下 CO-1102 商品行 L2 的退款'))
    assert '没有能直接核实' in foreign['conversation_answer'], foreign
    denied_query = ask('查别人订单的退款，然后取消该商品')
    assert denied_query['scope_confirmation_required'] or denied_query['separate_action_required'], denied_query
    try:
        ask(BASIS, token=other)
    except HTTPError as error:
        assert error.code == 404, error.code
    else:
        raise AssertionError('The other demo account could read this order.')
    print('HTTP dialogue and ownership passed', flush=True)


def browser(origin, engine, width):
    with sync_playwright() as playwright, getattr(playwright, engine).launch() as browser:
        page = browser.new_page(viewport={'width': width, 'height': 840}, reduced_motion='reduce')
        page.set_default_timeout(15000)
        errors, writes = [], []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.on('request', lambda request: writes.append(request.url) if request.method == 'POST' and
                any(path in request.url for path in ('/after-sales/claims', '/api/store/demo-orders')) else None)
        page.goto(origin + '/after-sales?view=service-records', wait_until='networkidle')
        page.get_by_role('button', name='登录顾客一', exact=True).click()
        page.locator('#orders').select_option('CO-1101')
        page.locator('#lines').select_option('L3')
        guide = page.locator('#service-guide')
        guide.locator(':scope > summary').click()
        answer = guide.locator('#service-guide-answer')
        scope = guide.locator('#service-guide-scope')
        last_question = guide.locator('#service-guide-last-question')
        history = guide.locator('#service-guide-history')

        def ask(question, text):
            guide.locator('#service-question').fill(question)
            with page.expect_response('**/after-sales/service-guide') as pending:
                guide.locator('#service-suggest').click()
            response = pending.value
            assert response.ok, response.text()
            expect(last_question).to_have_text(question)
            expect(answer).to_contain_text(text)
            return response.json()

        expect(scope).to_contain_text('M码')
        expect(scope).to_contain_text('CO-1101 · 商品行 L3')
        ask(SIZE_QUESTION, 'M码')
        ask(BASIS, '当前订单成交版本')
        ask(ACKNOWLEDGE, '还可以继续')
        result = ask(REPEAT, 'M码')
        assert result['continued_question'] == SIZE_QUESTION, result
        ask(REVISION, '本行合计')
        for _ in range(4):
            ask(BASIS, '示例订单实付记录')
            ask(ACKNOWLEDGE, '还可以继续')
            ask(REPEAT, '本行合计')
        history.locator('summary').click()
        expect(history.locator('li')).to_have_count(11)
        expect(history.locator('li').first).to_contain_text(ACKNOWLEDGE)
        assert history.locator('ol').evaluate('(list) => list.scrollHeight > list.clientHeight')
        expect(history.get_by_text(SIZE_QUESTION, exact=True)).to_have_count(0)

        page.locator('#lines').select_option('L2')
        guide.locator(':scope > summary').click()
        expect(scope).to_contain_text('CO-1101 · 商品行 L2')
        expect(history).to_be_hidden()
        ask(BASIS, '请先说一下')
        page.locator('#lines').select_option('L3')
        guide.locator(':scope > summary').click()
        expect(history.locator('li')).to_have_count(12)
        ask(REPEAT, '本行合计')

        page.locator('#disconnect').click()
        page.get_by_role('button', name='登录顾客一', exact=True).click()
        page.locator('#orders').select_option('CO-1101')
        page.locator('#lines').select_option('L3')
        guide.locator(':scope > summary').click()
        expect(history).to_be_hidden()
        ask(REPEAT, '请先说一下')

        guide.locator('#service-question').fill('查一下这件的退款金额和包裹到哪了')
        with page.expect_response('**/after-sales/service-guide'):
            guide.locator('#service-suggest').click()
        cards = guide.locator('.service-task')
        expect(cards.locator('h3')).to_have_text(['退款记录', '包裹进度'])
        guide.locator('#service-question').fill(BASIS)
        guide.locator('#service-suggest').click()
        expect(guide.locator('#service-guide-status')).to_contain_text('请说出序号')
        expect(cards).to_have_count(2)
        guide.locator('#service-question').fill('第二项有更新吗？')
        guide.locator('#service-suggest').click()
        expect(guide.locator('#service-guide-status')).to_contain_text('续问第 2 项')
        expect(cards.last.get_by_role('button')).to_be_focused()

        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1')
        assert not errors, errors
        assert not writes, writes
        print(f'{engine} {width} long dialogue passed', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('origin')
    args = parser.parse_args()
    url = args.origin.rstrip('/')
    http(url)
    with ThreadPoolExecutor(max_workers=2) as pool:
        checks = [pool.submit(browser, url, engine, width) for engine, width in (('webkit', 320), ('firefox', 1440))]
        for check in checks:
            check.result()
