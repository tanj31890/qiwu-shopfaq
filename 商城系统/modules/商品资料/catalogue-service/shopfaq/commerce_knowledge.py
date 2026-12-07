"""Versioned public specification registry and optional learned evidence selection."""

from collections import defaultdict
from fractions import Fraction
import hashlib
import json
import math
from dataclasses import replace
from pathlib import Path
import re

from commerce_errors import CommerceError
from comparison_request import comparison_request, edition_text, inserted_width, timed_stages
from inquiry_parts import (PACKAGE_LOOKUP_FIELD, active_customer_text, confirmed_model_request, inquiry_partition,
                           is_order_selector, model_identity_request, private_order_topic)
from product_guidance import EDITION, norm
from spec_dialogue import (BUSINESS_OR_DIFFERENT_OBJECT, DIFFERENT_OBJECT, DELTA_SIGN, Dialogue, OBJECT_REMOVED, RECORDING_MEASURE,
                           REFERENCE_QUERY, REPLACES_MEASURE, RETURN_BY_REFERENCE, SPEC_REQUEST, TOTAL_REPLACEMENT, WITHDRAW_REQUEST,
                           RequestFrame, ReturnRequest, Scope, changed_total, delta_operand, is_acknowledgement, return_request)
from spec_intent import (ASK, CORRECTION, PLACE_OBJECT, SHARED_BATCH_PLAN, SHORT_SPEC, SHORT_WEIGHT, SOLID_OBJECT,
                         VALUE_CORRECTION, applies_only_under_extra_conditions, has_special_scope, measurement_values,
                         names_different_subject, normalize_terms, selection_text)
from spec_quantities import (UNITS, aggregate_quantity, is_quantity_reply, member_total, mentions_explicit_quantity,
                             quantities_for_limit)
from spec_operands import FILL_TOKEN, SAME_COMPARISON_USE, measure_scope, operands_only, project_operands, still_unmeasured
from spec_semantics import (DECK, FIT_LIMIT_REQUEST, FIT_QUESTION, INNER_CLAIM, LIMIT_RELATION, NONUNIFORM_LOAD, RECORD_LEAD,
                            assembly_condition_context, assembly_events, assembly_state,
                            clock_restart, load_asks_about_another_support, load_condition_context, localized_load,
                            project_fit_edge, suspended_load, whole_load_scope,
                            fit_direction, unsupported_reason, without_foreign_opening)


ROOT = Path(__file__).resolve().parent
LIVE_DOCS = tuple(ROOT / "v5_corpus" / split / "docs.jsonl" for split in ("train", "dev"))
FIELDS = {
    "load_limit": r"承重|载重|负重|最大负荷|能承多少|能压多重|能扛(?:多少|几(?:公斤|千克|斤))|可承受多少|能撑多|压在上面的分量|最多能压多少",
    "fill_limit": r"容量|灌装上限|能装多少水|最多装多少|最多装多少液体|可以装多少|最多盛多少|最大盛装量|灌到顶|一次能盛下多少|能接几毫升",
    "fit_limit": r"适配.{0,6}宽|宽度上限|最宽|可放多宽|能夹多宽|允许多宽|塞进去.{0,10}多宽|容得下多宽",
    "time_limit": r"计时上限|定时上限|最长.{0,8}(?:多久|时间)|定时.{0,5}(?:多久|上限)|拉到头能定多长|"
                  r"单次(?:定时|计时|倒数|倒计时)(?:时长|时间)?(?:是|为)?(?:多长|多少|最长)",
    "material": r"材质|用料|(?:本体|主体|主要|骨架|壳体)材料|什么材料|什么料|啥料|什么材质|什么做的|材料是什么",
    "net_weight": r"净重|自重|不含包装|去掉外包装|不算盒子|不要包装重量|本体.{0,6}多重|自身.{0,7}(?:多少|多重|重量)|"
                  r"(?:本体|自身|自己)(?:的)?(?:有)?(?:多重|多少克|几克)|单个有多重|单独算.{0,4}多少|"
                  r"单拿出来上秤|自己称出来|空.{0,4}克数|净(?:个|只).{0,5}多重|不放纸时.{0,6}重量|(?:东西|空壶)本身.{0,6}(?:重|分量)",
}
LIMIT_QUERY = re.compile(r"行不行|规格上|会超|是否超|超过吗|能否|能不能|是否可以|可以吗|放得下|罩得住|顶得住|装得下|装得进|能承受|能装|"
                         r"到得了|可不可以|扛得住|够用吗|可以用吗|可以设|允许吗|合规吗|能用吗|会不会超|越过标称|能接完|塞得进去|"
                         r"会不会到头|能设.{0,5}吗|会溢出|兜得住|能这么放|能这样放|这样放可以|可以装完|一次能装完|"
                         r"够装吗|能容纳|按(?:横)?宽(?:度)?(?:卡不卡|会不会卡)|"
                         r"在.{0,8}承重.{0,4}(?:内|范围)|能放(?:在)?上面|能放.{0,6}吗|"
                         r"(?:承重|载重|负重|容量|容积|计时|定时)(?:的)?上限.{0,4}(?:够吗|够不够|够用吗)|"
                         r"能(?:一起|合计|全|都|一次|一回|一趟|一锅).{0,6}(?:装|放|盛|夹|塞|倒)|能夹(?:吗|进去|下|得住)|一次装完|"
                         r"(?:能|可|可以)(?:装下|塞下|放进去|搁得下|顶得住)[吗么不呢?？]|(?:盛|装|容)得进(?:去)?[吗么不呢?？]|"
                         r"(?:放|夹|装|塞|插)(?:得)?进(?:去)?(?:够吗|够不够)|"
                         r"(?:能|可不可以|可以|可)(?:全(?:部|都|程)?|完全|完整|一(?:次|趟|轮)|顺利)?"
                         r"(?:装进|装完|倒完|灌完|盛完|倒数完|计时完|数完|倒完数|接着倒数)|"
                         r"(?:夹口|套口|槽口)(?:的)?(?:宽度|横宽).{0,6}(?:够不够|够吗)|"
                         r"(?:按|核对|比较)(?:这款|整件|整车|原先的)?(?:承重|载重|容量|容积)(?:够吗|够用吗|够不够)|"
                         r"(?:能|可不可以|可以)(?:一次|一口气|一直|不停地)?(?:走完|跑完|倒完数|数到底)|"
                         r"(?:装|盛|灌)(?:得)?进(?:去)?(?:够吗|够不够)|能(?:过|承受|撑住)(?:吗|么|呢|[?？]|$)")
NEEDS_COMPARISON = re.compile(r"(?:会不会|是否|会|能不能|能否)(?:超(?:过)?|装完|装下|撑住|放下|倒数完)|"
                              r"(?:放得下|装得下|撑得住|接得住|撑得起|够不够|够用|行不行)[吗嘛么呢?？]*\s*$")
USE_DECISION_END = re.compile(r"(?:能(?:不能)?|可以|可不可以|会(?:不会)?|是否|撑得|顶得|放得|装得)"
                              r"[^。！？!?；;]{1,18}(?:吗|嘛|么|吧|[?？])\s*[?？]?$")
USE_REFERENCE = re.compile(r"(?:按|照|用|沿用)(?:刚才|先前|前面|之前|上(?:一)?轮)?(?:说的|提到的|的)?"
                           r"(?:这|那)?(?:个|种|次)?(?:用法|摆法|放法|装法|条件|工况|设置)|"
                           r"(?:这样|这么)(?:放|挂|用|装|摆|接|倒|做)|(?:该|此|这(?:个|种|一)?|那(?:个|种|一)?)(?:用法|工况|摆法)|"
                           r"(?:用法|工况|摆法|放法|操作|设置)(?:没有变|不变|照旧|仍旧|还是刚才那样|保持原样)|"
                           r"(?:其他|其余|剩余)(?:用法|条件|设置|操作|摆法)?(?:都|全)?(?:保持原样|没变|不变|照旧|一样)")
NOMINAL_ASK = re.compile(
    r"^(?:(?:还|另|另外|单独|单纯|再|只)?(?:请问|请查|请给|问|查|报|告诉我|帮我(?:查|看|问))\s*)?"
    r"(?:(?:整件|整体|整架|整车|主体|本体|规格卡|标牌|登记|官方|该款|连续(?:通电|供电)时)(?:的|上)?\s*)*"
    r"(?:标称|额定|在册|明示|内部|单次)?(?:的)?"
    r"(?:承重(?:上限)?|载重(?:上限)?|容量(?:上限)?|(?:计时|定时|倒计时)上限|适配宽度(?:上限)?|净重|材质)"
    r"(?:值)?(?:是|为)?(?:多少|多大|多重|多久|什么|哪种)\s*[?？。！!呀呢]*$"
)
NOMINAL_ANCHOR = re.compile(r"整(?:件|体|架|车|机)|主体|本体|规格卡|标牌|登记|官方|标称|额定|在册|连续(?:通电|供电)时")
NOMINAL_COMMAND = re.compile(
    r"(?:标称|额定|登记|在册)[^，,。；;!?！？]{1,16}?(?:请|能不能|能否)?(?:也|再|单独)?"
    r"(?:报给我|说一下|告诉我|给我(?:一下|个数)|列出来)\s*$"
)
NOMINAL_NOTE = re.compile(
    r"^(?:(?:另外|顺带|顺便|还|我|也|再|先)\s*)*(?:(?:想|要|需要|麻烦)\s*)?"
    r"(?:抄(?:下|录|一下)?|记(?:下|一下|录)?|登记|报(?:个|一下)?)(?:这(?:款|件|台|只)的?)?"
    r"[^，,。；;!?！？]{0,16}?(?:标称|额定|在册|标牌上|规格卡上)[^，,。；;!?！？]{1,14}$"
)
NOMINAL_READ = re.compile(
    r"^(?:(?:另|还|再|先|同时|顺便|顺带|另外|单独|也)\s*)*(?:请|麻烦|帮我)?"
    r"(?:给|报|列(?:出)?|提供(?:一下)?|告诉|查(?:一下)?|核(?:对|实|一下)?|说(?:一下)?)(?:我)?"
    r"(?:[^，,。；;!?！？]{0,18}?(?:标称|额定|在册|登记|规格卡上)[^，,。；;!?！？]{1,14}|"
    r"(?:单次|单轮|每轮)(?:计时|定时|倒计时|倒数)上限|(?:整件|整机|本体|主体)[^，,。；;!?！？]{0,14}主体材质)$"
)
NEXT_OPERATION = re.compile(
    r"^(?:(?:第[二三四五2-5](?:项|点|个|个问题|问)|下(?:一)?(?:个|项|问))"
    r"(?:是|我|要|想|麻烦|再|另外)*(?:查|问|确认|核对|看)?|"
    r"(?:实际|这次|本次)(?:的)?(?:用法|工况|用途|操作)(?:我)?(?:另|再)(?:问|查|确认))\s*[：:]|"
    r"^(?:实际|这次|本次)(?:的)?(?:用法|工况|用途|操作)(?:我)?$|"
    r"^(?:我(?:还|也)想|另(?:外)?(?:我)?(?:想|要)?)(?:查|问|确认|核对)(?:一件事|一下)[，,:：]?"
)
OPERATION_PREMISE = re.compile(
    r"(?:底面|底板|底部|托盘|台面|夹扣|栏杆|挂钩).{0,13}(?:负荷|重量|承|撑|压|接触|脱离|均匀|定位|限位|防滑)|"
    r"(?:全程|中途|开始|半程|没电|断电|供电|电池|电源|插头|接上|断开)|"
    r"^(?:准备|计划|打算|实际|我(?:要|可以|准备|打算|用|把|手上|手头|目前)|底板|样机|设备)(?:.{0,18})"
    r"(?:取|拆|拔|装|放|推|倒|塞|插|盛|挂|放置|测|量|称|读|不接触)"
)
OPERATION_CHANGE = re.compile(
    r"^(?:现在|本次|这次|实际|后来|我)?(?:想|要|打算)?(?:改(?:成|为|用)|重新|调整为)"
    r"[^。？！;；]{0,42}(?:均匀|平放|平铺|均布|贴在|放在|承托|连续供电|从头开始)"
)
NEXT_OPERAND_PREMISE = re.compile(r"^(?:现在|这次|这回|本次)?(?:我)?(?:换(?:了|成|用)|改用)"
                                 r"(?:另外|另)(?:一)?(?:杯|份|批|张|包|块)")
