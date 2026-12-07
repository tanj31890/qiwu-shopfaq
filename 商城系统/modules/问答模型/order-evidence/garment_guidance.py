"""Storefront guidance for garment dimensions and independently verified brand details."""

import re


BRAND_DETAILS = {
    "https://www.primary.com/products/kids-long-sleeve-popover-dress-in-plaid": {
        "pocket": "这款连衣裙的口袋开在裙身侧缝。",
        "fastening": "这款连衣裙是套头款，后领开口用纽扣和扣袢固定。",
    }
}
GARMENT_CATEGORY = re.compile(r"^(服饰|服装穿戴|婴儿服装|浴袍|(?:男装|女装|童装).+)$")
HEM_POSITION = re.compile(r"过膝|及膝|盖(?:不盖|住|到)?.{0,3}膝|到(?:膝盖|脚踝|小腿|大腿)|(?:裙摆|下摆|穿(?:上|着|起来)).{0,6}到哪|拖地")
LENGTH_NAMES = {
    "裙长": re.compile(r"裙长(?!袖)|裙(?:子|身)(?:长度|有多长)|(?:肩膀?|腰头|腰线).{0,12}(?:裙摆|裙边)|(?:连衣裙|半身裙|裙摆).{0,10}(?:多长|几厘米|多少公分)"),
    "袖长": re.compile(r"袖长|袖子.{0,7}(?:多长|多少厘米|几公分)|肩(?:点|缝|头).{0,9}袖口"),
    "裤长": re.compile(r"裤长|裤(?:子|腿).{0,7}(?:多长|多少厘米|几公分)|腰头.{0,9}裤脚"),
    "衣长": re.compile(r"衣长|衣(?:服|身).{0,7}(?:多长|多少厘米|几公分)|肩(?:膀|点|缝|头).{0,9}(?:衣摆|下摆)"),
}
OTHER_TOPIC = re.compile(r"材质|面料|纤维|成分|里料|洗涤|怎么洗|缩水|货号|什么颜色|还有货|"
                         r"多少钱|该选.{0,3}码|尺码怎么选|不问.{0,4}(?:多长|长度|裙长|袖长)")
POCKET = re.compile(r"口袋|衣兜|侧兜|有(?:没有)?兜|装东西的兜")
FASTENING = re.compile(r"怎么穿(?:脱|进去)|如何穿脱|套头|开襟|开衫|扣子|纽扣|拉链|"
                       r"(?:后领|领后).{0,6}(?:开口|(?:怎么|如何)(?:打?开|解开?))")
CUFF = re.compile(r"袖(?:口|边)|手腕(?:处|那[里边])|袖子(?:最)?下端")
CUFF_DESIGN = re.compile(r"扣|拉链|松紧|弹力|收紧|收口|开合|魔术贴|怎么开")
FRONT = re.compile(r"胸前|前襟|前胸|前面|正面|(?:衣服|裙子)前")
TRIM_MATERIAL = re.compile(r"(?:口袋(?:内衬|里布)?|扣子|纽扣|扣袢|拉链)(?:的|用|是|不|什么|哪种|用的)*"
                           r"(?:材质|材料|金属|塑料|棉|用料|什么做)")
DRESS_PAGE_LIMIT = re.compile(r"能装|放得下|装得下|能放|多深|多大|几个|几颗|几粒|多少|牢固|好扣|好解|防盗|隐形")
POCKET_FOLLOWUP = re.compile(r"(?:那|它|里面|这个|请问|能不能|可以)*\s*(?:能装|能放|放得下|装得下|放得进|有多深|多深).{0,15}")

def brand_note(message):
    return {"mode":"clarify","message":message,"brand_reference":True}


