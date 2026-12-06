"""Read-only help for common questions about the selected order line."""
import re


ISSUES = (
    (r"少发|缺件|少件|少了(?:一|两|几|\d+)件|缺了.{0,8}(?:配件|商品|一件)",
     "选「少发或缺件」，写明少了哪件商品或哪个配件、缺了多少。补发安排由值班人员核对后确认。"),
    (r"损坏|破损|故障|坏了|断了|碎了",
     "选「损坏或故障」，说明商品到货时的状态和具体异常。如希望换货，也可在「自助退换」选择「质量换货」并试算。"),
    (r"发错|寄错|错发|收错|规格不符",
     "选「发错或规格不符」，写明下单规格和实际收到的规格，保留商品标签以便核对。"),
)
PROCEDURE = re.compile(r"(?:怎么|咋|怎样|如何|在哪(?:里)?).{0,8}(?:退|换货)|(?:退货|换货)(?:怎么|咋|怎样|如何).{0,8}(?:申|办|操作)")
RESOLUTION = re.compile(r"了|收到|到货|实收|怎么办|怎么处理|怎么登记|如何处理|咋办|报修|申请")
MANUAL = re.compile(r"(?:为什么|为啥|怎么).{0,8}(?:要|得|需要)?人工|人工(?:怎么|咋|如何)(?:核对|处理|提交)")


def explain_service(line, question):
    """Return a scoped explanation and an optional place to continue."""
    if re.search(r"运费|邮费|寄回费用", question):
        if re.search(r"谁(?:出|付|承担)|怎么(?:算|付|出)|多少|退货|寄回|换货|包邮", question):
            return {"text": "当前商品行的售后记录没有列明运费金额或承担方。如需核对，请在「报告商品或收货问题」选对应问题，并说明问的是原配送还是退换寄件费用。", "target": "issue"}
    if re.search(r"保修|质保|保固", question):
        return {"text": "当前订单的售后记录没有列明保修期限或范围。如需核对，选「损坏或故障」，说明商品问题及要核对的保修条款。", "target": "issue"}
    if MANUAL.search(question):
        if (line.get("purchase") or {}).get("service_policy") == "food":
            return {"text": "这条食品订单需要值班人员核对商品和包装状态。请在同一商品行选择对应问题，说明实物和包装情况后提交工单。", "target": "issue"}
        return {"text": "少发、破损、发错或包裹有争议时，值班人员需要比对订单与实收情况。如遇到这类问题，请选对应问题并写明实际情况。", "target": "issue"}
    issues = [text for pattern, text in ISSUES if re.search(pattern, question)]
    if issues and RESOLUTION.search(question):
        if len(issues) > 1:
            return {"text": "同一商品行有多种问题时，选「同一件商品有多个问题」，勾选各项，并分别写明涉及的数量和实际收到的情况。", "target": "issue"}
        return {"text": issues[0], "target": "issue"}
    if PROCEDURE.search(question):
        if (line.get("purchase") or {}).get("service_policy") == "food":
            return {"text": "这条食品订单需要人工核对商品和包装状态。请在同一商品行说明要办理的售后和商品状态，再提交工单。", "target": "issue"}
        return {"text": "在「自助退换」选择售后类型、商品当前拆封状态和申请数量，再点「试算售后条件」。符合条件时，可填写申请原因并确认提交。", "target": "eligibility"}
    return None