IMPLICIT_LOAD_COMPARISON = re.compile(
    r"^(?:(?:那|再|如果|要是|改成|改为|则)\s*)*(?:均匀平放|全底面平放|平铺|均布|平放)"
    rf"(?:在|到|于)(?:整块|整个|整面|完整的?|全幅)?{DECK}"
    r"[^。！？?!；;]{0,16}(?:承重|承受|托住|撑住|会超)"
)
SELECTED_RECORD_LOOKUP = re.compile(rf"^(?:请|麻烦|帮我|请帮我)?(?:查|看|说|报|列出|告诉我)(?:一下)?\s*{RECORD_LEAD}")
VARIANT_ORDINAL = re.compile(r"(?:^|(?:问|按|用|看|选|定|是|留下|保留|比较|决定留))\s*(?:(?:前面|后面|刚才|前头)说的)?"
                             r"(?P<choice>前者|后者|先说的那款|后说的那款|第[一二12](?:种|款|个版(?:本)?))"
                             r"(?=[，,。！!？?；;的能要可先还\s]|$)")
HYPOTHETICAL_USE = re.compile(r"(?:假设|假定|设想)(?:这回|这次|实际|我|先|要){0,4}(?:用|倒|盛|装|放|设|是|为)?"
                              r"\s*(?=[0-9零一二两三四五六七八九十])")
NO_SKU = re.compile(r"还没定款|没留意.{0,4}版本|版本.{0,6}没留意|不知道哪个款|没确认.(?:版|款)|型号不清楚")
MEASURED_LIQUID_BATCH = re.compile(rf"(?P<amount>{FILL_TOKEN.pattern})\s*[这那](?:一)?批(?=\s*(?:水|米|汤|液体)?(?:倒|灌|移|挪|放|盛))")
SUBJECT_REFERENCE = re.compile(r"这(?:件|款|个|一版|台|只|把|双|套)|它|刚才|刚确认|刚说|接着|先前|"
                               r"那(?:件|款|只|把|双|套)|同一商品|我最后选|前者|后者|头一个|第[一二12](?:件|个|款)|"
                               r"换[问查成]|不要刚才|不问刚才|之前那|还是那|上一款")
SUBJECT_RESET = re.compile(r"(?:换成?|改问|另看|再换|改查)(?:一|另一个)?(?:[件款个](?:商品|型号)|商品|品牌)|"
                           r"(?:别|不|不用|不想|不要)(?:管|看|查|问|说|继续聊)?(?:之前|刚才|前面|原先)(?:的)?(?:这个|那个|那款|那件|这一款)|"
                           r"(?:刚才|前面|上一轮)(?:说|问|选)?的?(?:这个|那个|那款|那件)?(?:算了|不用了|先跳过|先放着)|"
                           r"(?:不用|不要|别|不再|不)(?:管|选|看|买|查|问|说|考虑)(?:这|那)(?:款|个|件|台|把|只|套)(?:了|$)|"
                           r"(?:这|那)(?:一)?(?:款|个|件|台|把|只|套)(?:就|我|我先|先)?(?:放弃|不选|算了|不问|取消|不用了)")
REVISED_SCOPE = re.compile(r"(?:^|[，,。；;])\s*(?:不是|非|不要|别查|不看|不问|不查)\s*(?P<excluded>[^，,。；;]{1,80})"
                           r"[，,。；;]\s*(?:我)?(?:要的是|要问的是|只问|换问|是|要问|想查|看|问)?\s*")
UNKNOWN_FIELD = re.compile(r"颜色|配色|产地|哪里做|外包.{0,5}(?:尺寸|宽|重|多)|附件|配件|工艺|售价|价格|成本|估价|"
                           r"有货|库存|质保|保修|故障|保价|发票|优惠|维修(?!箱|包|工具|车)|功率|耗电|电压|电流|音量|噪音|"
                           r"防水|保养|消毒|怎么清洗|怎么安装|说明书|配送|送到|快递|防烫|过敏|刺激|皮疹|"
                           r"安全认证|有毒|孕妇|食品级|送没送|送不送|附赠|滤网|密度|哪家检测|什么机构.{0,4}测|外面.{0,8}宽|外壳.{0,5}宽|"
                           r"外廓|外部尺寸|整机外形|响铃|铃声|单角|集中承重|局部承重|"
                           r"(?<!不)(?<!没)(?<!没有)(?<!不会)(?:断电|停电)[^，,。；;!?！？]{0,24}(?:继续|接着|续计|记忆|设定|之前)|"
                           r"续航|电池寿命|比较耐用|更耐用|哪种.{0,6}耐用|(?:运行|持续)用电|"
                           r"(?:每(?:一)?|单独一)(?:层|格|口|抽屉|挂点).{0,10}(?:承重|负重|顶多重|能放|能装|允许装)|"
                           r"(?:停了|停止|暂停|保留|存储|记忆)[^，,。；;!?！？]{0,16}(?:时间|多久|时长|计时)")
OTHER_PRODUCT = re.compile(r"另一(?:件|款|个)(?:型号|商品|产品|品牌)?|另一个型号|别家|其他(?:品牌|型号)|别的(?:品牌|型号)|不同(?:品牌|型号)|非原装")
DISMISSED = re.compile(r"^(?:我)?(?:不是|没问|不(?:想|要查|要问|问|用查|用看)|(?:先)?别(?:管|查|问|看|报)|先不(?:问|查|看|管)|"
                       r"(?:先|暂时|暂且|这次|目前|此处)?(?:不必|免|不要|不用|不需要|不想听|不想知道|先不想)(?:报|说|答|查|考虑|讲|看|问|回|听|给|了解|管))")
AFTER_FIELD_WITHDRAWAL = re.compile(r"(?:先|暂时|可以|就|我|了|暂且|的话|这次|\s)*(?:别|不|不用|不必|不要|不需要|不想|免)"
                                    r"(?:再|给我)?(?:说|回|管|提|看|问|报|讲|查|告诉|考虑|答|了解|用回答|听|知道)"
                                    r"(?:了|啦|一下|的|我|细节|\s)*$|(?:先(?:放|搁)一边|先算了|先不提|暂时略过|"
                                    r"另查|另外再查|以后再问|不在这儿问)$")
PRIORITY_FIELD = re.compile(r"(?:我)?(?:现在|其实|此时|就|单独)?(?:只|仅|光)(?:想|要|打算|希望)?"
                            r"(?:问|查|说|报|回答|给|知道|告诉|看|了解|核对)")
RELATED_UNKNOWN = re.compile(
    r"防漏|抗冲击|抗摔|气密|密封(?!桶|壶|盒|罐|杯|瓶|袋|包装)|下水|能摔|耐(?:用|磨|拉|晒|高温|低温|腐蚀)|承压|压强|"
    r"额定负载.{0,10}寿命|(?:使用|电池|材料|使用年限)寿命|多久(?:坏|更换|报废|生锈)|"
    r"适合.{0,10}(?:电器|儿童|婴儿|宠物|孕妇|老人|猫|狗)|(?:脚|手|佩戴|穿着).{0,8}(?:合脚|合适|合身)|"
    r"缺.{0,3}(?:零件|螺丝|轮子|垫片|包装|配件)|(?:螺丝|轮子|垫片|零件).{0,7}(?:漏|没收到|少了|去哪买)|"
    r"摞(?:在|叠|起来|高)|(?:能|可|可以|想|要|打算|一共)摞|摞.{0,2}(?:层|个|件)|"
    r"叠.{0,4}(?:层|个|放)|一次放.{0,8}(?:件|个|张|支)|能(?:放|装|夹|夹住)(?:得下|下)?(?:几|多少)[个张件把支]|"
    r"(?:(?:拆|抽|取|拔|拿|换).{0,5}电池|电池.{0,4}(?:拆|抽|取|拔|拿|换)).{0,20}(?:记住|保留|多久|多少分钟|是否继续)|"
    r"(?:外廓|整个.{0,16})(?:总共|最外侧|外侧|含凸起|凸起).{0,7}(?:多宽|宽多少)|(?:着力点|受力点).{0,15}(?:一边|一侧|挪|腿|一角)"
)
SEMANTIC_CUES = {
    "material": r"料|做|制造|制成|结构|组成|成分|部分用|用的什么",
    "load_limit": r"重|压|负荷|负担|扛|撑|托起",
    "fill_limit": r"装|盛|灌|倒入|容积|体积",
    "fit_limit": r"宽|横向|口径|直径|边长|夹口|开合",
    "time_limit": r"定时|计时|倒数|倒计时|设.{0,5}时间|一轮.{0,7}(?:走|多长)",
    "net_weight": r"克|秤|重量|多重|分量|多沉",
}
CURRENT_VARIANT = re.compile(r"(?:继续|还是用|仍选|照旧|同款|同一版|这个版本|这版)")
COMPOUND_LINK = re.compile(r"(?:另(?:一个|外)|顺带|顺便|还想|还有|再问)(?:问下|问一下)?"
                           r"|以及|(?:也|还)想知道|(?:和|、)(?=\s*(?:这|它|其|承重|材质|净重|容量|多重|能不能|另外|配件))")
