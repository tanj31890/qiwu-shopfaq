"""Bind a buyer's requested relation and operands to an already checked source claim."""
import re

from catalogue_manual_cells import ManualQuestion
from catalogue_source_claims import ClaimQuestion, squash

# These are noun forms, not synonyms for individual catalogue products. Every
# matched name also has to occur in this row's reviewed source name or aliases.
NOUN = ((r"(?<![a-z])lens(?:es)?(?![a-z])|镜头", "镜头"),
        (r"(?<![a-z])mount(?![a-z])|卡口", "卡口"))
MODEL = re.compile(r"(?<![a-z0-9._-])(?=[a-z0-9-]*\d)[a-z][a-z0-9]*(?:-[a-z0-9]+)+(?![a-z0-9._-])", re.I)
IDENTITY_CODE = re.compile(r"(?<![a-z0-9_-])(?=[a-z0-9._-]*\d)[a-z][a-z0-9._-]*[a-z0-9](?![a-z0-9_-])", re.I)
BATTERY_DECLARATION = re.compile(r"(?:电池(?:包)?|battery)\s*(?:型号|编号)?\s*(?:是|为|=|:|：)\s*(.+)", re.I)
CHARGER = re.compile(r"^(?:(?:我|已|已经|确认|核对|核实|选定|使用|用的|配套的)\s*)*"
                     r"(?:充电器|充电座|charger)(?:型号|编号)?\s*(?:是|为|选用|用|=|:|：)\s*"
                     r"([a-z0-9][a-z0-9._-]{1,40})$", re.I)
UNCERTAIN = re.compile(r"撤回|作废|不确定|不清楚|未定|未确认|可能|假设|如果|或是|或者|听说|据说|不是|并非|不一定|换成|改用")
CARRIER = re.compile(r"(?:原厂|官网|厂家|官方|随机|原配|随附|标准包装|随箱|清单|资料|说明书|手册|"
                     r"规格|表格|记载|显示|公布|记为|写的|列的|列出|标注|按|里|中|上|的|请问|请|再问|"
                     r"另外|那么|又|也|这款|这台|该款|该型号|机身|工具|这是)*")
END = r"(?:呢|吗|么|呀)?"
IDENTIFIER = re.compile(r"@(?:的)?(?:产品)?(?:型号|编号|型番|modelnumber)(?:又|是|为|标为|写作)*(?:什么|哪个|哪款|多少)"+END)
USE = re.compile(r"(?:(?:是否|可以|能否|可不可以|能不能|可否|能|可)?(?:用|使用|搭配|装用|支持|兼容|适配))@"+END)
ADAPTER = re.compile(r"(?:是否|是不是|还|必须|一定|要不要|需不需要|需要|要|须|得)+(?:用|加|另配|装)?"
                     r"(?:卡口)?转接(?:环|器)?"+END)
MANUAL_PAIR = r"(?:这(?:个|组|套|种)(?:搭配|组合|配对)|@b(?:电池)?(?:与|和|配|搭配|用)@c(?:充电器)?)"
TIME = re.compile(MANUAL_PAIR+r"(?:的)?(?:近似|大约|预计|标称|参考|约)?充电(?:时间|时长|耗时)?"
                  r"(?:大约|约|是|为|需|要|需要)*(?:多少分钟|几分钟|多少|多久|多长时间)"+END)
COMPAT = re.compile(MANUAL_PAIR+r"(?:是否|可以|能否)?(?:兼容|适配|搭配充电)"+END)


def lexical(text):
    text = text.casefold()
    text = re.sub(r"(?<![a-z0-9])([a-z0-9]+)-mount\b",r"\1 mount",text)
    for pattern, name in NOUN:
        text = re.sub(pattern, name, text)
    return squash(text)


def headless(text):
    return text[CARRIER.match(text).end():]


def replace_code(text, code, marker):
    return re.sub(r"(?<![a-z0-9._-])"+re.escape(code)+r"(?![a-z0-9._-])",marker,text,flags=re.I)


def charger_declaration(clause):
    match=CHARGER.fullmatch(clause.strip(" ，,。；;？！!?"))
    return match[1].casefold() if match else None


