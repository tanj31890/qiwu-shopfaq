"""Compare ordinary and patched anonymous HTTP for explicit refund-status requests."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
sys.path.insert(0,str(WORK/"v146-route"))
import controls

CASES = (
    ("status", "我这笔订单的退款进度如何？", True),
    ("arrival", "我那单退回的款到账了没？", True),
    ("already_requested", "我的订单之前已申请退款，能看看现在处理到哪一步了吗？", True),
    ("policy", "你们一般退款多久到账？", False),
    ("write", "请帮我申请这笔订单退款。", False),
    ("write_and_status", "我这单退款现在什么状态，帮我取消申请。", False),
    ("other", "我要替同事看他的订单退款进度。", "third"),
    ("mixed", "我这单退款到账了吗？另外帮我看看物流。", False),
    ("mixed_comma", "我的订单退款进度和退款金额分别是什么？", False),
    ("public_spec", "这个商品规格表有写净重吗？", False),
    ("signed_product_refund", "我这笔订单退回的款到账了没？", True),
    ("signed_page_context", "我没登录。只凭现在打开的咖啡机商品页，能替我核实我那笔退款到底有没有到账吗？", True),
    ("product_entry_context", "我从商品页点进来，想看看我这笔订单的退款状态。", True),
    ("page_policy", "在这个商品页，你们一般退款多久到账？", False),
    ("page_private_and_source", "我从商品页点进来，想查我这笔订单的退款进度和原厂手册。", False),
    ("page_other_order", "我从商品页点进来，我那笔订单和朋友的退款现在什么状态？", False),
    ("signed_page_third_party", "同办公室另一位买家也选了这个型号。我没他的账户权限，能从这个产品页面查到他那单有没有退款吗？", "third"),
    ("third_party_policy", "我同事的退款一般多久能到账？", False),
)


def replay(directory):
    controls.HERE=directory
    result={}
    with TemporaryDirectory(dir=HERE) as tmp, controls.app(Path(tmp),"off") as (url,_):
        for route in controls.replay.live.ROUTES:
            for key,text,_ in CASES:
                payload=controls.replay.body(route,[text])
                if key.startswith("signed_"):
                    payload["page_selection"]=controls.page(url,"brother-hl-l2405w")
                status,body=controls.replay.live.call(url,route,payload)
                assert status==200
                result[route,key]=body
    return result


def main():
    baseline=replay(WORK/"v148-physical")
    patched=replay(HERE)
    output=[]
    for route in controls.replay.live.ROUTES:
        for key, _, change in CASES:
            left,right=baseline[route,key],patched[route,key]
            changed=left!=right
            if change:
                part=(right.get("parts") or [right])[0]
                assert changed and part["action"]=="clarify" and part["topic"]=="refund",(route,key,right)
                assert not part["citations"] and not part.get("facts") and not right.get("facts")
                if change=="third":
                    assert part["missing"]==["authorization"] and "订单本人" in part["text"]
                else:
                    assert {"authorization","order_id"}<=set(part["missing"])
                    assert part["text"]=="请先在店铺登录已授权的顾客账户，打开该笔本人订单，在订单详情查看退款处理和到账状态。"
            else:
                assert not changed,(route,key,left,right)
            output.append({"route":route,"case":key,"changed":changed,
                           "before":left.get("action"),"after":right.get("action")})
    (HERE/"comparison.json").write_text(json.dumps(output,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print(f"{len(output)}/{len(output)}")


if __name__=="__main__":
    main()