INDEPENDENT_QUESTION = re.compile(r"(?:是否|能否|还可不可以|能不能|会不会|有没有|怎么|如何|用不用|要不要|需不需要|"
                                  r"能.{0,8}(?:吗|不)|.{1,7}(?:是什么|吗[呀呢]?|多重|多久|多少|多长|多宽))\s*[?？。]*$")
REQUEST_ONLY = re.compile(r"^(?:能不能|能|可以)?(?:先|帮我)?(?:报|给|说|讲|告诉)(?:个|个准)?(?:数|数字|答案|说法)(?:吗|呢|嘛)?[?？。]*$")
QUICK_SUBJECT = re.compile(r"^(?:还想知道|再问下|顺便问下|请问|我还想|再问一下|就|只|那|那就|也看看|顺带)\s*")
ALT_VARIANT = re.compile(r"别的款|另一版|换个版本|上一版|下一版|那一版|不同版本|另一种款|没(?:挑|选)好.{0,3}(?:款|版本)|"
                         r"(?:这个|这个款|这版|之前那款|上一款|这款|那款)(?:先)?(?:不看|排除|不选|不要|不用)")
SCOPE_FOLLOWUP = re.compile(r"^(?:那|再确认一下|那它|到底)?\s*(?:是多少|多少|多大呢|多少来着|多少啊|具体呢)[呀吗呢?？。]*$")
LIST_FIELDS = re.compile(r"(?:各(?:自)?|分别|都)(?:是|为)?(?:多少|是什么|什么|报一下|说一下|说说|列一下)[吗呢?？。]*$")
LIST_JOIN = re.compile(r"、|以及|和|跟")
LIST_REQUEST_LEAD = re.compile(r"^(?:(?:麻烦|请|我想|我需要|要|想)?(?:提供|列出|说一下|确认一下|了解一下|查一下|帮我核对|"
                               r"告诉我|问一下)|我需要|我想(?:比较|对比|问|了解|知道)|(?:想|要)(?:比较|对比|问|了解|知道))")
LIST_ATTRIBUTE = re.compile(r"材质|材料|用料|净重|重量|容量|容积|承重|适配|尺寸|计时|定时|保修|质保|配件|附件|包装|"
                            r"耐用|防水|开票|库存|价格|发货")
POSTPONED_SELECTOR = re.compile(r"[,，]\s*(?:我)?(?:说的?|指的?)是\s*(?P<selector>[^，,。？?]{1,120})[。？?]*$")
WITHDRAWN_VARIANT = re.compile(r"^\s*(?:先|就|已经|暂时)?(?:放弃|不用了|不选|排除|不要|取消|算了)")
REPORTED_LIMIT = re.compile(
    r"(?:标称|额定|整机|产品)?(?:承重|容量|适配宽度|可容宽度|宽度|定时|计时)上限"
    r"(?:为|是|写(?:的是)?|标(?:注)?(?:为|的是|是)|[:：])?"
    r"\d+(?:\.\d+)?\s*(?:公斤|千克|斤|kg|毫升|升|ml|厘米|毫米|公分|cm|mm|分钟|秒)"
    r"(?:的话|的情况下)?(?=[,，。；;]|$)"
)
QUESTION_WITHOUT_VALUE = re.compile(r"(?:还|也|暂时|尚)?(?:没(?:有)?|未(?:能)?|忘了)(?:称|量|测)(?:出来|准确|好|过|到)?"
                                    r"(?:具体(?:数值|尺寸|宽度|重量)|准确数值)?")
CORRECT_VALUE_REPLY = re.compile(r"^(?:更正为|需要改为|重新(?:测|量|称)(?:出|得)?(?:是|为)?|"
                                 r"(?:刚才|之前|原来)(?:的)?(?:数字|值|重量|宽度|时间)?(?:有误|报错了|量错了)[，,]?\s*)(?P<value>.+)$")
COMPARE_VALUE_REPLY = re.compile(r"^(?:那(?:换成|改成|如果|要是)?|换成|改成|假如|如果)\s*(?P<value>.+?)"
                                  r"\s*[，,]?\s*(?:呢|会超吗|会不会超|能放吗|够吗|可以吗|可以装下吗|能装下吗|能夹吗|超不超)[？?。！!]*$")
VARIANT_LOOK_BACK = re.compile(r"^(?:那(?:就)?|如果|换(?:成|到)?|改(?:成|看)?|看看|看下|再看|\s)*"
                                  r"(?P<label>[^，,？?。！!]{1,40}?)(?:的|又)?(?:呢|怎么样|如何)[？?。！!]*$")


def matches(text, subjects, alias):
    result = []
    for item in subjects:
        word = norm(alias(item))
        if word and (match := re.search(r"(?<![a-z0-9])" + re.escape(word) + r"(?![a-z0-9])", text)):
            result.append((match.start(), item))
    return [item for _, item in sorted(result)]


