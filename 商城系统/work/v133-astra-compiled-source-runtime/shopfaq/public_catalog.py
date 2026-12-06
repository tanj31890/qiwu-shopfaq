"""Read-only, exact-model answers over a local, versioned source snapshot."""

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import re
from time import perf_counter
from urllib.parse import urlsplit

from catalogue_basis import REQUIRES_COMPLETE_BASIS, catalogue_count, verifies_catalogue_basis
from catalogue_counts import conflicting_count
from catalogue_contents import (ACTUAL_CONTENTS, PACKING_SOURCE, REVISION as CONTENTS_REVISION, UNRESOLVED_PART,
                                asks_actual_contents, content_ask, content_record, contents_inquiry,
                                package_attribute, packaging_record)
from catalogue_dialogue import drop_topic_transition, named_requests, without_background
from catalogue_instance import (BUYER_RECIPIENT, CLAUSES as INSTANCE_CLAUSES, FACT_TARGET, SYSTEM_RESULT,
                                change_event, document_target, trailing_observation)
from catalogue_reading import (CatalogueConstraints, catalogue_reading, reading_remainder, relation_conflicts,
                               single_catalogue_reading, whole_place_settings)
from catalogue_record import (CatalogueRecord, MANUFACTURER_SOURCE_HEAD, REGIONAL_SOURCE_HEAD, hide_source_locations,
                              load_record_manifests, requested_record, shared_source_context, source_locations)
from catalogue_spans import ORIGINAL, OWN_TARGET, REFERENCE_OWNER, product_asks
from commerce_errors import CommerceError
from documented_fields import (BAG_VOLUME_FIELDS, documented_field, general_bag_volume_request, ranked_documented_field,
                               undocumented_component_fields)
from engine import POLICY_TOPICS
from evidence_applicability import Applicability, ScopeProof, UNDOCUMENTED_CONFIGURATION, observed_terms
from inquiry_parts import (BOUND_LOOKUP_HEAD, HARD_BOUNDARY, MODEL_ASSIGNMENT, MODEL_GUESS, MODEL_HYPOTHESIS,
                           MODEL_LOOKUP, MODEL_OWNER, MODEL_REQUEST_CLOSED, OLD_ITEM, OTHER_ITEM, OWN_ITEM, PACKAGE_LOOKUP_FIELD,
                           RETIRED_REFERENCE, STRONG_QUESTION, UNKNOWN_MODEL_IDENTITY, UNCONFIRMED_SELECTION, WITHDRAW_REQUEST,
                           active_customer_text, confirmed_model_request, current_policy_topics, inquiry_partition,
                           model_identity_request, parts_service_request, private_order_topic, shared_lookup_objects)
from measurement_contract import WEIGHT_REFERENCE, WEIGHT_UNITS
from product_guidance import norm
from purchase_intent import CATALOGUE_RATING, has_instance_change, purchase_field
from reviewed_scope import matches_original_card
from spec_intent import (ASK, CONDITIONAL_APPLICATION, CORRECTION, SHORT_SPEC, applies_only_under_extra_conditions,
                         has_special_scope, names_different_subject, normalize_terms, requests_changed_instance,
                         selection_text)


SNAPSHOT = Path(__file__).resolve().parent / "v6_public" / "catalogue" / "facts.jsonl"
BRAND_CATALOGUE = Path(__file__).resolve().parent / "v7_catalog" / "facts.jsonl"
FIELD_TERMS = {
    "gpio_headers_installed": r"(?:排针|针排).{0,7}(?:预焊|装好|预装|焊好)|(?:预焊|装好|预装|焊好)(?:排针|针排)",
    "weight": r"重量|自重|多重|多沉",
    "mass": r"重量|机身重|多重",
    "net_weight": r"机身重|重量|自重|净重|多重",
    "width": r"机身宽|宽度|多宽|外宽",
    "depth": r"进深|深度|整机有多深",
    "height": r"身高|机身高|高度|多高",
    "length": r"长度|多长",
    "thickness": r"厚度|多厚",
    "capacity": r"容量|容积|能装多少",
    "battery_capacity": r"电池容量|电池.{0,9}毫安|几毫安|电量规格",
    "battery_life": r"续航|电池能用多久",
    "display_size": r"屏幕尺寸|显示屏大小|屏幕几寸|几寸屏|屏幕有多大",
    "screen_size": r"屏幕尺寸|显示屏大小|屏幕几寸|几寸屏|屏幕有多大",
    "resolution": r"分辨率|像素数|像素",
    "processor": r"芯片|处理器|cpu|soc",
    "memory": r"运行内存|内存|ram",
    "storage": r"存储容量|硬盘|机身存储",
    "mount": r"卡口|镜头接口|镜头座",
    "lens_mount": r"卡口|镜头接口|镜头座",
    "focal_length": r"焦距|焦段",
    "material": r"材质|用料|什么材料",
    "port": r"连接端口|接口",
    "operating_system": r"系统版本|操作系统|预装系统",
    "release_date": r"发布日期|哪年发布|发布于哪年|哪年上市",
    "inception": r"发布日期|哪年发布|发布于哪年|哪年上市",
    "energy_use": r"年耗电|一年用电|年用电",
    "annual_energy_use": r"年耗电|一年用电|年用电",
    "annual_energy": r"年耗电|一年用电|年用电|一年.{0,7}(?:几度|多少度|耗电)",
    "water_use": r"用水|耗水|几加仑水",
    "water_per_cycle": r"用水|耗水|每次.{0,6}水|每循环.{0,6}水",
    "energy_factor": r"能效因子",
    "bluetooth": r"蓝牙版本|蓝牙",
    "ports": r"连接端口|接口",
    "power": r"额定功率|标称功率",
    "color": r"颜色|配色",
    "shelf_load": r"承重|载重|放多少(?:公斤|千克|斤)|能放多重",
    "bag_volume_core": r"主包|主体(?:的)?容积|只算包[身体]|不算(?:水壶袋|两侧袋|外袋)",
    "bag_volume_all": r"连(?:着|同)?(?:水壶袋|两侧袋|外袋)|算上.{0,8}(?:水壶袋|侧袋|外袋)|总容量",
    "box_volume": r"容量|容积|多少升",
    "roll_volume": r"容量|容积|装多少升",
    "pump_weight": r"气筒.{0,5}(?:重|分量)|重量|多重",
    "shorts_weight": r"重量|多重|多少克",
    "lid_material": r"材质|用料|什么料|啥料|材料|什么做的",
}
RETAIL = re.compile(r"多少钱|售价|现价|库存|有货|断货|下架|什么时候到|物流|订单|可退|退货|包邮|折扣|保修|质保|补发|开票|发票")
UNSUPPORTED_ASSERTION = re.compile(r"肯定兼容|一定能|可以安全|能不能给婴儿|能接我|能不能接我|是否兼容我的|数据一定能传|能不能水洗")
ACTUAL_CONSUMPTION = re.compile(r"保证.{0,18}(?:用电|电费|度电|耗电)|实际电费|账单|我家.{0,12}(?:电费|耗电|用水)|"
                                r"(?:明年|我一直开|我每天用).{0,28}(?:花|用电|电费|耗电)")
UNKNOWN_EDITION = re.compile(r"^(?:\s*(?:[-_/]\s*)?)(?:(?:pro\s*max|plus|pro|ultra|max|mini|se|"
                             r"mark\s*[ivx0-9]+|mk[-\s]*[ivx0-9]+)(?![a-z0-9])|[一二三四五六七八九十0-9]+代|"
                             r"\d{4}(?:款|版)|(?:国行|美版|日版|欧版|旗舰|海外|青春|专业|升级|新版|改版|儿童)(?:款|版)?)",
                             re.I)
ALL_FIELDS = re.compile(r"参数|规格|介绍一下|有哪些规格")
LOOKUP_LEAD = re.compile(r"^(?:[\s,，:：]+|(?:另外|还有)[\s,，:：]+|(?:另问|再问)(?:一下|下)?|顺便|顺带|"
                         r"(?:请问|麻烦(?:帮我)?(?:查下|看看|确认一下)?|我想(?:问|了解|核对|确认)|"
                         r"想请教|我想知道|想问一下|想知道|想确认|这(?:一)?[款件台双个只把套块]|它的|的))+")
LOOKUP_TAIL = re.compile(r"(?:[\s,，。！？?!]+|吗|(?<!什)么|呢|呀|啊)+$")
LOOKUP_SURFACE = {
    "是否能够": "能", "能不能": "能", "能否": "能", "是否可以": "可以", "可不可以": "可以", "可否": "可以",
    "是否": "", "是否有": "有", "有没有": "有", "有无": "有", "怎么样": "怎么", "怎样": "怎么", "如何": "怎么", "咋": "怎么",
    "是哪种": "什么", "是哪类": "什么", "是何种": "什么", "是什么": "什么", "是哪一种": "什么",
    "是多少": "多少", "为多少": "多少", "有多长": "多长", "有多大": "多大", "有多重": "多重",
}
LOOKUP_SURFACE_PATTERN = re.compile("|".join(map(re.escape, sorted(LOOKUP_SURFACE, key=len, reverse=True))))
METHOD_LOOKUP = re.compile(r"(?P<object>[\u3400-\u9fff]{2,12})怎么(?P<verb>固定|收紧|更换|清洗|调节|安装|调整|摆放|保养|拆卸)$")
SOURCE_CONTEXT = re.compile(
    r"^[\s，,]*(?:我(?:在|想|正|正在)?(?:对比|比较)(?:这|那)?[两二]"
    r"(?:瓶|盒|件|款)(?:商品|产品|版本|精华)?|"
    r"我(?:想|在)?(?:找|查|看|核对)(?:瓶子|外盒|包装盒|外包装|标签)上的(?:成分|标签|标示|配方))\s*[，,。]\s*"
)
SOURCE_CONTEXT_TAIL = re.compile(r"[?？。]\s*我(?:想|要|只是想|准备)(?:对一下|核对|检查)(?:手里|收到)?的?(?:外盒|标签|包装盒)[?？。\s]*$")
ATTRIBUTED_HEAD = re.compile(r"^(?:这(?:一)?[瓶盒件款]|到底|具体|原厂标的|品牌标示的|官方记录的|的|[\s，,])+")
FIELD_ASK_END = re.compile(r"(?:的)?(?:是多少|是什么|有多少|怎么样|怎么说|多少|呢)$")
FIELD_CONFIRM = re.compile(r"^(?:(?:对|好)[，,]\s*)?(?:(?:我)?(?:现在)?(?:要|想|只|就)?(?:查|选|问|核对|确认)(?:的是)?)?\s*")
FIELD_CONTINUATION = re.compile(r"^(?:就(?:查|选|问|核对|确认)|(?:对|好)[，,])")
REVIEWED_FOLLOWUP = "继续核对原问「"
LOCATED_SOURCE = re.compile(
    r"(?:[\s，,:：]|请|帮我|麻烦|我想|我只想|这次|现在)*(?:只|仅)?"
    r"(?:按(?:照)?|依据|根据|照着|查|核对|看|用|从)\s*"
    r"(?:(?:原厂|厂商|厂家|官方|能效|公开)?(?:手册|指南|说明书|认证表|登记表|规格表|资料|报告|公示表|网页)"
    r"(?:里的|中的|上的|的|中|里|上)?\s*)?"
)
LOCATED_VALUE = re.compile(
    r"[\s，,:：]*(?:请|帮我|麻烦)?(?:只|仅)?(?:查|看|核对|报|读|列出|给我)?(?:一下)?"
    r"(?:(?:该处|这一栏|该栏|此栏|这一项|此项|该项|里面|它|其|那一项)(?:的)?)?"
    r"(?:数值|原值|数据|记录值|登载值|栏内值|值|怎么写|怎么标|写的(?:是)?多少|填的(?:是)?多少)"
    r"(?:是多少|为多少|是多少呢|多少|是什么|呢|吗)?[\s。？！?!]*"
)
REGISTRY_RECORD = (r"(?:能源之星|energy\s*star|能效认证|公开认证|官方登记|公开库|公开登记|认证公开库|认证登记库|"
                   r"认证(?:数据|登记|公开)?[库表]|(?:公开)?认证资料)"
                   r"(?:的)?(?:公开发布|公开登记|认证登记|登记资料|公开库|数据库|记录|条目|认证值|登记表|一栏|登载数据){0,3}"
                   r"(?:\s*(?:pd_id|编号|号)(?:等于|为|是|[:：=])?\s*#?\s*\d{4,14})?")
