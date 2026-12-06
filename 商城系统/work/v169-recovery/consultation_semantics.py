"""Use the course ranker to link indirect catalogue questions to a source to check."""

import re


# Descriptions represent the question's subject, never a fact about a product.
ROLES = {
    "颜色": ("商品外观", "所选商品看上去是什么颜色，属于哪种色系，红色还是蓝色，深浅、花色或配色", "外观配色"),
    "品牌创立资料": ("品牌沿革", "这个牌子是什么来头，从哪里起步，谁创办的，最早如何发展起来", "品牌由来"),
    "产品设计背景": ("产品设计", "这款作品是谁操刀，构思从何而来，为什么设计成这样，设计灵感和作者", "设计由来"),
    "其他问题": ("其他资料", "材质做工、尺寸用途、能否搭配、怎么用、如何选购、库存、价格及售后", "其他问题"),
}
PRODUCT = "当前商品"
CONDITION = "已选商品的介绍与规格"
DOCUMENT = (dict(id="consult-topic-v1", status="active", product=PRODUCT, condition=CONDITION,
                 fields=dict.fromkeys(ROLES), roles=ROLES),)
# Keep transactional, physical-observation and multi-intent questions on their dedicated paths.
OUT_OF_SCOPE = re.compile(r"退|付款|扣款|收款|货款|订单号|物流|发票|账|帐|实物|实收|收到|到手|尺码|是否适合|好看|哪个好|推荐|掉色|褪色|色差|配件|染色|保修|另外|以及|顺便|分别|多[少久]|几[个件种]|包装|实拍|照片")
DOCUMENTATION = re.compile(r"牌子|品牌|厂牌|创办|主理人|来头|沿革|渊源|来历|操刀|构思|灵感|设计|原创者|出自谁|"
                           r"色系|色调|色泽|色儿|配色|偏深|偏浅|深色|浅色|(?:红|蓝|白|黑|紫|黄|绿|粉|灰)(?:的还是|色还是|还是)")


def infer_topic(question):
    if len(question) > 100 or OUT_OF_SCOPE.search(question) or not DOCUMENTATION.search(question):
        return ()
    from field_ranking_cache import shared_model

    result = shared_model.suggest(DOCUMENT, dict(product=PRODUCT, condition=CONDITION, question=question),
                                  acceptance=(-5.0, 1.3))
    if result["mode"] == "model" and result["fields"][0] != "其他问题":
        return (result["fields"][0],)
    return ()