class Knowledge:
    def __init__(self, paths=LIVE_DOCS, model=None):
        self.model = model
        self.docs = {}
        self.products = {}
        self.variants = defaultdict(set)
        self.groups = defaultdict(dict)
        for path in paths:
            with Path(path).open(encoding="utf-8") as stream:
                for line in stream:
                    row = json.loads(line)
                    key = row["doc_id"]
                    product, variant, field = row["product_id"], row["variant"], row["field"]
                    group = self.groups[product, variant]
                    unit = row["unit"]
                    value = row["value"]
                    number = type(value) in (int, float) and math.isfinite(value) and value > 0
                    valid_value = (number and unit in UNITS[field]
                                   if field in UNITS else
                                   number and unit == "克" if field == "net_weight"
                                   else isinstance(value, str) and bool(value) and not unit)
                    if (key in self.docs or field in group or field not in FIELDS or not valid_value
                            or not all(isinstance(row[k], str) and row[k] and "/" not in row[k]
                                       for k in ("doc_id", "product_id", "product_name", "variant", "field_name"))
                            or self.products.get(product, row["product_name"]) != row["product_name"]):
                        raise ValueError("Inconsistent knowledge record")
                    normalized = norm(row["text"])
                    if not all(norm(str(value)) in normalized
                               for value in (row["product_name"], variant, row["field_name"], row["value"])):
                        raise ValueError(f"Knowledge text and typed record differ: {key}")
                    self.docs[key] = group[field] = row
                    self.products[product] = row["product_name"]
                    self.variants[product].add(variant)
        if not self.docs or len(set(self.products.values())) != len(self.products):
            raise ValueError("Knowledge registry requires unique product names")
        self.variant_labels = {norm(label) for labels in self.variants.values() for label in labels}
        canonical = json.dumps(self.docs, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        self.version = "simulated-spec-" + hashlib.sha256(canonical).hexdigest()[:16]

    def listing(self, query=""):
        q = norm(query)
        return {"products": [{"product_id": key, "name": name, "variants": sorted(self.variants[key])}
                             for key, name in self.products.items() if q in norm(name) or q == norm(key)]}

    @staticmethod
    def _id(doc):
        return f'{doc["product_id"]}/{doc["doc_id"]}'

    def evidence(self, identifier, version):
        product, _, key = identifier.partition("/")
        row = self.docs.get(key)
        if row and product == row["product_id"] and version == self.version:
            return {"id": identifier, "version": version, "title": f'{row["product_name"]} {row["variant"]}',
                    "body": row["text"]}
        return None

    def _products_in(self, text):
        return matches(text, self.products, lambda key: self.products[key] if norm(self.products[key]) in text else key)

    def _variants_in(self, text, product):
        variants = sorted(self.variants[product])
        exact = matches(text, variants, str)
        if exact:
            return exact
        return [label for label in variants if len(label) > 2 and label[-1] in "版款"
                and re.search(re.escape(norm(label[:-1])) + r"(?:这|那)(?:只|个|款|件)", text)]

    def _identity_mention(self, text):
        return bool(self._products_in(text) or any(label in text for label in self.variant_labels))

    def accepts(self, question, context):
        product = context.get("knowledge_product_id")
        query = normalize_terms(norm(question))
        return bool(self._products_in(norm(question)) or (
            isinstance(product, str) and product in self.products
            and (SUBJECT_REFERENCE.search(question) or CORRECTION.search(question)
                 or REVISED_SCOPE.search(question) or self._variants_in(query, product) or VARIANT_ORDINAL.search(query)
                 or SELECTED_RECORD_LOOKUP.search(query) or clock_restart(query)
                 or SHORT_SPEC.fullmatch(QUICK_SUBJECT.sub("", query))
                 or any(self._typed_spec(part) for part in re.split(r"[?？;；。]+", query) if part.strip())
                 or SUBJECT_RESET.search(query) or SCOPE_FOLLOWUP.fullmatch(query)
                 or self._numeric_reply(query) or comparison_request(query, query))))

    def recovery(self, question, previous, context):
        selector = selection_text(norm(question))
        old = norm(previous)
        if model_identity_request(old, self._products_in) is None:
            return question
        previous_products = self._products_in(old)
        ids = self._products_in(selector)
        if len(ids) == 1 and (not previous_products or ids == previous_products):
            product = ids[0]
        else:
            product = context.get("knowledge_product_id")
            if not isinstance(product, str) or product not in self.products or ids:
                return question
        remaining = selector.replace(norm(self.products[product]), "").replace(norm(product), "").strip()
        variants = self._variants_in(remaining, product)
        if not remaining and ids and not previous_products:
            return f"{selector}，{previous}"
        if len(variants) != 1 or remaining != norm(variants[0]):
            return question
        if self._variants_in(old, product):
            return question
        if not ids:
            selector = f"{self.products[product]}{selector}"
        return f"{selector}，{previous}"

    @staticmethod
    def request_inputs(payload):
        if not isinstance(payload, dict) or payload.keys() - {"question", "history", "product_id", "variant"}:
            raise CommerceError(400, "invalid_fields", "请输入商品咨询和可选的已选款式。")
        question, history = payload.get("question"), payload.get("history", [])
        selected, chosen = payload.get("product_id"), payload.get("variant")
        if (not isinstance(question, str) or not 1 <= len(question.strip()) <= 1200
                or not isinstance(history, list) or len(history) > 8
                or any(not isinstance(row, dict) or row.keys() != {"role", "content"}
                       or row["role"] not in ("user", "assistant") or not isinstance(row["content"], str)
                       or len(row["content"]) > 1200 for row in history)
                or any(value is not None and not isinstance(value, str) for value in (selected, chosen))):
            raise CommerceError(400, "invalid_question", "知识问答输入格式无效。")
        return question, history, selected, chosen

    def answer(self, payload):
        question, history, selected, chosen = self.request_inputs(payload)
        query = norm(active_customer_text(question))
        if not query:
            return self._reply("unknown_field", "这项咨询已结束。请告诉我接下来想核对哪项商品规格。")
        clauses = self._distinct_questions(query)
        if clauses and any(private_order_topic(clause) for clause in clauses):
            return self._combine(clauses, history, selected, chosen)
        if private_order_topic(query):
            return self._reply("unknown_field", "这项交易需要从已授权的订单入口查询。")
        if history and (resumed := self._resume_model_confirmation(query, history)) is not None:
            return resumed
        if history and (resumed := self.continue_dialogue(query, history, selected, chosen)) is not None:
            return resumed
        if history and (resumed := self._resume_measurement(query, history, selected, chosen)) is not None:
            return resumed
        if history and (resumed := self._resume_variant_lookup(query, history, selected)) is not None:
            return resumed
        return self._answer_request(query, history, selected, chosen)

    def _answer_request(self, query, history, product=None, variant=None, observations=None, *, assembly_context=None):
        clauses = self._distinct_questions(query)
        if clauses:
            return self._combine(clauses, history, product, variant, observations, assembly_context=assembly_context)
        return self._resolve(query, history, product, variant, observations, assembly_context=assembly_context)

    def _request_frame(self, scope, question, reply, observations):
        parts = reply.get("parts", [reply])
        frames = []
        for part in parts:
            facts = part["facts"]
            if (facts["knowledge_product_id"], facts["knowledge_variant"]) != (scope.product, scope.variant):
                continue
            decision, field = part["decision"], facts["field"]
            if decision == "clarify_value" and len(parts) == 1 and LIMIT_QUERY.search(question):
                fields = [key for key, doc in self.groups[scope.product, scope.variant].items()
                          if key in UNITS and LIMIT_RELATION[key].search(question)
                          and not unsupported_reason(key, question, norm(doc["product_name"]), comparison=True)]
                field = fields[0] if len(fields) == 1 else None
            if field and decision in {"fact", "check_limit", "clarify_value"}:
                measured = observations.get((scope, field), [])
                operand = measured[0] if len(measured) == 1 and decision == "check_limit" else None
                frames.append(RequestFrame(scope, field, decision, operand, measure_scope(question).switched))
        comparisons = [frame for frame in frames if frame.decision in {"check_limit", "clarify_value"}]
        if len(comparisons) == 1:
            return comparisons[0]
        return frames[0] if len(frames) == 1 else None

    def _history_questions(self, history):
        for row in history:
            if row["role"] != "user":
                continue
            question = norm(active_customer_text(row["content"]))
            if not question:
                continue
            clauses = self._distinct_questions(question)
            if clauses and any(private_order_topic(clause) for clause in clauses):
                yield from clauses
            else:
                yield question

    def _dialogue_projection(self, history):
        state = Dialogue()
        previous = []
        for question in self._history_questions(history):
            row = {"role": "user", "content": question}
            if model_identity_request(question, self._products_in) is None:
                state.interrupt(cancel=True)
                previous.append(row)
                continue
            returned = self._public_return(question)
            canceled = bool(WITHDRAW_REQUEST.search(question))
            structural = next(assembly_events(question, stated_only=True), None) is not None
            if not canceled and not structural and not state.assembly_context and (
                    pending := self._replacement_frame(state.request, question)):
                state.bind(pending.scope, pending)
                if (measured := self._dialogue_measurement(pending, question, switched=True)) is not None:
                    state.request = replace(pending, decision="check_limit", operand=measured)
                previous.append(row)
                continue
            if canceled or not returned and (BUSINESS_OR_DIFFERENT_OBJECT.search(question) or private_order_topic(question)):
                state.interrupt(cancel=canceled or bool(DIFFERENT_OBJECT.search(question)))
                previous.append(row)
                continue
            if not structural and (OBJECT_REMOVED.search(question) or NONUNIFORM_LOAD.search(question)
                    or localized_load(question) or suspended_load(question)) and not self._products_in(question):
                state.interrupt()
                previous.append(row)
                continue
            if is_acknowledgement(question):
                continue
            if not structural and not state.assembly_context and (frame := state.request):
                if (measured := self._dialogue_measurement(frame, question)) is not None:
                    state.request = replace(frame, decision="check_limit", operand=measured)
                    continue
            ids = self._products_in(question)
            if SUBJECT_RESET.search(question) or REVISED_SCOPE.search(question) and not ids:
                state.interrupt(cancel=True)
            focus = state.active
            if returned and not ids:
                question = returned.question
                focus = self._return_scope(state, returned)
                if focus and not question.strip():
                    state.bind(focus, None)
                    previous.append(row)
                    continue
            elif not focus and RETURN_BY_REFERENCE.match(question) and self._spec_clause(question):
                focus = self._return_scope(state, ReturnRequest("unique", question, question))
            observations = {}
            if ids or focus and not BUSINESS_OR_DIFFERENT_OBJECT.search(question) and (
                    structural or self._spec_clause(question) or self._variants_in(question, focus.product)
                    or REFERENCE_QUERY.search(question)):
                if ids:
                    reply = self._answer_request(question, previous, observations=observations,
                                                 assembly_context=state.assembly_context)
                else:
                    variants = self._variants_in(question, focus.product)
                    switch = VARIANT_LOOK_BACK.fullmatch(question)
                    if switch and len(variants) == 1 and norm(variants[0]) == switch["label"]:
                        last = state.request
                        if last and last.scope == focus and last.decision == "fact":
                            new_scope = Scope(focus.product, variants[0])
                            if last.field in self.groups[new_scope.product, new_scope.variant]:
                                state.bind(new_scope, RequestFrame(new_scope, last.field, "fact"))
                                previous.append(row)
                                continue
                    reply = self._answer_request(question, previous, focus.product,
                                                 None if variants else focus.variant, observations,
                                                 assembly_context=state.assembly_context)
                scopes = {(leaf["facts"]["knowledge_product_id"], leaf["facts"]["knowledge_variant"])
                          for leaf in reply.get("parts", [reply])}
                if len(scopes) == 1:
                    product, variant = next(iter(scopes))
                    if product and variant:
                        scope = Scope(product, variant)
                        state.bind(scope, self._request_frame(scope, question, reply, observations))
                        if structural:
                            state.assembly_changed(question)
                    else:
                        state.interrupt(cancel=True)
                else:
                    state.interrupt(cancel=True)
            else:
                state.interrupt()
            previous.append(row)
        return state

    def _replacement_frame(self, frame, text):
        if (not frame or frame.field not in UNITS or frame.decision not in {"clarify_value", "check_limit"}
                or not measure_scope(text).switched or not SAME_COMPARISON_USE.search(text)
                or self._products_in(text) or self._variants_in(text, frame.scope.product)):
            return None
        name = norm(self.products[frame.scope.product])
        if unsupported_reason(frame.field, text, name) or applies_only_under_extra_conditions(text) or SUBJECT_RESET.search(text):
            return None
        return replace(frame, decision="clarify_value", operand=None, operand_switched=True)

    def _dialogue_measurement(self, frame, text, *, switched=False):
        if frame.decision not in {"clarify_value", "check_limit"} or frame.field not in UNITS:
            return None
        window = measure_scope(text)
        if (self._products_in(text) or self._variants_in(text, frame.scope.product)
                or not switched and (BUSINESS_OR_DIFFERENT_OBJECT.search(text) or window.switched)
                or SUBJECT_RESET.search(text)
                or WITHDRAW_REQUEST.search(text) or OBJECT_REMOVED.search(text) or has_special_scope(text)
                or applies_only_under_extra_conditions(text)):
            return None
        if names_different_subject(text, (norm(self.products[frame.scope.product]),)):
            return None
        names_other_field = any(re.search(pattern, text) for key, pattern in FIELDS.items()
                                if key != frame.field and not (key == "net_weight" and frame.field == "load_limit"))
        if names_other_field or unsupported_reason(frame.field, text, norm(self.products[frame.scope.product])):
            return None
        units = UNITS[frame.field]
        source_text = window.current(text)
        source_turn = text
        text, retained = project_operands(text, window=window, switched=switched or frame.operand_switched)
        if still_unmeasured(source_turn, retained, window.start or 0):
            return None
        if window.name is None:
            text = window.current(text)
        if switched and DELTA_SIGN.search(text):
            return None
        if any(mentions_explicit_quantity(text, other_units) for key, other_units in UNITS.items()
               if key != frame.field):
            return None
        if total := changed_total(text, units):
            return total
        if DELTA_SIGN.search(text):
            if frame.field == "fit_limit":
                return None
            doc = self.groups[frame.scope.product, frame.scope.variant].get(frame.field)
            # The delta parser must see any explicitly nominated baseline, including a seller quote.
            return delta_operand(source_text, frame.operand, units, doc["unit"]) if doc else None
        literal = self._numeric_reply(text)
        replaces = bool(REPLACES_MEASURE.search(text) or CORRECT_VALUE_REPLY.fullmatch(text)
                        or COMPARE_VALUE_REPLY.fullmatch(text) or TOTAL_REPLACEMENT.search(text)
                        or any(item.observed for item in retained) and USE_DECISION_END.search(text))
        if frame.field == "fit_limit":
            text = project_fit_edge(text, units)
        if switched:
            return quantities_for_limit(text, units)
        if not replaces and (frame.decision != "clarify_value" or not literal and not RECORDING_MEASURE.search(text)):
            return None
        if not (literal or RECORDING_MEASURE.search(text) or replaces):
            return None
        return quantities_for_limit(literal or text, units)

    def _public_return(self, query):
        parsed = return_request(query)
        if parsed and not private_order_topic(query) and not BUSINESS_OR_DIFFERENT_OBJECT.search(parsed.question):
            if not parsed.question.strip() or self._spec_clause(parsed.question):
                return parsed
        return None

    def _return_scope(self, state, returning):
        reference = returning.reference
        candidates = state.scopes
        named = self._products_in(reference)
        if named:
            candidates = {scope for scope in candidates if scope.product in named}
        variants = {label for product in self.products for label in self._variants_in(reference, product)}
        if variants:
            candidates = {scope for scope in candidates if scope.variant in variants}
        elif EDITION.search(reference):
            return None
        return state.return_scope(returning.which, candidates)

    def is_return_request(self, query):
        return self._public_return(normalize_terms(norm(query))) is not None

    def continue_dialogue(self, question, history, selected=None, chosen=None):
        if not history:
            return None
        query = normalize_terms(norm(question))
        if model_identity_request(query, self._products_in) is None:
            return self._answer_request(query, history, selected, chosen)
        returning = self._public_return(query)
        explicit = self._products_in(query)
        assembly_history = any(
            row["role"] == "user" and next(assembly_events(row["content"], stated_only=True), None) is not None
            for row in history
        )
        if not returning and explicit and not assembly_history:
            return None
        if not returning and VARIANT_ORDINAL.search(query):
            ordinal = self._resolve(query, history, selected, chosen)
            if ordinal["facts"]["knowledge_product_id"]:
                return ordinal
        delta = DELTA_SIGN.search(query)
        switched = measure_scope(query).switched
        revision = (REPLACES_MEASURE.search(query) or TOTAL_REPLACEMENT.search(query)) and any(
            mentions_explicit_quantity(query, units) for units in UNITS.values())
        measurement = self._numeric_reply(query) or revision or RECORDING_MEASURE.search(query) or delta
        power_resume = clock_restart(query)
        requested_use = bool((USE_DECISION_END.search(query) or NEEDS_COMPARISON.search(query) or power_resume) and not delta)
        _, retained = project_operands(query) if requested_use and not returning else ("", [])
        missing_value = requested_use and not returning and still_unmeasured(query, retained)
        measured_value = any(item.observed for item in retained)
        reference = REFERENCE_QUERY.search(query)
        lookup = VARIANT_LOOK_BACK.fullmatch(query)
        if not (returning or measurement or reference or lookup or switched or requested_use or assembly_history):
            return None
        state = self._dialogue_projection(history)
        frame = state.request
        scope_matches = bool(frame and (not selected or selected == frame.scope.product)
                             and (not chosen or chosen == frame.scope.variant))
        focus = state.active
        if (not returning and focus and (state.assembly_context or self._distinct_questions(query))
                and not (BUSINESS_OR_DIFFERENT_OBJECT.search(query) or SUBJECT_RESET.search(query)
                         or WITHDRAW_REQUEST.search(query) or explicit and explicit != [focus.product])
                and (requested_use or self._spec_clause(query))):
            if (selected and selected != focus.product) or (chosen and chosen != focus.variant):
                return self._reply("clarify_variant", "请确认本次咨询对应的商品和款式。", missing=["variant"])
            return self._answer_request(query, history, focus.product, focus.variant,
                                        assembly_context=state.assembly_context)
        if not returning and explicit:
            return None
        if (scope_matches and frame.decision in {"clarify_value", "check_limit"} and frame.field in UNITS
                and not BUSINESS_OR_DIFFERENT_OBJECT.search(query) and not self._variants_in(query, frame.scope.product)
                and not self._distinct_questions(query) and not switched and not power_resume):
            if missing_value and not HYPOTHETICAL_USE.search(query):
                return self._reply("clarify_value", "请补充这次实际物品的数值和单位。",
                                   frame.scope.product, frame.scope.variant, missing=["measurement"])
            measurement = measurement or measured_value
        if (not returning and USE_REFERENCE.search(query) and state.active and self._spec_clause(query)
                and not BUSINESS_OR_DIFFERENT_OBJECT.search(query)):
            focus = state.active
            if (selected and selected != focus.product) or (chosen and chosen != focus.variant):
                return self._reply("clarify_variant", "请确认本次咨询对应的商品和款式。", missing=["variant"])
            return self._answer_request(query, history, focus.product, focus.variant)
        if (power_resume and not returning and scope_matches and frame.field == "time_limit"
                and not BUSINESS_OR_DIFFERENT_OBJECT.search(query) and not self._variants_in(query, frame.scope.product)):
            return self._answer_request(query, history, frame.scope.product, frame.scope.variant)
        if (scope_matches and frame.decision == "fact" and frame.field in UNITS and requested_use
                and not returning and not BUSINESS_OR_DIFFERENT_OBJECT.search(query)
                and LIMIT_RELATION[frame.field].search(query)
                and mentions_explicit_quantity(query, UNITS[frame.field])):
            return self._answer_request(query, history, frame.scope.product, frame.scope.variant)
        if switched and scope_matches and (pending := self._replacement_frame(frame, query)):
            doc = self.groups[pending.scope.product, pending.scope.variant].get(pending.field)
            if doc and (quantity := self._dialogue_measurement(pending, query, switched=True)):
                return self._limit_reply(doc, quantity)
            return self._reply("clarify_value", "请提供这次实际使用的物品尺寸或用量及单位。",
                               pending.scope.product, pending.scope.variant, missing=["measurement"])
        if measurement and scope_matches and (quantity := self._dialogue_measurement(frame, query)):
            doc = self.groups[frame.scope.product, frame.scope.variant].get(frame.field)
            if doc:
                return self._limit_reply(doc, quantity)
        if measurement and frame and not scope_matches:
            return self._reply("clarify_variant", "当前选择和前文规格不一致，请重新确认要核对的商品和款式。",
                               missing=["variant"])
        if delta and not returning and not BUSINESS_OR_DIFFERENT_OBJECT.search(query):
            return self._reply("clarify_value", "请确认同一对象、同一用法下增减后的总量和单位。",
                               missing=["measurement"])
        if returning:
            question = returning.question
            focus = self._return_scope(state, returning)
            if focus and (not selected or selected == focus.product) and (not chosen or chosen == focus.variant) and question.strip():
                return self._answer_request(question, [], focus.product, focus.variant,
                                            assembly_context=state.assembly_context_for(focus))
            if focus and not question.strip():
                return self._reply("clarify_field", "已回到该商品，请说明要查的规格。",
                                   focus.product, focus.variant, missing=["field"])
            return self._reply("clarify_product", "请确认要回到哪件商品和哪一款。", missing=["product_id"])
        if (reference and not BUSINESS_OR_DIFFERENT_OBJECT.search(query)
                and self._spec_clause(query) and not applies_only_under_extra_conditions(query)):
            focus = state.active
            if not focus and RETURN_BY_REFERENCE.match(query):
                focus = self._return_scope(state, ReturnRequest("unique", query, query))
                if not focus:
                    return self._reply("clarify_product", "请确认要继续咨询的商品和款式。", missing=["product_id"])
            if focus:
                if (selected and selected != focus.product) or (chosen and chosen != focus.variant):
                    return self._reply("clarify_variant", "请确认本次咨询对应的商品和款式。", missing=["variant"])
                return self._answer_request(query, [], focus.product, focus.variant)
        if lookup and state.request and state.request.decision == "fact" and state.active == state.request.scope:
            focus = state.active
            label = next((variant for variant in self.variants[focus.product] if norm(variant) == lookup["label"]), None)
            if label:
                if (selected and selected != focus.product) or (chosen and chosen not in {focus.variant, label}):
                    return self._reply("clarify_variant", "请确认要切换的是哪件商品的款式。", missing=["variant"])
                doc = self.groups[focus.product, label].get(state.request.field)
                if doc:
                    return self._document_answer(doc)
                return self._reply("unknown_field", "未登记这一款的对应规格。", focus.product, label)
        return None

    @staticmethod
    def _numeric_reply(query):
        correction = CORRECT_VALUE_REPLY.fullmatch(query) or COMPARE_VALUE_REPLY.fullmatch(query)
        value = correction["value"] if correction else query
        return value if any(is_quantity_reply(value, units) for units in UNITS.values()) else None

    def _resume_measurement(self, query, history, selected, chosen):
        quantity = self._numeric_reply(query)
        if quantity is None:
            return None
        last_user = next((i for i in range(len(history) - 1, -1, -1) if history[i]["role"] == "user"
                          and not self._numeric_reply(norm(history[i]["content"]))), None)
        if last_user is None:
            return None
        prior = norm(history[last_user]["content"])
        if not LIMIT_QUERY.search(prior) or measure_scope(prior).switched:
            return None
        earlier = history[:last_user]
        clauses = self._distinct_questions(prior)
        if clauses:
            result = self._combine(clauses, earlier, selected, chosen)
            parts = result["parts"]
        else:
            clauses = [prior]
            parts = [self._resolve(prior, earlier, selected, chosen)]
        eligible = {"clarify_value"}
        if CORRECT_VALUE_REPLY.fullmatch(query) or COMPARE_VALUE_REPLY.fullmatch(query):
            eligible.add("check_limit")
        pending = [(clause, part) for clause, part in zip(clauses, parts)
                   if part["decision"] in eligible and LIMIT_QUERY.search(clause)]
        if len(pending) != 1:
            return None
        base, part = pending[0]
        facts = part["facts"]
        base = QUESTION_WITHOUT_VALUE.sub("", base)
        return self._resolve(f"{base}，实际是{quantity}", earlier, facts["knowledge_product_id"], facts["knowledge_variant"])

    def _resume_model_confirmation(self, query, history):
        if query.endswith("?") or not self.selects_model(query):
            return None
        selector = selection_text(query)
        product = self._products_in(selector)[0]
        if len(self._variants_in(selector, product)) != 1:
            return None
        previous = next((norm(row["content"]) for row in reversed(history) if row["role"] == "user"), "")
        resumed = confirmed_model_request(previous, selector, self._products_in)
        if (not resumed or self._products_in(previous) != [product] or self._distinct_questions(previous)
                or not any(self._spec_clause(part) for part in re.split(r"[?？;；。]", resumed))):
            return None
        pending = self._resolve(previous, [], None, None)
        if pending["decision"] == "clarify_product" and pending["missing"] == ["product_id"]:
            return self._answer_request(resumed, [])
        return None

    def _resume_variant_lookup(self, query, history, selected):
        lookback = VARIANT_LOOK_BACK.fullmatch(query)
        if not lookback or not any(norm(label) == lookback["label"] for labels in self.variants.values()
                                   for label in labels):
            return None
        last_user = next((i for i in range(len(history) - 1, -1, -1) if history[i]["role"] == "user"), None)
        if last_user is None:
            return None
        prior = norm(history[last_user]["content"])
        if self._distinct_questions(prior):
            return None
        last = self._resolve(prior, history[:last_user], selected, None)
        if last["decision"] != "fact":
            return None
        product, field = last["facts"]["knowledge_product_id"], last["facts"]["field"]
        label = next((variant for variant in self.variants[product] if norm(variant) == lookback["label"]), None)
        if label is None:
            return None
        doc = self.groups[product, label].get(field)
        if not doc:
            return self._reply("unknown_field", "未登记这一款的对应规格。", product, label)
        return self._resolve(f"{self.products[product]}{label}的{doc['field_name']}是多少？", [], product, label)

    def selects_model(self, text):
        text = selection_text(norm(text))
        products = self._products_in(text)
        if len(products) != 1:
            return False
        product = products[0]
        remainder = text.replace(norm(self.products[product]), "").replace(norm(product), "").strip()
        return not remainder or any(remainder == norm(variant) for variant in self.variants[product])

    def lookup_subject(self, subject):
        subject = norm(subject)
        products = self._products_in(subject)
        if len(products) != 1:
            return None
        product = products[0]
        variants = [variant for variant in self.variants[product] if any(
            subject == name + norm(variant) or subject == name + " " + norm(variant)
            or len(self.variants[product]) == 1 and subject == name
            for name in (norm(self.products[product]), norm(product)))]
        return (product, variants[0]) if len(variants) == 1 else None

    def lookup_fields(self, owner, field):
        field = normalize_terms(norm(field))
        return {key for key, doc in self.groups[owner].items()
                if field == normalize_terms(norm(doc["field_name"])) or re.fullmatch(FIELDS[key], field)}

    def answer_lookup(self, owner, field):
        candidates = self.lookup_fields(owner, field)
        if len(candidates) == 1:
            reply = self.answer({"question": f"{field}是什么？", "product_id": owner[0], "variant": owner[1]})
            if not reply["citations"] or reply["facts"].get("field") in candidates:
                return reply
        return self._reply("unknown_field", f"该款的规格卡没有登记“{field}”的唯一对应项。", *owner)

    def exact_lookup_field(self, subject, field):
        """Accept explicitly named SKU and nominal field objects for list lookups."""
        owner = self.lookup_subject(subject)
        if not owner:
            return False
        field = normalize_terms(norm(field))
        return (bool(self.lookup_fields(owner, field))
                or any(re.fullmatch(pattern, field) for pattern in FIELDS.values())
                or bool(PACKAGE_LOOKUP_FIELD.fullmatch(field)))

    def _distinct_questions(self, query):
        def shaped(part):
            return bool(self._spec_clause(part) or private_order_topic(part) and not is_order_selector(part)
                        or self._public_return(part))

        # Keep condition/premise fragments attached to the question that uses them.
        if PRIORITY_FIELD.search(query) or AFTER_FIELD_WITHDRAWAL.search(query):
            return []
        if fields := self._enumerated_questions(query):
            return fields
        bound = inquiry_partition(
            query, shaped,
            preserve=lambda sentence: bool(CORRECTION.search(sentence) or REVISED_SCOPE.search(sentence)),
            selector=lambda text: is_order_selector(text) or self.selects_model(text),
            follows=self._premise_for_next_question,
        )
        if bound and comparison_request(query, query) and len(bound) == 2:
            before, last = bound
            # An embedded "how long / how wide" with an explicitly unknown
            # value is a premise for the actual-use decision that follows.
            if (not re.search(r"[?？]", query[:query.rfind(last)]) and still_unmeasured(before, ())
                    and not private_order_topic(before) and not NOMINAL_ANCHOR.search(before)
                    and not NOMINAL_COMMAND.search(before)):
                return []
        if bound and any(self._premise_for_next_question(clause) for clause in bound):
            return bound
        has_nominal_command = any(NOMINAL_COMMAND.search(part) for part in re.split(r"[?？;；。]+", query))
        hard_separator = r"[?？;；。]+" if has_nominal_command or private_order_topic(query) else r"[?？;；]+"
        clauses = [fragment.strip() for fragment in re.split(hard_separator + r"|(?:另外|顺便)(?=(?:我还|再问|问一下|[这它]))", query)
                   if fragment.strip()]
        separated_questions = len(clauses) > 1
        if len(clauses) == 1 and not (CORRECTION.search(query) or REVISED_SCOPE.search(query)):
            clauses = [fragment.strip() for fragment in re.split(r"[，,]|(?:另外|顺带|顺便)(?:问下|问一下)?", query)
                       if fragment.strip()]
        if 2 <= len(clauses) <= 8:
            recognized = [shaped(clause) for clause in clauses]
            if all(recognized) or (any(recognized) and all(
                    spec or (not REQUEST_ONLY.fullmatch(clause)
                             and (ASK.search(clause) if separated_questions else INDEPENDENT_QUESTION.search(clause)))
                    for spec, clause in zip(recognized, clauses))):
                return clauses
        if not (CORRECTION.search(query) or REVISED_SCOPE.search(query)):
            linked = [part.strip(" ，,。！？?") for part in COMPOUND_LINK.split(query) if part.strip(" ，,。！？?")]
            if (2 <= len(linked) <= 8 and any(shaped(part) for part in linked)
                    and all(shaped(part) or INDEPENDENT_QUESTION.search(part) for part in linked)):
                return linked
        return bound

    @staticmethod
    def _premise_for_next_question(clause):
        return bool(NEXT_OPERATION.search(clause) or OPERATION_PREMISE.search(clause)
                    or NEXT_OPERAND_PREMISE.search(clause) or still_unmeasured(clause, ())
                    or any(mentions_explicit_quantity(clause, units) for units in UNITS.values()))

    def _enumerated_questions(self, query):
        selector = ""
        suffix = POSTPONED_SELECTOR.search(query)
        if suffix and self.selects_model(suffix["selector"]):
            selector = suffix["selector"]
            query = query[:suffix.start()]
        end = LIST_FIELDS.search(query)
        before = query[:end.start()] if end else query
        chunks = re.split(r"[,，]", before)
        tail = chunks[-1].strip()
        lead = LIST_REQUEST_LEAD.match(tail)
        if not end and not lead:
            return []
        fields = LIST_JOIN.split(tail[lead.end():].strip() if lead else tail)
        if len(fields) < 2 or any(not LIST_ATTRIBUTE.search(field) for field in fields):
            return []
        if any(applies_only_under_extra_conditions(prefix) for prefix in chunks[:-1]):
            return []
        header = "，".join(fragment for chunk in [selector, *chunks[:-1]]
                          if (fragment := chunk.strip()) and not AFTER_FIELD_WITHDRAWAL.search(fragment))
        requests = [part.strip() + "是多少？" for part in fields]
        if header:
            requests[0] = f"{header}，{requests[0]}"
        return requests

    @staticmethod
    def _typed_spec(clause):
        text = normalize_terms(clause)
        return bool(comparison_request(text, text) or SHORT_SPEC.fullmatch(text) or (ASK.search(text) or SPEC_REQUEST.search(text)
                    or NOMINAL_COMMAND.search(text) or NOMINAL_NOTE.fullmatch(text) or NOMINAL_READ.fullmatch(text)) and (
                        clock_restart(text) or any(re.search(pattern, text) for pattern in FIELDS.values())
                        or LIMIT_QUERY.search(text) and any(mentions_explicit_quantity(text, units) for units in UNITS.values())))

    @staticmethod
    def _spec_clause(clause):
        text = normalize_terms(clause)
        return Knowledge._typed_spec(text) or bool((ASK.search(text) or SPEC_REQUEST.search(text)) and (
            UNKNOWN_FIELD.search(text) or RELATED_UNKNOWN.search(text) or has_special_scope(text)))

    def _combine(self, clauses, history, selected, chosen, observations=None, *, assembly_context=None):
        parts = []
        current = (selected, chosen)
        prior_inquiry = None
        for clause in clauses:
            ids = self._products_in(clause)
            product, variant = current
            if ids:
                if len(ids) != 1 or ids[0] != product:
                    product, variant = None, None
                elif self._variants_in(clause, product):
                    variant = None
            elif product and self._variants_in(clause, product):
                proposed_variant = self._variants_in(clause, product)
                variant = None
                if parts and len(proposed_variant) == 1 and parts[-1]["decision"] == "fact":
                    label = proposed_variant[0]
                    rest = re.sub(r"^(?:那|这个|那就)?\s*" + re.escape(norm(label)), "", clause)
                    last_field = parts[-1]["facts"]["field"]
                    if re.fullmatch(r"(?:的|也|咋样|怎么样|呢|吧|\s)*", rest) and last_field:
                        doc = self.groups[product, label].get(last_field)
                        if doc:
                            clause = f"{clause}，{doc['field_name']}是多少？"
            if private_order_topic(clause):
                parts.append(self._reply("unknown_field", "这项交易需要从已授权的订单入口查询。"))
                continue
            elif observations is None and self._public_return(clause):
                item = self.continue_dialogue(clause, history) or self._reply(
                    "clarify_product", "请先确认要回到哪件商品。", missing=["product_id"])
            else:
                item = self._resolve(clause, history, product, variant, observations, prior_inquiry=prior_inquiry,
                                     assembly_context=assembly_context)
            parts.append(item)
            facts = item["facts"]
            current = (facts["knowledge_product_id"], facts["knowledge_variant"])
            prior_inquiry = (*current, clause) if all(current) else None
        sources = {(item["id"], item["version"]): item for part in parts for item in part["citations"]}
        last_product, last_variant = current
        response = self._reply("multi_scope", "\n".join(item["text"] for item in parts), last_product, last_variant,
                               evidence=list(sources.values()), missing=list(dict.fromkeys(
                                   key for item in parts for key in item["missing"])))
        response["action"] = ("answer" if sources else
                              "clarify" if any(item["action"] == "clarify" for item in parts) else "uncovered")
        if any(item["strategy"] == "learned" for item in parts):
            response["strategy"] = "learned"
        response["parts"] = parts
        return response

    def _resolve(self, query, history, selected, chosen, observations=None, *, prior_inquiry=None, assembly_context=None):
        query = model_identity_request(query, self._identity_mention)
        if query is None:
            return self._reply("clarify_product", "请核对实际要查的商品型号；示例资料无法确认该商品。", missing=["product_id"])
        previous = next((norm(active_customer_text(row["content"])) for row in reversed(history) if row["role"] == "user"), "")
        previous = model_identity_request(previous, self._identity_mention) or ""
        scope = query
        revised = REVISED_SCOPE.search(query)
        if revised:
            positive = query[revised.end():].lstrip()
            if self._products_in(revised["excluded"]) and not self._products_in(positive):
                return self._reply("clarify_product", "刚才的商品已排除，请确认现在要查的商品。", missing=["product_id"])
            if self._products_in(positive) or any(self._variants_in(positive, item) for item in self.products):
                scope = positive
        changed = list(CORRECTION.finditer(query))
        if changed:
            fragment = query[changed[-1].end():].strip()
            if re.match(r"[,，\s]*(?:不是|不查|不要|并非)", fragment):
                fragment = re.split(r"[,，；。]\s*(?:我)?(?:要|想(?:查|问|看)|选|看)", fragment)[-1]
            if fragment and not re.match(r"不是|并非|不选", fragment):
                if self._products_in(fragment) or any(self._variants_in(fragment, item) for item in self.products):
                    scope = fragment
        ids = self._products_in(scope)
        if not ids and scope != query:
            explicit = self._products_in(query)
            if len(explicit) == 1 and self._variants_in(scope, explicit[0]):
                ids = explicit
        negative = any(re.search(r"(?:不是|并非|别查|不要(?:查|问)?|不看|不问|不再考虑|不买|排除)\s*(?:要买的|那款|那个)?"
                                 + re.escape(norm(self.products[key])), scope)
                       or re.search(re.escape(norm(self.products[key]))
                                    + r"(?:这款|这个|这件)?(?:我|先|就)?(?:不要了|不选了|不问了|放弃了?|取消了?|排除|算了)", scope)
                       for key in ids)
        if revised and scope == query and selected and selected in self.products:
            excluded = revised["excluded"]
            negative |= bool(self._products_in(excluded) or any(word in excluded for word in ("这款", "这件", "它", "那款")))
        if negative or SUBJECT_RESET.search(scope) or (not ids and OTHER_PRODUCT.search(query)):
            return self._reply("clarify_product", "请说明改问的是哪件商品。", missing=["product_id"])
        previous_ids = self._products_in(previous)
        prior_canceled = REVISED_SCOPE.search(previous)
        if prior_canceled:
            excluded = self._products_in(prior_canceled["excluded"])
            previous_ids = [item for item in self._products_in(previous[prior_canceled.end():]) if item not in excluded]
            previous = previous[prior_canceled.end():]
        elif SUBJECT_RESET.search(previous):
            previous_ids = []
        reference = re.search(r"前者|后者|头一个|第[一二12](?:件|个|款)", query)
        variant_reference = VARIANT_ORDINAL.search(query)
        current_choice = re.split(r"(?:现在|最后|接下来)(?:挑|选|看|问|要)", previous)[-1]
        if current_choice != previous:
            retained = self._products_in(current_choice)
            if len(retained) == 1:
                previous_ids = retained
        if not ids and reference and len(previous_ids) == 2:
            ids = [previous_ids[int(reference[0] == "后者" or reference[0][1:2] in ("二", "2"))]]
        elif not ids and len(previous_ids) == 1:
            previous_name = self.products[previous_ids[0]]
            head = previous_name[-1:]
            same_item = head in "架钟凳夹壶盒座瓶" and re.search(
                rf"(?:这|该|同一){head}(?:体|的|子)?|{head}单独", query)
            short_question = (SHORT_SPEC.fullmatch(QUICK_SUBJECT.sub("", normalize_terms(query)))
                              or SCOPE_FOLLOWUP.fullmatch(query))
            if (same_item or short_question or self._variants_in(query, previous_ids[0])
                    or variant_reference or USE_REFERENCE.search(query) or clock_restart(query)
                    or OPERATION_CHANGE.search(query) and self._typed_spec(query)
                    or SUBJECT_REFERENCE.search(query) or CORRECTION.search(query) or re.search(r"^(?:不|不是)[，,]", query)):
                ids = previous_ids
        if selected and selected not in self.products:
            ids = []
        if selected and selected in self.products and not ids:
            ids = [selected]
        if len(ids) != 1 or (selected and ids[0] != selected and scope == query):
            return self._reply("clarify_product", "请先确认具体商品。", missing=["product_id"])
        product = ids[0]
        if not self._products_in(scope):
            names = [norm(self.products[product]), *(norm(value) for value in self.variants[product])]
            if names_different_subject(scope, names):
                return self._reply("clarify_product", "这句话提到了另一个商品，请确认要查的具体型号。",
                                   missing=["product_id"])
        mentioned = self._variants_in(scope, product)
        if selected and selected != product:
            chosen = None
        elif chosen and scope != query and mentioned and chosen not in mentioned:
            chosen = None
        # Only carry a variant from a user assertion bound to the same product.
        changed_variant = ALT_VARIANT.search(query)
        ordinal_bound = False
        if not mentioned and variant_reference and previous_ids == [product] and not changed_variant:
            prior_variants = self._variants_in(previous, product)
            if len(prior_variants) == 2 and not re.search(r"不选|不要|排除|撤回|取消|不是|不同商品", previous):
                second = re.search(r"后者|后说|第[二2]", variant_reference["choice"])
                mentioned = [prior_variants[int(bool(second))]]
                ordinal_bound = True
        if not mentioned and product in previous_ids and not changed_variant:
            historical = self._variants_in(previous, product)
            if len(historical) == 1 and (len(previous_ids) == 1 or re.search(r"都选|都是|均为", previous)):
                mentioned = historical
        if not mentioned and chosen in self.variants[product] and not (changed_variant and not CURRENT_VARIANT.search(query)):
            mentioned = [chosen]
        residue = scope.replace(norm(self.products[product]), "").replace(norm(product), "")
        for label in self.variants[product]:
            residue = residue.replace(norm(label), "")
        residue = re.sub(rf"这(?:一|个)?版(?:本)?|该版(?:本)?|两批(?={SHARED_BATCH_PLAN})", "", residue)
        residue = MEASURED_LIQUID_BATCH.sub(lambda match: match["amount"], residue)
        residue = edition_text(residue)
        conflicting = any(re.search(r"(?:不是|不选|并非|不要)\s*" + re.escape(norm(label)), scope)
                          or any(WITHDRAWN_VARIANT.match(scope[match.end():])
                                 for match in re.finditer(re.escape(norm(label)), scope))
                          for label in mentioned)
        if (len(mentioned) != 1 or NO_SKU.search(query) or (chosen is not None and chosen not in self.variants[product])
                or (chosen and chosen != mentioned[0] and not (CORRECTION.search(query) or ordinal_bound))
                or conflicting or (EDITION.search(residue) and not ordinal_bound)):
            return self._reply("clarify_variant", "请确认具体款式或版本；各款资料独立。", product,
                               missing=["variant"])
        variant = mentioned[0]
        docs = self.groups[product, variant]
        assembly_operation = (assembly_context[1] if assembly_context
                              and assembly_context[0] == Scope(product, variant) else "")
        if SCOPE_FOLLOWUP.fullmatch(query) and previous_ids == [product] and not applies_only_under_extra_conditions(previous):
            fields = [key for key, pattern in FIELDS.items() if re.search(pattern, normalize_terms(previous))]
            if len(fields) != 1 or LIMIT_QUERY.search(previous):
                return self._reply("clarify_field", "请确认这次要核对的规格项。", product, variant, missing=["field"])
            detail = previous
        else:
            detail = scope if scope != query and self._spec_clause(scope) else query
        product_name, variant_name = norm(self.products[product]), norm(variant)
        other_support = "load_limit" in docs and load_asks_about_another_support(detail, product_name, variant_name)
        previous_setup = ""
        same_turn_load = ("load_limit" in docs and prior_inquiry
                          and prior_inquiry[:2] == (product, variant) and IMPLICIT_LOAD_COMPARISON.match(detail))
        if same_turn_load and load_asks_about_another_support(prior_inquiry[2], product_name, variant_name):
            same_turn_load = False
        if same_turn_load or USE_REFERENCE.search(detail):
            if prior_inquiry and prior_inquiry[:2] == (product, variant):
                previous_setup = prior_inquiry[2]
            elif previous_ids == [product] and self._variants_in(previous, product) == [variant]:
                previous_setup = previous
            elif is_acknowledgement(previous):
                earlier = (norm(active_customer_text(row["content"])) for row in reversed(history)
                           if row["role"] == "user")
                latest = next((item for item in earlier if item and not is_acknowledgement(item)), "")
                if self._products_in(latest) == [product] and self._variants_in(latest, product) == [variant]:
                    previous_setup = latest
        operation = f"{previous_setup}。{detail}" if previous_setup else detail
        direction = fit_direction(operation, product_name, variant_name) if "fit_limit" in docs else None
        if direction == "interior":
            detail = without_foreign_opening(detail)
        for entity in (product_name, variant_name):
            detail = detail.replace(entity, " ")
        last_bare_request = re.split(r"[。！？!?；;]+", detail.rstrip("。！？!?；;"))[-1].strip()
        # Mentioning the nameplate in a load calculation still requires the current installation.
        claimed_rating = re.search(r"(?:承重|载重|容量|宽度|时长|净重)(?:上限)?"
                                   r"(?:是不是|是否(?:是|为))(.+)$", last_bare_request)
        reads_card = (NOMINAL_READ.fullmatch(last_bare_request)
                      and not LIMIT_QUERY.search(last_bare_request)
                      and not USE_REFERENCE.search(last_bare_request)
                      and (not any(mentions_explicit_quantity(last_bare_request, units) for units in UNITS.values())
                           or claimed_rating and any(is_quantity_reply(claimed_rating[1], units) for units in UNITS.values())))
        if (reads_card
                or NOMINAL_ASK.fullmatch(last_bare_request) and NOMINAL_ANCHOR.search(last_bare_request)):
            detail = last_bare_request
            previous_setup = ""
            assembly_operation = ""
            direction = None
        answer = self._answer_field(detail, product, variant, docs, observations, direction=direction,
                                    prior_operation=previous_setup, other_support=other_support,
                                    assembly_operation=assembly_operation)
        if self.model is not None and getattr(self.model, "mode", None) == "bge-shadow":
            proposal = self.model.propose(query, product, self._candidates(docs))
            answer["shadow"] = {key: proposal.get(key)
                                for key in ("shadow_ref", "shadow_intent", "shadow_margin", "shadow_valid")}
        return answer

    def _candidates(self, docs):
        return [{"id": self._id(row), "topic": row["field"], "title": row["field_name"],
                 "text": row["text"], "product_id": row["product_id"], "product_name": row["product_name"],
                 "variant": row["variant"]} for row in docs.values()]

    def _answer_field(self, query, product, variant, docs, observations=None, *, direction=None, prior_operation="",
                      other_support=False, assembly_operation=""):
        outer_fit = direction == "exterior"
        priority = list(PRIORITY_FIELD.finditer(query))
        if (priority and not applies_only_under_extra_conditions(query[:priority[-1].start()])
                and not any(mentions_explicit_quantity(query[:priority[-1].start()], units) for units in UNITS.values())):
            query = query[priority[-1].end():]
        clauses = re.split(r"([。！？!?，,；;]+)", query)
        for index in range(0, len(clauses), 2):
            fragments = re.split(r"(?=(?:只(?:想|要|问)|就(?:想|要|告诉)))", clauses[index])
            clauses[index] = "，".join(fragment for clause in fragments if (fragment := clause.strip())
                                      and not DISMISSED.search(fragment) and not AFTER_FIELD_WITHDRAWAL.search(fragment)
                                      and not re.search(r"先不(?:查|问)|不问|先不管$", fragment))
        cleaned = "".join(clauses)
        source_query = normalize_terms(cleaned)
        operation = "。".join(dict.fromkeys(part for part in (assembly_operation, prior_operation, source_query) if part))
        if assembly_state(operation)[0]:
            return self._reply("unknown_field", "现有记录只覆盖完整商品，无法确认拆改或缺件后的规格。", product, variant)
        if "time_limit" in docs and clock_restart(operation):
            return self._uncovered_field_scope("time_limit", source_query, product, variant, operation=operation)
        query = source_query
        window = measure_scope(query)
        query, retained = project_operands(query, window=window)
        projected_source = query
        if window.name is None:
            query = window.current(query)
        start = (window.start or 0) if window.name is None else 0
        missing_current_value = still_unmeasured(source_query, retained, start) and not HYPOTHETICAL_USE.search(query)
        explicit_observation = any(fact.observed for fact in retained)
        scope_check = whole_load_scope(query) if "load_limit" in docs else query
        if UNKNOWN_FIELD.search(query) or RELATED_UNKNOWN.search(query) or has_special_scope(scope_check):
            return self._reply("unknown_field", "该款登记的资料未覆盖这个问题。", product, variant)
        if "fit_limit" in docs and not outer_fit:
            query = project_fit_edge(query, UNITS["fit_limit"])
        if SOLID_OBJECT.search(query) and PLACE_OBJECT.search(query):
            if "fit_limit" not in docs:
                return self._reply("unknown_field", "当前资料缺少放入物品所需的尺寸条件。", product, variant)
            if not measurement_values(query, UNITS["fit_limit"]):
                return self._reply("clarify_value", "请提供要放入物品的尺寸及单位。", product, variant,
                                   missing=["measurement"])
        recognized = [key for key, pattern in FIELDS.items() if re.search(pattern, query)]
        if not recognized and SHORT_WEIGHT.fullmatch(QUICK_SUBJECT.sub("", query)):
            recognized = ["net_weight"]
        fit_check = "fit_limit" in docs and (FIT_LIMIT_REQUEST.search(source_query) or
                                             INNER_CLAIM.search(source_query) and FIT_QUESTION.search(source_query))
        limit_check = LIMIT_QUERY.search(source_query) or fit_check
        request = comparison_request(source_query, query, docs)
        if request:
            if not request.field:
                return self._reply("unknown_field", "需要先明确本次使用方式以及对应的规格。", product, variant)
            recognized = [request.field]
            limit_check = True
        if not limit_check and USE_DECISION_END.search(source_query):
            limit_check = any(key in docs and LIMIT_RELATION[key].search(operation)
                              and mentions_explicit_quantity(source_query, units) for key, units in UNITS.items())
        measurements, grouped_fields = {}, set()
        omitted_members = {}
        if limit_check:
            corrected = VALUE_CORRECTION.split(query)[-1]
            corrected = REPORTED_LIMIT.sub("", corrected)
            for key, units in UNITS.items():
                if mentions_explicit_quantity(corrected, units):
                    measurements[key] = quantities_for_limit(corrected, units)
            if request and request.field == "time_limit":
                staged, duration = timed_stages(source_query, projected_source)
                if staged:
                    measurements["time_limit"] = duration
            if request and request.field == "fit_limit":
                selected_insert, width = inserted_width(source_query, projected_source)
                if selected_insert:
                    measurements["fit_limit"] = width
            for key in ("fill_limit", "load_limit"):
                if key in docs and (LIMIT_RELATION[key].search(source_query) or request and request.field == key):
                    collective = bool(request and request.field == key and request.collective)
                    members = None if window.switched else member_total(source_query, projected_source, key, collective=collective)
                    if members is not None:
                        grouped_fields.add(key)
                        measurements[key] = members.amount
                        omitted_members[key] = members.omitted_spans
                        continue
                    explicit, amount = aggregate_quantity(query, UNITS[key], collective=collective)
                    if explicit:
                        grouped_fields.add(key)
                        measurements[key] = amount
            if not measurements and prior_operation and not assembly_operation and not missing_current_value:
                inherited = operands_only(normalize_terms(prior_operation))
                if direction == "interior":
                    inherited = without_foreign_opening(inherited)
                inherited = REPORTED_LIMIT.sub("", inherited)
                for key, units in UNITS.items():
                    if mentions_explicit_quantity(inherited, units):
                        measurements[key] = quantities_for_limit(inherited, units)
        choices = recognized or [key for key in measurements if key in docs]
        if limit_check and other_support and "load_limit" in choices:
            return self._reply("unknown_field", "这款商品的承重资料无法用来判断承托它的其他物体是否合适。",
                               product, variant)
        if outer_fit and (not choices or choices == ["fit_limit"]):
            return self._reply("unknown_field", "现有记录只给出能放入这款商品的物品宽度。请提供本款外尺寸后再核对。",
                               product, variant)
        if limit_check and not measurements and (window.switched or VALUE_CORRECTION.search(query)
                or missing_current_value or re.search(r"忘了.{0,4}(?:多重|多宽)", query)):
            return self._reply("clarify_value", "请补充实际要核对的数值和单位。", product, variant,
                               missing=["measurement"])
        if limit_check and not measurements and not choices:
            related = [key for key in docs if key in LIMIT_RELATION and LIMIT_RELATION[key].search(operation)]
            if len(related) == 1 and (
                    RECORDING_MEASURE.search(source_query) or re.search(r"量得|测得|称得|读数|量筒|量杯", source_query)):
                field = related[0]
                if not self._uncovered_field_scope(field, query, product, variant, outer_fit=outer_fit,
                                                   operation=operation):
                    return self._reply("clarify_value", "请提供实际需要比较的数值和单位。", product, variant,
                                       missing=["measurement"])
        strategy = "rules"
        if (len(choices) > 1 and not measurements
                and re.search(r"和|以及|另外|也想|分别|顺便|再问|，|[；;]", query)
                and all(key in docs for key in choices)):
            parts = [self._uncovered_field_scope(key, query, product, variant, outer_fit=outer_fit, operation=operation)
                     or self._document_answer(docs[key])
                     for key in choices]
            citations = [citation for item in parts for citation in item["citations"]]
            text = "\n".join(item["text"] for item in parts)
            decision = "multi_fact" if all(part["action"] == "answer" for part in parts) else "multi_scope"
            result = self._reply(decision, text, product, variant, evidence=citations)
            result["parts"] = parts
            return result
        if len(choices) > 1:
            return self._reply("clarify_field", "请确认要核对的规格项，或把问题分开。", product, variant,
                               missing=["field"])
        if not choices and self.model is not None and getattr(self.model, "mode", None) != "bge-shadow":
            proposal = self.model.propose(cleaned, product, self._candidates(docs))
            strategy = "learned"
            for key, row in docs.items():
                if (proposal.get("action") == "answer" and proposal.get("intent") == key
                        and re.search(SEMANTIC_CUES[key], query)
                        and proposal.get("ref") == self._id(row)):
                    choices = [key]
                    break
        if not choices or choices[0] not in docs:
            return self._reply("unknown_field", "该款登记的资料未覆盖这个问题。", product, variant,
                               strategy=strategy)
        field = choices[0]
        doc = docs[field]
        if unsupported := self._uncovered_field_scope(field, query, product, variant, strategy,
                                                        comparison=bool(limit_check and measurements), outer_fit=outer_fit,
                                                        operation=operation, directed=bool(request and request.field == field)):
            return unsupported
        if request and field not in request.observed_dimensions:
            return self._reply("clarify_value", "请提供这次实际使用对象的数值和对应单位。", product, variant,
                               missing=["measurement"], strategy=strategy)
        # A type-incompatible measurement never authorizes a compatibility claim.
        if limit_check and measurements:
            quantity = measurements.get(field)
            if missing_current_value and omitted_members.get(field):
                scoped_source = list(source_query)
                for left, right in omitted_members[field]:
                    scoped_source[left:right] = " " * (right - left)
                missing_current_value = still_unmeasured("".join(scoped_source), retained, start)
            if delta := DELTA_SIGN.search(query):
                units = UNITS.get(field)
                if units:
                    if total := changed_total(query, units):
                        quantity = total
                    elif field in grouped_fields and any(change["remove"] for change in DELTA_SIGN.finditer(query)):
                        quantity = None
                    elif field not in grouped_fields and not mentions_explicit_quantity(query[:delta.start()], units):
                        quantity = None
            if (quantity is None or missing_current_value
                    or not explicit_observation and re.search(r"之前|上个月", query)
                    or re.search(r"我爸|他.{0,5}重|我哥|另一个人|小孩|未知.{0,5}(?:重|宽)", query)):
                return self._reply("clarify_value", "请确认要比较的同一对象的数值和单位。", product, variant,
                                   missing=["measurement"], strategy=strategy)
            reply = self._limit_reply(doc, quantity, strategy)
            if observations is not None and reply["decision"] == "check_limit":
                observations.setdefault((Scope(product, variant), field), []).append(quantity)
            return reply
        if limit_check and field in UNITS and not measurements and (NEEDS_COMPARISON.search(query) or re.search(
                r"\d|(?:量|测|称)(?:过|了|到|出)|(?:对象|东西|手上).{0,8}(?:多重|多宽|多少)|这样|这个数|这个量", source_query)):
            return self._reply("clarify_value", "请提供想比较的数值和对应单位。", product, variant,
                               missing=["measurement"], strategy=strategy)
        return self._document_answer(doc, strategy)

    def _uncovered_field_scope(self, field, query, product, variant, strategy="rules", comparison=False, *,
                               outer_fit=None, operation=None, directed=False):
        if reason := unsupported_reason(field, query, norm(self.products[product]), comparison,
                                        outer_fit=outer_fit, operation=operation, directed=directed):
            return self._reply("unknown_field", reason, product, variant, strategy=strategy)
        conditions = assembly_condition_context(operation if operation is not None else query)
        if field == "load_limit":
            conditions = load_condition_context(conditions)
        if applies_only_under_extra_conditions(conditions):
            return self._reply("unknown_field", "现有规格未说明该使用条件，无法据此确认。", product, variant,
                               strategy=strategy)
        return None

    def _limit_reply(self, doc, quantity, strategy="rules"):
        product, variant, field = doc["product_id"], doc["variant"], doc["field"]
        threshold = Fraction(str(doc["value"])) * Fraction(str(UNITS[field][doc["unit"]]))
        value = quantity.within(threshold)
        if value is None:
            return self._reply("clarify_value", "你给出的区间跨过了这款的规格上限，请确认实际数值及单位。",
                               product, variant, missing=["measurement"], strategy=strategy)
        scope_text = "所含数值均" if quantity.kind != "point" else ""
        text = doc["text"] + f"比较结果，{quantity.label}{scope_text}{'没有超过' if value else '超过'}该项在册上限。"
        citation = self.evidence(self._id(doc), self.version)
        return self._reply("check_limit", text, product, variant, field, value, "", [citation], strategy=strategy)

    def _document_answer(self, doc, strategy="rules"):
        citation = self.evidence(self._id(doc), self.version)
        return self._reply("fact", doc["text"], doc["product_id"], doc["variant"], doc["field"],
                           doc["value"], doc["unit"], [citation], strategy=strategy)

    @staticmethod
    def _reply(decision, text, product=None, variant=None, field=None, value=None, unit="", evidence=None,
               missing=None, strategy="rules"):
        action = "clarify" if decision.startswith("clarify") else "uncovered" if decision == "unknown_field" else "answer"
        return {"topic": "specification", "action": action, "decision": decision, "text": text,
                "facts": {"knowledge_product_id": product, "knowledge_variant": variant, "field": field,
                          "answer_value": value, "answer_unit": unit},
                "citations": evidence or [], "missing": missing or [], "strategy": strategy}