def consult(rows, question, fields, history):
    if not all(GARMENT_CATEGORY.fullmatch(row.get("category", "")) for row in rows):
        return None
    sources = {row.get("store", {}).get("source_url") for row in rows}
    source = next(iter(sources)) if len(sources) == 1 else None
    names = " ".join(row.get("store", {}).get("name", row["product"]) for row in rows)
    dress = "裙" in names
    # If the user corrects the topic, interpret the requested part of the question.
    ask = re.split(r"(?:只想|只要|改为|改问|只问|还是想问)", question)[-1]
    if source and TRIM_MATERIAL.search(ask) and not any(TRIM_MATERIAL.search(field) for field in fields):
        return brand_note("当前规格没有单列这个部位的材料。面料成分无法说明纽扣、扣袢或口袋里布的用料。")
    if OTHER_TOPIC.search(ask) or "多长时间" in ask:
        return None
    is_hem = dress and not POCKET.search(ask) and HEM_POSITION.search(ask)
    measure = next((name for name, pattern in LENGTH_NAMES.items() if pattern.search(ask)), None)
    if is_hem or (dress and measure == "衣长" and "衣长" not in fields):
        measure = "裙长"
    if measure and (measure != "裙长" or dress) and (measure != "裤长" or "裤" in names):
        # A published back length or inseam has its own measurement endpoints.
        # Keep those fields available to the usual evidence-selection path.
        if any(measure in field or (measure == "衣长" and "后中长" in field) for field in fields):
            return None
        if not source:
            return None
        message = f"当前规格没有列出{measure}实测值。"
        if is_hem:
            message += "仅凭照片或身高，无法确定裙摆穿起来是否过膝。"
        if measure == "裙长" and "连衣裙" in names:
            message += "可从肩点量到希望裙摆落下的位置，再向品牌核对所选尺码从同一肩点到裙摆的长度。"
        else:
            message += "可把合身的同类衣物平铺量好，再向品牌核对所选尺码相同起止位置的实测值。"
        return brand_note(message)
    pocket = POCKET.search(ask) or (history and POCKET.search(history[-1]) and POCKET_FOLLOWUP.fullmatch(ask.strip("？?。 ")))
    fastening = FASTENING.search(ask)
    if not source:
        return None
    if CUFF.search(ask) and CUFF_DESIGN.search(ask):
        cuff_fields = [field for field in fields if CUFF.search(field) and not re.search(r"长度|尺寸|袖长|围度|宽",field)]
        if cuff_fields:
            return {"mode":"directory","recommendation":{"basis":"matched","fields":cuff_fields}}
        return brand_note("品牌资料未列出所选规格的袖口设计，无法核对是松紧、纽扣还是其他收口方式。")
    if not (pocket or fastening):
        return None
    details = BRAND_DETAILS.get(source)
    if details:
        notes = []
        if pocket:
            notes.append(details["pocket"])
            if FRONT.search(ask):
                notes.append("品牌资料未另外列出前侧或胸前口袋。")
        if fastening:
            notes.append(details["fastening"])
            if FRONT.search(ask):
                notes.append("品牌资料未单列前襟的开合细节。")
        if pocket and re.search(r"能装|能放|放得|装得|多深|多大|容量",ask):
            notes.append("品牌说明没有给出口袋深度或开口尺寸，无法确认能放下多大的物品。")
        elif DRESS_PAGE_LIMIT.search(ask):
            notes.append("品牌说明没有给出你问的这项细节。")
        return brand_note("".join(notes))
    relevant = [field for field in fields if (pocket and re.search(r"口袋|衣兜",field))
                or (fastening and re.search(r"门襟|开合|穿戴方式|系扣",field))]
    if relevant:
        reply = {"mode":"directory","recommendation":{"basis":"matched","fields":relevant}}
        if DRESS_PAGE_LIMIT.search(ask):
            reply["qualification"] = "可核对已公布的设计说明，其中没有写明的细节仍需向品牌确认。"
        return reply
    if pocket:
        return brand_note("当前规格资料没有单列口袋设计，位置、开口和容量可再核对品牌商品页。")
    return brand_note("当前规格资料没有单列开合方式，可再核对品牌商品页的穿脱说明。")
