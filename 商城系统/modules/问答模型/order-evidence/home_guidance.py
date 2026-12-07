"""Verified brand-page and packaging details for selected home products."""

import re

from mat_guidance import FISH, mat_note, mat_scope_issue


VASE = "https://kikkerland.com/products/pasta-bud-vases"
KIDS_STRAW = "https://gir.co/products/kids-straw"
VASE_SIZE = "品牌商品页标示的小花瓶尺寸为直径约 2.5 厘米、高约 6 厘米。"
VASE_PART_SIZE = re.compile(
    r"(?:瓶口|开口|内径|瓶底|底座|底下|包装|礼盒|盒子).{0,6}(?:多宽|多高|多大|尺寸|直径|厘米|公分)"
    r"|(?:多宽|多高|多大|尺寸|直径).{0,3}(?:瓶口|开口|内径|瓶底|底座|底下|包装|礼盒|盒子)"
)
VASE_SIZE_QUESTION = re.compile(r"多高|多宽|有多大|高度|直径|几厘米|多少厘米|几公分|多少公分|尺寸")
DISHWASHER_DETAILS = re.compile(r"上层|下层|上架|下架|篮筐|哪一层|哪层|哪档|几度|什么温度|"
                                r"多少度|消毒|热烘|烘干|几分钟|洗得干净|清洗剂|洗涤剂")
STRAW_COUNT = re.compile(r"包装规格|几根|多少根|(?:每|一)(?:包|盒|份).{0,8}(?:几|多少)(?:支|个)|"
                         r"(?:吸管|内装)(?:的)?(?:总数|根数|数量)|根数")
STRAW_GIFT = re.compile(r"赠送|附赠|另送|赠品")
STRAW_LENGTH = re.compile(r"多长(?!时间)|长度|(?:几|多少)(?:厘米|毫米|公分)|内径|外径|直径|多粗")
STRAW_TOTAL = re.compile(r"加起来|合起来|合计|总共|一共|"
                         r"(?:买|选|拍|订).{0,3}[一二两三四五六七八九十百\d]+\s*(?:份|包|盒|组|套)")
STRAW_PACK = re.compile(r"(2|5|10)-Pack")
HYPOTHETICAL_STRAW_TOTAL = re.compile(
    r"(?:如果|假如|要是)?(?:我)?(?:想|要|打算)?(?:买|选|拍|订)\s*"
    r"([1-9][0-9]{0,2}|[一二两三四五六七八九十])\s*份\s*[,，]?\s*"
    r"(?:(?:一共|总共|合计|加起来|合起来)\s*)?(?:能|会|可以)?"
    r"(?:拿到|收到|得到|有|是)?(?:几|多少)根(?:吸管)?[？?。！!]*"
)
SINGLE_DIGIT_QUANTITY = dict(zip("一二两三四五六七八九十", (1, 2, 2, 3, 4, 5, 6, 7, 8, 9, 10)))


PUBLISHED_DETAILS = {
    VASE: (
        (r"材质|什么(?:材料|做的)|(?:是|用)(?:瓷|陶瓷|陶土|陶器|玻璃|塑料).{0,3}(?:做|的|吗)|瓷质",
         "品牌商品页列出的材质是瓷。"),
        (r"(?:几个|几只|几件|几支|多少个|多少只|四个|四只|4个|4只).{0,5}(?:瓶|花器)|"
         r"(?:一整?套|一盒|一份|每套|每盒|每份).{0,12}"
         r"(?:几个|几只|几件|几支|多少个|多少只|多少件|多少支)(?=[？！?。！\s]|$)",
         "品牌商品页标明每套有 4 只小花瓶。"),
    ),
    FISH: (
        (r"下雨|雨淋|淋雨|淋着|淋湿|沾水|防水|怕水|水管|水洗|冲洗|冲一冲|冲一下|"
         r"(?:泡|浸|冲)(?:在)?水|洗衣机|怎么洗|怎么清理|如何清洁|咋洗|"
         r"(?:露天|户外|室外|门外).{0,10}(?:铺|放|摆|用|可以|行吗|行么|好吗)|"
         r"(?:铺|放|摆|用).{0,8}(?:露天|户外|室外|门外)",
         "Kikkerland 的商品标签写明，清理时把尘土抖掉，放在有遮挡的地方，避免弄湿。因此应避开会淋雨的位置，也不要用水冲洗。"),
    ),
    KIDS_STRAW: (
        (r"(?:洗|刷)(?:碗|盘)(?:的)?机|dishwasher",
         "可以。GIR 在这款儿童吸管的使用与保养说明中标明可用洗碗机清洗。"),
    ),
}

def consult(rows, question, previous=""):
    # Use only the manufacturer page linked to the selected variant.
    sources = {row.get("store", {}).get("source_url") for row in rows}
    if len(sources) != 1:
        return None
    source = next(iter(sources))
    scope_issue = mat_scope_issue(source, question)
    if scope_issue:
        return {"mode": "clarify", "message": scope_issue}
    if source == KIDS_STRAW:
        packs = {row["fields"].get("尺寸", {}).get("value", "") for row in rows}
        pack = STRAW_PACK.fullmatch(next(iter(packs))) if len(packs) == 1 else None
    else:
        pack = None
    if pack:
        length = "当前规格的资料未列出吸管的实测尺寸。"
        wants_length = STRAW_LENGTH.search(question)
        if STRAW_COUNT.search(question) and not STRAW_GIFT.search(question):
            qualification = "点选包装规格可核对每份的吸管根数。"
            if STRAW_TOTAL.search(question):
                qualification = "合计按商品页当前所选份数计算。若要核对其他份数，请先调整购买数量。"
            hypothetical = HYPOTHETICAL_STRAW_TOTAL.fullmatch(question.strip())
            if hypothetical:
                number = hypothetical[1]
                quantity = int(number) if number.isascii() else SINGLE_DIGIT_QUANTITY[number]
                count = int(pack[1])
                qualification = (f"当前规格每份 {count} 根，买 {quantity} 份一共 {count * quantity} 根。"
                                 "点选包装规格可核对商品页当前所选份数的合计。")
            return {"mode": "directory", "recommendation": {"basis": "matched", "fields": ["尺寸"]},
                    "qualification": qualification + (length if wants_length else "")}
        if wants_length:
            return {"mode": "clarify", "message": length}
    notes = [message for pattern, message in PUBLISHED_DETAILS.get(source, ())
             if re.search(pattern, question, re.IGNORECASE)]
    thickness = mat_note(source, question, previous)
    if thickness:
        notes.insert(0, thickness)
    if source == VASE and (VASE_SIZE_QUESTION.search(question) or VASE_PART_SIZE.search(question)):
        notes.append(VASE_SIZE)
        if VASE_PART_SIZE.search(question):
            notes.append("品牌没有单列你问到的那部分尺寸。")
    if not notes:
        return None
    if source == KIDS_STRAW and DISHWASHER_DETAILS.search(question):
        notes.append("品牌的保养说明未写明你问到的这项清洗细节。")
    return {"mode": "clarify", "message": "".join(notes), "brand_reference": True}