def declarations(context):
    found=set()
    for turn in context:
        for clause in re.split(r"[,，。；;]",turn):
            if re.search(r"充电器|充电座|charger",clause,re.I):
                code=charger_declaration(clause)
                if code is None:
                    return set()
                found.add(code)
    return found


class QuestionFrames:
    def __init__(self, claims):
        self.chargers={p.column for p in claims.values() if isinstance(p, ManualQuestion)}

    def owner_history(self, history):
        # Remove only complete, positive source-registered charger assignments
        # from the SKU resolver's view. The proof still gets the original turns.
        projection=[]
        for turn in history:
            clauses=re.split(r"[,，]",turn)
            retained=[s for s in clauses if charger_declaration(s) not in self.chargers]
            projection.append("，".join(retained) if len(clauses)!=len(retained) else turn)
        return projection

    def matches(self, claim, focus, context, previous, *, owner_history=None):
        if any(mark in focus for mark in ("@","#")) or UNCERTAIN.search(focus):
            return False
        if isinstance(claim,ManualQuestion):
            return self.manual(claim,focus,context,owner_history if owner_history is not None else context)
        if not isinstance(claim,ClaimQuestion):
            return False
        text=lexical(focus)
        if claim.kind=="compatible_target":
            if (claim.conditions.get("adapter")=="required" and previous==(claim.row["product_id"],claim.entity)
                    and ADAPTER.fullmatch(headless(text))):
                return "required_adapter"
            for name in (claim.data["subject"]["source"],*claim.data["subject"]["aliases"]):
                name=lexical(name)
                if text.count(name)==1 and USE.fullmatch(headless(text.replace(name,"@"))):
                    return "compatible_target"
            return False
        if claim.kind not in {"membership","included_name"}:
            return False
        # A model question can use a packing-list row only if the published
        # item value itself carries exactly one identifier and its noun.
        value=claim.row["value"]
        ids=MODEL.findall(value)
        if (len(ids)!=1 or claim.entity!=value.casefold().strip()
                or not value.casefold().startswith(ids[0].casefold()+" ")):
            return False
        code=ids[0]
        for name in (claim.data["subject"]["source"],*claim.data["subject"]["aliases"]):
            if not re.search(re.escape(code),name,re.I):
                continue
            description=lexical(re.sub(re.escape(code),"",name,flags=re.I).strip())
            names={description}
            if re.fullmatch(r"(?:可充电|锂离子)*电池",description) and "battery" in claim.entity:
                names.add("电池")
            for operand in names:
                if len(operand)>=2 and text.count(operand)==1 and IDENTIFIER.fullmatch(headless(text.replace(operand,"@"))):
                    return "listed_item_identifier"
        return False

    def manual(self, claim, focus, context, owner_history):
        if any(UNCERTAIN.search(t) for t in owner_history):
            return False
        # Inheriting a table operand requires a single consistent pair. The
        # raw dialogue can mention an unknown replacement that the catalogue
        # identity resolver cannot name. Retain it for this check.
        paired={claim.battery,claim.column}
        for turn in owner_history:
            for clause in re.split(r"[,，。；;]",turn):
                codes={m.casefold() for m in IDENTITY_CODE.findall(clause)}
                if codes-paired:
                    return False
                battery=BATTERY_DECLARATION.search(clause)
                if battery and "@b" not in replace_code(battery[1],claim.battery,"@b"):
                    return False
        text=replace_code(focus,claim.battery,"@b")
        text=replace_code(text,claim.column,"@c")
        if "@c" not in text:
            if declarations(context)!={claim.column}:
                return False
            text=re.sub(r"(?:这台|这个|该)(?:充电器|充电座)","@c",text)
        if ("@c" not in text and not re.search(r"这(?:个|组|套|种)(?:搭配|组合|配对)",text)):
            return False
        text=headless(squash(text))
        # 给 pairs a published time with its object. For a transitive charging
        # question it remains in the predicate and cannot reverse its roles.
        if claim.kind=="charge_time" and text.startswith("给"):
            text=text.removeprefix("给")
        if claim.kind=="charge_time":
            return "approximate_charge_time" if TIME.fullmatch(text) else False
        return "charger_pair_compatibility" if COMPAT.fullmatch(text) else False
