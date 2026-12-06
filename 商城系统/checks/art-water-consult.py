"""Check the frozen wet-brush cases against the real selected SKU and original brand text."""
import json
import sys
import time
from urllib.request import Request, urlopen

CASES = [
    ('dev-short', 'RETAIL-eeboo-45853851025606', '涂完以后用湿笔刷把颜色推开，这样做对吗？', True),
    ('dev-wash', 'RETAIL-eeboo-45853851091142', '先在纸面铺一片色，再用沾湿的毛笔扫过，能让边缘散一些吗？', True),
    ('test-soft', 'RETAIL-eeboo-45853850960070', '我想把铅笔留下的硬边柔和一点，画好后用湿刷带一带可行吗？', True),
    ('test-bleed', 'RETAIL-eeboo-45853850927302', '画好的彩线拿蘸过清水的画笔轻扫，会在旁边化开吗？', True),
    ('test-sequence', 'RETAIL-eeboo-45259602559174', '想做淡淡的一层颜色，先涂出笔迹再用潮湿的毛刷带过去，对不对？', True),
    ('confusion-marker', 'RETAIL-kikkerland-44878903509049', '涂完以后用湿笔刷把颜色推开，这样做对吗？', False),
    ('confusion-graphite', 'RETAIL-kikkerland-45582166261817', '手边的湿画笔可以让这支笔的颜色在纸上化开吗？', False),
    ('confusion-dry', 'RETAIL-eeboo-45853848371398', '我这盒也想在铅笔画完后拿湿刷扫开，标签有这个用法吗？', False),
    ('negative-permanence', 'RETAIL-eeboo-45853851025606', '想把画留很久，已经刷过水的颜色能永久不褪吗？', False),
    ('negative-support', 'RETAIL-eeboo-45853850960070', '涂在布袋上再拿湿笔刷推一遍，洗衣后还留得住吗？', False),
    ('negative-count', 'RETAIL-eeboo-45853850927302', '我想用自己的刷子，这盒有多少种颜色？', False),
    ('negative-accessory', 'RETAIL-eeboo-45259602559174', '除了彩铅，盒子里还会附一把湿画笔吗？', False),
    ('negative-clean', 'RETAIL-eeboo-45853851091142', '画完以后怎么清洗笔刷上沾的颜色？', False),
]


def ask(origin, sku, q):
    data = dict(sku=sku, quantity=1, question=q, catalogue_context=None)
    request = Request(origin+"/api/store/consult", json.dumps(data).encode(), {"Content-Type":"application/json"})
    with urlopen(request, timeout=90) as response:
        return json.load(response)


def main(origin):
    deadline = time.monotonic()+120
    while True:
        warm = ask(origin, "RETAIL-eeboo-45853851091142", "纸上画过之后，再碰点水让颜色散开行吗？")
        if not warm.get("model_preparing") or time.monotonic() >= deadline:
            break
        time.sleep(1)
    assert warm.get("recommendation")=={"basis":"model","fields":["使用方式"]}, warm
    brand = ask(origin, "RETAIL-eeboo-45853851091142","这种适合湿笔刷晕染的彩色铅笔是哪家出的？")
    assert brand.get("recommendation")=={"basis":"matched","fields":["品牌"]} and "eeBoo" in brand["qualification"],brand
    hits = 0
    for name, sku, question, positive in CASES:
        response = ask(origin, sku, question)
        selected = response.get("recommendation") or {}
        if positive:
            assert selected.get("fields") == ["使用方式"] and response.get("brand_reference"), (name,response)
            assert "先用水溶性彩铅画出线条，再加水晕染成水彩效果" in response.get("qualification",""), (name,response)
            hits += selected.get("basis")=="model"
            if name=="dev-short":
                assert selected["basis"]=="model", response
        else:
            assert "使用方式" not in selected.get("fields",[]) and "水彩效果" not in response.get("qualification",""), (name,response)
    print(f"{len(CASES)} wet-brush SKU checks passed; {hits}/5 supported cases used the trained ranker.")


if __name__ == "__main__":
    main(sys.argv[1].rstrip("/"))