REGISTRY_SOURCE_PREFIX = re.compile(
    rf"^(?:[\s，,:：。；;]+|请|麻烦|帮我|只|仅|这次|现在)*(?:按(?:照)?|依照|依据|根据|以|看|查)"
    rf"\s*{REGISTRY_RECORD}(?:的|里面|里的?|里面的|中|中的|所列|给的)?(?:为准)?"
    rf"(?=[\s，,:：。；;]|查|核对|报|问|看|$)[\s，,:：。；;]*"
)
REGISTRY_SOURCE_SUFFIX = re.compile(
    rf"[\s，,:：。；;]+(?:以|按|照|依照|依据|根据)\s*{REGISTRY_RECORD}(?:为准)?[\s。？！?!]*$"
)
REGISTRY_ATTRIBUTION = re.compile(
    rf"^[\s，,:：]*(?:{REGISTRY_RECORD})(?:里|中|上|里面|所)?(?:给出|写出|记载|登载|列出|标注|列|写|登记)的[\s，,:：]*"
)
REGISTRY_CHANGE = re.compile(r"^[\s，,:：]*(?:现在|这次|那就)?(?:改问|改查|重新查|另问|另查)[\s，,:：]*")
PACKAGING_NOTE = re.compile(r"[,，]\s*(?:外箱|包装(?:盒|袋)?|吊牌|标签)(?:上(?:的)?(?:字|字样))?"
                            r"(?:有磨损|磨花|磨损|弄脏|掉了|看不清)(?:了)?[\s。！!]*$")
REGISTRY_COMMAND = re.compile(
    r"^(?:[\s，,:：]+|(?:好的|嗯|明白了|对|行)[\s，,:：]+|请问|请|给我|麻烦|帮我|我想(?:知道|问|查|了解|核对|看)|想知道|能不能|可以|"
    r"可否|我(?:只|就|仅)(?:想|要)?|只|仅|这次|现在|就|另(?:问|查)|再(?:问|查)|(?:查|问|确认|核对|报|看)一下|"
    r"查|问|确认|核对|报|看|关于|说一下|告诉我|说的是|问的是|这(?:一)?[款件台部个把套]|整机|的)+"
)
REGISTRY_NOMINAL = re.compile(
    r"^(?:厂家标的|原厂标的|原厂(?:资料|登记|公示)?|公开(?:认证|登记|规格)?|"
    r"认证(?:记录|资料|登记|数据|表)?(?:里的|中的|的)?|官方(?:登记|资料)?|标称|额定|的)+"
)
REGISTRY_QUERY_TAIL = re.compile(
    r"(?:的)?(?:是多少|为多少|多少|是什么|为哪种|是什么类型|有多少|的原值|的数值|的值|原值|数值|"
    r"怎么标|怎么写|按表怎么写|底数|来着|(?:麻烦|请)?(?:报|读|给)(?:我)?一下|呢|吗|啊|[\s，,。？！?!])+$"
)
REGISTRY_FIELD_QUESTIONS = {
    "annual_energy": re.compile(r"(?:一年|每年|年)(?:大概|约|预计)?(?:要)?(?:用|耗|消耗)(?:电量)?(?:多少|几)(?:度(?:电)?|千瓦时)"),
    "cpu_cores": re.compile(r"(?:cpu\s*|处理器(?:的)?)?物理(?:核心|核)(?:个数|数目|数量|数)"),
}
MODEL_LIKE = re.compile(r"(?<![a-z0-9])[a-z]{1,10}[\s-]?[a-z0-9-]*\d{2,}[a-z0-9-]*(?![a-z0-9])")
NUMERIC_MODEL = re.compile(r"(?<![\w.-])\d{2,4}-\d{2,4}-\d{3,}(?![\d-])", re.ASCII)
# A mention can establish persistent identity only in a buyer selection or
# an addressed product inquiry. The entire lead must carry that meaning.
OWNER_LEAD = re.compile(
    r"(?:(?:我|我们)?(?:手上|手头|手边|手里)(?:的|这[一台件款个把部]*)?[\u4e00-\u9fff]{0,8}"
    r"(?:型号|货号|款号|品号)(?:是|为|[:：])?\s*|"
    r"(?:(?:我|我们)(?:自己|手上|手头|手边|手里|家里|目前|现在|这次)?(?:这[一台件款个把部]*|的)?)?"
    r"(?:(?:已经|已|刚|要|想|需要)?(?:核实|确认|选|选择|买|购买|用|收到|查|询问|问|核对|了解)(?:过|了|的)?)?"
    r"(?:(?:实际|具体|完整|确切|商品|产品|机器)?(?:型号|货号|款号|品号))?(?:就?是|为|[:：])?\s*)")
TOPIC_LEAD = re.compile(
    r"^(?:我(?:们)?(?:手上|手头|手边|手里|家里|这里)?(?:的)?|请|帮我|这次|这一回|今天|现在|目前|接下来|"
    r"先|只|就|要|想|在|准备|打算|继续|正在|实际|关于|确认|核对|查查|查看|咨询|选择|购买|"
    r"看|查|问|选|买|用|收到|说|指|的(?:是)?|这(?:一)?[件台款个把套双块]|型号|货号|款号|是|为|[:：\s])*")
TOPIC_TAIL = re.compile(r"(?:这(?:一)?[款台件个把套双块]|的?(?:原厂|厂家|官方|商品|产品)?"
                       r"(?:参数|规格|技术资料|产品页|说明书|商品尺寸|配置))[。.!！\s]*$")
REPORTED_IDENTITY = re.compile(r"(?:卖家|店家|店铺|商家|别人|别家)(?:发来|提供|贴|给我|发给我)?的?"
                               r"(?:截图|价签|例子|示例|报价单)|(?:表格|文件|笔记|清单)(?:里|上|中)(?:面)?"
                               r"(?:抄|摘|记|写|列|出现)|(?:只|仅)?(?:用|当|拿|用来|拿来)?"
                               r"(?:作|做|当作|当成)(?:为|个|一个)?(?:例子|示例|参考|对照)")
TOPIC_CLOSED = re.compile(r"^(?:我|现在|这次|那就|先|暂时|这个|该型号|这款|算了|[，,\s])*(?:不(?:查|问)了|"
                          r"不用(?:再)?(?:查|问)了?|先放一放|算了)[。.!！\s]*$")
IDENTITY_RESET = re.compile(r"(?:不再|不用|不要|取消|撤回).{0,8}(?:该型号|这个型号|那个型号)|"
                            r"(?:型号|款号).{0,6}(?:不要用|不用了|作废)|不是(?:之前|刚才|前面).{0,8}(?:款|台|型号)|"
                            r"(?:改问|改查|换查|换)(?:另(?:外)?一?|一)[台款件个]|(?:仅供|只是|只作|只做|拿来作)(?:一个)?(?:参照|参考|举例|示例)")
MODEL_SUFFIX = re.compile(r"^\s*(?:[-_/]\s*(?:[a-z]{1,4}\d*|\d{1,5})|([a-z][a-z0-9-]{0,6}))(?![a-z0-9])")
ARTICLE_REFERENCE = re.compile(
    r"(?:商品|产品)?(?:货号|款号|品号|型号)\s*(?:为|是|[:：])?\s*"
    r"(?P<code>[a-z0-9][a-z0-9.-]{1,22}[a-z0-9])(?=[\s，,。；;？！?!:：的]|$)"
)
ARTICLE_SELECTION = re.compile(
    r"(?:^|(?<=[，,。；;！？?!\r\n]))\s*(?:(?:更正为|改成|换成|改问|另问|再问|请查|核对|确认)\s*)?"
    r"(?P<identity>(?:我(?:想)?(?:看|查|问|说|指|选)(?:的)?是\s*)?"
    r"(?:我(?:手上|手里|手头|拿的)?(?:的)?\s*)?"
    rf"(?:(?:这|那)(?:一)?(?:款|件|个|台)(?:商品|产品)?(?:的)?)?{ARTICLE_REFERENCE.pattern})"
)
# A standalone article or a leading article heading is a catalogue selector.
# Ordinary numbers with units, dates, seller text and order references are not.
ARTICLE_HEADING = re.compile(r"^\s*(?P<code>[a-z0-9][a-z0-9.-]{2,22}[a-z0-9])\s*"
                             r"(?=$|[，,。；;：:！？?!\r\n])")
FIELD_WORDS = frozenset({"and", "size", "psi", "bar", "ph", "weight", "width", "height", "length", "depth", "of", "with", "how", "what"})
COMPARE_REQUEST = re.compile(r"分别|各自|对比|比较|哪个.{0,5}(?:大|小|重|轻|宽|窄|高|低|贵|便宜)")
RELATIVE = re.compile(r"(?:哪个|哪款|哪一个).{0,5}(?:更|较)(?P<direction>大|小|重|轻|宽|窄|高|低)")
RELATIVE_FIELDS = {
    "大": {"width", "capacity", "box_volume", "bag_volume_core", "pot_outside", "shelf_load"},
    "重": {"weight", "mass", "net_weight", "pump_weight", "shorts_weight"},
    "宽": {"width", "panel_width"},
    "高": {"height", "shelf_load", "pump_pressure"},
}
RELATIVE_OPPOSITES = {"小": "大", "轻": "重", "窄": "宽", "低": "高"}
ONE_SHELF = re.compile(r"(?:(?:每|单|这|那)(?:一)?(?:块|片|层)?(?:搁板|层板|托板)|(?:每|单|一)(?:层|块|片))")
WHOLE_CABINET_LOAD = re.compile(
    r"总(?:承重|载重|负荷)|(?:整架|整柜|整个(?:书柜|书架|柜子)|全柜|所有(?:搁板|层板)|"
    r"各层相加|层板.{0,8}合计)[^，,。！？?!；;]{0,10}(?:承重|载重|负荷|能放多重)|"
    r"(?:[一二两三四五六七八九十\d]+|各|所有)层(?:合在一起|加起来|合计)[^，,。！？?!；;]{0,12}"
    r"(?:承重|载重|负荷|能放(?:多少|多重))"
)
SHELF_HARDWARE = r"(?:托钉|销钉|搁板钉|支撑钉|层板夹|固定扣|紧固螺丝)"
HARDWARE_LOAD = re.compile(
    rf"{SHELF_HARDWARE}(?:自身|单独|这颗|的)?[^，,。！？?!；;]{{0,6}}(?:承重|载重|能撑多重|能承受)"
)
ALTERED_SHELF = re.compile(
    rf"(?:拆(?:掉|下|了)|卸(?:掉|下|了)|少(?:了)?|缺(?:了)?|漏装|只剩(?:下)?)[^，,。！？?!；;]{{0,14}}{SHELF_HARDWARE}|"
    rf"{SHELF_HARDWARE}[^，,。！？?!；;]{{0,10}}(?:没装|未装|拆(?:掉|下|了)|卸(?:掉|下|了)|"
    r"断了|缺了|少了)|(?<!没)(?<!未)(?<!没有)(?<!从未)(?:锯短|锯掉|切短|截短|打孔|改装|锯过)|"
    r"改过的(?:单块|这一块|这块|那块)?(?:搁板|层板|托板)"
)


def _legacy_shelf_load(query, product_name):
    """An unstructured per-shelf fact still has a documented measurement basis."""
    if (WHOLE_CABINET_LOAD.search(query) or ALTERED_SHELF.search(query)
            or HARDWARE_LOAD.search(query) and not ONE_SHELF.search(query)):
        return False
    is_cabinet = re.search(r"书架|书柜|柜体|储物架|置物架", product_name)
    return not is_cabinet or bool(ONE_SHELF.search(query))


def _trusted_url(value):
    try:
        parsed = urlsplit(value)
        return parsed.scheme == "https" and bool(parsed.hostname) and parsed.username is None and parsed.password is None
    except (ValueError, TypeError):
        return False


def _lookup_surface(text):
    text = LOOKUP_TAIL.sub("", LOOKUP_LEAD.sub("", text))
    if re.search(r"[，,。；;？！?!]", text):
        return ""
    text = LOOKUP_SURFACE_PATTERN.sub(lambda match: LOOKUP_SURFACE[match[0]], text)
    text = re.sub(r"可(?=替换|更换|安装|清洗|拆卸|调整|调节|摆放)", "可以", text)
    return re.sub(r"\s+", " ", text)


def _field_surfaces(labels):
    for label in labels:
        if key := _lookup_surface(label):
            yield key
            if method := METHOD_LOOKUP.fullmatch(key):
                yield "怎么" + method["verb"] + method["object"]


def _attributed_request(text):
    text = SOURCE_CONTEXT.sub("", SOURCE_CONTEXT_TAIL.sub("", text))
    text = ATTRIBUTED_HEAD.sub("", text)
    exact = LOOKUP_TAIL.sub("", LOOKUP_LEAD.sub("", text))
    return {_lookup_surface(exact), _lookup_surface(FIELD_ASK_END.sub("", exact))} - {""}


def _alias_pattern(value):
    if not norm(value):
        raise ValueError("Empty catalogue alias")
    return r"(?<![a-z0-9])" + re.escape(norm(value)).replace(r"\ ", r"[\s-]*") + r"(?![a-z0-9])"


def _has_extension(text, start, end):
    suffix = text[end:]
    if UNKNOWN_EDITION.match(suffix):
        return True
    extra = MODEL_SUFFIX.match(suffix)
    return bool(extra and re.search(r"[a-z0-9]$", text[start:end]) and extra[1] not in FIELD_WORDS)


