"""Simulated checkout snapshots kept apart from the public product catalogue."""

from copy import copy, deepcopy
import json
from pathlib import Path
import re


DEMO = Path(__file__).with_name('data') / 'market-purchase-demo.json'
LINE = re.compile(r'(?<![A-Z0-9])L[0-9]+(?![A-Z0-9])', re.I)
SKU = re.compile(r'(?<![A-Z0-9])SKU[0-9]+(?![A-Z0-9])', re.I)
SIZE = re.compile(r'(?<![A-Z0-9])(XXL|XL|XS|S|M|L|[2-6][0-9]|[二三四五六][零一二三四五六七八九])\s*[码号]', re.I)
SIZE_DIGITS = str.maketrans('零一二三四五六七八九', '0123456789')
UNBOUND_SIZE = re.compile(r'[大中小]码|[大中小]号|加大款|特大款')
SPECIFICATION = re.compile(r'参数|规格|尺寸|售卖单位|包装|几袋|几包|配料|过敏原|保存|买的是|成交版本|什么码|什么号|怎么穿|怎么安装')
OTHER_LANE = re.compile(r'快递|物流|包裹|妥投|退货|退款|换货|工单|实付|付款|签收|取消')
PARCEL_QUANTITY_UNIT = re.compile(r'(?:几|多少)\s*([盒瓶架袋片包件个台根副条双套])')
PARCEL_RECORD = re.compile(r'(?:包裹|运单)[^，,。]{0,10}(?:登记|记载|列出|记录)')


def recorded_unit_request(question):
    return bool(PARCEL_QUANTITY_UNIT.search(question) and PARCEL_RECORD.search(question))


def load(shop):
    data = json.loads(DEMO.read_text(encoding='utf8'))
    profiles = {}
    for product in data['products']:
        sku = product['id']
        purchase = product['purchase']
        if sku in shop.products or sku in profiles or not SKU.fullmatch(sku):
            raise ValueError(f'Duplicate or invalid simulated variant: {sku}')
        if (purchase['unit'] not in {'盒', '瓶', '架', '件', '条', '个', '套', '双'}
                or purchase['service_policy'] not in {'standard', 'food'}
                or not purchase['name'] or not purchase['edition']):
            raise ValueError(f'Invalid simulated purchase definition: {sku}')
        if field := purchase.get('package_field'):
            value = purchase['fields'][field]
            if value.get('unit') != 'count' or type(value.get('value')) is not int or value['value'] < 1:
                raise ValueError(f'Invalid package quantity for {sku}')
        profiles[sku] = dict(product)
    for order in data['orders']:
        for line in order['lines']:
            snapshot = line['purchase']
            variant = profiles[line['product_id']]['purchase']
            if snapshot != variant:
                raise ValueError(f'New simulation contains an inconsistent snapshot for {order["id"]}/{line["line_id"]}')
    private = copy(shop)
    private.products = {**shop.products, **profiles}
    return private, profiles, data['orders']


def purchased_spec(shop, order, question):
    """Use only the variant and document attached to the authorized order line."""
    if not SPECIFICATION.search(question) or OTHER_LANE.search(question):
        return None
    purchased = [line for line in order['lines'] if line.get('purchase')]
    if not purchased:
        return None
    line_ids = {value.upper() for value in LINE.findall(question)}
    sku_ids = {value.upper() for value in SKU.findall(question)}
    names = {profile['purchase']['name'] for profile in shop.products.values() if profile.get('purchase')
             and profile['purchase']['name'].casefold() in question.casefold()}
    if not names and (line_ids or sku_ids) and not any(
        line['line_id'] in line_ids or line['product_id'] in sku_ids for line in purchased
    ):
        return None
    if not names and not line_ids and not sku_ids and len(purchased) != len(order['lines']):
        return None
    sizes = {size.upper().translate(SIZE_DIGITS) for size in SIZE.findall(question)}
    lines = [line for line in purchased if (not line_ids or line['line_id'] in line_ids)
             and (not sku_ids or line['product_id'] in sku_ids)
             and (not names or line['purchase']['name'] in names)
             and (not sizes or {size.upper().translate(SIZE_DIGITS) for size in SIZE.findall(line['purchase']['edition'])} & sizes)]
    if (len(lines) != 1 or len(line_ids) > 1 or len(sku_ids) > 1 or len(names) > 1 or len(sizes) > 1
            or UNBOUND_SIZE.search(question) and not sizes):
        return ('请确认要核对的已购商品行与成交版本。', None, ['line_id'])
    line = lines[0]
    purchase = line['purchase']
    title = f'{purchase["name"]}（{purchase["edition"]}，{line["line_id"]}）'
    fields = purchase.get('fields', {})
    facts = dict(line_id=line['line_id'], product_id=line['product_id'], purchase=deepcopy(purchase))
    if not fields:
        return (f'{title}按{purchase["unit"]}购买。该成交版本暂缺可核对的厂家规格资料。', facts, [])
    values = '、'.join(f'{name} {item["value"]}{item.get("display_unit", item["unit"] if item["unit"] != "code" else "")}'
                     for name, item in fields.items())
    return (f'{title}按{purchase["unit"]}购买。关联的原件记录为{values}。', facts, [])
