"""Explain the actual specification selected in a pendant's catalogue."""

from decimal import Decimal
import re

from mat_guidance import length_text


SIZE = re.compile(r"^(灯罩|圆盘|圆环|灯球)?尺寸（英寸）$")
GROUP = re.compile(r'^(\d+)\s*\(((?:\d+")+)\)(?:x(\d+))?$')
SIZE_QUESTION = re.compile(r"多宽|最宽|直径|多大|尺寸|英寸|多少厘米|几厘米|多少公分|几公分|"
                           r"(?:换成|换算|算成).{0,5}(?:厘米|公分|毫米)|横(?:向|着).{0,4}(?:占|多)")
GROUP_QUESTION = re.compile(r"几(?:只|个|颗|枚)?(?:灯)?球|几个头|几头|几盏|几颗|几只|球数|灯球组合|多少.{0,3}(?:灯)?球")
HANG = re.compile(r"吊(?:杆|线|绳|缆).{0,7}(?:长|宽|尺寸|厘米|公分)|下垂|垂下来|装好.{0,5}(?:高度|多高)|"
                 r"层高|安装高度|离(?:桌面|地面|天花板)|总(?:高|长度)|整(?:灯|体).{0,4}(?:多高|高度)")
ELECTRICAL = re.compile(r"接(?:电|地|线)|电压|火线|零线|线路|开关|驱动|承重|瓦数|变压|调光|电工")
PART = re.compile(r"灯罩|圆盘|圆环|灯球")


def matched(field, message):
    return dict(mode="directory", qualification=message, brand_reference=True,
                recommendation={"basis":"matched","fields":[field]})


def consult(rows, question):
    if len(rows)!=1 or rows[0].get("category")!="吊灯" or rows[0].get("store",{}).get("brand")!="Pablo Designs":
        return None
    if ELECTRICAL.search(question):
        return None
    fields=rows[0]["fields"]
    if HANG.search(question):
        return dict(mode="clarify", brand_reference=True,
                    message="当前规格资料未列出装好后的垂吊高度。尺寸选项对应指定部件，请从品牌页核对该款安装图上的吊线或吊杆范围。")
    if not (SIZE_QUESTION.search(question) or GROUP_QUESTION.search(question)):
        return None
    if "灯球组合" in fields:
        group=GROUP.fullmatch(fields["灯球组合"]["value"])
        if group:
            sizes="、".join(re.findall(r"\d+",group[2]))
            composition=f"所选组合是 {group[1]} 个灯球，尺寸为 {sizes} 英寸"
            if group[3]:
                composition+=f"，各 {group[3]} 个"
            return matched("灯球组合",composition+"。这些是各灯球的尺寸，组合整体宽度需核对品牌摆放图。")
    for name,field in fields.items():
        axis=SIZE.fullmatch(name)
        if not axis or not re.fullmatch(r"\d+(?:\.\d+)?",field["value"]):
            continue
        if GROUP_QUESTION.search(question) and not SIZE_QUESTION.search(question):
            break
        inches=field["value"]
        part=axis[1] or "规格"
        cm=length_text(Decimal(inches)*Decimal("2.54"))
        asked=PART.search(question)
        note=f"当前所选{part}标称 {inches} 英寸，换算约 {cm} 厘米。"
        if asked and asked[0]!=part:
            note+=f"现有资料未单列{asked[0]}的尺寸。"
        return matched(name,note)
    return dict(mode="clarify",brand_reference=True,
                message="所选规格尚未列出你问的尺寸或灯球数量。可以从品牌商品页核对这款的尺寸图。")