def _catalogue_rows(blobs, manifests):
    for path, blob in blobs:
        _, documents = manifests.get(hashlib.sha256(blob).hexdigest(), (None, {}))
        for line_number, line in enumerate(blob.decode("utf-8-sig").splitlines(), 1):
            if not line.strip():
                continue
            row = json.loads(line)
            if not isinstance(row, dict):
                raise ValueError(f"Invalid public catalogue row in {path}:{line_number}")
            record = None
            if "source_record" in row:
                key = row["source_record"]
                declaration = documents.get(key) if isinstance(key, str) else None
                if (declaration is None or row.get("source_url") != declaration[0]
                        or not isinstance(row.get("source_section"), str) or not row["source_section"].strip()):
                    raise ValueError(f"Unapproved public evidence reference in {path}:{line_number}")
                record = declaration[1]
            yield row, record


@dataclass(frozen=True)
class ReviewedChoice:
    product_id: str
    field: str
    query: str
    scope_source: str
    source_context: str

    @property
    def subquestion(self):
        return self.product_id, self.query, self.scope_source, self.source_context


class PublicCatalog:
    def __init__(self, path=None, model=None, extra_paths=(), record_manifests=(), *, scope_model=None,
                 field_contracts=(), source_inventories=()):
        self.scope_model = scope_model
        self.model = model if getattr(model, "mode", None) == "bge-shadow" else None
        self.catalogue_policy = getattr(self.model, "catalogue_policy", None)
        self.docs = {}
        self.products = {}
        self.applicability = {}
        self.scope_proofs = {}
        self.catalogue_records = {}
        by_alias = defaultdict(set)
        paths = [Path(path)] if path is not None else [entry for entry in (SNAPSHOT, BRAND_CATALOGUE) if entry.is_file()]
        paths.extend(Path(entry) for entry in extra_paths)
        blobs = [(path, path.read_bytes()) for path in paths]
        manifests = load_record_manifests(map(Path, record_manifests))
        if manifests.keys() - {hashlib.sha256(blob).hexdigest() for _, blob in blobs}:
            raise ValueError("Public source manifest does not match any loaded catalogue")
        for row, reviewed_record in _catalogue_rows(blobs, manifests):
            required = ("id", "product_id", "product_name", "family", "category", "field", "label",
                        "value", "unit", "source_url")
            if (any(not isinstance(row.get(key), str) or (key != "unit" and not row[key].strip()) for key in required)
                    or not isinstance(row.get("aliases"), list)
                    or any(not isinstance(alias, str) or not alias.strip() for alias in row["aliases"])
                    or not isinstance(row.get("field_aliases", []), list)
                    or any(not isinstance(alias, str) or not alias.strip() for alias in row.get("field_aliases", []))
                    or type(row.get("exact_source_request", False)) is not bool
                    or not _trusted_url(row["source_url"])
                    or (row.get("revision_url") is not None and not _trusted_url(row["revision_url"]))
                    or "/" in row["id"] or "/" in row["product_id"] or row["id"] in self.docs or len(row["value"]) > 500):
                raise ValueError(f"Invalid public fact {row.get('id')!r}")
            key = row["product_id"]
            product = self.products.setdefault(key, {"name": row["product_name"], "family": row["family"], "facts": [],
                                                      "targets": set(), "conditions": set(), "reviewed": []})
            if (product["name"], product["family"]) != (row["product_name"], row["family"]):
                raise ValueError(f"Conflicting model identity: {key}")
            product["facts"].append(row)
            if "scope_proof" in row:
                if reviewed_record is None:
                    raise ValueError(f"Reviewed scope requires an approved source: {row['id']!r}")
                self.scope_proofs[row["id"]] = ScopeProof.load(row["scope_proof"])
                product["reviewed"].append(row)
            if "applicability" in row:
                applicability = Applicability.load(row["applicability"])
                self.applicability[row["id"]] = applicability
                product["targets"].update(applicability.target_terms)
                product["conditions"].update(applicability.condition_terms)
            self.docs[row["id"]] = row
            self.catalogue_records[row["id"]] = reviewed_record or CatalogueRecord.from_row(row)
            for alias in [row["product_name"], key, *row["aliases"]]:
                by_alias[norm(alias)].add(key)
        if not self.products:
            raise ValueError("Empty public catalogue")
        self.aliases = [(re.compile(_alias_pattern(alias)), keys) for alias, keys in by_alias.items()]
        self.article_models = defaultdict(set)
        self.contents_products = {row["product_id"] for row in self.docs.values()
                                 if content_record(row, self.catalogue_records[row["id"]])}
        self.package_products = {row["product_id"] for row in self.docs.values()
                                 if packaging_record(row, self.catalogue_records[row["id"]])}
        for row in self.docs.values():
            article = row.get("article_or_style")
            if isinstance(article, str):
                self.article_models[norm(article)].add(row["product_id"])
        self.field_labels = {
            row["id"]: frozenset(normalize_terms(norm(name)) for name in (row["label"], *row.get("field_aliases", [])))
            for row in self.docs.values()
        }
        self.field_phrases = frozenset(label for labels in self.field_labels.values() for label in labels)
        self.reviewed_labels = frozenset(_lookup_surface(norm(self.docs[item]["label"])) for item in self.scope_proofs)
        self.attributed_fields = {row["id"]: frozenset(_field_surfaces(self.field_labels[row["id"]]))
                                  for row in self.docs.values() if row.get("exact_source_request")}
        self.lookup_fields = defaultdict(set)
        for row in self.docs.values():
            for label in _field_surfaces(self.field_labels[row["id"]]):
                self.lookup_fields[(row["product_id"], label)].add(row["field"])
        data = b"\n".join(blob for _, blob in blobs)
        if manifests:
            data += b"\x00approved-sources\x00" + b"".join(manifests[key][0] for key in sorted(manifests))
        self.semantic_contracts = None
        if bool(field_contracts) != bool(source_inventories):
            raise ValueError("Public field contracts and local source inventories must be supplied together")
        if field_contracts:
            from catalogue_field_contracts import SemanticContracts
            self.semantic_contracts = SemanticContracts(self, field_contracts, source_inventories, blobs)
            data += b"\x00reviewed-field-contracts\x00" + self.semantic_contracts.digest.encode("ascii")
        self.version = "public-spec-" + hashlib.sha256(data).hexdigest()[:16]

    def bind_verified_aliases(self,aliases):
        for text,keys in aliases.items():
            if not keys or not keys<=self.products.keys():
                raise ValueError("Verified alias has no registered product")
            # _mentions still merges alternative owners at the same span.
            self.aliases.append((re.compile(_alias_pattern(text)),set(keys)))

    def _mentions(self, text):
        candidates = {}
        for pattern, keys in self.aliases:
            for match in pattern.finditer(text):
                candidates.setdefault(match.span(), set()).update(keys)
        for match in ARTICLE_SELECTION.finditer(text):
            if keys := self.article_models.get(match["code"]):
                candidates.setdefault(match.span("identity"), set()).update(keys)
        if (heading := ARTICLE_HEADING.match(text)) and (keys := self.article_models.get(heading["code"])):
            code = heading["code"]
            if len(keys) == 1 and (not code.isdecimal() or len(code) >= 5):
                candidates.setdefault(heading.span("code"), set()).update(keys)
        result, end = [], -1
        for (start, stop), keys in sorted(candidates.items(), key=lambda item: (item[0][0], -item[0][1])):
            if start >= end:
                result.append((start, stop, keys))
                end = stop
        return result

    def accepts(self, question, context):
        chosen = context.get("public_product_id")
        query = norm(question)
        if (self._mentions(query) or ARTICLE_SELECTION.search(query)
                or self._article_mentions(query) and self._product_asks(query, chosen)):
            return True
        if not isinstance(chosen, str) or chosen not in self.products:
            return False
        scoped = normalize_terms(query)
        reviewed = self.products[chosen]["reviewed"]
        subject_question = ASK.search(scoped) and any(
            term in scoped for row in reviewed for term in self.scope_proofs[row["id"]].subject_terms)
        return bool(re.search(r"这(?:件|款|台|辆|个|部|双|把|套|块)|它|刚才|接着|那款|那双|那把", question)
                    or SHORT_SPEC.fullmatch(scoped)
                    or self._asks_contents(chosen, scoped)
                    or chosen in self.contents_products and contents_inquiry(scoped)
                    or catalogue_reading(scoped) is not None
                    or self._has_verified_basis(chosen, scoped)
                    or (chosen, _lookup_surface(BOUND_LOOKUP_HEAD.sub("", scoped))) in self.lookup_fields
                    or reviewed and (subject_question or self._field_in_span(chosen, scoped))
                    or requested_record(scoped) and self._field_in_span(chosen, scoped)
                    or self._product_asks(query, chosen))

    def selects_model(self, text):
        text = selection_text(norm(text))
        return any((start, end) == (0, len(text)) for start, end, _ in self._mentions(text))

    def _buyer_subject(self, text):
        """Return the single public model the buyer actually identified in this turn."""
        query = model_identity_request(text, self._dialogue_mentions)
        if not query or IDENTITY_RESET.search(query):
            return None
        changes = list(CORRECTION.finditer(query))
        if changes and self._dialogue_mentions(query[changes[-1].end():]):
            query = query[changes[-1].end():]
        mentions = self._dialogue_mentions(query)
        owners = set().union(*(ids for _, _, ids in mentions))
        if len(owners) != 1 or any(_has_extension(query, start, end) for start, end, _ in mentions):
            return None
        if MODEL_LIKE.search(self._registry_request_text(query, mentions)):
            return None
        key, = owners
        if any(not any(start <= reference.start("code") and reference.end("code") <= stop
                       for start, stop, _ in mentions) for reference in ARTICLE_REFERENCE.finditer(query)):
            return None
        for start, end, _ in mentions:
            prefix = re.split(r"[,，。;；?!！？\n]", query[:start])[-1]
            suffix = re.split(r"[,，。;；?!！？\n]", query[end:], maxsplit=1)[0]
            clause = prefix + query[start:end] + suffix
            before, after = prefix.strip(), suffix.strip()
            if (REPORTED_IDENTITY.search(clause) or
                    REPORTED_IDENTITY.match(query[end:].lstrip("，,。；; "))):
                continue
            subject_clause = prefix + query[start:end] if TOPIC_TAIL.fullmatch(after) else clause
            if (OTHER_ITEM.search(subject_clause) or REFERENCE_OWNER.search(subject_clause) or OLD_ITEM.search(clause)
                    or MODEL_GUESS.search(clause) or MODEL_HYPOTHESIS.search(clause)
                    or re.search(r"不是|并非|别查|不查|举例|假定|之前|先前|上次", clause)):
                return None
            if (re.search(r"(?:我(?:这.{0,4})?|我(?:买|选|用|拿到|查|看)的)(?:实际|确认|确定)?是[^，,。;；?!！？]{0,9}$", before)
                    or re.match(r"^(?:我|这次我)(?:只|在|想)?(?:查|核对|查看)", before)
                    and re.search(r"资料|清单|指南|手册|说明", after)):
                return key
            if (re.search(r"(?:货号|型号|款号|品号)(?:为|是)?\s*$", before)
                    or not after and re.search(r"(?:是|为)\s*$", before)):
                return key
            if ((not before and not after) or self.selects_model(clause)
                    or OWNER_LEAD.fullmatch(before) and (
                        self._named_question(query, key, False) or before and not after
                        or OWN_ITEM.search(before)
                    )):
                return key
            # An addressed catalogue item may use a brand/category followed by
            # the exact article code. Verify those words against this product;
            # mention of an identifier in unrelated prose is not a selection.
            title = norm(self.products[key]["name"])
            if len(mentions) > 1:
                rest = self._registry_request_text(query, mentions).split(",")[0].strip(" 的")
                if rest and rest in title:
                    return key
            label = before[TOPIC_LEAD.match(before).end():].strip()
            category = norm(self.products[key]["facts"][0].get("category", ""))
            if not after and len(category) >= 2 and label.endswith(category):
                return key
            if ARTICLE_REFERENCE.search(clause):
                label = re.sub(r"(?:的)?(?:型号|货号|款号|品号)(?:为|是|[:：])?\s*$", "", label).strip()
            owned = re.fullmatch(r"(.{1,24}?)(?:就?是|为)(.*)", label) if OWN_ITEM.search(before) else None
            if owned and owned[1] in title:
                label = owned[2].strip()
            if label and (len(label) < 2 or label not in title):
                continue
            if (not after or TOPIC_TAIL.fullmatch(after)
                    or self._named_question(clause, key, False)):
                return key
        return None

    def _dialogue_mentions(self, text):
        mentions = self._mentions(text)
        for start, stop, owners in self._article_mentions(text):
            if not any(a <= start and stop <= b and owners == known for a, b, known in mentions):
                mentions.append((start, stop, owners))
        return sorted(mentions, key=lambda item: (item[0], -item[1]))

    def _tentative_article(self, text):
        # A code offered as a guess can invalidate an earlier identification.
        # It must never become a confirmed product mention in its own right.
        def proposed(fragment):
            for guess in MODEL_GUESS.finditer(fragment):
                heading = ARTICLE_HEADING.match(fragment[guess.end():])
                if heading and heading["code"] in self.article_models:
                    return True
            return False

        return proposed(text) and model_identity_request(
            text, lambda clause: self._dialogue_mentions(clause) or proposed(clause)) is None

    def dialogue_product(self, question, history, selected=None):
        """Return (known SKU, explicit conflict). Missing information is neither."""
        current = active_customer_text(norm(question))
        selected = selected if isinstance(selected, str) and selected in self.products else None
        if not current or self._mentions(current) or self._article_mentions(current):
            return None, False  # The existing current-turn router binds explicit models.
        if self._tentative_article(current):
            return None, True
        conflict = bool(IDENTITY_RESET.search(current) or UNKNOWN_MODEL_IDENTITY.search(current)
                        or MODEL_OWNER.search(current))
        seen_public = selected is not None
        for turn in reversed(history[-16:]):
            if turn["role"] != "user" or not 1 <= len(turn["content"]) <= 1200:
                continue
            original = norm(turn["content"])
            prior = active_customer_text(original)
            mentions = self._dialogue_mentions(prior)
            if private_order_topic(prior) or current_policy_topics(prior, POLICY_TOPICS):
                if not mentions or not any(
                    not private_order_topic(clause) and not current_policy_topics(clause, POLICY_TOPICS)
                    and self._is_request(clause) for clause in HARD_BOUNDARY.split(prior)
                ):
                    return None, False
            if self._tentative_article(prior):
                return None, True
            if not mentions:
                conflict |= bool(IDENTITY_RESET.search(original) or TOPIC_CLOSED.fullmatch(original)
                                 or UNKNOWN_MODEL_IDENTITY.search(prior)
                                 or re.search(r"(?:刚才|前面|之前|那个|这个).{0,5}(?:型号|货号|款号)", prior)
                                 and UNCONFIRMED_SELECTION.search(prior.rstrip("。?!！？ "))
                                 or ARTICLE_REFERENCE.search(prior) or NUMERIC_MODEL.search(prior)
                                 or MODEL_LIKE.search(prior) and not private_order_topic(prior))
                continue
            seen_public = True
            if conflict:
                break
            if public_subject := self._buyer_subject(prior):
                selected = public_subject
                break
            owners = set().union(*(keys for _, _, keys in mentions))
            if model_identity_request(prior, self._dialogue_mentions) is None:
                return None, True
            identity_clauses = [(part, hits[0][0]) for part in re.split(r"[,，。；;？！?!\n]", prior)
                                if (hits := self._dialogue_mentions(part))]
            conflict = (len(owners) != 1 or any(_has_extension(prior, a, b) for a, b, _ in mentions)
                        or bool(IDENTITY_RESET.search(original) or UNKNOWN_MODEL_IDENTITY.search(prior)
                                or REPORTED_IDENTITY.search(prior)
                                or WITHDRAW_REQUEST.search(prior) or MODEL_REQUEST_CLOSED.search(prior))
                        or any(OTHER_ITEM.search(part) or OLD_ITEM.search(part) or MODEL_GUESS.search(part)
                               or REFERENCE_OWNER.search(part[:start])
                               or MODEL_HYPOTHESIS.search(part) or re.search(r"如果|假如|假定|不是|并非|举例|怀疑", part)
                               for part, start in identity_clauses))
            conflict |= any(not any(start <= reference.start("code") and reference.end("code") <= stop
                                    for start, stop, _ in mentions)
                            for reference in ARTICLE_REFERENCE.finditer(prior))
            if not conflict:
                key, = owners
                # Separate buyer identity from the availability of an answer to
                # the prior question. A known selection can agree with a plain
                # catalogue mention even when that turn did not ask a question.
                addressed = (STRONG_QUESTION.search(prior) or ASK.search(prior) or
                             any(MODEL_LOOKUP.search(part) or OWN_ITEM.search(part) and MODEL_ASSIGNMENT.search(part)
                                 for part, _ in identity_clauses))
                if selected != key:
                    selected = key if addressed and self._named_question(prior, key, True) else None
            break
        if not seen_public:
            return None, False
        if conflict:
            return None, True
        if selected and self._different_selected_product(current, selected):
            return None, True
        return selected, False

    def modified_dialogue_item(self, history):
        turns = [turn["content"] for turn in history[-16:] if turn["role"] == "user"]
        return self._instance_scopes(turns)

    def _component_subjects(self, key, text):
        proofs = (self.scope_proofs[row["id"]] for row in self.products[key]["reviewed"])
        return {proof.subject for proof in proofs if any(term in text for term in proof.subject_terms)}

    def _instance_scopes(self, turns, owner=None, previous=None):
        # A verified SKU owns an assertion. Its reviewed card subjects distinguish
        # independent components. An unknown component stays scoped to the whole item.
        if not any(change_event(clause) for raw in turns for clause in INSTANCE_CLAUSES.split(raw)):
            return previous or {}
        scopes = {key: set(subjects) for key, subjects in (previous or {}).items()}
        for raw in turns:
            text = active_customer_text(norm(raw))
            if private_order_topic(text) or IDENTITY_RESET.search(raw) or UNKNOWN_MODEL_IDENTITY.search(text):
                scopes.clear()
                owner = None
                continue
            for clause in INSTANCE_CLAUSES.split(text):
                mentions = self._mentions(clause) or self._article_mentions(clause)
                if mentions:
                    owners = set().union(*(ids for _, _, ids in mentions))
                    introduction = clause[:mentions[0][0]]
                    recipient = not REFERENCE_OWNER.search(introduction) or BUYER_RECIPIENT.search(introduction)
                    owner = next(iter(owners)) if len(owners) == 1 and recipient and not any(
                        _has_extension(clause, a, b) for a, b, _ in mentions) else None
                # Changing a selected identifier is a dialogue operation. Mask only
                # that verb when its direct object is the selected catalogue item.
                event_text = clause
                for start, stop, _ in reversed(mentions):
                    prefix = clause[:start]
                    correction = re.search(r"(?:改成|换成|改为|换为)\s*$", prefix)
                    if correction and re.fullmatch(
                            r"(?:那|请|就|还是|应该|实际|现在|这次|我|要|把|将|刚才|之前|报错的|写错的|说错的|"
                            r"型号|货号|品号|款号|编号|\s)*", prefix[:correction.start()]):
                        event_text = event_text[:correction.start()] + event_text[stop:]
                event = change_event(event_text)
                if owner is None or not event:
                    continue
                subjects = self._component_subjects(owner, clause)
                if event > 0:
                    for row in self.products[owner]["reviewed"]:
                        proof = self.scope_proofs[row["id"]]
                        if any(term in clause for term in proof.conflict_terms):
                            subjects.add(proof.subject)
                    scopes.setdefault(owner, set()).update(subjects or {None})
                elif subjects:
                    scopes.get(owner, set()).difference_update(subjects)
                elif re.search(r"(?:没有|没|未曾|并未)(?:任何)?(?:改装|改动|改造)(?:过)?(?:整机|整台|这台|它)?$", clause):
                    scopes.pop(owner, None)
        return scopes

    def continued_answer(self, question, selected, history, *, scope_source):
        changed_item = self.modified_dialogue_item(history)
        return self.answer(question, selected, scope_source=scope_source, changed_item=changed_item)

    def lookup_subject(self, subject):
        subject = norm(subject)
        matches = self._mentions(subject)
        if len(matches) == 1 and matches[0][:2] == (0, len(subject)) and len(matches[0][2]) == 1:
            return next(iter(matches[0][2]))
        return None

    def answer_lookup(self, key, field, *, scope_source="", history=()):
        normalized = normalize_terms(norm(field))
        fields = self.lookup_fields.get((key, _lookup_surface(normalized)), ())
        if not fields:
            fields = {row["field"] for row in self.products[key]["facts"] if row["field"] in FIELD_TERMS
                      and re.fullmatch(FIELD_TERMS[row["field"]], normalized)}
        if len(fields) == 1:
            expected, = fields
            reply = self._single(normalized, key, requested_field=expected, scope_source=scope_source,
                                 changed_item=self.modified_dialogue_item(history))
            return self._with_shadow(field, reply)
        return self._reply("uncovered", f"该型号的公开资料没有登记“{field}”的唯一对应项。", key)

    def exact_lookup_field(self, subject, field):
        if not self.lookup_subject(subject):
            return False
        field = normalize_terms(norm(field))
        return (field in self.field_phrases or bool(PACKAGE_LOOKUP_FIELD.fullmatch(field))
                or any(re.fullmatch(pattern, field) for pattern in FIELD_TERMS.values()))

    def recovery(self, question, previous, *, confirmation_only=False):
        selector = selection_text(norm(question))
        found = self._mentions(selector)
        if len(found) != 1 or found[0][:2] != (0, len(selector)) or len(found[0][2]) != 1:
            return question
        previous = norm(previous)
        if confirmation_only and not question.rstrip().endswith(("?", "？")):
            resumed = confirmed_model_request(previous, selector, self._mentions)
            if resumed and self._is_request(resumed):
                key = next(iter(found[0][2]))
                families = {self.products[item]["family"] for _, _, keys in self._mentions(previous)
                            for item in keys}
                if families == {self.products[key]["family"]}:
                    pending = self.answer(previous)
                    if ("parts" not in pending and pending["action"] == "clarify"
                            and pending["missing"] == ["product_id"]):
                        return resumed
        if confirmation_only or model_identity_request(previous, self._mentions) is None:
            return question
        candidates = self._mentions(previous)
        if not candidates:
            return f"{selector}，{previous}"
        if len(candidates) == 1:
            start, end, keys = candidates[0]
            if len(keys) > 1 and found[0][2] <= keys and not _has_extension(previous, start, end):
                return f"{selector}，{previous[:start]}{previous[end:]}"
        return question

    def listing(self, query=""):
        pattern = norm(query)
        return {"version": self.version, "products": [
            {"product_id": key, "name": item["name"], "family": item["family"]}
            for key, item in self.products.items() if pattern in norm(item["name"]) or pattern == norm(key)]}

    def evidence(self, identifier, version):
        if version != self.version or not identifier.startswith("PUBLIC/"):
            return None
        row = self.docs.get(identifier.removeprefix("PUBLIC/"))
        if row is None:
            return None
        value = row["value"] + (" " + row["unit"] if row["unit"] else "")
        scope = row.get("qualifier")
        body = f'{row["product_name"]} 的{row["label"]}为 {value}。'
        if isinstance(scope, str) and scope:
            body += "口径：" + scope
        elif row["field"] in ("energy_use", "annual_energy_use", "annual_energy_kwh", "annual_energy"):
            body += "这是公开认证的年用电指标，实际使用量随使用条件而变。"
        details = {}
        record = self.catalogue_records[row["id"]]
        if record.document_id:
            details["source_record"] = {name: value for name in (
                "document_id", "publisher_id", "publication", "region", "year", "quarter", "month", "revision", "source_sha256"
            ) if (value := getattr(record, name)) is not None}
            details["source_section"] = row["source_section"]
        if proof := self.scope_proofs.get(row["id"]):
            details["scope_proof"] = proof.to_reply()
        if applicability := self.applicability.get(row["id"]):
            details["applicability"] = applicability.to_reply()
            if applicability.target_terms:
                body += f"适用对象为{applicability.target_terms[0]}。"
            if applicability.conditions:
                conditions = "、".join(group[0] for group in applicability.conditions)
                body += f"记录适用条件为{conditions}。"
        if self.semantic_contracts and (contract:=self.semantic_contracts.source_tables.get(row["id"])):
            from catalogue_field_contracts import seal
            from catalogue_source_table import table_evidence
            if (seal(row),record,seal(contract))!=self.semantic_contracts.sealed.get(row["id"]):
                return None
            body,details["source_table"]=table_evidence(row,contract["source_table"])
        return {"id": identifier, "version": version, "title": f'{row["product_name"]} {row["label"]}',
                "body": body, "source_url": row["source_url"], "revision_url": row.get("revision_url"),
                "source_scope": "public_specification", **details}

    def answer(self, question, selected=None, *, scope_source=None, review_choices=None, changed_item=None):
        if not isinstance(question, str) or not 1 <= len(question.strip()) <= 1200 or (
                selected is not None and not isinstance(selected, str)):
            raise CommerceError(400, "invalid_question", "请输入商品型号与咨询内容。")
        q = norm(question)
        active = active_customer_text(q)
        scope_source = active_customer_text(norm(scope_source)) if scope_source is not None else active
        projected = self.project_dialogue(active, selected)
        if projected != active:
            active = q = projected
        if bound := self.named_dialogue_answer(active, scope_source=scope_source, review_choices=review_choices, changed_item=changed_item):
            return bound
        if (COMPARE_REQUEST.search(q) and not CORRECTION.search(q)
                and (comparison_request := model_identity_request(q, self._mentions)) is not None):
            comparison = self._compare(comparison_request, selected, scope_source=scope_source, changed_item=changed_item)
            if comparison is not None:
                return comparison
        plan = self._product_asks(active, selected) if active else None
        if active:
            mentions = self._mentions(active)
            if (len(mentions) == 1 and REFERENCE_OWNER.search(active[:mentions[0][0]])
                    and (own := OWN_TARGET.search(active, mentions[0][1]))
                    and not re.search(r"[?？]", active[mentions[0][1]:own.start()])
                    and not STRONG_QUESTION.search(active, mentions[0][1], own.start())):
                return self._reply("clarify", "请核对手里这件商品的型号，参考资料描述的是另一件商品。", missing=["product_id"])
            named = set().union(*(item[2] for item in mentions))
            if len(named) == 1 or not named and selected in self.products:
                key = next(iter(named), selected)
                scoped = self._registry_request_text(active, mentions)
                if key in self.contents_products and contents_inquiry(scoped) and UNRESOLVED_PART.search(scoped):
                    return self._reply("clarify", "请核对所问配件的编号，或提供说明书中对应的图示。", key, missing=["part_id"])
                # An introductory source or reported count is a premise of the
                # following question. Keep it with a single contents request.
                one_request = not re.search(r"[?？;；].*\S", scoped.rstrip(" ?？;；")) and len(
                    re.findall(r"几(?=[枚颗件只个把根套支张])|多少|哪个编号|什么编号", scoped)) <= 1
                if (self._has_verified_basis(key, scoped, counts_only=True) or
                        one_request and key in self.contents_products and
                        (contents_inquiry(scoped) or self._asks_contents(key, scoped))):
                    return self._with_shadow(active, self._single(active, selected, scope_source=scope_source,
                                                                   review_choices=review_choices, changed_item=changed_item))
            if plan and len(plan[1]) == 1:
                return self._answer_product_asks(active, *plan, scope_source=scope_source, review_choices=review_choices, changed_item=changed_item)
            if ((len(mentions) == 1 or not mentions and selected in self.products)
                    and not private_order_topic(active) and single_catalogue_reading(active)):
                return self._with_shadow(active, self._single(active, selected, scope_source=scope_source,
                                                               review_choices=review_choices, changed_item=changed_item))
        if plan:
            return self._answer_product_asks(active, *plan, scope_source=scope_source, review_choices=review_choices, changed_item=changed_item)
        clauses = shared_lookup_objects(q, self.exact_lookup_field)
        if clauses:
            return self._answer_clauses(clauses, None, scope_source=scope_source, source_context=shared_source_context(active),
                                        review_choices=review_choices, changed_item=changed_item)
        clauses = [s.strip() for s in re.split(r"[?？;；\r\n]+", q) if s.strip()]
        if len(clauses) == 1 and RETAIL.search(q):
            pieces = [s.strip() for s in re.split(r"[,，]", q) if s.strip()]
            if len(pieces) > 1 and all(ASK.search(s) or RETAIL.search(s) for s in pieces):
                clauses = pieces
        if len(clauses) <= 1 or len(clauses) > 4 or not all(ASK.search(item) or RETAIL.search(item) for item in clauses):
            clauses = inquiry_partition(q, self._is_request, preserve=self._preserve_request,
                                        selector=self.selects_model, coordinated=self._independent_requests)
            if not clauses:
                return self._with_shadow(q, self._single(q, selected, scope_source=scope_source, review_choices=review_choices, changed_item=changed_item))
        return self._answer_clauses(clauses, selected, scope_source=scope_source, source_context=shared_source_context(active),
                                    review_choices=review_choices, changed_item=changed_item)

    def project_dialogue(self, text, selected):
        # A selection correction before the first question supersedes earlier
        # identifiers, while later questions keep their own explicit owners.
        q = norm(text)
        replacements = list(re.finditer(r"(?:^|[,，。;；])\s*(?:请|我|现在|其实|这次|应该)?(?:改为|改成|改查|更正为|实际是)\s*", q))
        if replacements:
            marker = replacements[-1]
            before, after = q[:marker.start()], q[marker.end():]
            if (not re.search(r"[?？]", before) and self._dialogue_mentions(before)
                    and any(start == 0 for start, _, _ in self._dialogue_mentions(after))):
                text = after
        if isinstance(selected, str) and selected in self.products or self._mentions(norm(text)):
            return without_background(drop_topic_transition(text), lambda fragment: self._mentions(norm(fragment)))
        return text

    def named_dialogue_answer(self, text, *, scope_source, review_choices=None, changed_item=None, history=()):
        text = norm(text)
        if RETAIL.search(text) or CORRECTION.search(text):
            return None
        clauses = named_requests(text, self._mentions, self._named_question, _has_extension)
        if clauses:
            if changed_item is None:
                changed_item = self.modified_dialogue_item(history)
            return self._answer_clauses(clauses, None, scope_source=active_customer_text(norm(scope_source)),
                                        source_context=shared_source_context(text), review_choices=review_choices, changed_item=changed_item)
        return None

    def confirm_reviewed_field(self, question, previous, selected=None, *, history=()):
        if (not previous or len(previous) > 1200 or private_order_topic(question) or private_order_topic(previous)
                or any(mark in question for mark in ("；", ";", "\n"))):
            return None
        followup = normalize_terms(norm(question))
        current = FIELD_CONFIRM.sub("", followup, count=1).strip(" \"“”‘’「」。，,！!？?")
        if not current or len(current) > 54:
            return None
        selected = selected if isinstance(selected, str) else None
        owners = set().union(*(ids for _, _, ids in self._mentions(norm(previous))))
        if not owners and selected in self.products:
            owners = {selected}
        if len(owners) != 1:
            return None
        owner, = owners
        reviewed = self.products[owner]["reviewed"]
        surface = _lookup_surface(current)
        if not any(_lookup_surface(norm(row["label"])) == surface for row in reviewed):
            return None
        changed_item = self.modified_dialogue_item(history)
        prior = self.answer(previous, selected, changed_item=changed_item)
        options = prior["facts"].get("field_options", ())
        key = prior["facts"].get("public_product_id")
        matches = {option["field"] for option in options if _lookup_surface(norm(option["label"])) == surface}
        original = active_customer_text(norm(previous))
        if key != owner or "parts" in prior or len(matches) != 1:
            if not FIELD_CONTINUATION.match(followup):
                return None
            if key == owner and prior["action"] == "uncovered":
                return prior
            if options or "parts" in prior:
                return self._reply("clarify", "请指出要继续核对的那一项，并确认适用的资料和配置。", owner,
                                   missing=["field"])
            if key != owner or not CatalogueConstraints.from_request(original).present():
                return None
            matches = {row["field"] for row in reviewed if _lookup_surface(norm(row["label"])) == surface}
            if len(matches) != 1:
                return None
        field, = matches
        return self._single(self.project_dialogue(original, owner), owner, requested_field=field,
                            scope_source=original, confirmed_field=True, changed_item=changed_item)

    def resolve_reviewed_choice(self, choice, *, history=()):
        return self._single(choice.query, choice.product_id, requested_field=choice.field, scope_source=choice.scope_source,
                            source_context=choice.source_context, confirmed_field=True,
                            changed_item=self.modified_dialogue_item(history))

    def is_reviewed_field_selection(self, question):
        if not 1 <= len(question) <= 80:
            return False
        text = FIELD_CONFIRM.sub("", normalize_terms(norm(question)), count=1).strip(" \"“”‘’「」。，,！!？?")
        return _lookup_surface(text) in self.reviewed_labels

    def _named_question(self, text, key, commanded):
        scoped = text
        for start, end, _ in reversed(self._mentions(text)):
            scoped = scoped[:start] + " " + scoped[end:]
        scoped = normalize_terms(scoped)
        return bool(catalogue_reading(scoped) is not None or self._is_request(scoped)
                    or commanded and self._field_in_span(key, scoped)
                    or STRONG_QUESTION.search(scoped) and self._field_in_span(key, scoped))

    def _article_mentions(self, text):
        # Short numeric article codes are meaningful in an identity statement.
        # A measurement, price or order number must not select a product.
        match = re.search(r"(?:货号|款号|品号|型号|铭牌(?:上)?|都是)\s*(?:为|是)?\s*([a-z0-9-]{3,24})(?=[\s，,。；;？！?!:：]|$)", text)
        if match and (models := self.article_models.get(match[1])):
            return [(*match.span(1), models)]
        return []

    def _product_asks(self, text, selected):
        if RETAIL.search(text) or CORRECTION.search(text) or self._preserve_request(text):
            return None
        mentions = self._mentions(text) or self._article_mentions(text)
        if not mentions and selected in self.products and self._different_selected_product(text, selected):
            return None
        return product_asks(text, mentions, selected, self.products, self._field_in_span, _has_extension)

    def _different_selected_product(self, query, selected):
        query = CONTENTS_REVISION.sub("", query)
        stated = re.sub(r"^(?:[这那](?:一款|款|台|部|辆|个)|它)(?:是|的)?", "", query)
        return bool(UNKNOWN_EDITION.match(stated) or MODEL_LIKE.search(stated) or NUMERIC_MODEL.search(stated) or ARTICLE_REFERENCE.search(query)
                    or names_different_subject(query, [norm(self.products[selected]["name"])])
                    or re.search(r"另一(?:款|件|个型号)|其他型号|别的型号|别家|同系列别款|另一个品牌", query))

    def _purchase_scope(self, key, source):
        # An explicit model or its immediate deictic continuation can own the
        # change. Keep the constraint everywhere when ownership is unresolved.
        if not has_instance_change(source):
            return ""
        previous = None
        for sentence in re.split(r"[。！？!?；;\r\n]+", source):
            owners = set().union(*(keys for _, _, keys in self._mentions(sentence)))
            if owners:
                previous = next(iter(owners)) if len(owners) == 1 and not REFERENCE_OWNER.search(sentence) else None
            elif private_order_topic(sentence):
                previous = None
            if not has_instance_change(sentence):
                continue
            owner = previous if owners or re.match(r"\s*(?:我(?:手[上里边]|收到的)?(?:的)?)?(?:这[件款个台部只支把双]|那[件款个台部只支把双]|它|该款)", sentence) else None
            if owner is None or owner == key:
                return sentence
        return ""

    @staticmethod
    def _scope_through(source, request, *, stop=None):
        if not request:
            return source
        start = source.find(request)
        if start < 0 or source.find(request, start + 1) >= 0:
            return source
        end = start + (len(request) if stop is None else stop)
        if end and HARD_BOUNDARY.fullmatch(source[end - 1]):
            return source[:end]
        boundary = HARD_BOUNDARY.search(source, end)
        return source[:boundary.start()] if boundary else source

    def _field_in_span(self, key, text, exact=False, *, scope_source=""):
        field = normalize_terms(text)
        field = hide_source_locations(field, source_locations(field))
        if (key, _lookup_surface(field)) in self.lookup_fields:
            return True
        if exact:
            return False
        rows = self.products[key]["facts"]
        candidates = {row["field"] for row in rows}
        reading = catalogue_reading(field)
        predicate = self._reviewed_predicate(key, field)
        return bool(self._asks_contents(key, field) or reading and reading.field in candidates or
                    self._has_verified_basis(key, field) or
                    any(self.scope_proofs[row["id"]].asks(predicate, self.field_labels[row["id"]])
                        for row in self.products[key]["reviewed"]) or
                    purchase_field(field, candidates, scope_source=self._purchase_scope(key, scope_source)) or
                    any(matches_original_card(row, field) or documented_field(row, field) for row in rows) or
                    any(label in field for row in rows for label in self.field_labels[row["id"]]))

    def _asks_contents(self, key, text):
        return any(content_ask(row, self.catalogue_records[row["id"]], text) for row in self.products[key]["facts"])

    def package_questions(self, text, selected):
        """Keep a premise and its question together, provided the SKU and domain are unambiguous."""
        q = norm(text)
        mentions = self._dialogue_mentions(q)
        keys = set().union(*(ids for _, _, ids in mentions)) if mentions else {selected}
        if len(keys) != 1:
            return None
        key, = keys
        if key not in self.package_products or key not in self.products:
            return None
        if any(_has_extension(q, start, stop) for start, stop, _ in mentions):
            return None
        if not mentions and self._different_selected_product(q, key):
            return None
        questions = [item.strip() for item in re.findall(r"[^?？;；]+[?？]?", q) if item.strip()]
        if not 1 <= len(questions) <= 6 or not any("?" in s or ASK.search(s) for s in questions):
            return None
        fields = self.products[key]["facts"]
        for clause in questions:
            if (current_policy_topics(clause, POLICY_TOPICS) or private_order_topic(clause) and not parts_service_request(clause)
                    or not (PACKING_SOURCE.search(clause) or parts_service_request(clause) or ACTUAL_CONTENTS.search(clause)
                            or any(alias in re.sub(r"\s+", "", clause) for row in fields
                                   for alias in self.field_labels[row["id"]]))):
                return None
        return key, questions

    def _has_verified_basis(self, key, text, *, counts_only=False):
        requests = self._basis_requests(text)
        for row in self.products[key]["facts"]:
            record = self.catalogue_records[row["id"]]
            request = requests.get(record.issuer, text)
            if catalogue_count(row, record, request) or not counts_only and verifies_catalogue_basis(row, record, request):
                return True
        return False

    def _basis_requests(self, text):
        # Interpret the field after a source declaration. Record restrictions
        # were taken from the original request and still filter every row.
        return {"certification": self._without_registry_attribution(text),
                "manufacturer": MANUFACTURER_SOURCE_HEAD.sub("", REGIONAL_SOURCE_HEAD.sub("", text), count=1)}

    def _answer_product_asks(self, question, key, spans, *, scope_source, review_choices=None, changed_item=None):
        parts = []
        shared_source = shared_source_context(question)
        for span in spans:
            request = question[span.start:span.stop]
            local_scope = self._scope_through(scope_source, question, stop=span.stop)
            conditioned = bool(span.condition and CatalogueConstraints.from_request(span.condition).conditions)
            if span.condition and not conditioned:
                reply = self._reply("uncovered", f"要核对“{request}”，请提供在“{span.condition}”条件下适用的资料。", key)
            elif span.actual and not self._instance_scopes([local_scope], key).get(key):
                reply = self._reply("uncovered", f"要核对“{request}”，请提供改动后这件商品的实测或维修记录。", key)
            else:
                qualified = f"{span.condition}，{request}" if conditioned else request
                sources = "，".join(dict.fromkeys(filter(None, (shared_source, span.source_context))))
                reply = self._with_shadow(request, self._single(qualified, key, scope_source=local_scope,
                                                                source_context=sources, review_choices=review_choices, changed_item=changed_item))
                if (reply["action"] == "answer" and reply["strategy"] != "ranked-catalogue"
                        and "catalogue_calculation" not in reply["facts"]
                        and not self._field_in_span(key, qualified, scope_source=local_scope)):
                    # A generic field term inside a longer, unregistered noun
                    # phrase can refer to an accessory instead of the product.
                    surface = FIELD_ASK_END.sub("", _lookup_surface(normalize_terms(request)))
                    if not all(re.fullmatch(FIELD_TERMS.get(field, r"(?!)"), surface)
                               or field == "shelf_load" and ONE_SHELF.search(request)
                               and _legacy_shelf_load(request, self.products[key]["name"])
                               for field in reply["facts"].get("public_fields", {})):
                        reply = self._reply("uncovered", "该型号的资料没有覆盖这一对象和规格。", key)
                if reply["action"] == "uncovered":
                    reply["text"] = f"关于“{request}”，{reply['text']}请提供对应部件或工况的资料以便核对。"
            parts.append(reply)
        return parts[0] if len(parts) == 1 else self._join_parts(parts, key)

    def _answer_clauses(self, clauses, selected, *, scope_source, source_context="", review_choices=None, changed_item=None):
        parts = []
        for clause in clauses:
            choice = None if self._mentions(clause) else selected
            item = self._with_shadow(clause, self._single(clause, choice, scope_source=scope_source,
                                                         source_context=source_context, review_choices=review_choices, changed_item=changed_item))
            parts.append(item)
            selected = item["facts"].get("public_product_id")
        return self._join_parts(parts, selected)

    def _join_parts(self, parts, selected):
        refs = {ref["id"]: ref for item in parts for ref in item["citations"]}
        reply = self._reply("answer" if refs else "clarify" if any(item["action"] == "clarify" for item in parts)
                            else "uncovered", "\n".join(item["text"] for item in parts), selected, list(refs.values()),
                            list(dict.fromkeys(key for item in parts for key in item["missing"])))
        reply["parts"] = parts
        return reply

    def _is_request(self, text):
        text = normalize_terms(text)
        return bool(RETAIL.search(text) or SHORT_SPEC.fullmatch(text)
                    or (ASK.search(text) or STRONG_QUESTION.search(text)) and (any(term in text for term in self.field_phrases)
                                              or any(re.search(pattern, text) for pattern in FIELD_TERMS.values())))

    def _independent_requests(self, before, after):
        if COMPARE_REQUEST.search(before) or COMPARE_REQUEST.search(after):
            return False
        left = self._mentions(before)
        right = self._mentions(after)
        if len(left) != 1 or not right or len(left[0][2]) != 1 or len(right[0][2]) != 1:
            return False
        if left[0][2] == right[0][2]:
            return False
        # Check the adjacent request when more products follow this one.
        right_clause = after[:right[1][0]] if len(right) > 1 else after
        return self._is_request(before) and self._is_request(right_clause)

    def _preserve_request(self, text):
        if CORRECTION.search(text):
            return True
        clauses = [part.strip() for part in re.split(r"[,，]", text) if part.strip()]
        if len(clauses) > 2 and self.selects_model(clauses[0]):
            clauses = clauses[1:]
        return len(clauses) > 1 and all(WHOLE_CABINET_LOAD.search(part) for part in clauses)

    def _compare(self, query, selected, *, scope_source, changed_item=None):
        matches = self._mentions(query)
        keys = set().union(*(ids for _, _, ids in matches))
        if len(keys) != 2 or any(len(ids) != 1 for _, _, ids in matches):
            return None
        if ((selected and selected not in keys)
                or any(_has_extension(query, start, end) or re.search(r"(?:不是|不要|不比较|别看)\s*$", query[:start])
                       for start, end, _ in matches)):
            return self._reply("clarify", "请分别确认要比较的完整型号。", missing=["product_id"])
        scoped = query
        for start, end, _ in reversed(matches):
            scoped = scoped[:start] + " " + scoped[end:]
        relative = RELATIVE.search(scoped)
        direction = relative["direction"] if relative else None
        axis = RELATIVE_OPPOSITES.get(direction, direction)
        # A bare comparative names an axis without a complete field query.
        relative_hint = {"重": "重量", "轻": "重量", "宽": "宽度", "窄": "宽度"}.get(direction, "")
        ordered = list(dict.fromkeys(next(iter(ids)) for _, _, ids in matches))
        items = [self._single(f"{key} {scoped} {relative_hint}", None, scope_source=scope_source, changed_item=changed_item) for key in ordered]
        fields = [item["facts"].get("public_fields", {}) for item in items]
        common = fields[0].keys() & fields[1].keys()
        if len(common) != 1 or len(fields[0]) != 1 or len(fields[1]) != 1:
            return self._reply("uncovered", "两个型号缺少同一口径的公开资料，暂时无法比较。")
        bases = [self._measure_basis(item["citations"][0]["id"].removeprefix("PUBLIC/")) for item in items]
        if bases[0] != bases[1]:
            return self._reply("uncovered", "两个型号的规格适用对象或使用条件不同，无法直接比较。")
        field = next(iter(common))
        first, second = fields[0][field], fields[1][field]
        conclusion = ""
        if direction and first["unit"] and first["unit"] == second["unit"] and field in RELATIVE_FIELDS.get(axis, ()):
            try:
                a, b = (Fraction(item["value"]) for item in (first, second))
                winner = 0 if (a < b if direction in RELATIVE_OPPOSITES else a > b) else 1
                conclusion = ("按这项公开规格，两款数值相同。" if a == b else
                              f"按这项公开规格，{self.products[ordered[winner]]['name']}更{direction}。")
            except (ValueError, ZeroDivisionError):
                pass
        lines = [item["text"] for item in items]
        if conclusion:
            lines.append(conclusion)
        return self._reply("answer", "\n".join(lines), refs=[ref for item in items for ref in item["citations"]])

    def _with_shadow(self, question, answer):
        key = answer["facts"].get("public_product_id")
        if self.model is None or self.catalogue_policy or key not in self.products or answer["action"] == "clarify":
            return answer
        product = self.products[key]
        candidates = [{"id": key + "/" + row["id"], "topic": row["field"],
                       "product_id": key, "product_name": product["name"], "variant": key,
                       "text": self.evidence("PUBLIC/" + row["id"], self.version)["body"]}
                      for row in product["facts"]]
        result = self.model.propose(question, key, candidates)
        answer["shadow"] = {field: result.get(field) for field in ("shadow_ref", "shadow_intent", "shadow_valid", "shadow_margin")}
        return answer

    def _ranked_catalogue_reply(self, key, scoped, answer, eligible, *, located_value=False):
        if (self.catalogue_policy not in {"shadow", "assist"} or answer["action"] == "answer"
                or private_order_topic(scoped) or not (ASK.search(scoped) or STRONG_QUESTION.search(scoped) or "?" in scoped)):
            return answer
        product = self.products[key]
        rows = product["facts"]
        literals = {key, product["name"]}
        for row in rows:
            literals.update((row["id"], row["value"], row.get("model_number", ""), row.get("article_or_style", ""),
                             row.get("source_url", ""), *row["aliases"]))
        terms = sorted({norm(term) for term in literals if isinstance(term, str) and norm(term)},
                       key=lambda term: (-len(term), term))
        redact = re.compile("|".join(map(re.escape, terms)))
        candidates = []
        for row in rows:
            qualifier = row.get("qualifier")
            description = row["label"] + ("。" + qualifier if isinstance(qualifier, str) else "")
            candidates.append({"id": key + "/" + row["id"], "topic": row["field"], "product_id": key, "variant": key,
                               "text": redact.sub(" ", norm(description)).strip()})
        start = perf_counter()
        proposed = self.model.rank_fields(redact.sub(" ", norm(scoped)).strip(), key, candidates)
        elapsed = round((perf_counter() - start) * 1000, 2)

        # A proposal may identify a field. A separate closed object/property
        # contract, or a unique requested source heading, must prove the row.
        proof_text = scoped.lstrip(" ，,")
        directive = shared_source_context(proof_text)
        if directive and proof_text.startswith(directive):
            # Every eligible row has already satisfied this source directive.
            proof_text = proof_text[len(directive):].lstrip(" ：:，,")
        supported = defaultdict(list)
        for field, records in eligible.items():
            for row in records:
                if located_value or (self.catalogue_records[row["id"]].issuer == "manufacturer"
                                     and ranked_documented_field(row, proof_text)):
                    supported[field].append(row)
        used = False
        if self.catalogue_policy == "assist" and len(supported) == 1 and next(iter(supported)) in proposed:
            recovered = self._render_fields(key, supported, competing=eligible)
            if recovered["action"] == "answer":
                answer = recovered
                answer["strategy"] = "ranked-catalogue"
                used = True
        answer["shadow"] = {"catalogue_fields": proposed, "verified_fields": sorted(supported),
                            "applied": used, "latency_ms": elapsed}
        return answer

    def _single(self, query, selected, *, requested_field=None, scope_source="", source_context="", confirmed_field=False,
                review_choices=None, changed_item=None):
        scope_source = self._scope_through(scope_source, query)
        query = trailing_observation(query) or query
        query = model_identity_request(query, self._mentions)
        if query is None:
            return self._reply("clarify", "请核对实际要查的商品型号；示例资料无法确认该商品。", missing=["product_id"])
        mentions = self._mentions(query)
        changes = list(CORRECTION.finditer(query))
        if changes:
            recent = [item for item in mentions if item[0] >= changes[-1].end()]
            if recent:
                mentions = recent
        latest = changes[-1].end() if changes else 0
        # A number elsewhere in prose cannot establish a SKU. An unresolved
        # explicit identifier also prevents using another SKU from history.
        if any(claim.start("code") >= latest
               and not any(start <= claim.start("code") and claim.end("code") <= end for start, end, _ in mentions)
               for claim in ARTICLE_REFERENCE.finditer(query)):
            return self._reply("clarify", "请核对所提供款号对应的完整商品型号。", missing=["product_id"])
        if any(re.search(r"(?:不是|并非|不要查|别查)\s*$", query[:start]) or _has_extension(query, start, end)
               for start, end, _ in mentions):
            return self._reply("clarify", "请核对确切型号或版本。", missing=["product_id"])
        product_ids = set().union(*(ids for _, _, ids in mentions))
        if not product_ids and selected in self.products:
            if self._different_selected_product(query, selected):
                return self._reply("clarify", "请明确想查的型号。", missing=["product_id"])
            product_ids = {selected}
        if len(product_ids) != 1:
            return self._reply("clarify", "请提供产品的完整型号。", missing=["product_id"])
        key = next(iter(product_ids))
        if selected and key != selected and not changes:
            return self._reply("clarify", "所选商品和问题中的型号不同，请确认以哪一个为准。", missing=["product_id"])
        scoped = query
        for start, end, _ in reversed(mentions):
            scoped = scoped[:start] + " " + scoped[end:]
        scoped = normalize_terms(scoped)
        question = source_context + "，" + scoped if source_context else scoped
        constraints = CatalogueConstraints.from_request(question)
        current = self._instance_scopes([scope_source], key, changed_item)
        altered = current.get(key)
        reply = self._answer_scoped(key, query, scoped, constraints, mentions_model=bool(mentions),
                                    requested_field=requested_field, scope_source=scope_source,
                                    source_context=source_context, confirmed_field=confirmed_field, review_choices=review_choices)
        if altered and reply["citations"]:
            ids = [ref["id"].removeprefix("PUBLIC/") for ref in reply["citations"]]
            # Travel, supported load and similar ratings depend on the assembly,
            # even when the named measurement subject is a different component.
            dependent = any(SYSTEM_RESULT.search(self.docs[identifier]["label"]) for identifier in ids)
            requested = self._component_subjects(key, scoped)
            proofs = [self.scope_proofs.get(identifier) for identifier in ids]
            subjects = tuple(term for proof in proofs if proof for term in proof.subject_terms)
            independent = not (dependent or None in altered or FACT_TARGET.search(scoped)) and all(
                proof and proof.subject in requested - altered for proof in proofs)
            if not independent and not document_target(scoped, constraints.sources and not dependent, subjects):
                return self._reply("uncovered", "已确认商品型号。要核对改动后的实物，请提供该件商品的实测或维修记录。", key)
        if self.scope_model is not None and not constraints.edition and not private_order_topic(question):
            instance_context = self._purchase_scope(key, scope_source)
            if private_order_topic(instance_context) or ORIGINAL.search(scoped) or CATALOGUE_RATING.search(scoped):
                instance_context = ""
            self._assess_scope(key, question, constraints, reply, instance_context)
        return reply

    def _assess_scope(self, key, question, constraints, reply, instance_context):
        from catalogue_scope_model import applicability_inputs

        chosen = {ref["id"].removeprefix("PUBLIC/") for ref in reply["citations"]}
        rows = [row for row in self.products[key]["facts"] if row["id"] in chosen
                or self.catalogue_records[row["id"]].issuer in {"manufacturer", "certification"}]
        inputs = applicability_inputs(question, rows, self.catalogue_records, self.applicability, constraints,
                                      instance_context=instance_context)
        indexed = sorted(zip(rows, inputs, strict=True), key=lambda item: (item[0]["id"] not in chosen,
                                                                            -item[1].signals[0], item[0]["id"]))
        batch = indexed[:max(8, len(chosen))]
        if not batch:
            return
        started = perf_counter()
        try:
            scores = self.scope_model.predict([pair for _, pair in batch])
        except (OSError, RuntimeError, TypeError, ValueError):
            reply["scope_shadow"] = {"status": "unavailable"}
            return
        reply["scope_shadow"] = {"rows": [dict(ref="PUBLIC/" + row["id"], rule_proposed=row["id"] in chosen, **score)
                                          for (row, _), score in zip(batch, scores, strict=True) if score is not None],
                                 "candidates": len(batch), "latency_ms": round((perf_counter() - started) * 1000, 2)}

    def _answer_scoped(self, key, query, scoped, constraints, *, mentions_model, requested_field, scope_source,
                       source_context, confirmed_field, review_choices):
        product = self.products[key]
        if constraints.edition:
            return self._reply("clarify", "请核对该地区或版本的完整货号。", missing=["product_id"])
        if constraints.measurement.rollup:
            if gap := WEIGHT_REFERENCE.fullmatch(scoped.strip(" ，,")):
                measure = gap["measure"].strip() + "是多少？"
                premise = source_context + "，" + measure if source_context else measure
                nominal = self._answer_scoped(key, measure, measure, CatalogueConstraints.from_request(premise),
                                              mentions_model=mentions_model, requested_field=requested_field,
                                              scope_source=scope_source, source_context=source_context,
                                              confirmed_field=confirmed_field, review_choices=review_choices)
                if self._attach_weight_difference(gap, nominal):
                    return nominal
            return self._reply("uncovered", "现有资料只说明对应规格的计量范围。请提供参与计算的各项及其使用条件。", key)
        locations = source_locations(scoped)
        sections = [item for item in locations if item.active and not item.excluded and item.kind == "section"]
        located_value = (len(sections) == 1 and LOCATED_SOURCE.fullmatch(scoped[:sections[0].start])
                         and LOCATED_VALUE.fullmatch(scoped[sections[0].end:]))
        scoped = hide_source_locations(scoped, locations)
        reading = catalogue_reading(scoped)
        remaining = reading_remainder(scoped, reading)
        scope_source = reading_remainder(scope_source, reading)
        if requests_changed_instance(scoped):
            return self._reply("uncovered", "需要核对改动后这件商品的实际记录。现有资料记录的是该型号的规格。", key)
        if RETAIL.search(scoped) or UNSUPPORTED_ASSERTION.search(scoped) or ACTUAL_CONSUMPTION.search(query):
            return self._reply("uncovered", "本型号的公开资料未覆盖该范围，请核对使用条件或对应商家资料。", key)
        narrow = has_special_scope(remaining)
        conditional = CONDITIONAL_APPLICATION.search(remaining)
        target = observed_terms(scoped, product["targets"])
        conditions = observed_terms(scoped, product["conditions"])
        exact = re.sub(r"^(?:请问|想问一下|想知道|想确认|这(?:一)?[款件台双个]|的|[\s，,])+|[\s？，。！?!]+$", "", scoped)
        exact_field = FIELD_ASK_END.sub("", exact)
        summary_request = bool(re.fullmatch(r"[\s,，:：]*(?:的)?(?:规格|参数)(?:表|是什么|有哪些)?[\s?？。]*", scoped))
        reviewed = product["reviewed"]
        if reviewed:
            predicate = self._reviewed_predicate(key, scoped)
            requested = [row for row in reviewed if (requested_field is None or row["field"] == requested_field)
                         and (summary_request or confirmed_field or self.scope_proofs[row["id"]].asks(predicate, self.field_labels[row["id"]]))]
            if requested or len(reviewed) == len(product["facts"]):
                answer = self._reviewed_answer(key, scoped, constraints, requested, summary_request=summary_request,
                                               offer_options=requested_field is None)
                self._add_reviewed_choices(answer, key, query, scope_source, source_context, review_choices)
                if self.catalogue_policy and requested_field is None and not summary_request and answer["action"] != "answer":
                    addressed = defaultdict(list)
                    if located_value and reading is None and not (narrow or conditional):
                        for row in self._reviewed_candidates(key, scoped, constraints, reviewed):
                            addressed[row["field"]].append(row)
                    return self._ranked_catalogue_reply(key, scoped, answer, addressed, located_value=True)
                return answer
        attributed = _attributed_request(REGIONAL_SOURCE_HEAD.sub("", scoped)) if self.attributed_fields else ()
        by_field = defaultdict(list)
        eligible = defaultdict(list)
        documented_rows = defaultdict(list)
        verified_rows = defaultdict(list)
        counted_rows = defaultdict(list)
        basis_requests = self._basis_requests(scoped)
        basis_surfaces = {issuer: {_lookup_surface(request), _lookup_surface(REGISTRY_QUERY_TAIL.sub("", request))}
                          for issuer, request in basis_requests.items()}
        enclosing_fields = undocumented_component_fields(scoped)
        for row in product["facts"]:
            field = row["field"]
            labels = self.field_labels[row["id"]]
            scope = self.applicability.get(row["id"])
            record = self.catalogue_records[row["id"]]
            if not constraints.permits(row, scope, record) or relation_conflicts(scoped, field):
                continue
            if packaging_record(row, record) and scope is None and not summary_request:
                if (not (target or conditions or conditional or parts_service_request(scoped) or asks_actual_contents(scoped))
                        and package_attribute(row, scoped)):
                    eligible[field].append(row)
                    by_field[field].append(row)
                continue
            if content_record(row, record) and scope is None and not summary_request:
                if not (target or conditions or conditional) and content_ask(row, record, scoped):
                    eligible[field].append(row)
                    by_field[field].append(row)
                continue
            if field in enclosing_fields:
                continue
            basis_request = basis_requests.get(record.issuer, scoped)
            count = catalogue_count(row, record, basis_request)
            if count is None and conflicting_count(field, scoped):
                continue
            verified_basis = verifies_catalogue_basis(row, record, basis_request)
            complete_field = (field in REQUIRES_COMPLETE_BASIS
                              and any(surface in basis_surfaces.get(record.issuer, ()) for surface in _field_surfaces(labels)))
            if (field in REQUIRES_COMPLETE_BASIS and not (verified_basis or summary_request or located_value
                    or complete_field)):
                continue
            bound = self.attributed_fields.get(row["id"])
            attributed_match = bound is not None and bool(bound.intersection(attributed))
            if bound is not None and not (summary_request or attributed_match):
                continue
            documented = (scope is None and not (target or conditions) and record.issuer == "manufacturer"
                          and documented_field(row, scoped))
            legacy_shelf_ask = scope is None and field == "shelf_load" and bool(
                re.search(FIELD_TERMS["shelf_load"], scoped)
            )
            if legacy_shelf_ask and not (documented or _legacy_shelf_load(scoped, product["name"])):
                continue
            if scope:
                generic_field = FIELD_TERMS.get(field, r"(?!x)x")
                nominal = (summary_request or exact in labels or exact_field in labels or bool(re.fullmatch(
                    rf"(?:标称|额定|铭牌的?|公布的?)?(?:{generic_field})(?:上限|数值|是多少|多少|是什么|呢)?", exact)))
                if not scope.permits(scoped, target, conditions, nominal=nominal):
                    continue
                eligible[field].append(row)
                if attributed_match or any(label in scoped for label in labels) or re.search(FIELD_TERMS.get(field, r"(?!x)x"), scoped):
                    by_field[field].append(row)
                continue
            if target or conditions:
                continue
            eligible[field].append(row)
            if count is not None and requested_field in {None, field}:
                counted_rows[field].append((row, count))
            if verified_basis:
                verified_rows[field].append(row)
                by_field[field].append(row)
                continue
            if documented:
                by_field[field].append(row)
                documented_rows[field].append(row)
                continue
            if bound is not None:
                if attributed_match and not (narrow or conditional or applies_only_under_extra_conditions(scoped)):
                    by_field[field].append(row)
                continue
            if conditional:
                if exact in labels or (exact_field in labels and re.search(r"条件|要求|限制", exact_field)):
                    by_field[field].append(row)
                continue
            labels_match = any(label in scoped and (not narrow or has_special_scope(label)) for label in labels)
            if labels_match or matches_original_card(row, scoped) or legacy_shelf_ask and ONE_SHELF.search(scoped) or (
                    not narrow and re.search(FIELD_TERMS.get(field, r"(?!x)x"), scoped)):
                by_field[field].append(row)
        if len(counted_rows) == 1:
            field, entries = next(iter(counted_rows.items()))
            if len({match for _, match in entries}) == 1:
                # A positive match accounts for all active words, including
                # exclusions, and every selected row already passed the gates above.
                reply = self._render_fields(key, {field: [row for row, _ in entries]}, competing=eligible)
                label, values, unit = entries[0][1]
                if reply["action"] == "answer" and label:
                    if len(values) == 1:
                        value, = values
                        text = f"原厂资料列明随附{label} {value} {unit}。"
                    else:
                        value = str(sum(map(int, values)))
                        text = f"按原厂分别列明的数量，随附{label}共 {value} {unit}。"
                    reply["facts"]["recorded_count"] = {"subject": label, "value": value, "unit": unit}
                    reply["text"] = text
                return reply
        if reading is not None:
            field = reading.field
            if field == "place_settings" and not whole_place_settings(self._without_registry_attribution(scoped), mentions_model=mentions_model):
                return self._reply("uncovered", "公开登记仅覆盖整机的最大标准餐具套数。所问对象需要对应的装载资料。", key)
            rows = eligible.get(field, ())
            if narrow or conditional or applies_only_under_extra_conditions(remaining):
                explicit_rows = by_field.get(field, ())
                rows = [row for row in rows if row["id"] in self.applicability or row in explicit_rows]
            if not rows:
                reply = self._reply("uncovered", "该型号的资料未记录所问的对象、工况或计量口径。", key)
                return self._ranked_catalogue_reply(key, scoped, reply, {}) if requested_field is None else reply
            by_field = {field: rows}
        if documented_rows and reading is None:
            by_field = documented_rows
        if len(verified_rows) == 1 and reading is None:
            by_field = verified_rows
        if not by_field and not (narrow or conditional) and BAG_VOLUME_FIELDS <= eligible.keys() and general_bag_volume_request(scoped):
            by_field = {field: eligible[field] for field in ("bag_volume_core", "bag_volume_all")}
        if not by_field and summary_request:
            by_field = eligible
        if not by_field and not (narrow or conditional) and located_value and len(eligible) == 1:
            by_field = eligible
        if not by_field and not (narrow or conditional or applies_only_under_extra_conditions(scoped)):
            proposals = self.lookup_fields.get((key, _lookup_surface(scoped)), ())
            if len(proposals) == 1:
                field, = proposals
                if (field != "shelf_load" or _legacy_shelf_load(scoped, product["name"])) and field in eligible:
                    by_field[field] = eligible[field]
            if (not by_field and not constraints.measurement.aggregate_intent
                    and (field := purchase_field(scoped, eligible, scope_source=self._purchase_scope(key, scope_source)))):
                by_field[field] = eligible[field]
        if requested_field is not None:
            by_field = {field: rows for field, rows in by_field.items() if field == requested_field}
        if by_field and reading is None and not (located_value or summary_request):
            # An alias inside a longer request identifies a candidate. It
            # does not prove that a component, source or test condition left
            # in that request is the same as the original registry value.
            uncertain = []
            for field, rows in list(by_field.items()):
                known = [row for row in rows if not self._is_registry(row)
                         or row in verified_rows.get(field, ())
                         or self._registry_value_question(scoped, row)]
                if known:
                    by_field[field] = known
                else:
                    uncertain.extend(rows)
                    del by_field[field]
            if not by_field and uncertain:
                reply = self._registry_scope_choice(key, uncertain)
                return self._ranked_catalogue_reply(key, scoped, reply, {}) if requested_field is None else reply
        if not by_field:
            reply = self._reply("uncovered", "该型号的公开资料没有覆盖这项规格。", key)
            return self._ranked_catalogue_reply(key, scoped, reply, eligible) if requested_field is None else reply
        return self._render_fields(key, by_field, competing=eligible if reading is None else None)

    @staticmethod
    def _attach_weight_difference(request, answer):
        fields = answer["facts"].get("public_fields", {})
        if answer["action"] != "answer" or len(answer["citations"]) != 1 or len(fields) != 1:
            return False
        value, = fields.values()
        if value["unit"] not in WEIGHT_UNITS or not re.fullmatch(r"\d{1,8}(?:\.\d{1,6})?", value["value"]):
            return False
        input_unit = request["unit"]
        output_unit = request["output"] or input_unit
        baseline = Decimal(request["amount"]) * WEIGHT_UNITS[input_unit]
        difference = Decimal(value["value"]) * WEIGHT_UNITS[value["unit"]] - baseline
        magnitude = format((abs(difference) / WEIGHT_UNITS[output_unit]).normalize(), "f")
        direction = "above" if difference > 0 else "below" if difference < 0 else "equal"
        relative = "多" if difference > 0 else "少" if difference < 0 else "相差"
        answer["facts"]["catalogue_calculation"] = {"operation": "difference", "reference": {"value": request["amount"], "unit": input_unit},
                                                       "result": {"value": magnitude, "unit": output_unit, "direction": direction}}
        answer["text"] += f" 按您给出的 {request['amount']} {input_unit} 作参照，标示重量{relative} {magnitude} {output_unit}。"
        return True

    def _is_registry(self, row):
        record = self.catalogue_records[row["id"]]
        return bool(record.issuer == "certification" and record.dataset and record.entry and row.get("source_column_title"))

    def _registry_value_question(self, question, row):
        raw = self._without_registry_attribution(REGISTRY_CHANGE.sub("", PACKAGING_NOTE.sub("", question)))
        commanded = REGISTRY_COMMAND.sub("", raw).strip()
        text = REGISTRY_NOMINAL.sub("", commanded).strip()
        # A declared product category may be the grammatical owner. Never
        # remove an arbitrary "something 的" prefix from a field name.
        category = normalize_terms(norm(row["category"]))
        if text.startswith(category + "的"):
            text = text[len(category) + 1:]
        labels = set(_field_surfaces(self.field_labels[row["id"]]))
        field_pattern = FIELD_TERMS.get(row["field"], r"(?!)")
        measured_question = REGISTRY_FIELD_QUESTIONS.get(row["field"])
        for phrase in (raw, commanded, text):
            phrase = phrase.strip(" ，,。？！?!")
            for value in (phrase, REGISTRY_QUERY_TAIL.sub("", phrase)):
                if (_lookup_surface(value) in labels or re.fullmatch(field_pattern, value)
                        or measured_question and measured_question.fullmatch(value)):
                    return True
        return False

    @staticmethod
    def _without_registry_attribution(question):
        without_source = REGISTRY_SOURCE_PREFIX.sub("", question)
        without_source = REGISTRY_ATTRIBUTION.sub("", without_source)
        return REGISTRY_SOURCE_SUFFIX.sub("", without_source)

    def _selects_registry_source(self, question, row):
        request = REGISTRY_CHANGE.sub("", question)
        return self._without_registry_attribution(request) != request and self._registry_value_question(question, row)

    @staticmethod
    def _registry_request_text(text, mentions):
        for start, end, _ in reversed(mentions):
            text = text[:start] + " " + text[end:]
        return normalize_terms(text)

    @staticmethod
    def _registry_scope_option(row, record):
        return {"label": f'改查 {row["product_name"]} 的{row["label"]}（公开认证）',
                "text": f'{row["product_name"]}，按公开库记录编号{record.entry}，{row["label"]}的原值是多少？'}

    def _registry_scope_choice(self, key, rows):
        options = {}
        for row in rows:
            option = self._registry_scope_option(row, self.catalogue_records[row["id"]])
            if len(option["text"]) <= 1200:
                options.setdefault(row["field"], option)
            if len(options) == 2:
                break
        if not options:
            return self._reply("uncovered", "该型号的公开资料没有覆盖这一问的条件。", key)
        reply = self._reply("clarify", "公开登记有相关指标，但还不能确认它适用于你问的对象或计量口径。"
                            "请补充部件、条件或资料出处，也可以明确改查所列的公开认证值。", key, missing=["registry_scope"])
        reply["facts"]["scope_options"] = list(options.values())
        return reply

    def bind_registry_followup(self, answer, question, history):
        """A repeated field does not cancel the buyer's earlier evidence scope."""
        registry_rows = {ref["id"]: row for ref in answer["citations"]
                         if (row := self.docs.get(ref["id"].removeprefix("PUBLIC/"))) and self._is_registry(row)}
        if not history or not registry_rows:
            return answer
        active = active_customer_text(norm(question))
        current = self._registry_request_text(active, self._mentions(active))
        pending = {ref_id: row for ref_id, row in registry_rows.items() if not self._selects_registry_source(current, row)}
        blocked = self._registry_restrictions(pending, history)
        if not blocked:
            return answer
        revised = []
        for part in answer.get("parts", [answer]):
            restricted = [registry_rows[ref["id"]] for ref in part["citations"] if ref["id"] in blocked]
            if not restricted:
                revised.append(part)
                continue
            key = restricted[0]["product_id"]
            if "public_fields" in part["facts"]:
                other_fields = defaultdict(list)
                for ref in part["citations"]:
                    if ref["id"] not in blocked:
                        row = self.docs[ref["id"].removeprefix("PUBLIC/")]
                        other_fields[row["field"]].append(row)
                if other_fields:
                    revised.append(self._render_fields(key, other_fields))
            revised.append(self._registry_scope_choice(key, restricted))
        return revised[0] if len(revised) == 1 else self._join_parts(revised, answer["facts"].get("public_product_id"))

    def _registry_restrictions(self, pending, history):
        blocked = set()
        for turn in reversed(history[-16:]):
            if not pending:
                break
            text = turn["content"]
            if turn["role"] != "user" or not 1 <= len(text) <= 1200:
                continue
            previous = active_customer_text(norm(text))
            if RETIRED_REFERENCE.fullmatch(previous.strip(" ，,。！!")):
                break
            if not self._is_request(previous):
                continue
            mentions = self._mentions(previous)
            owners = set().union(*(ids for _, _, ids in mentions))
            fields = {ref_id: row for ref_id, row in pending.items() if not owners or row["product_id"] in owners}
            if not fields:
                continue
            scoped = self._registry_request_text(previous, mentions)
            qualified = {ref_id for ref_id, row in fields.items() if self._selects_registry_source(scoped, row)}
            if not qualified and all(self._registry_value_question(scoped, row) for row in fields.values()):
                continue
            selected = {row["product_id"] for row in fields.values()}
            # The public catalogue can inspect an earlier public subquestion
            # even when the same message also asked about a private order.
            prior = self.answer(previous, next(iter(selected)) if len(selected) == 1 and not mentions else None)
            for ref in prior["citations"]:
                if ref["id"] in qualified:
                    pending.pop(ref["id"], None)
            for part in prior.get("parts", [prior]):
                options = {item["text"] for item in part["facts"].get("scope_options", ())}
                unresolved = part["action"] == "uncovered" and "parts" not in prior and CatalogueConstraints.from_request(scoped).present()
                for ref_id, row in fields.items():
                    if ref_id not in pending or row["product_id"] != part["facts"].get("public_product_id"):
                        continue
                    option = self._registry_scope_option(row, self.catalogue_records[row["id"]])
                    if option["text"] in options or unresolved and any(label in scoped for label in self.field_labels[row["id"]]):
                        blocked.add(ref_id)
                        pending.pop(ref_id)
        return blocked

    def _reviewed_predicate(self, key, query):
        terms = {term for row in self.products[key]["reviewed"]
                 if (choice := self.scope_proofs[row["id"]].selection) for term in choice.terms}
        if not terms:
            return query
        pattern = "|".join(map(re.escape, sorted(terms, key=lambda term: (-len(term), term))))
        return UNDOCUMENTED_CONFIGURATION.sub(" ", re.sub(pattern, " ", query))

    def _reviewed_candidates(self, key, query, constraints, rows, *, summary_request=False):
        product = self.products[key]
        targets = observed_terms(query, product["targets"])
        conditions = observed_terms(query, product["conditions"])
        selections = defaultdict(set)
        exclusions = defaultdict(set)
        for row in product["reviewed"]:
            choice = self.scope_proofs[row["id"]].selection
            if choice is not None:
                if choice.mentioned(query):
                    selections[choice.axis].add(choice.value)
                if choice.excluded(query):
                    exclusions[choice.axis].add(choice.value)
        for row in rows:
            identifier = row["id"]
            proof = self.scope_proofs[identifier]
            if choice := proof.selection:
                selected = selections.get(choice.axis)
                excluded = exclusions.get(choice.axis, ())
                if (choice.value in excluded or selected is not None and selected != {choice.value}
                        or selected is None and (excluded or not choice.default)):
                    continue
            scope = self.applicability.get(identifier)
            binding = self.attributed_fields.get(identifier)
            if binding is not None and not (summary_request or binding.intersection(_attributed_request(REGIONAL_SOURCE_HEAD.sub("", query)))):
                continue
            if scope is not None and not scope.permits(query, targets, conditions, nominal=True):
                continue
            if (not relation_conflicts(query, row["field"]) and proof.permits(query) and constraints.permits(row, scope,
                    self.catalogue_records[identifier], documented_conditions=proof.assumptions)):
                yield row

    def _reviewed_answer(self, key, query, constraints, requested, *, summary_request, offer_options):
        fields = defaultdict(list)
        for row in self._reviewed_candidates(key, query, constraints, requested, summary_request=summary_request):
            fields[row["field"]].append(row)
        if not fields:
            if offer_options and not requested and not summary_request:
                ranked = []
                candidates = self._reviewed_candidates(key, query, constraints, self.products[key]["reviewed"])
                for row in candidates:
                    score = self.scope_proofs[row["id"]].suggestion_score(query)
                    if score[0]:
                        ranked.append((score, row))
                if ranked:
                    ranked.sort(key=lambda item: (-item[0][0], -item[0][1], item[1]["field"]))
                    return self._clarify_fields(key, (row for _, row in ranked))
            return self._reply("uncovered", "当前核验的资料不足以确认所问部件、配置或实物状态。", key)
        if len(fields) > 1 and not summary_request:
            return self._clarify_fields(key, (rows[0] for rows in fields.values()))
        return self._render_fields(key, fields)

    def _clarify_fields(self, key, rows):
        options = {}
        for row in rows:
            options.setdefault(row["field"], row["label"])
            if len(options) == 2:
                break
        labels = "或".join(f"“{label}”" for label in options.values())
        reply = self._reply("clarify", f"您要核对的是{labels}吗？请回复对应项，或说明其他部件和规格。", key, missing=["field"])
        reply["facts"]["field_options"] = [{"field": field, "label": label} for field, label in options.items()]
        return reply

    def _add_reviewed_choices(self, answer, key, query, scope_source, source_context, review_choices):
        options = answer["facts"].get("field_options")
        if not options:
            return
        product = self.products[key]["name"]
        focus = "，".join(fragment.strip() for fragment in (source_context, query) if fragment.strip())
        if private_order_topic(focus):
            return
        explicit = bool(self._mentions(query))
        for option in options:
            label, field = option["label"], option["field"]
            suffix = f"」的{label}（{product}）"
            text = f"{REVIEWED_FOLLOWUP}{focus}{suffix}"
            if len(text) > 1200:
                # The replay verifies the full original subquestion. The
                # shortened display alone cannot identify its constraints.
                signature = hashlib.sha256(focus.encode("utf-8")).hexdigest()[:16]
                text = f"{REVIEWED_FOLLOWUP}{focus[:80]}…{focus[-80:]}{suffix}〔{signature}〕"
            action = {"kind": "reply", "label": f"{product} · {label}", "text": text}
            if len(text) > 1200:
                continue
            option["followup"] = action
            option["explicit_product"] = explicit
            if review_choices is not None:
                choice = ReviewedChoice(key, field, query, scope_source, source_context)
                review_choices.setdefault(norm(action["text"]), {})[choice] = action

    def _measure_basis(self, identifier):
        if scope := self.scope_proofs.get(identifier) or self.applicability.get(identifier):
            return scope.measure_basis
        return "product", ()

    def _render_fields(self, key, by_field, *, competing=None):
        refs = []
        for field, rows in by_field.items():
            comparable = competing[field] if competing is not None else rows
            signatures = {(row["value"], row["unit"], self._measure_basis(row["id"])) for row in comparable}
            if len(signatures) != 1:
                return self._reply("clarify", "公开资料对这一规格的记录不一致，请核对对应地区或版本。", key,
                                   missing=["source_version"])
            refs.append(self.evidence("PUBLIC/" + rows[0]["id"], self.version))
        reply = self._reply("answer", "\n".join(ref["body"] for ref in refs), key, refs)
        reply["facts"]["public_fields"] = {field: {"value": by_field[field][0]["value"], "unit": by_field[field][0]["unit"]}
                                           for field in by_field}
        return reply

    @staticmethod
    def _reply(action, text, product=None, refs=None, missing=None):
        return {"topic": "public_specification", "action": action, "text": text,
                "facts": {"public_product_id": product} if product else {},
                "citations": refs or [], "missing": missing or [], "strategy": "rules"}
