import json,sys
from urllib.request import urlopen,Request
origin=sys.argv[1]
first,other="RETAIL-primary-43821397573691","RETAIL-kikkerland-44878903476281"
q="包裹拆开后才发现尺码寄错，能从订单登记吗？"
def ask(sku,q,h=None,ctx=None):
    data=dict(sku=sku,question=q,history=h or [],catalogue_context=ctx,quantity=1)
    return json.load(urlopen(Request(origin+"/api/store/consult",json.dumps(data).encode(),{"Content-Type":"application/json"})))

a=ask(first,q)
assert a["after_sales_service"]=="wrong_item"
assert ask(first,"那怎么处理？",[q],a["catalogue_context"])["after_sales_service"]=="wrong_item"
follow=ask(first,"我是说要在哪里填这个？",[q],a["catalogue_context"])
assert follow.get("after_sales_service")=="wrong_item" and follow.get("receipt_question")==q,follow
assert not ask(other,"那怎么处理？",[q]).get("after_sales")
assert not ask(first,"要在哪里填这个？",["这款选中的还有多少库存？"],a["catalogue_context"]).get("after_sales")
assert not ask(first,"那怎么处理？",["还有什么颜色？"],a["catalogue_context"]).get("after_sales")
print("Receipt follow-up retained on the same item and cleared after product or topic change.")

for description,expected_service in [
    ("吊牌上是XS，订单写的是L。","wrong_item"),
    ("刚拆包，颜色不对，不确定是我勾错了还是寄错了。",None),
]:
    initial=ask(first,description)
    assert initial.get("variant_proposal"),initial
    reply=ask(first,"那该怎么登记？",[description],initial["catalogue_context"])
    assert reply.get("receipt_question")==description and reply.get("after_sales"),reply
    assert reply.get("after_sales_service")==expected_service,reply
    clean_reply=ask(other,"那该怎么登记？",[description])
    assert not clean_reply.get("receipt_question") and not clean_reply.get("after_sales_service"),clean_reply
print("Learned and uncertain receipt follow-ups preserve evidence and stay within the selected product.")

for question, expected in (
    ("我选的是短毛款，盒子拆了是长毛的，订单也核过了。","variant_compare_check"),
    ("侧标写着加厚，可我这单勾的是轻薄款。","variant_compare_check"),
    ("我给家人买的，下单时没留意挑了小号，能换成中号吗？","variant_selection_check"),
):
    result=ask(first,question)
    assert result.get("variant_proposal")==expected and not result.get("after_sales_service"),(question,result)

print("Open-ended specification observations and buyer selection guide to confirmation.")
for question in (
    "家人买的，付款时没留意挑了小号，我只想看看自己的订单。",
    "还没下单，想知道如果付款时没看仔细挑了儿童版能换吗？",
    "我买的是雾面，图片展示镜面，包裹还没有收到。",
    "评论里有人说外盒是春款、侧标写着冬款，我来问库存。",
):
    result=ask(first,question)
    assert not result.get("variant_proposal") and result.get("after_sales_service")!="wrong_item",(question,result)
print("Third-party, hypothetical and catalogue evidence controls passed.")