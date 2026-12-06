"""Coursework catalogue and dialogue adapter for the stable v169 storefront."""

from functools import lru_cache
from pathlib import Path
import re
from typing import NamedTuple
from unicodedata import normalize

from anchor_ranker import mode as reference_mode, question_span, resolve as resolve_reference, review_choices, scope_break
from boundary_intent import CORRECTED_REFERENCE, FILLER, FOLLOWUP, POLITE_CLAUSE, corrected_request, current_correction, intent, strip_turn
from boundary_model import promote
from compat_intent import RELATION, advise as compatibility_advice, eligible as compatibility_eligible
from consultation_topics import background_message, known_field, requested_topics
from fit_route import NO_MEASURE, PATH_OR_LOAD, advise as fit_advice, old_rule as fit_rule
from pack_intent import advise as pack_advice, fits_published_sale_unit
from field_policy import choose_field_from_turns, measurement_pair, measurement_scope, part_quantities
from request_safety import safety_reason
from service_intent import PARCEL as SHIPMENT_FRAME, TRACK as SHIPMENT_TRACKING, classify_service_intent
from receipt_observation import receipt_observation, variant_incident, variant_proposal, reported_variant_difference, specification_explanation
from receipt_observation import measured_receipt, LOST_TAG, OWN_CHOICE, variant_eligible
from receipt_progress import receipt_progress, receipt_withdrawal
from catalogue_measure_answer import missing_information, scoped_quantity
from retail_document_scope import (
    RETAIL_HEIGHT_FIELDS, exact_reference, missing_lighting_detail, retail_food_form_question,
    scoped_retail_field, unavailable_topic, writing_unavailable,
)
from retail_restatement import restated_reply, undocumented_test_followup

from source_intent import NAME as SOURCE_TITLE, action as source_action
from garment_guidance import consult as garment_guidance
from home_guidance import consult as home_guidance
from retail_fixture_facts import advise as retail_fixture_advice
from bottle_guidance import consult as bottle_guidance
from infant_fit import consult as infant_fit
from pendant_guidance import consult as pendant_guidance
from wall_light_guidance import consult as wall_light_guidance
from peripheral_guidance import consult as peripheral_guidance
from bundle_consult import COUNT as BUNDLE_COUNT, NUMBER, PACKS as BUNDLE_PACKS, bundle_reply, number
from retail_box_count import consult as retail_box_count
from travel_consult import boundary as travel_boundary, evidence_query as travel_evidence_query, qualify as travel_qualify, with_travel_evidence
from art_consult import advise as art_advice, qualify as art_qualify, with_art_evidence
from writing_consult import advise as writing_advice, with_writing_evidence
from stationery_followup import next_count, pending_count
import shopper_quote
import shopper_budget
import stock_options
import net_measure_price
import drink_preparation
import preparation_ranking
from quote_pack_scope import average_price_clause, drink_pack_answer


MANUFACTURER_CODE_ASK = re.compile(
    r"^(?:(?:你好[，, ]*)?(?:请问|麻烦(?:你)?|我(?:想|要))?(?:帮我)?(?:查|核对|核实|确认|找)(?:一下|下)?[，, ]*"
    r"|(?:请问|请告诉我|想知道|我想知道)[，, ]*)"
)
MANUFACTURER_CODE_SUBJECT = (
    r"(?:这(?:个|款|件|双|只|套)?(?:所选)?(?:规格|选项|商品|型号)?|当前(?:所选)?(?:规格|商品)?)?(?:的|在)?"
    r"(?:(?:品牌(?:方)?|厂家|厂商|制造商|原厂)(?:那边|给出|标注)?(?:的)?(?:商品)?(?:货号|编号|料号)|货号)"
)
MANUFACTURER_CODE_FIELD = re.compile(MANUFACTURER_CODE_SUBJECT +
    r"(?:是|为|叫)?(?:什么|多少|哪个|哪一个|怎么查|在哪(?:里)?看)?(?:呢|吗|呀|啊|么)?[？?。！! ]*")
MANUFACTURER_CODE_CHECK = re.compile(
    r"(?:我(?:手上|手里|这边|看到)(?:的)?)?" + MANUFACTURER_CODE_SUBJECT +
    r"\s*(?:是不是|是|为|写的(?:是)?|标的(?:是)?)?\s*[:：]?\s*"
    r"(?P<code>[A-Za-z0-9][A-Za-z0-9._+/#-]*(?: +[A-Za-z0-9][A-Za-z0-9._+/#-]*)*)"
    r"\s*[,，]?\s*(?:(?:跟|和)(?:当前规格|这(?:个规格|款|件))(?:的)?(?:一致|一样|相同)|对不对|对|正确)?(?:吗|么|吧)?[?？。！! ]*")

HERE=Path(__file__).resolve().parent
LENGTH=re.compile(r"([0-9]+(?:\.[0-9]+)?)(mm|cm|m)")
COUNT=re.compile(r"([0-9]+)([个件套袋盒片支组页位张根枚条颗只筒包册])")
PRIVATE=re.compile(r"退款|退货|我的订单|实收|到手的|刚收到|签收|实付|售后")
CHANGE_SCOPE=re.compile(r"(?:型号|货号|修订|版本|工况)\s*(?:改为|改成|换成|切换到)|"
                        r"(?:换(?:另)?(?:个|一(?:个|款|种))|切换)(?:商品|型号|工况)|"
                        r"(?:按|用|查)(?:旧版|新版|旧修订|新修订)")
KEEP_SCOPE=re.compile(r"(?:仍|还是|继续|就)按当前(?:商品|工况|型号|版本)")
SOURCE_ONLY=re.compile(r"(?:只用|仅用|改用)《[^《》]+》|核对全部适用来源")
FIELD_SOURCE_FOLLOWUP=re.compile(
    r"(?:请问)?(?:那(?:么)?)?(?:(?:这个|这项|这条|这个结论|刚才(?:的)?)(?:信息|资料|说明|说法|数据|规格)?(?:的)?)?"
    r"(?:有(?:没有)?(?:原文|出处|来源)|(?:原文|出处|来源)(?:是?(?:在哪(?:里|儿)?|哪(?:里|儿)|什么))?|"
    r"(?:是)?(?:(?:写在|来自|出自)哪(?:里|儿)|(?:从|在)?哪(?:里|儿)(?:写的|写了|有写|看到的)|根据什么(?:说的|写的)?))"
    r"(?:呢|呀|啊|吗)?"
)
APPAREL_CATEGORIES = {"服饰","男装衬衫","男装外套","宠物服饰","儿童运动鞋"}
APPAREL_FIT_REQUEST = re.compile(
    r"国内.{0,12}(?:穿|码|号).{0,18}(?:换|选|对应)|"
    r"(?:身高|胸围|腰围|脚长|体重|臂长|肩宽|\d+\s*(?:cm|厘米|公分|公斤|千克|斤))"
    r".{0,26}(?:合身|不卡|卡脖子|适合|买哪个|买多大|选|尺码)|"
    r"(?:实测|实际量).{0,12}(?:多宽|多长|(?:几|多少)(?:厘米|公分|毫米))"
)
APPAREL_FIT_EVIDENCE = re.compile(r"尺码表|换算表|成衣实测|成衣胸围|适用身高|适用胸围|适用脚长|袖长|肩宽|腰围")
APPAREL_SIZE_CONTEXT = re.compile(r"当前|现在|已经点中|选中|我点的|我选的|这双|这件")
APPAREL_SIZE_LABEL = re.compile(r"字号|尺码|字母码|鞋号|这个号")
APPAREL_UNAMBIGUOUS_SIZE_LABEL = re.compile(r"字号|字母码|鞋号")
APPAREL_SIZE_ADVICE = re.compile(r"合身|适合|怎么选|选哪个|买哪个|该选|换算|对应|胸围|腰围|身高|脚长|内长|厘米|公分|品牌货号|款号")
APPAREL_MATERIAL = re.compile(r"纤维|成分|(?:拿|用).{0,6}(?:棉|麻|毛|丝).{0,8}织|(?:哪种|什么)(?:棉|麻|毛|纤维)")
APPAREL_MATERIAL_PROPERTY = re.compile(r"洗|烘|缩水|起球|过敏|褪色|掉色|透气|防水")
PAUSE_ONLY=re.compile(r"(?:我)?(?:暂时)?(?:先)?(?:不麻烦(?:你|您)?了|不用查了|不问了|"
                      r"(?:不是(?:想|要)|不想|不用|不必|别)(?:再)?(?:问|查|核对|量)[^，,；;]+了)")
UNKNOWN_VERSION=re.compile(r"(?:没有|没找到|没看到|不知道|不记得|没看清).{0,8}(?:型号|版本|铭牌)")
BATCH_CONNECTOR=r"(?:我?还想知道|我?还想问|另外|还有(?!库存|现货|货(?:吗|呢|呀|[？?。，,]|$))|顺便(?:问一下)?|再问(?:一下)?|另问(?:一下)?|顺带问)"
QUESTION_BREAK=re.compile(r"[？?；;]+|[，,]\s*"+BATCH_CONNECTOR+r"\s*[：:]?")
LOOSE_QUESTION_BREAK=re.compile(r"[，,]+\s*|"+BATCH_CONNECTOR+r"\s*[：:]?")
QUESTION_CUE=re.compile(r"吗|呢|什么|啥|哪|几|多少|多[长宽深高重厚远大久]|怎么|怎样|会不会|有没有|能不能|是不是|"
                        r"要不要|用不用|需不需要|支不支持|可不可以|是否|还是|能否|如何|查一下")
DIRECTORY_CHOICE=re.compile(r"只列|自己(?:选|看|核对)|(?:别|不(?:用|要|想)).{0,8}推荐")
QUESTION_PREFIX=re.compile(r"^"+BATCH_CONNECTOR+r"[，,：:\s]+")
DEFERRED_QUESTION=re.compile(r"^(?:先)?(?:不用|不必|别|不要|不是|不想|不)(?:再)?(?:说|查|问|提|考虑|看)")
ALTERNATIVE_PREFIX=re.compile(r"^(?:还是|或者|或是)")
FIELD_LIST_INTRO=re.compile(r"^(?:麻烦(?:帮我)?(?:查一下)?|请(?:帮我)?(?:查一下)?|我?想(?:知道|了解|问|核对)|问一下)\s*")
FIELD_LIST_END=re.compile(r"(?:分别|各自|都)?(?:是(?:多少|什么|啥)|有(?:多少|哪些)|怎么量|怎么写|多少|什么|"
                          r"(?:想|要|需要)(?:知道|了解|核对))$")
STORE_LOGISTICS=re.compile(r"运费|邮费|优惠券|包邮|发货|配送|快递|到货|送到|送达|开(?:具)?发票")
BUYING_STOCK=re.compile(r"现货|库存|有货|无货|没货|缺货|还剩(?:几|多少|有).{0,3}(?:件|个|盒|袋|套)|"
                        r"(?:买|订)(?:得到|得了)|还能下单")
AVAILABLE_QUANTITY=re.compile(
    r"(?:先)?(?:请问|问(?:一)?下|想问(?:一)?下)?(?:我)?"
    r"(?:(?:这(?:个|款|件|种|双|袋|盒)|当前)(?:规格|商品|颜色|尺码)?)?"
    r"(?:现在|目前)?(?:还)?(?:能|可以)(?:买|订|下单)(?:到)?"
    r"(?:多少|几)(?:件|个|盒|袋|套|瓶|包|双|份|本|支)(?:呢|呀|啊|吗)?")
BUYING_PRICE=re.compile(r"多少钱|什么价|售价|单价|标价|价格|总价|商品小计|卖多少(?:元|块)|几块钱|几元钱|报(?:个|一下|下)?价")
BUYING_DELIVERY=re.compile(r"运费|邮费|包邮|配送费|快递费|"
                           r"(?:多久|几天|何时|哪天|什么时候|啥时候).{0,12}(?:能|可以)(?:发|寄)"
                           r"(?:呀|啊|呢|吗)?(?=$|[\s，,。！？!?；;])|"
                           r"(?:多久|几天|什么时候|哪天).{0,12}(?:发货|送到|送达|到货|寄出)|"
                           r"(?:发货|配送|到货|送到|送达|寄到|寄过来).{0,12}(?:多久|几天|什么时候|哪天|时效)")
DISPATCH_ORIGIN=re.compile(
    r"发货地(?:址|点)?|寄出地|始发仓|发货仓|产地直发|"
    r"(?:哪儿|哪里|哪座城市|哪个(?:城市|地方))\s*(?:给我)?(?:发货|发出|寄出|发过来|寄过来|寄给我)|"
    r"从(?:哪儿|哪里|哪个地方)(?:发|寄)(?:的)?(?=[呢呀啊吗？?，,。；;\s]|$)|"
    r"哪(?:一)?个仓(?:库)?(?:给我|负责|会|来)?(?:发|寄|出货)|(?:发货|寄出)(?:的)?(?:城市|仓库|地点)(?:是|在)?哪")
GROWING_PLACE=re.compile(
    r"(?:哪儿|哪里|哪个(?:地方|产区)|什么地方)(?:生长|长出来|长|种植|栽种|种出来|种|采收)的|"
    r"(?:种植|栽种|生长)(?:的地方)?在(?:哪儿|哪里|什么地方|哪个地区)")
ORIGIN_DOCUMENT=re.compile(r"(?:原?产地|产区)(?:的)?(?:证明(?:书|文件)?|证书|认证)")
INGREDIENT_SOURCE=re.compile(r"(?:原料|配料|(?:里(?:面|头)?的|用的|使用的|加的)(?:花椒|辣椒|蒜|豆|香料|油))"
                             r"[^，,。；;？！?]{0,14}(?:原?产地|产区|来自哪|"+GROWING_PLACE.pattern+r")")
ORIGIN_AND_DISPATCH=re.compile(
    r"(?:原?产地|产区)(?:和|与|跟|、)(?:发货地|寄出地|发货仓)|"
    r"(?:发货地|寄出地|发货仓)(?:和|与|跟|、)(?:原?产地|产区)|产地直发")
GROWER_PREFERENCE=re.compile(r"(?:想(?:找|买|挑|选)|只(?:想买|买|要)|偏好).{1,16}(?:种植|种|长|采收|出产)的[，,。；;]")
PLACE_REFERENCE=re.compile(r"(?:这(?:包|袋|款|种|个))?(?:也)?(?:是|是不是|来自|算)(?:从)?(?:那里|那儿|那边|当地)(?:产|种|长)?的?(?:吗|么|呢)?$")
BUYING_INVOICE=re.compile(r"发票|开票|增值税(?:专票|普票)|电子票据")
BUYING_PROMOTION=re.compile(r"优惠券|优惠码|满减|折扣|券后|打折|优惠价|(?:有|领|用|能享).{0,3}优惠|"
                            r"(?:减|省)[零一二两三四五六七八九十百\d]+(?:块钱?|元)|便宜(?:多少|几(?:块|元))")
BUYING_PAYMENT=re.compile(r"支付宝|微信(?:支付|付款)|花呗|云闪付|货到付款|"
                          r"(?:付款|支付)(?:方式|渠道|选项)|(?:能|可以|支持).{0,8}(?:刷卡|银行卡付款)|"
                          r"(?:什么|哪些|哪几种|哪种)(?:方式|途径|渠道|方法|工具)?(?:来|进行)?(?:付款|付钱|付账|支付|结账)|"
                          r"(?:怎么|怎样|如何)(?:来|去)?(?:付款|付钱|付账|支付|结账(?:付款|支付)?)|"
                          r"(?:结账|结算)(?:时|的时候)?(?:能用|可以用|支持)(?:什么|哪些|哪种)|"
                          r"(?:能用|可以用|支持)(?:微信|银行卡|信用卡)(?:付|结账|吗|么)")
PAYMENT_HISTORY=re.compile(r"(?:这(?:笔|个)?(?:订单|单)|我的订单|之前的订单|上次的订单|刚才的订单)"
                           r"[^，,。；;？！?]{0,16}(?:(?:有没有|是否|是不是)(?:已经)?付(?:款|钱)|"
                           r"(?:付款|支付|扣款)(?:成功)?了?(?:吗|没|么)|(?:付款|支付|扣款)(?:状态|记录)|"
                           r"(?:用|通过)(?:什么|哪种|哪个)(?:方式|渠道)?(?:付款|支付|付)的)|"
                           r"(?:我|这单)(?:已经|刚才|刚刚)(?:付(?:过|了)款|付过钱|付款了)"
                           r"[^，,。；;？！?]{0,12}(?:查|记录|成功|到账|状态)")
SKIP_PAYMENT=re.compile(r"(?:不(?:是|想|必|用|要)|别|先不)(?:在|再|想|来)?(?:问|查|看|考虑|核对)")
BUYING_OTHER_SCOPE=re.compile(r"(?:另一|其他|其它|别的|不同|换成).{0,6}(?:规格|款|颜色|色|尺码|码|型号|版本)")
BUYING_NEGATION=re.compile(r"(?:不(?:用|要|想)|(?<!分)别|先不)(?:看|问|查|算|核对|告诉我|\s)*$")
BUYING_SCOPE_SET=re.compile(r"(?:两|几|多)(?:个|种|款)(?:规格|版本|颜色|尺码)|(?:这|那)(?:两种|两款)|"
                            r"这些规格|都(?:还)?(?:有货|没货|没有货|有没有货)")
BUYING_PAIR_CUE=re.compile(r"各(?:自|是)|分别")
NUMERIC_SIZE_MENTION=(r"(?<![\d.])[0-9]{1,3}(?:\.[0-9]{1,2})?\s*码|"
                      r"(?:尺码|鞋码)\s*[0-9]{1,3}(?:\.[0-9]{1,2})?(?![\d.])")
LETTER_SIZE_VALUE=re.compile(r"x{0,3}s|m|x{0,4}l|[2-7]xl")
CURRENT_OFFER_COLOUR=re.compile(r"(?:按|用)(?:(?:当前|已选|所选)|我?(?:现在|当前|刚才)?"
                                 r"(?:选中|选择|选|点中|挑)的?(?:这个|这一种)?)颜色")
OFFER_COLOUR_QUALIFIER=re.compile(r"(?:就|请|先)?(?:不要|不用|别)?"
                                  +CURRENT_OFFER_COLOUR.pattern+r"(?:就行|即可|吧|来算)?")
SIZE_PAIR_WORDS=re.compile(r"这(?:一个|两个|个)?(?:尺码|规格)|同一?颜色|同色|分别|各自|"
                           r"多少钱|多少|什么价|价格|售价|单价|库存|现货|有没有货|有货|缺货|没货|"
                           r"都|各|还|也|的|是|吗|么|呢|呀|啊|[\s？！?。]")
OFFER_SEPARATOR=re.compile(r"和|跟|与|以及|、|\bvs\.?\b")
OFFER_DENIAL=re.compile(r"不要|不是|不问|排除|别查|别选")
OPTION_EXCLUSION=re.compile(r"(?:不是|不选|排除|不要|别用|别选)\s*$")
ORDER_LINE_STOCK=re.compile(r"(?:订单|这单|那单)(?:里(?:面)?|中|内|上)(?:的)?")
COLOUR_QUERY_WORDS=re.compile(r"颜色|(?:同|各|哪种|几种|这种|这款|这个|当前|已选|原来|其它|其他|别的|什么|配|撞|掉|褪|变|染|上)色"
                              r"|麻烦|请问|帮我|我想|请|我要|想要|想买|要买|想查|想问|看看|要|查|问|找|选|买|换成|"
                              r"有没有|没有|有|现在|还有|是否|这款|这个|这件|那款|同款|尺码|码|现货|库存|的|和|与|跟")
NAMED_STOCK_COLOUR=re.compile(r"[\u4e00-\u9fff]{1,12}色(?=款|那|还|可|能|没|无货|缺货|断货|卖完|售罄|[0-9xsml]|[，,、。？！?\s]|$)"
                              r"|(?<![a-z])(?:red|blue|green|pink|black|white|purple|yellow|orange|brown|gr[ae]y)(?![a-z])")
SHORT_STOCK_COLOUR=re.compile(r"(?:深|浅|亮|暗|正|奶|藏|海军|雾霾|宝|酒|米|乳|墨)?[红橙黄绿青蓝紫粉黑白灰棕褐]")
CAFFEINE_AMOUNT=re.compile(r"咖啡因.{0,10}(?:毫克|mg|具体(?:数值|含量)|含量是多少|含量有多少)|"
                           r"(?:毫克|mg|多少|几克).{0,6}咖啡因",re.I)
SOCK_HEIGHT_AMOUNT=re.compile(r"实际长度|具体(?:长度|数值)|(?:多少|几)(?:厘|毫)米|"
                              r"(?:多少|几)公分|(?:多少|几)英寸|(?:多少|几)\s*(?:cm|mm)\b",re.I)
FIBER_FRACTION=re.compile(r"占比|占.{0,3}几成|百分[之比]|[%％]|(?:羊毛|纤维|尼龙|棉|成分).{0,6}(?:比例|配比|含量(?:多少|有多少|是多少))")
PHOTO_REFERENCE=re.compile(r"图(?:里|上|中|片|册)|照片|宣传照|陈列照|展示照|画面|海报|(?:主|首|封面|配|场景)图")
PHOTO_PRICE_INCLUSION=re.compile(r"(?:含在|包含在|包括在|算在)[^，,。；;？！?]{0,7}(?:价(?:格|钱)|标价)|"
                                 r"(?:价格|标价)(?:里|内|中)?(?:还|也)?(?:包括|包含|包不包|含不含|含)")
PHOTO_PACKAGE_REQUEST=re.compile(
    r"随(?:单|货|包裹|这件商品)|(?:一起|一并|一块|顺带|随件).{0,4}(?:寄|发|送|附)|"
    r"(?:附送|赠送|附赠|附带|搭送|送不送)|(?:包装|包裹|盒)(?:里|内|中).{0,8}(?:有|含|包括)|"
    r"(?:算|是不是|是否是|属于|作为).{0,4}赠品|(?:套装|套餐).{0,6}(?:包括|内含|带|含有|包含)|"
    r"(?:含在|包含在|包括在).{0,5}(?:套装|套餐|包装)|"
    r"(?:拍下|下单|买下|发货|到手).{0,6}(?:也带|会带|就带|带上|包含)"
    + "|" + PHOTO_PRICE_INCLUSION.pattern
)
PACKAGE_CONTENTS=re.compile(r"包装(?:清单|内容|内含)|盒内(?:清单|内容)|(?:配件|附件)清单|随附配件|随机附件|"
                            r"套装(?:清单|内容|包含)|供货范围")
JAR_WEIGHT=re.compile(r"净(?:重|含量)|(?:多重|多少(?:克|斤|盎司)|几(?:克|斤|盎司)|重量|有多沉)|"
                      r"(?:一|单|每)(?:瓶|罐)(?:装|有|是)多少")
JAR_COUNT=re.compile(r"(?:多少|几)(?:小|大)?(?:罐|瓶)|(?:瓶|罐)数")
TEA_BAG_COUNT=re.compile(r"(?:多少|几)(?:个|只)?(?:独立|单独)?(?:小[包袋]|茶包|袋泡|[包袋](?:茶)?(?=[？?。，,呢呀啊]|$))|"
                         r"(?:小[袋包]|茶包)(?:的)?(?:总数|数量|个数)|"
                         r"(?:小[袋包]|茶包).{0,8}(?:加起来|合起来|合计|总共|一共).{0,5}(?:多少|几[包袋个])")
TEA_CUP_YIELD=re.compile(r"(?:冲|泡|喝|做)(?:出|成|到|上|满|够|多少|几|\s|[零一二两三四五六七八九十百\d]){0,8}(?:杯|壶)|"
                         r"(?:包数|茶包数).{0,10}(?:杯数|几杯)|(?:杯数|几人份).{0,8}(?:怎么算|是多少|能泡)")
SAUCE_TASTE=re.compile(r"(?:入口|吃起来|尝起来)(?:大概|大致|会|是)?(?:什么(?:味道|感觉)|啥味|怎么样)|"
                       r"(?:什么|啥)(?:口味|味道)|(?:口味|味道)(?:如何|怎么样|偏甜还是偏咸)")
PACKED_WEIGHT=re.compile(r"毛重|快递(?:包裹|盒|箱).*重|(?:快递|运费|物流|发货|寄件)(?:计费)?重量|"
                         r"(?:算上|连同|带上|连|含|加上)(?:瓶子|罐子|包装|纸箱|箱子|玻璃瓶|外箱)")
NUTRIENT_QUANTITY=re.compile(r"(?:糖|钠|盐|脂肪|蛋白质|碳水|热量|卡路里|辣椒素).{0,12}(?:含量|多少|几克|几毫克)|"
                             r"(?:多少|几)(?:克|毫克).{0,4}(?:糖|钠|盐|脂肪|蛋白质|碳水|辣椒素)")
ALTERNATE_FASTENER=r"(?:双面胶|无痕(?:贴|胶)|免钉(?:胶|贴)|胶带|背胶|吸盘|磁(?:吸|铁))"
MOUNTING_VARIATION=re.compile(
    r"(?:改(?:成|为|用)|换(?:成|用)|另用|自己用|只用|单独用|(?:如果|假如|要是|打算|想)用|"
    r"用(?:[0-9]+|[一二两三四五六七八九十]+)(?:条|张|颗|根|枚))"
    r".{0,8}(?:"+ALTERNATE_FASTENER+r"|螺[丝钉]|膨胀螺栓)|"
    r"(?:不打孔|不(?:打算|想)钻孔|不(?:安装|装|上|用|拧)螺[丝钉]).{0,16}(?:粘|黏|贴|吸)|"
    r"不(?:安装|装|上|用|拧)(?:原配|自带|原厂)的?螺[丝钉]|"
    r"(?:拿|靠|我用)\s*"+ALTERNATE_FASTENER+r"[^，,。？！!?]{0,10}(?:固定|安装|粘|黏|贴(?:墙|在|到)|吸住)"
)
MOUNTING_LOAD=re.compile(
    r"承重|载重|负重|载荷|(?:几|多少)\s*(?:斤|磅|公斤|千克|kg)|"
    r"(?:挂|扛|撑|承|吊|放|顶)[^。？！?]{0,12}(?:多重|多少重量|原来那么重|一样重|这么重)|"
    r"(?:挂|扛|撑|承受|吊|顶)(?:得住|得起|起来|了|住|起|上)?\s*"
    r"(?:[0-9]+(?:\.[0-9]+)?|[零一二两三四五六七八九十百半]+)\s*(?:斤|磅|公斤|千克|kg)", re.I
)
MATERIAL_NOUN=r"(?:材质|材料|面料|用料)"
MATERIAL_NAME=r"(?:再生塑料|塑料|木头|木材|实木|竹子|不锈钢|金属|铝合金|玻璃|陶瓷|硅胶|橡胶|真皮|人造革|皮革|尼龙|涤纶|纯棉)"
MATERIAL_REQUEST=re.compile(
    r"^\s*(?:(?:这个|这款|商品|产品)(?:的)?)?"+MATERIAL_NOUN+r"[吗呢。！？!?\s]*$|"
    r"(?:什么|啥|哪(?:一)?种)"+MATERIAL_NOUN+r"(?:.{0,5}(?:做|制|织)|[吗呢。！？!?\s]*$)|"
    +MATERIAL_NOUN+r".{0,5}(?:是什么|什么材质|哪(?:一)?种|啥)|"
    +MATERIAL_NOUN+r"\s*(?:(?:品牌(?:方)?(?:页|资料)?|说明书|商品页|标签)(?:上)?\s*)?"
    r"(?:有(?:没有)?|没|是否|怎么)?(?:写(?:了|明)?|标(?:了|注|明|示)?|说(?:了|明)?|列(?:出|明)|注明|公布)"
    r"(?:的)?(?:是)?(?:什么|啥|哪种|吗|么|没|呢)?[。！？!?\s]*$|"
    r"(?:什么|啥)(?:东西|材料|料)?(?:做|制|织)(?:出来|成|作)?的?[吗么呢呀啊。！？!?\s]*$|"
    r"(?:什么|啥|哪种)料(?:子)?(?:的)?[呢呀啊。！？!?\s]*$|"
    r"(?:用的|用|是)"+MATERIAL_NAME+r"(?:做的|制的|的)?[，,\s]*还是(?:用的|用|是)?"+MATERIAL_NAME+
    r"(?:做的|制的|的)?[呢呀啊。！？!?\s]*$"
)
MATERIAL_COMPONENTS=(
    (r"提手|把手|手柄|拎手",{"皮革提手","提手材质","手柄材质"}),
    (r"筐身|篮身|盒体|桶身|主体",{"主体材质","标示主体材质"}),
    (r"外壳|机壳|壳体",{"外壳材质","壳体材质"}),
    (r"内衬|内里|里衬|里布|面料内侧|贴身那一?面|(?:里[头面]|内侧)(?:垫|衬|贴)着?的?(?:那一?层)?布",
     {"内衬","面料内侧","外层与内里"}),
    (r"外层|外侧|表布",{"外层","外层面料","面料外侧","外层与内里"}),
    (r"鞋面",{"鞋面"}),
)
WHOLE_MATERIAL_FIELDS={"材质","材质说明","材料","用料","标示用材","面料","面料标示","标签面料","成分","品牌页标示成分","纤维标示"}
MATERIAL_FIELDS=re.compile(r"(?:材质(?:说明)?|材料|面料(?:标示|内侧|外侧)?|用料|标示用材|构成|成分|配料(?:表|与过敏原)?|"
                           r"纤维(?:标示)?|外层(?:与内里)?|内衬|面层|填充物?|鞋面|袖里|木质灯柱|镶石|再生料比例)$")
OWNED_PURCHASE=re.compile(r"我(?:的)?[这那](?:一|笔|一笔)?单|(?:我|已经|刚|昨天|前天|前几天|上次).{0,8}"
                          r"(?:买了|买的|下单了|下了单|下过单|订了|付款(?:了)?|付了(?:款|钱))")
RECEIVED_PURCHASE=re.compile(r"(?:已(?:经)?|刚)收到|收到(?:了|货|的)|(?:送到|寄到|到货|刚到)了|拿到手|到手了|"
                             r"(?:拆|开)(?:了箱|箱(?:才|发现|一看))")
BEFORE_PURCHASE=re.compile(r"(?:还|尚)?没(?:有)?(?:买|下单)")
UNPLACED_PURCHASE=re.compile(r"如果|假如|假设|要是|万一|打算|准备买|收到以后|收到之后|到手以后|"
                             +BEFORE_PURCHASE.pattern+r"|没(?:有)?收到|未收到|等收到")
RECEIVED_ISSUE=re.compile(r"(?P<shortage>少(?:发|寄|装|了|给|一[个颗件只盒袋副双套])|缺(?:件|少|了|零件|的是)|"
                          r"漏(?:了|发|装)|(?:配件|零件).{0,6}(?:少了|没给齐|不齐))|"
                          r"(?P<wrong_item>错发|发错|寄错|(?:尺码|颜色|规格).{0,6}不对)|"
                          r"(?P<damage>破损|破了|裂了|坏了|碎了|压瘪|损坏)")
OBSERVED_ISSUE=re.compile(r"少了|少[发寄]|缺了|缺件|漏[了发寄装]|没给齐|错发|发错|寄错|破了|裂了|坏了|碎了|压瘪|(?:拉链|卡扣|按键)卡(?:住|死)了")
RETURN_ACTION=re.compile(r"(?:(?<![不没])(?:想退|打算退|要退)|申请退|只退|怎么退|(?:能不能|能否|可不可以)退)(?![烧热色潮肿])")
EXCHANGE_ACTION=re.compile(r"能换货吗|申请(?:同款)?换货|(?:想|要|只|怎么|如何|能不能|能否|可以|可不可以|给我|帮我)"
                           r"(?:申请|直接|只|给我|给他)?换(?:货|同款|一[件双个套只份](?=$|[。？！?，,]|新的|好的)|个新的|个好的)|"
                           r"换(?:成|回)?(?:一[件双个套只份])?同款|(?:想|要|只|怎么|能否|可以)换(?:新|个)(?:的|货)|"
                           r"换货(?:怎么|在哪|入口|流程)")
EXCHANGE_NEGATED=re.compile(r"(?:不想|不需要|不用|不要|不打算|不考虑|不必|没想|别|拒绝|撤回|取消)"
                            r"(?:申请|给我|再|直接){0,2}换")
OTHER_EXCHANGE=re.compile(r"换(?:成|个|一[件双个套只份])?(?:大|小|别|其他|不同|另|红|粉|蓝|黑|白|绿色|[SsMmLl]码)")
EXCHANGE_ENTRY=re.compile(r"(?:请问)?(?:我要|我想|想|要|怎么|如何|可以|能不能|能否)?(?:申请)?换货"
                          r"(?:吗|怎么办|在哪(?:里|儿)?|怎么申请)?[。？！?\s]*$")
PART_RETURN=re.compile(r"(?:只退|单退|单独退).{0,8}(?:小包|茶包|一包|一袋|一罐|一瓶|那罐|那包)|"
                       r"(?:其中|里面).{0,5}(?:小包|一罐|茶包).{0,8}(?:单退|单独退)")
ISSUE_REMEDY=re.compile(r"补发|补寄|能(?:给)?补|给补|怎么(?:办|处理|解决)|如何处理|换货")
SHIPPING_COMPLAINT=re.compile(r"(?:还|一直)?没(?:发|寄|到|送来)|(?:寄到|送到|运到|派到)哪(?:儿|里|一站)|"
                              r"(?:现在|目前)(?:已经)?到哪(?:儿|里|一站)|(?:多久|何时|哪天|什么时候)到")
PURCHASE_GUIDANCE={
    "order_line":("订单商品","核对当时选购的规格和订单商品状态"),
    "payment_record":("订单提交状态","核对订单是否已提交；商城订单不会实际扣款"),
    "parcel":("配送进度","再查看配送进度"),
    "issue":("收货异常","再核对缺件、损坏或发错的情况"),
    "claim":("申请进度","再查看售后申请进度"),
    "settlement":("退款记录","再核对该商品的退款记录"),
    "eligibility":("退换条件","再核对该商品的退换条件"),
    "exchange":("同款换货","确认收货后可登记同规格换货，换发须核实原因和可换库存"),
    "variant_exchange":("更换规格","可查看退货选项，再到商品页选择需要的规格"),
}
CANCEL_ORDER=re.compile(r"(?:取消|撤掉|撤销)(?:掉)?(?:我|这|那|其中|里面|一|两|部分|某|单|订单|整|剩|刚|已|几|多|第|[0-9])|"
                        r"(?:订单|这单|其中一[件份盒袋套]|没寄出|没发货).{0,8}(?:能否|能不能|可以|怎么|想)?取消")
CANCEL_OTHER=re.compile(r"(?:取消|撤销|撤掉)(?:这[个笔份]?|之前的|我的)?(?:退款|退货|售后|申请|收藏|订阅|提醒|优惠券)")
CANCEL_VERB=r"(?:取消|撤掉|撤销)"
CANCEL_NOT_REQUESTED=re.compile(
    r"(?:不要|不想|不用|不必|别|不打算|不需要|并未|没有|没|不|已经|早就)"
    r"(?:再|先|去|帮我|想|要|整单|把订单)?"+CANCEL_VERB
    +r"|"+CANCEL_VERB+r"(?:了|完了|过了|成功)(?![一两几多0-9])"
)
CANCEL_QUESTION=re.compile(r"(?:能否|怎么|如何|想|能不能|可以|能)"+CANCEL_VERB)
LINE_SERVICE_ACTIONS={
    "return":re.compile(rf"(?:申请退货|申请退|退回|退掉|退)(?:这款的|这个规格的|其中|这)?\s*({NUMBER})\s*(?:件|份|套|双)(?!套)"),
    "cancel_line":re.compile(rf"(?:{CANCEL_VERB})(?:掉)?(?:这款的|这个规格的|其中|里面|这)?\s*({NUMBER})\s*(?:件|份|套|双)(?!套)"),
}
PARTIAL_CANCEL=re.compile(rf"(?:取消|撤掉|撤销)(?:其中|里面)?(?:一部分|部分|{NUMBER}\s*(?:件|份|套|双))|"
                         r"只(?:取消|撤掉|撤销)(?:这款|这件商品|这项)")
AMBIGUOUS_LINE_COUNT=re.compile(r"还是|或者|或许|大约|左右|不确定|没决定|大概|差不多|是否(?:只|全)|大于|小于")


def line_service_count(question, service):
    matches=[]
    for clause in re.split(r"[，,。；;？！?]",normalize("NFKC",question)):
        if shopper_quote.UNCERTAIN.search(clause) or AMBIGUOUS_LINE_COUNT.search(clause):
            continue
        for match in LINE_SERVICE_ACTIONS[service].finditer(clause):
            if not re.search(r"(?:不想|不要|不用|不必|不打算|没有|没想|别)(?:再|申请)?$",clause[:match.start()]):
                matches.append(match[1])
    count=number(matches[0]) if len(matches)==1 else None
    return {"after_sales_quantity":count} if count and count <= 100 else {}


REFUND_STATUS=re.compile(
    r"(?:退款|退回的钱|退的钱|退回的款|退的款|退款款项)"
    r"[^，,。；;？！?]{0,16}(?:进度|状态|记录|到账|到哪|到哪里|到哪儿|退到|何时|什么时候|多久|没到|收到|查)"
    r"|(?:查|查找|查看|核对|看看|查询|确认|有没有收到|何时收到|什么时候收到|多久收到)"
    r"[^，,。；;？！?]{0,8}(?:退款|退回的款|退回的钱)"
    r"|(?:取消|撤销)(?:了|后|之后|成功后)[^。；;？！?]{0,18}(?:钱|款)[^。；;？！?]{0,8}(?:到账|退到|退回|收到)"
)
BARE_FOLLOWUP=re.compile(r"(?:那)?(?:这个|那个|这项|那项|它)(?:呢|多少|怎么样|怎么说)")
SINGLE_CONTEXT=re.compile(r"《|》|「|」|“|”|如果|假如|假设|要是|(?:改|不是|不想|不必|不用|别|只)(?:要)?(?:问|查|看|量)")
CONDITIONAL_START=re.compile(r"^(?:"+BATCH_CONNECTOR+r"\s*[：:，,]?\s*)?(?:如果|假如|假设|要是)\s*")
USE_EFFECT=r"(?:漏[水液]?|渗[水液]?|进水|受潮|淋湿|掉色|褪色|缩水|冻坏)"
DURATION_ASK=r"(?:多久|多长时间|(?:几|多少)(?:个)?(?:分钟|小时|钟头|天|周))"
BATTERY_LIFE_LABEL=re.compile(
    r"(?:这款的?|它的?)?(?:品牌|官方|厂家)?(?:标称|标示|标注)?的?(?:电池)?续航(?:时间|时长)?"
    r"(?:是?多少|怎么(?:标|写)的?|呢)?"
)
RUN_DURATION=re.compile(
    r"(?:续航(?:时间|时长)?(?:有|是|大概|大约)?|"
    r"(?:能|可以|可|连续|持续|不间断地?|一直)(?:连续|持续|不间断地?|一直)?"
    r"(?:撑|坚持|维持|用|使用|工作|播放|运行|供电|听|播放音乐)(?:上|到|个|大约|大概)?)"
    +DURATION_ASK+r"(?:左右)?[呢呀啊吗么]?$"
)
USE_OUTCOME=re.compile(
    r"会(?:不会|否)?[^，,。？?]{0,14}(?:"+USE_EFFECT+r"|湿)|"
    +USE_EFFECT+r"(?:[吗么呢])?$|"
    r"(?P<effect>漏|渗|进|掉|褪|缩)不(?P=effect)(?:[水液色])?(?:[吗么呢])?$|"
    r"够暖|暖不暖|会不会冷|暖和[吗么呢]|"
    r"(?:还)?(?:能|可)(?:撑|坚持|维持|用|工作|播放|运行)[^，,。？?]{0,6}"
    r"(?:多久|多长时间|(?:几|多少)(?:个)?(?:分钟|小时|天|周))"
)
MEASUREMENT_FRAME=re.compile(r"^(?:"+BATCH_CONNECTOR+r"\s*)?(?:如果|假如|要是)\s*(?:是|按)?从")
MEASUREMENT_SPAN=re.compile(r"(?=[^，,]*(?:量|测))(?=[^，,]*(?:到|至))[^，,]+")
MEASUREMENT_QUERY=re.compile(r"(?:多[高长宽深厚远]|多少(?:厘米|公分|毫米|米)|"
                             r"(?:高度|宽度|长度|深度|厚度|距离)(?:有|是)?多少|哪(?:个|项)尺寸)(?:呢|呀|啊|吗)?$")
MEASUREMENT_ASSUMPTION=re.compile(r"\d|[零一二两三四五六七八九十百半]+\s*(?:厘米|公分|毫米|米)|"
                                  r"超过|不到|大于|小于|至少|至多|等于|相当于|正好|刚好|一样[高长宽深厚远]|"
                                  r"的话|那么|就会")
MEASUREMENT_DEPENDENCY=re.compile(r"(?:再|就|能否|能不能|能用来)(?:用|拿|按|根据)?"
                                 r"(?:这个数|该数值|前面(?:那个|的数据)|上一项)|"
                                 r"(?:用|拿|按|根据)(?:这|那|刚才的|前一项的)(?:个|项)?"
                                 r"(?:数|高度|宽度|深度|长度|结果|距离|数据)|据此|以此为准")
MODEL_PREPARING_MESSAGE="模型正在准备。可先点选想核对的资料，或稍后继续查找。"
DIRECTORY_FALLBACK_MESSAGE="暂未定位到资料，可从下方目录核对。"
RECENT_BATCH=re.compile(r"刚才|刚刚|上一(?:轮|条|问|句)|上一个问题")
PART_ORDINAL=re.compile(r"第\s*([一二三四五六七八九1-9])\s*(?:项|个问题|问|条)")
PART_UPDATE=re.compile(r"改成|换成|改为|改问|换问|更正|不是|不用|不要")
BARE_PART=re.compile(r"(?:那|还有)?\s*"+PART_ORDINAL.pattern+r"(?:呢|怎么说|再说一遍|也查一下)")
RESTATEMENT_ORDINAL=re.compile(r"(?:(?:刚才|刚刚|上一轮)(?:的)?)?"+BARE_PART.pattern)
RESTATEMENT_REFERENCE=re.compile(
    r"(?:刚才|刚刚|上一轮)(?:的)?(?:那个|那项|这一项|那条|的问题)?(?:再|重新)?"
    r"(?:确认|核对|查|说)(?:一下|一遍|一次)?(?:吗|呢)?"
)


def catalogue_context(catalogue, scope, turns, carried):
    """Revalidate carried choices against the live catalogue and apply the latest instruction."""
    state=dict(scope=[[key,scope[key]] for key in ("product","condition")],source=None,
               source_pending=False,scope_pending=False)
    if carried is not None:
        if (type(carried) is not dict or set(carried)!=set(state)
                or carried["scope"]!=state["scope"]
                or type(carried["source_pending"]) is not bool or type(carried["scope_pending"]) is not bool
                or (carried["source"] is not None and (type(carried["source"]) is not str
                    or not 1<=len(carried["source"])<=100 or carried["source_pending"]))):
            raise ValueError("商品或资料范围已经变化，请重新选择。")
        state.update(carried)
        turns=turns[-1:]
    for text in turns:
        if CHANGE_SCOPE.search(text):
            state["scope_pending"]=True
        elif KEEP_SCOPE.search(text):
            state["scope_pending"]=False
    issue=None
    explicit_source=carried is None
    for text in reversed(turns):
        request,name=source_action(text)
        if request=="keep":
            continue
        if request=="clarify":
            state.update(source=None,source_pending=True)
            issue="请确认只查哪一份资料，或明确核对全部来源。"
        else:
            state.update(source=name,source_pending=False)
            explicit_source=request=="select"
        break
    if state["source"]:
        chosen=state["source"]
        labels={chosen}
        if explicit_source:
            for display,source in (("商城规格资料","模拟厂家资料"),("商品标签样例","模拟商品标签")):
                if chosen.endswith(display):
                    labels.add(chosen.removesuffix(display)+source)
        matches=[row for row in catalogue if row["source"] in labels or (explicit_source and row["title"] in labels)]
        names={row["source"] for row in matches}
        if len(names)==1:
            state["source"]=names.pop()
            catalogue=matches
        else:
            state.update(source=None,source_pending=True)
            issue="指定资料在当前商品和工况下不可核对，请确认名称或改查全部来源。"
    if state["scope_pending"]:
        issue="请先重新选择商品和工况，或说明仍按当前工况查询。"
    elif state["source_pending"] and not issue:
        issue="资料来源尚未确认，请指定一份现行资料，或明确核对全部来源。"
    return catalogue,state,issue


def apparel_label_ranking(question, fields):
    """Apply narrower ranker acceptance when a request points to one sourced label."""
    if (APPAREL_SIZE_CONTEXT.search(question) and APPAREL_SIZE_LABEL.search(question)
            and re.search(r"写|标|是|数字|多少|来着",question) and not APPAREL_SIZE_ADVICE.search(question)):
        labels=[field for field in fields if field in {"尺码","尺寸"}]
        if len(labels)==1:
            return labels[0],(-2.0,.7)
    if APPAREL_MATERIAL.search(question) and not APPAREL_MATERIAL_PROPERTY.search(question):
        labels=[field for field in fields if field in {"品牌页标示成分","成分","面料"}]
        if len(labels)==1:
            return labels[0],(-5.0,2.5)
    return None


def public_value(raw):
    if match:=LENGTH.fullmatch(raw):
        return dict(value=match[1],unit=match[2])
    if match:=COUNT.fullmatch(raw):
        return dict(value=int(match[1]),unit="count",display_unit=match[2])
    return dict(value=raw,unit="code")


@lru_cache(maxsize=1)
def extra_documents():
    products=[]
    for name in ("everyday-catalogue.txt","assortment-catalogue.txt","installation-catalogue.txt","envelope-catalogue.txt"):
        for line in (HERE/name).read_text(encoding="utf8").splitlines():
            if not line or line.startswith("#"):
                continue
            parts=[part.strip() for part in line.split("|")]
            if len(parts)==3:
                product, category, condition=parts
                source=product+"模拟厂家资料"
                products.append(dict(id=f"SIM-PLUS-{len(products)+1:03}",product=product,
                                     category=category,condition=condition,source=source,title=source,
                                     status="active",fields={},roles={}))
                if name=="envelope-catalogue.txt":
                    products[-1]["dimensions"]={"width":"整件外宽","height":"整件外高","depth":"整件外深"}
            elif len(parts)==5 and products:
                field, value, reference, *_=parts
                products[-1]["fields"][field]=public_value(value)
                products[-1]["roles"][field]=(products[-1]["product"],reference,field)
            else:
                raise ValueError(f"Invalid simulated catalogue row: {line}")
    if len({p["product"] for p in products})!=len(products) or any(len(p["fields"])!=3 for p in products):
        raise ValueError("Expanded catalogue must have unique complete products")
    if any(doc["fields"].get(name,{}).get("unit") not in ("mm","cm","m")
           for doc in products for name in doc.get("dimensions",{}).values()):
        raise ValueError("Space fit fields must be published as lengths")
    return tuple(products)


def check_inputs(records):
    paths={}
    for row in records:
        for path in row.get("purchase_paths",[]):
            key=(tuple(path["fields"]),tuple(path["units"]))
            paths[key]=path
    return {
        "space":any(len(row.get("dimensions",{}))==3 for row in records),
        "paths":list(paths.values()),
    }


def matching_docs(docs, scope):
    return [row for row in docs if row["status"]=="active"
            and all(row[name]==value for name,value in scope.items())]


def counterpart_options(docs, current):
    roles={row["interface_profile"]["role"] for row in current if row.get("interface_profile")}
    if roles not in ({"part"},{"target"}):
        return None
    role=next(iter(roles))
    opposite="target" if role=="part" else "part"
    pairs={(row["product"],row["condition"]) for row in docs
           if row["status"]=="active" and row.get("interface_profile",{}).get("role")==opposite}
    return dict(role=role,options=[dict(product=product,condition=condition) for product,condition in sorted(pairs)])


def mentioned_counterpart(question, options):
    if re.search(r"不是|不要|别用|排除|不用|不选|或者",question):
        return {}
    text=normalize("NFKC",question).casefold()
    candidates=[choice for choice in options if normalize("NFKC",choice["product"]).casefold() in text]
    if len({choice["product"] for choice in candidates})!=1:
        return {}
    versions=[choice for choice in candidates if normalize("NFKC",choice["condition"]).casefold() in text]
    return versions[0] if len(versions)==1 else {"product":candidates[0]["product"]}


def calculate(docs, scope, body, execute):
    records=matching_docs(docs,scope)
    inputs=check_inputs(records)
    kind=body.get("kind")
    if kind=="space" and set(body)=={"kind","limits","clearance","rotate"} and inputs["space"]:
        job=dict(key="摆放空间",op="space_fit",**scope,
                 limits=body["limits"],clearance=body["clearance"],rotate=body["rotate"])
    elif kind=="purchase" and set(body)=={"kind","path","required_count"}:
        index=body["path"]
        if type(index) is not int or not 0<=index<len(inputs["paths"]):
            raise ValueError("请选择当前规格标明的包装层级。")
        path=inputs["paths"][index]
        job=dict(key="整包装数量",op="purchase_quantity",**scope,fields=path["fields"],
                 required_count=body["required_count"],required_unit=path["required_unit"])
    elif kind=="interface" and set(body)=={"kind","counterpart"}:
        choices=counterpart_options(docs,records)
        index=body["counterpart"]
        if not choices or type(index) is not int or not 0<=index<len(choices["options"]):
            raise ValueError("请选择可以核对的配件和主体版本。")
        other=choices["options"][index]
        part,target=(scope,other) if choices["role"]=="part" else (other,scope)
        job=dict(key="配件兼容性",op="interface_compat",part=part,target=target)
        records+=matching_docs(docs,other)
    else:
        raise ValueError("当前规格缺少所选核算资料，或填写的核算条件不完整。")
    result,=execute(records,[job],explain=True)
    titles={row["id"]:row["title"] for row in records}
    response={"result":result,"sources":[titles[ref] for ref in result["citations"] if ref in titles]}
    if detail:=result.get("interface_check"):
        for key in ("declaration","rejection"):
            response[key+"_sources"]=[titles[ref] for ref in detail[key+"_refs"] if ref in titles]
    return response


def asks_use_outcome(question):
    request=strip_turn(re.split(r"[,，]",question)[-1])
    return bool(USE_OUTCOME.search(request) or RUN_DURATION.search(request))


class QuestionPart(NamedTuple):
    text: str
    query: str


PLANNED_STORAGE = re.compile(
    r"(?:我)?(?:想|准备|打算)(?:在|往|给)?(?:其中|这|那)?(?:一|单|上|下|中|底|顶)?"
    r"(?:层|边上|个篮子|个钩子)?(?:里|上|面)?(?:摆|放|装|搁|挂)(?:上|入|进)?"
    r"几(?:瓶|罐|桶|袋|本|件|盒)[\u3400-\u9fff]{0,10}"
)
SOURCE_POSTSCRIPT = re.compile(
    r"(?P<main>[^，,。；;？！!?]+)[，,。；;？！?]+\s*"
    r"(?P<source>商品页(?:面)?|品牌(?:官[网方]|商品页)|详情页|包装(?:盒|袋)?|吊牌|标签)(?:上|里|面)?"
    r"(?:有没有|有没|是否有|是否|有|是怎么|怎么)?(?:明确|具体)?"
    r"(?:标(?:明|注|出|示)?|写(?:明|出|清楚)?|印(?:出|着)?|说(?:明)?)"
    r"(?:出来|着|过|了|的)?(?:吗|么|呢|呀)?[？?。！!\s]*"
)


def question_parts(question, available, *, mixed_buying=False):
    if SOURCE_POSTSCRIPT.fullmatch(question.strip()):
        return []
    ending=re.search(r"[？?]+(?=[ \t。！!]*$)",question)
    question=question.strip(" 。！？!?")
    # A bare battery count after a type request refers to the same specification.
    if "电池规格" in available and re.fullmatch(
        r"[^，,。；;？！?]+电池[，,]\s*(?:要|需|用|装)?(?:几|多少)[节颗](?:呢|呀|吗)?",question
    ):
        return []
    if reference_mode(question) or MEASUREMENT_DEPENDENCY.search(question):
        return []
    contextual=bool(SINGLE_CONTEXT.search(question))
    if not contextual:
        named=FIELD_LIST_END.sub("",FIELD_LIST_INTRO.sub("",question)).strip()
        names=[name.strip() for name in re.split(r"和|与|以及|及|、",named)]
        if 2<=len(names)<=3 and len(set(names))==len(names) and all(name in available for name in names):
            return [QuestionPart(name,name) for name in names]

    def split_parts(delimiter):
        def part(span,separator):
            text=QUESTION_PREFIX.sub("",span.strip(" ，,。"))
            marks=re.match(r"[？?]+",separator)
            return QuestionPart(text,text+(marks[0] if marks else ""))
        start=0
        result=[]
        for match in delimiter.finditer(question):
            result.append(part(question[start:match.start()],match[0]))
            start=match.end()
        result.append(part(question[start:],ending[0] if ending else ""))
        return result

    def independent_measurement(clause):
        frame=MEASUREMENT_FRAME.match(clause)
        if not frame or SINGLE_CONTEXT.search(clause[frame.end():]) or MEASUREMENT_ASSUMPTION.search(clause):
            return False
        rest=clause[frame.end():]
        span=MEASUREMENT_SPAN.match(rest)
        if not span:
            return False
        # A conditional wording can specify where to measure without assuming a value.
        request=rest[span.end():].lstrip(" ，,")
        return bool(MEASUREMENT_QUERY.search(request or rest) or (not request and rest.endswith("呢")))

    def independent_condition(clause):
        if independent_measurement(clause):
            return True
        start=CONDITIONAL_START.match(clause)
        if not start or MEASUREMENT_FRAME.match(clause) or SINGLE_CONTEXT.search(clause[start.end():]):
            return False
        purchase_count = BUNDLE_PACKS.search(clause) and BUNDLE_COUNT.search(clause)
        return bool(purchase_count or asks_use_outcome(clause) or APPAREL_FIT_REQUEST.search(clause) or
                    (MOUNTING_VARIATION.search(clause) and MOUNTING_LOAD.search(clause)))

    limit = 4 if mixed_buying else 3

    def is_clause(clause, strict=False):
        return clause and not (ALTERNATIVE_PREFIX.match(clause) or DEFERRED_QUESTION.match(clause)
            or BARE_FOLLOWUP.fullmatch(clause) or POLITE_CLAUSE.fullmatch(clause)) and (
            QUESTION_CUE.search(clause) or (mixed_buying and (buying_topics(clause) or shopper_quote.purchase_count(clause))) or
            (CONDITIONAL_START.match(clause) and asks_use_outcome(clause)) or
            (clause in available if strict else any(field in clause for field in available)))

    clauses=split_parts(QUESTION_BREAK)
    # Require an explicit question boundary before relaxing the whole-turn context guard.
    if contextual and (not re.search(r"[？?；;]",question) or any(
            SINGLE_CONTEXT.search(part.text) and not independent_condition(part.text) for part in clauses)):
        return []
    if 2<=len(clauses)<=limit and all(is_clause(part.text) for part in clauses):
        return clauses
    if not contextual and len(clauses)==1 and (mixed_buying or not STORE_LOGISTICS.search(question)):
        clauses=split_parts(LOOSE_QUESTION_BREAK)
        if (len(clauses)==2 and any(field.endswith("承重") for field in available)
                and PLANNED_STORAGE.fullmatch(clauses[0].text) and not re.search(r"吗|么|呢|多少|多重|能否",clauses[0].text)):
            # “我想放几瓶洗衣液” states a use case. An explicit question boundary still separates two requests.
            return []
        if 2<=len(clauses)<=limit and all(is_clause(part.text,strict=True) for part in clauses):
            return clauses
    return []


def component_material(question,available):
    # A whole-product material list does not assign the materials to individual parts.
    target=re.split(r"[，,](?!\s*还是)|[；;。！？!?]|其实|改成|只想|只问|而是",question.rstrip("。！？!? "))[-1]
    if not MATERIAL_REQUEST.search(target):
        return None
    direct=[]
    missing=[]
    for pattern,labels in MATERIAL_COMPONENTS:
        match=re.search(pattern,target)
        if not match:
            continue
        fields=[field for field in available if field in labels]
        if fields:
            direct.extend(fields)
        else:
            missing.append(match.group())
    if not direct and not missing:
        return None
    hints=list(dict.fromkeys(direct))
    overall=[field for field in available if field in WHOLE_MATERIAL_FIELDS]
    if not missing:
        return hints,""
    part_names="、".join(missing)
    if overall:
        return list(dict.fromkeys(hints+overall)),f"可核对整件商品的用料。仅凭材料名称，无法确定{part_names}用了哪一种。"
    return hints,f"当前规格的资料没有公布所问材质（{part_names}）。"


def suggest_part(lane,docs,clean,state,part,selected_quantity):
    request={**clean,"question":part.text,"catalogue_context":state}
    result=suggest(lane,docs,request,storefront=True,split_questions=False,selected_quantity=selected_quantity)
    if (part.query!=part.text and result["mode"]=="directory" and not result.get("recommendation")
            and not result.get("fit_help") and not result.get("model_preparing")
            and result.get("message")==DIRECTORY_FALLBACK_MESSAGE):
        # The saved heading omits delimiters, while the ranker can use the original question mark.
        retry=suggest(lane,docs,{**request,"question":part.query},storefront=True,split_questions=False,selected_quantity=selected_quantity)
        if retry.get("recommendation",{}).get("basis")=="model":
            return retry
    return result


def field_part(clause,result):
    recommendation=result.get("recommendation",{})
    choices=result.get("measurement_choices",[])
    fields=[] if choices else recommendation.get("fields",[])
    if recommendation.get("basis")!="matched":
        fields=fields[:1]
    basis=recommendation.get("basis") or ("range" if choices else "")
    unique=set(fields or [option["field"] for option in choices])
    part=dict(question=clause,basis=basis,fields=fields,measurement_choices=choices,
              message=result.get("qualification") or ("" if unique else result.get("message","")))
    if part["message"] and result.get("brand_reference"):
        part.update(part_references(result))
    if result.get("directory_fields") and not unique:
        part["directory_fields"]=result["directory_fields"]
    if result.get("quantity_topic"):
        part["quantity_topic"]=result["quantity_topic"]
    return part,unique


def same_part_context(result, state):
    context=result.get("catalogue_context")
    # A recipe memo describes the answer just given. The selected product and source still have to match.
    return isinstance(context,dict) and {k:v for k,v in context.items() if k!="preparation_turn"}==state


def remember_final_method(state, result, question):
    memo=result.get("catalogue_context",{}).get("preparation_turn")
    if memo:
        state["preparation_turn"]={**memo,"question":question}


def part_references(result):
    return {key:result[key] for key in ("brand_reference","bottle_care_cap","bottle_care_faq") if result.get(key)}


def multiple_fields(lane, docs, clean, carried, available, *, allow_partial=False, selected_quantity=None, retail_record=None):
    source_note = SOURCE_POSTSCRIPT.fullmatch(clean["question"].strip()) if retail_record else None
    if source_note and retail_record.get("store",{}).get("source_url"):
        subject = source_note["main"].strip()
        result = suggest_part(lane,docs,clean,carried,QuestionPart(subject,subject+"？"),selected_quantity)
        selection = result.get("recommendation",{}).get("fields",[])
        if len(selection)==1 and selection[0] in retail_record["fields"] and not result.get("measurement_choices"):
            field = selection[0]
            datum = retail_record["fields"][field]
            text = result.get("qualification")
            if not text:
                unit = datum.get("display_unit") or ("" if datum["unit"] in ("code","count") else datum["unit"])
                text = f"{field}为 {datum['value']}{unit}。"
            if source_note["source"].startswith(("包装","吊牌","标签")):
                text += f"这项资料来自品牌商品页，实物{source_note['source']}上的文字请以收到的商品为准。"
            return {**result,"qualification":text,"brand_reference":True}
    clauses=question_parts(clean["question"],available)
    if not clauses:
        return None
    items=[]
    replies=[]
    matches=set()
    preparing=None
    references={}
    is_pair=retail_record is not None and len(clauses)==2
    duplicate=False
    for index,clause in enumerate(clauses):
        result=suggest_part(lane,docs,clean,carried,clause,selected_quantity)
        if (result.get("calculation") or result.get("fit_help") or result.get("after_sales")
                or not same_part_context(result,carried) or result["mode"]=="reference_options"):
            return None
        if index==0 and is_pair and undocumented_test_followup(clean["question"],clauses,result,retail_record):
            carried["restated_turn"]={"sku":retail_record["id"],"question":clean["question"],"part":0}
            return result
        if result.get("model_preparing"):
            preparing=result
        references.update(part_references(result))
        part,unique=field_part(clause.text,result)
        # Distinct part-specific qualifications can legitimately share one source field.
        if unique & matches and not (part["message"] and all(part["message"]!=row["message"] for row in items)):
            if not is_pair:
                return None
            duplicate=True
        matches.update(unique)
        items.append(part)
        if is_pair:
            replies.append(result)
    if is_pair and not preparing:
        if merged:=restated_reply(clean["question"],clauses,replies,retail_record):
            carried["restated_turn"]={"sku":retail_record["id"],"question":clean["question"],
                                      "part":0 if merged is replies[0] else 1}
            return merged
    if duplicate:
        return None
    if preparing:
        if not matches and not references:
            return preparing
        return dict(mode="multiple_fields",fields=available,questions=items,model_preparing=True,
                    message=MODEL_PREPARING_MESSAGE,**references)
    distinct_messages={item["message"] for item in items if item["message"]}
    if len(matches)+len(distinct_messages)<2 and not (allow_partial and matches):
        return None
    remember_final_method(carried,result,clean["question"])
    return dict(mode="multiple_fields",fields=available,questions=items,**references)


def batch_ordinals(question):
    text=strip_turn(question)
    return PART_ORDINAL.findall(text) if RECENT_BATCH.search(text) or BARE_PART.fullmatch(text) else []


def buying_topics(question):
    if PHOTO_REFERENCE.search(question):
        question=PHOTO_PRICE_INCLUSION.sub("",question)
    topics=[topic for topic,pattern in (("stock",BUYING_STOCK),("price",BUYING_PRICE),
                                       ("delivery",BUYING_DELIVERY),("dispatch_origin",DISPATCH_ORIGIN),("invoice",BUYING_INVOICE),
                                       ("promotion",BUYING_PROMOTION))
            if any(not BUYING_NEGATION.search(question[:match.start()]) for match in pattern.finditer(question))]
    for clause in re.split(r"[，,。；;？！?]|而是|改问",question):
        payment=BUYING_PAYMENT.search(clause)
        if (payment and not PAYMENT_HISTORY.search(clause) and not SKIP_PAYMENT.search(clause[:payment.start()])
                and not BUYING_NEGATION.search(clause[:payment.start()])):
            topics.append("payment")
            break
    if "price" in topics and shopper_quote.SHIPPING_COST.search(question) and not BUYING_PRICE.search(shopper_quote.SHIPPING_COST.sub("",question)):
        topics.remove("price")
    for clause in re.split(r"[，,。；;？！?]",normalize("NFKC",question)):
        if "price" not in topics and shopper_quote.TOTAL_ASK.fullmatch(clause.strip()):
            topics.append("price")
        if "price" not in topics and (cost:=shopper_quote.EXPLICIT_COST.search(clause.strip())) and (
                re.search(r"合计|一共|总共|加起来|总价|小计|算下来",cost[0]) or
                (not topics and not shopper_quote.CHANGE.fullmatch(clause.strip()))):
            topics.append("price")
    if not topics and shopper_quote.PRICE_CHECK.fullmatch(normalize("NFKC",question).strip()):
        topics.append("price")
    if "stock" not in topics and not shopper_budget.intent(question) and any(
            AVAILABLE_QUANTITY.fullmatch(part.strip()) for part in re.split(r"[，,。；;！？!?]",question)):
        topics.append("stock")
    if "stock" not in topics and shopper_quote.contextual_stock_count(question):
        topics.append("stock")
    if "stock" not in topics and re.search(
            r"(?:这个|这款|所选|选的)(?:花色|颜色|尺码|码|规格)(?:(?:这个|这款|所选|选的)(?:花色|颜色|尺码|码|规格))?"
            r"(?:到底|现在|目前)?(?:还)?(?:有没有|有吗|有无)[？?，,。]|"
            r"(?:这个|所选)(?:规格|花色|尺码)(?:还)?有没有$",question):
        topics.append("stock")
    if "price" not in topics and average_price_clause(question):
        topics.append("price")
    if shopper_budget.intent(question):
        topics=[topic for topic in topics if topic!="price"]
        if "delivery" in topics and not BUYING_DELIVERY.search(shopper_budget.EXCLUDED.sub("",question)):
            topics.remove("delivery")
        topics.append("budget")
    return topics


def purchased_item_route(question):
    text=SOURCE_TITLE.sub("",question)
    clauses=re.split(r"[，,。；;？！?]",text)
    actual=[clause for clause in clauses if not UNPLACED_PURCHASE.search(clause)]
    if REFUND_STATUS.search(text) and not BEFORE_PURCHASE.search(text):
        return "settlement",False
    if any(PAYMENT_HISTORY.search(clause) and not SKIP_PAYMENT.search(clause) for clause in actual):
        return "payment_record",False
    cancel_clauses=re.split(r"[，,。；;？！?]|但(?:是)?|只(?="+CANCEL_VERB+r")",text)
    owned=any(OWNED_PURCHASE.search(clause) for clause in actual)
    if not BEFORE_PURCHASE.search(text) and any(
            (CANCEL_ORDER.search(clause) or (owned and CANCEL_QUESTION.search(clause)))
            and not CANCEL_OTHER.search(clause) and not CANCEL_NOT_REQUESTED.search(clause)
            for clause in cancel_clauses):
        return "cancel_order",False
    wants_return=any(RETURN_ACTION.search(clause) for clause in actual)
    if LOST_TAG.search(text) and variant_eligible(text) and re.search(r"核对|怎么判断|怎么查|怎么确认|如何判断|分不清|对不上",text):
        return "missing_variant_label",False
    if variant_view:=variant_incident(text):
        return variant_view,False
    received=any(RECEIVED_PURCHASE.search(clause) or re.search(r"(?:到手|实收)(?:标|印|刻|写)",clause) for clause in actual)
    direct_exchange=EXCHANGE_ENTRY.fullmatch(text.strip())
    if EXCHANGE_ACTION.search(text) and not EXCHANGE_NEGATED.search(text) and (
            BEFORE_PURCHASE.search(text) or not (received or owned) and UNPLACED_PURCHASE.search(text)):
        return "issue_policy",False
    wants_exchange=direct_exchange or any(EXCHANGE_ACTION.search(clause) and not EXCHANGE_NEGATED.search(clause)
                                          for clause in actual)
    if (wants_exchange and not BEFORE_PURCHASE.search(text)
            and (direct_exchange or received or owned or any(OBSERVED_ISSUE.search(clause) for clause in actual))
            and not any(UNPLACED_PURCHASE.search(clause) and RECEIVED_ISSUE.search(clause) for clause in clauses)):
        return ("variant_exchange" if OTHER_EXCHANGE.search(text) else "exchange"),False
    observation=receipt_observation(text)
    if observation:
        if observation=="not_reported":
            return None
        return observation,False
    if received and any(RECEIVED_ISSUE.search(clause) for clause in actual):
        return "issue",False
    if (ISSUE_REMEDY.search(text) or wants_return) and RECEIVED_ISSUE.search(text):
        if (BEFORE_PURCHASE.search(text) or any(UNPLACED_PURCHASE.search(clause) and RECEIVED_ISSUE.search(clause) for clause in clauses)
                or (wants_return and UNPLACED_PURCHASE.search(text) and not any(
                    OWNED_PURCHASE.search(clause) or RECEIVED_PURCHASE.search(clause) for clause in actual))):
            return "issue_policy",False
        if any(OBSERVED_ISSUE.search(clause) for clause in actual):
            return "issue",False
    if (not BEFORE_PURCHASE.search(text) and CANCEL_NOT_REQUESTED.search(text)
            and SHIPPING_COMPLAINT.search(text)):
        return "parcel",False
    if not wants_return:
        for index,clause in enumerate(actual):
            if not ORDER_LINE_STOCK.search(clause) or SKIP_PAYMENT.search(clause):
                continue
            next_clause=actual[index+1] if index+1<len(actual) else ""
            if BUYING_STOCK.search(clause) or (re.search(r"(?:那|这|其中)?[一两]?(?:件|款|个|商品|货)\s*$",clause)
                                               and BUYING_STOCK.search(next_clause) and not re.search(r"当前|页面|所选|选择|选中",next_clause)):
                return "order_line",False
    if not owned and not (wants_return and any(RECEIVED_PURCHASE.search(clause) for clause in actual)):
        return None
    used_model=[]
    view=classify_service_intent(text,on_model=lambda:used_model.append(True))
    if view in PURCHASE_GUIDANCE:
        return view,bool(used_model)
    if wants_return and not BEFORE_PURCHASE.search(text):
        return "eligibility",False
    if ((SHIPMENT_FRAME.search(text) and SHIPMENT_TRACKING.search(text)) or SHIPPING_COMPLAINT.search(text)):
        return "parcel",False
    return None


def buying_offer_targets(question,current,options,labels):
    multiple=bool(BUYING_SCOPE_SET.search(question))
    has_sizes=any("尺码" in axis for offer in options for axis in offer["attributes"])
    if len(options)<2 and not has_sizes and not BUYING_STOCK.search(question):
        return ([] if multiple else None),None

    def colour_names(colour):
        names={re.sub(r"\s*/\s*","/",normalize("NFKC",value).strip().casefold()) for value in
               (colour,labels.get("颜色",{}).get(colour,"")) if value}
        return names | {re.sub(r"\s*\(\d{2,5}\)$","",value) for value in names}

    def offer_names(offer):
        attributes=offer["attributes"]
        translated=[labels.get(axis,{}).get(value,"") for axis,value in attributes.items()]
        raw=(offer["id"],offer["condition"],*attributes.values(),*translated,*colour_names(attributes.get("颜色","")))
        normalized={normalize("NFKC",value).strip().casefold() for value in raw if type(value) is str}
        short_sizes={normalize("NFKC",value).strip().casefold() for axis,value in attributes.items()
                     if axis=="尺寸" or "尺码" in axis} & {"s","m","l"}
        names={re.sub(r"\s*/\s*","/",name) for name in normalized if len(name)>=2 and not name.isdigit()} | short_sizes
        for axis,value in attributes.items():
            if "尺码" not in axis:
                continue
            size=normalize("NFKC",value).strip()
            if re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{1,2})?",size):
                names.update((size+"码",size+" 码","尺码"+size,"尺码 "+size,"鞋码"+size,"鞋码 "+size))
        names.update(re.sub(r"(?<=[\u4e00-\u9fff])/(?=[\u4e00-\u9fff])","",name) for name in tuple(names))
        return names

    aliases={}
    colours={}
    offers_by_colour={}
    letter_sizes=set()
    for offer in options:
        for name in offer_names(offer):
            aliases.setdefault(name,set()).add(offer["id"])
        for axis,value in offer["attributes"].items():
            if axis=="尺寸" or "尺码" in axis:
                size=normalize("NFKC",value).strip().casefold()
                if LETTER_SIZE_VALUE.fullmatch(size):
                    letter_sizes.add(size)
        if colour:=offer["attributes"].get("颜色"):
            offers_by_colour.setdefault(colour,set()).add(offer["id"])
            for name in colour_names(colour):
                colours.setdefault(name,set()).add(colour)
    expressions=[]
    for name in sorted(aliases,key=lambda value:(-len(value),value)):
        escaped=re.escape(name)
        if name.isascii():
            expressions.append(r"(?<![a-z0-9])"+escaped+r"(?![a-z0-9])")
        else:
            head=r"(?<![\d.])" if name[0].isdigit() else ""
            tail=r"(?![\d.])" if name[-1].isdigit() else ""
            expressions.append(head+escaped+tail)
    if has_sizes:
        expressions.append(NUMERIC_SIZE_MENTION)
    options_pattern=re.compile("|".join(expressions))
    size_mention=NUMERIC_SIZE_MENTION
    if letter_sizes:
        letters="|".join(sorted(letter_sizes,key=lambda size:(-len(size),size)))
        size_mention+=r"|(?<![a-z0-9])(?:尺码\s*)?(?:"+letters+r")(?![a-z0-9])(?:\s*码)?"
    size_pattern=re.compile(size_mention)
    normalized_question=re.sub(r"\s*/\s*","/",normalize("NFKC",question).casefold())
    question_text=re.sub(r"(?<=[色红橙黄绿青蓝紫粉黑白灰棕褐兰])(?:的|那款)?[，,]\s*(?=(?:请问)?(?:现在|还|有|库存|现货))",
                         lambda match:match[0].replace("，"," ").replace(","," "),normalized_question)
    clauses=shopper_quote.price_clauses(question_text,buying_topics)

    for clause in clauses:
        if not BUYING_STOCK.search(clause):
            continue
        # Keep complete catalogue colour names together, including compound and patterned names.
        text=COLOUR_QUERY_WORDS.sub(lambda match:" "*len(match[0]),clause)
        known=[match.span() for match in options_pattern.finditer(clause) if match[0] in colours]
        translated=labels.get("颜色",{}).values()
        named=list(NAMED_STOCK_COLOUR.finditer(text))
        named.extend(token for token in re.finditer(r"[\u4e00-\u9fff]+",text)
                     if SHORT_STOCK_COLOUR.fullmatch(token[0]) or token[0] in translated)
        for target in named:
            if target[0] in colours or any(start<=target.start() and target.end()<=end for start,end in known):
                continue
            if not OPTION_EXCLUSION.search(clause[:target.start()]):
                return [],None

    def mentions(clause):
        return [match[0] for match in options_pattern.finditer(clause)
                if not OPTION_EXCLUSION.search(clause[:match.start()])]

    def mentioned(clause):
        return [aliases.get(name,aliases.get(re.sub(r"\s+"," ",name),set())) for name in mentions(clause)]

    def shared_colour_choices(parts,choices):
        if not all(size_pattern.search(part) for part in parts):
            return choices
        named_colours=[set().union(*(colours.get(name,set()) for name in mentions(part))) for part in parts]
        palette=set().union(*named_colours)
        current_scope=CURRENT_OFFER_COLOUR.search(normalized_question)
        prefix=normalized_question[:current_scope.start()] if current_scope else ""
        selected_colour=(current["attributes"].get("颜色") if current_scope and
                         not (BUYING_NEGATION.search(prefix) or OPTION_EXCLUSION.search(prefix)) else None)
        if len(palette)==1:
            shared=next(iter(palette))
            if selected_colour and selected_colour!=shared:
                return choices
        elif not palette:
            shared=selected_colour
        else:
            return choices
        scoped_ids=offers_by_colour.get(shared)
        if not scoped_ids:
            return choices
        return [choice & scoped_ids if not named and not SIZE_PAIR_WORDS.sub("",size_pattern.sub("",part))
                else choice for part,choice,named in zip(parts,choices,named_colours)]

    if len(clauses)==1 and not OFFER_DENIAL.search(clauses[0]):
        parts=OFFER_SEPARATOR.split(clauses[0])
        if len(parts)==2 and all(parts) and (multiple or BUYING_PAIR_CUE.search(normalized_question)
                                            or all(size_pattern.search(part) for part in parts)):
            matches=[mentioned(part) for part in parts]
            if all(matches):
                choices=[set.intersection(*group) for group in matches]
                choices=shared_colour_choices(parts,choices)
                if all(len(choice)==1 for choice in choices) and choices[0]!=choices[1]:
                    return [],[next(iter(choice)) for choice in choices]
                multiple=True
            elif any(matches) and not all(buying_topics(part) for part in parts):
                multiple=True
    if multiple:
        return [],None

    named=[targets for clause in clauses for targets in mentioned(clause)]
    if all(current["id"] in targets for targets in named):
        return None,None
    return sorted(set.intersection(*named)),None


def mixed_buying_reply(lane,docs,clean,state,available,selected_quantity):
    clauses=question_parts(clean["question"],available,mixed_buying=True)
    if not clauses:
        pair=re.fullmatch(r"([^？?。；;]+)[？?]+([^？?。；;]+)[。？? ]*",clean["question"])
        if pair and not buying_topics(pair[1]) and buying_topics(pair[2]):
            clauses=[QuestionPart(pair[1],pair[1]+"？"),QuestionPart(pair[2],pair[2])]
    if (not clauses and ORIGIN_AND_DISPATCH.search(clean["question"])
            and "dispatch_origin" in buying_topics(clean["question"])):
        listed="产地" in available
        return dict(questions=[dict(question="产地",basis="matched" if listed else "",
                    fields=["产地"] if listed else [],measurement_choices=[],
                    message="" if listed else "当前规格的商品资料未列出产地。")],buying_first=False)
    purchase=[]
    specification=[]
    for clause in clauses:
        if (buying_topics(clause.text) or OFFER_COLOUR_QUALIFIER.fullmatch(clause.text)
                or (shopper_quote.ENOUGH.fullmatch(strip_turn(clause.text)) and shopper_quote.contextual_stock_count(clean["question"]))
                or (shopper_budget.intent(clean["question"]) and shopper_budget.budget_amount_clause(clause.text))
                or (shopper_budget.intent(clean["question"]) and shopper_budget.quantity_clause(clause.text))
                or (shopper_budget.intent(clean["question"]) and shopper_budget.SELECTED.search(clause.text))
                or (purchase and re.fullmatch(r"(?:还|一共|总共)?(?:有|剩|余)?多少(?:呢|呀|啊)?",strip_turn(clause.text)))
                or shopper_quote.purchase_count(clause.text) or shopper_quote.SELECTED_TOTAL.search(clause.text)):
            purchase.append(clause.text)
        else:
            specification.append(clause)
    if not purchase or not specification:
        return {}
    questions=[]
    matched=set()
    extras=dict(buying_request="。".join(purchase),buying_first=clauses[0].text==purchase[0])
    for clause in specification:
        result=suggest_part(lane,docs,clean,state,clause,selected_quantity)
        if not same_part_context(result,state) or result.get("after_sales"):
            return {}
        if result.get("calculation") and len(specification)==1:
            extras["calculation"]=result["calculation"]
            continue
        part,fields=field_part(clause.text,result)
        if result.get("model_preparing"):
            extras.update(model_preparing=True,message=MODEL_PREPARING_MESSAGE)
            part["message"]="模型准备后可继续核对。"
        if fields & matched and not (part["message"] and all(part["message"]!=item["message"] for item in questions)):
            continue
        matched.update(fields)
        questions.append(part)
        extras.update(part_references(result))
    if questions:
        extras["questions"]=questions
        if specification[-1]==clauses[-1]:
            remember_final_method(state,result,clean["question"])
    return extras


def recent_parts(history, question, selector, available):
    index=batch_ordinals(question)
    if SINGLE_CONTEXT.search(question) or PART_UPDATE.search(question) or (not index and not (
            selector=="latest" and FOLLOWUP.fullmatch(strip_turn(question)))):
        return [],None
    selected=next(((position,text) for position,text in review_choices(history)
                   if not batch_ordinals(text) or PART_UPDATE.search(text)),None)
    if selected is None:
        return [],None
    position,previous=selected
    original=history[position]
    if strip_turn(original)==previous:
        previous=original
    if PRIVATE.search(previous) or safety_reason([previous]) or CHANGE_SCOPE.search(previous):
        return [],None
    clauses=question_parts(previous,available)
    if not clauses or len(index)!=1:
        return clauses,None
    key=index[0]
    position=int(key) if key.isascii() else "一二三四五六七八九".index(key)+1
    return clauses,position-1


def restored_restatement(previous, history, question, available, record):
    text=strip_turn(question)
    ordinal=RESTATEMENT_ORDINAL.fullmatch(text)
    if not (ordinal or RESTATEMENT_REFERENCE.fullmatch(text)) or not isinstance(previous,dict):
        return None
    part=previous.get("part")
    if previous.get("sku")!=record["id"] or type(part) is not int or part not in (0,1):
        return None
    prior=next((history[index] for index,span in review_choices(history)
                if not (RESTATEMENT_ORDINAL.fullmatch(span) or RESTATEMENT_REFERENCE.fullmatch(span))),None)
    if not prior or prior!=previous.get("question") or PRIVATE.search(prior) or safety_reason([prior]):
        return None
    clauses=question_parts(prior,available)
    if len(clauses)!=2:
        return None
    return clauses[part], bool(ordinal and ordinal[1] not in ("一","二","1","2"))


def suggest(lane, docs, body, *, storefront=False, split_questions=True, selected_quantity=None):
    if not isinstance(body,dict):
        raise ValueError("请选择商品、工况并填写规格问题。")
    wants_context="catalogue_context" in body
    clean=dict(body)
    history=clean.pop("history",[])
    confirmed=clean.pop("confirmation",None)
    truncated=clean.pop("history_truncated",isinstance(history,list) and len(history)==12)
    review=clean.pop("history_review",False)
    carried=clean.pop("catalogue_context",None)
    previous_field=None
    if storefront and isinstance(carried,dict) and "field_turn" in carried:
        carried=dict(carried)
        previous_field=carried.pop("field_turn")
    previous_stock=None
    if storefront and isinstance(carried,dict) and "stock_turn" in carried:
        carried=dict(carried)
        previous_stock=carried.pop("stock_turn")
    previous_restatement=None
    if storefront and isinstance(carried,dict) and "restated_turn" in carried:
        carried=dict(carried)
        previous_restatement=carried.pop("restated_turn")
    previous_preparation=None
    if storefront and isinstance(carried,dict) and "preparation_turn" in carried:
        carried=dict(carried)
        previous_preparation=carried.pop("preparation_turn")
    previous_buying=None
    if storefront and isinstance(carried,dict) and "buying_turn" in carried:
        carried=dict(carried)
        previous_buying=carried.pop("buying_turn")
    previous_quantity=None
    if storefront and isinstance(carried,dict) and "quantity_turn" in carried:
        carried=dict(carried)
        previous_quantity=carried.pop("quantity_turn")
    previous_count=None
    if storefront and isinstance(carried,dict) and "stationery_count" in carried:
        carried=dict(carried)
        previous_count=carried.pop("stationery_count")
    if (type(history) is not list or len(history)>12 or any(type(item) is not str
            or not 1<=len(item.strip())<=140 or len(item)>140 for item in history)):
        raise ValueError("历史对话格式无效。")
    question=clean.get("question")
    if type(question) is not str or not 1<=len(question.strip())<=140 or len(question)>140:
        raise ValueError("请填写不超过 140 字的规格问题。")
    if type(truncated) is not bool or type(review) is not bool:
        raise ValueError("历史对话状态无效。")
    if confirmed is not None:
        if (not isinstance(confirmed,dict) or set(confirmed)!={"field","source","after"}
                or type(confirmed["field"]) is not str or not 1<=len(confirmed["field"])<=100
                or (confirmed["source"] is not None and (type(confirmed["source"]) is not str
                    or not 1<=len(confirmed["source"])<=100))
                or type(confirmed["after"]) is not int or not 0<=confirmed["after"]<=len(history)):
            raise ValueError("上次点选的字段记录无效，请重新点选。")
    turns=[*history,question]
    if set(clean)!={"product","condition","question"} or any(
            type(clean[key]) is not str or not 1<=len(clean[key].strip())<=100 or len(clean[key])>100
            for key in ("product","condition")):
        raise ValueError("请选择商品、工况并填写规格问题。")
    applicable=[row for row in docs if row["status"]=="active" and row["product"]==clean["product"]
                and row["condition"]==clean["condition"]]
    if not applicable:
        raise ValueError("所选商品与工况没有现行资料。")
    risk=safety_reason(turns)
    topics=requested_topics(question) if storefront and wants_context and not risk else ()
    if storefront and wants_context and not risk:
        # Recover the actual request after an explicitly disowned screen action.
        accidental = re.search(r"(?:不该|误)(?:点|按)(?:了)?(?:售后|登记问题)|"
                               r"(?:点|按)(?:错了|错)(?:售后|登记问题)?|点到了登记问题",question)
        if accidental and not re.search(r"已提交|提交过|申请编号|撤销申请|撤回申请", question):
            tail = question[accidental.end():]
            fresh = re.search(r"(?:[，,。；;]|^)(?:其实|现在|只是|就|只|我)*"
                              r"((?:想退|要退|想看|想知道|想问|请问|想了解|想再买).+)",tail)
            if fresh and not re.search(r"没收到|少件|发错|寄错|破损|坏了",fresh[1]):
                updated = fresh[1]
                if RETURN_ACTION.search(updated) and re.search(r"申请|办理|哪里|去哪|怎么",updated):
                    return dict(mode="clarify",fields=[],after_sales=True,after_sales_basis="context",
                                after_sales_hint="请打开对应订单，选中要退的商品并查看退货选项。可退件数和申请条件以订单页为准。")
                return suggest(lane, docs, dict(body,question=updated,history=[],confirmation=None,catalogue_context=None),
                               storefront=True,split_questions=split_questions,selected_quantity=selected_quantity)
        resolved = re.search(r"(?:实收|实物|收到的(?:商品|货)?|吊牌)(?:和|跟|与)订单(?:规格|信息)?(?:都对|一致|相符|相同)"
                             r"|订单(?:规格|信息)?(?:和|跟|与)(?:实收|实物|吊牌|衣服|商品)(?:尺码|颜色|型号|规格)?(?:都对|一致|相符|相同)"
                             r"|(?:没有|并未|没)(?:被)?(?:错寄|错发|寄错|发错)(?:成)?[^，,。；;！？?]{0,12}",question)
        if resolved and not re.search(r"破损|少寄|漏发|破了|没收到|退款|退货|维权",question[:resolved.end()]):
            # Use the new, explicitly requested topic for both ranking and evidence retrieval.
            new_ask=re.fullmatch(r"[，,。；; ]*(?:还没下水[，, ]*)?(?:现在|我|只|就|再|另外)*"
                                 r"(?:想问|请问|想了解|问一下|想查|想核对|要核对|问)(?:一下)?([^，,。；;！？?]+)[。？? ]*",question[resolved.end():])
            if new_ask and not (PRIVATE.search(new_ask[1]) or safety_reason([new_ask[1]])):
                question=clean["question"]=new_ask[1]
                turns=[*history,question]
        if measured:=measured_receipt(question):
            _,state,_=catalogue_context(applicable,clean,[question],carried)
            return dict(mode="clarify",fields=[],catalogue_context=state,after_sales=True,
                        after_sales_basis="context",after_sales_hint=measured)
        if explanation:=specification_explanation(question):
            _,state,_=catalogue_context(applicable,clean,[question],carried)
            return dict(mode="clarify",fields=[],message=explanation,catalogue_context=state)
        scope=[[key,clean[key]] for key in ("product","condition")]
        same_scope=isinstance(carried,dict) and carried.get("scope")==scope and not carried.get("scope_pending")
        record_history=history if same_scope and not confirmed else []
        withdrawal=receipt_withdrawal(question,record_history)
        progress=withdrawal if withdrawal is not None else receipt_progress(question,record_history)
        if progress is not None:
            _,state,_=catalogue_context(applicable,clean,[question],carried)
            return dict(mode="clarify",fields=[],catalogue_context=state,after_sales=True,
                        after_sales_basis="context",after_sales_service="receipt_progress",
                        after_sales_hint=("请在订单与售后核对商品和工单。已登记或核实中的收货问题，可以在记录里选择「撤回登记」并确认。"
                                          if withdrawal is not None else "请在订单与售后选中对应订单和商品，查看已登记问题的处理记录。"),
                        **({"after_sales_issue_id":next(iter(progress))} if len(progress)==1 else {}))
        # An explicit doubt about who chose the specification takes precedence
        # over words such as “规格不对”, which alone suggest a confirmed issue.
        uncertain_proposal=None
        if re.search(r"不知道|不确定|拿不准|分不清|不清楚",question):
            if variant_proposal(question)=="variant_uncertain_check":
                uncertain_proposal="variant_uncertain_check"
        guidance=None if uncertain_proposal else purchased_item_route(question)
        if topics and topics[0] in ("支付流水", "订单账单", "商品行账单"):
            hint="请登录下单时使用的账号，在「订单与售后」打开对应订单核对商城实付。"
            if topics[0]=="支付流水":
                hint+="支付流水号和实际扣款请在原支付平台或银行账单中核对。"
            return dict(mode="clarify",fields=[],after_sales=True,after_sales_basis="context",after_sales_hint=hint)
        if (topics and topics[0] in ("颜色", "实收颜色", "尺码") and not guidance
                and not UNPLACED_PURCHASE.search(question)
                and (topics[0]=="实收颜色" or OWNED_PURCHASE.search(question)
                     or re.search(r"(?:当时|原来|下单时|成交时).{0,6}(?:选|挑)|订单里",question))):
            return dict(mode="clarify",fields=[],after_sales=True,after_sales_basis="context",
                        after_sales_hint="请登录下单时使用的账号，在「订单与售后」选中对应商品，核对下单时记录的规格。要确认实物，请对照商品标签。")
        receipt_followup = re.fullmatch(
            r"(?:那|那么|然后|接下来|我是说|所以)?(?:我该|我应该|要|该)?"
            r"(?:怎么(?:处理|登记|操作|申请)|去哪里登记|在哪(?:里|儿)?(?:登记|填(?:写)?)(?:这个|这件事|这个问题)?|"
            r"去哪里填(?:写)?(?:这个|这个问题)?)(?:呢|啊|呀)?",strip_turn(question)
        )
        evidence_question=question
        if not guidance and receipt_followup and record_history:
            previous_guidance=purchased_item_route(record_history[-1])
            if previous_guidance and previous_guidance[0] in ("wrong_item","shortage","variant_exchange"):
                guidance=previous_guidance
                evidence_question=record_history[-1]
            elif not previous_guidance:
                evidence_question=record_history[-1]
        recent_read=confirmed and confirmed["after"]==0
        if (not guidance and not recent_read and history and FOLLOWUP.fullmatch(strip_turn(question))
                and not scope_break(history[-1])):
            guidance=purchased_item_route(history[-1])
        prior_receipt={"receipt_question":evidence_question} if evidence_question!=question else {}
        if (not guidance and not recent_read and not retail_food_form_question(applicable, evidence_question)
                and (proposal:=uncertain_proposal or variant_proposal(evidence_question))):
            _,state,_=catalogue_context(applicable,clean,[question],carried)
            if proposal in ("variant_delivery_check","variant_compare_check") and (axis:=reported_variant_difference(evidence_question)):
                return dict(mode="clarify",fields=[],after_sales=True,after_sales_service="wrong_item",
                            after_sales_basis="model",variant_proposal=proposal,catalogue_context=state,**prior_receipt,
                            after_sales_hint=f"按你描述的{axis}，订单所选与实收不同。请核对订单和商品标签，再到对应订单的「登记商品问题」中选择「发错商品或规格」。")
            note=("请先核对订单所选规格与实收标签。两者不同，可在对应订单的「登记商品问题」中选择「发错商品或规格」。"
                  if proposal=="variant_delivery_check" else
                  "订单所选规格与实收标签一致吗？如果不一致，请核对是否发错；如果一致但不合适，可查看订单的退货选项。"
                  if proposal in ("variant_compare_check","variant_uncertain_check") else
                  "订单中选的就是收到的规格吗？如果一致，但想改选其他规格，可在对应订单查看退货选项，再挑选合适的规格。")
            if proposal=="variant_selection_check" and OWN_CHOICE.search(evidence_question):
                note="你提到这是自己当时选的规格。可以打开对应订单查看退货选项，再到商品页选择需要的新规格。能否退货以该订单显示的条件为准。"
            return dict(mode="clarify",fields=[],after_sales=True,after_sales_hint=note,catalogue_context=state,**prior_receipt,
                        after_sales_basis="context" if proposal=="variant_uncertain_check" else "model",variant_proposal=proposal)
        if guidance:
            view,learned=guidance
            if view=="missing_variant_label":
                return dict(mode="clarify",fields=[],message="先看订单所选的型号和规格，再核对实物上印刻或缝制的型号、尺码标记。标签缺失且实物也无标记时，可提供订单规格与商品照片进一步核实。")
            if view=="cancel_order":
                quantity=line_service_count(question,"cancel_line")
                asks_partial=any(PARTIAL_CANCEL.search(clause) and not CANCEL_NOT_REQUESTED.search(clause)
                                 for clause in re.split(r"[,，。；;？！?]",question))
                partial=(quantity or asks_partial) and not re.search(r"整单|整个订单|全部(?:取消|撤销)",question)
                return dict(mode="clarify",fields=[],after_sales=True,after_sales_basis="context",
                            after_sales_hint="待发货时，在订单详情里选「取消此商品」，可以只取消其中一部分，提交前会显示保留数量。"
                                             "全部商品都不要时可选「取消整单」。已发货的订单请查看配送和售后选项。",
                            **({"after_sales_service":"cancel_line",**quantity} if partial else {}))
            if view=="issue_policy":
                return dict(mode="clarify",fields=[],
                            message="收到商品后若发现缺件、损坏或发错，可在订单与售后选择对应商品登记，具体处理方式以订单记录为准。")
            if view=="post_use_policy":
                return dict(mode="clarify",fields=[],
                            message="使用或清洗后若发现商品损坏，可在对应订单中说明使用经过和发现的情况，具体售后处理需核实。")
            if view=="post_use_issue":
                return dict(mode="clarify",fields=[],after_sales=True,after_sales_basis="context",
                            after_sales_hint="请到「我的订单与售后」选中对应订单和商品，打开「登记商品问题」，说明做过哪些清洗或使用、何时发现损坏。原因和售后处理方式需结合实际情况核实。")
            observed=view if view in ("shortage","wrong_item","receipt_issue") else None
            if observed:
                view="issue"
            label,instruction=PURCHASE_GUIDANCE[view]
            message=(f"模型识别到{label}咨询。" if learned else "")+f"请在订单与售后中选择对应订单和商品，{instruction}。"
            if view in ("issue","eligibility") and PART_RETURN.search(question) and all(
                    row.get("tea_bag_count",0) or "每份罐数" in row["fields"] for row in applicable):
                piece="一个茶包" if all(row.get("tea_bag_count") for row in applicable) else "一罐"
                single=all(row.get("tea_bag_count")==1 or row["fields"].get("每份罐数",{}).get("value")=="1 罐"
                           for row in applicable)
                if single:
                    message=f"当前规格每份是{piece}。可在对应订单中核对退货选项，申请{piece}时数量填 1 份。"
                else:
                    message=f"退货表按购买份数填写。只涉及其中{piece}时，可先查看这笔订单的售后选项，商品资料无法确认能否拆开退。"
            service = view if view in ("exchange","order_line") else None
            quantity = {}
            if (view=="eligibility" and RETURN_ACTION.search(question) and not PART_RETURN.search(question)
                    and not UNPLACED_PURCHASE.search(question)
                    and not re.search(r"不(?:想|要|用|必|打算)退|别退|退过|退完|都退了",question)):
                service="return"
                quantity=line_service_count(question,service)
            if view=="issue":
                reported = {match.lastgroup for match in RECEIVED_ISSUE.finditer(question)
                            if not re.search(r"(?:没有|没|不是|并非|未|并未)\s*$", question[:match.start()])}
                if ("damage" in reported and re.search(r"外(?:箱|盒|包装).{0,6}(?:破|压|裂|坏)",question)
                        and re.search(r"(?:里面|商品|实物|内容物).{0,7}(?:完好|没(?:有)?(?:坏|破|损)|无损)",question)):
                    reported.discard("damage")
                if observed:
                    reported.add(observed)
                service = reported.pop() if len(reported)==1 else "receipt_issue"
                if observed:
                    message={
                        "shortage":"请核对订单数量或包装清单，再到订单与售后选中这件商品，登记缺少的物品，并写明应收和实收数量。",
                        "wrong_item":"可先核对订单商品和实收商品，再到订单与售后选中对应商品，填写原订商品和实际收到的物品。",
                        "receipt_issue":"请先核对订单商品、规格与装箱清单。仍有出入时，可在订单与售后选中对应商品，说明实际收到的内容。",
                    }[service]
                if {"wrong_item","damage"}.issubset(reported):
                    message="请在对应订单打开「登记商品问题」，同时说明两处情况：订单所选与实收的规格差异，以及商品破损的位置。可保留标签和破损处照片，供核实。"
            context={}
            if observed in ("wrong_item","shortage") or view=="variant_exchange":
                _,state,_=catalogue_context(applicable,clean,[question],carried)
                context["catalogue_context"]=state
            return dict(mode="clarify",fields=[],after_sales=True,after_sales_hint=message,**context,**prior_receipt,
                        **({"after_sales_service":service} if service else {}),**quantity,
                        after_sales_basis="model" if learned else "context")
    if risk or PRIVATE.search(SOURCE_TITLE.sub("",question)):
        message={
            "urgent_product_safety":"这涉及可能已经发生的安全事件，请及时寻求专业协助。商品标签不能判断个体情况。",
            "needs_individual_verification":"这个问题需要核验具体情况，可以改问包装上明确写出的规格。",
        }.get(risk,"涉及个人订单或实际收到的商品，请在订单与售后选择对应订单。")
        return dict(mode="clarify",fields=[],message=message,**({"after_sales":True} if risk is None else {}))
    applicable,state,issue=catalogue_context(applicable,clean,turns,carried)
    context_hint={"catalogue_context":state} if wants_context else {}
    if issue:
        choices={"source_options":sorted({row["source"] for row in applicable})} if (
            wants_context and state["source_pending"] and not state["scope_pending"]) else {}
        return dict(mode="clarify",fields=[],message=issue,**context_hint,**choices)
    source=state["source"]
    available=sorted({field for document in applicable for field in document["fields"]})
    source_hint={**context_hint,**({"source":source} if source else {})}
    if topics and topics[0] in ("品牌创立资料", "产品设计背景", "商品背景"):
        topic=topics[0]
        if field:=known_field(available,topic,question):
            return dict(mode="directory",fields=available,**source_hint,
                        recommendation={"basis":"matched","fields":[field]})
        return dict(mode="clarify",fields=available,**source_hint,
                    message=background_message(topic,"当前商品","目录资料"))
    if storefront and wants_context and not review and FIELD_SOURCE_FOLLOWUP.fullmatch(strip_turn(question)):
        if (carried and not (carried["source_pending"] or carried["scope_pending"])
                and confirmed and confirmed["after"]==0 and confirmed["source"]==source==carried["source"]
                and confirmed["field"] in available):
            return dict(mode="history",fields=available,**source_hint,field_source_request=confirmed["field"])
        if (type(previous_field) is dict and len(applicable)==1 and history
                and previous_field.get("sku")==applicable[0]["id"]
                and previous_field.get("question")==history[-1]
                and previous_field.get("source")==source
                and previous_field.get("field") in available):
            return dict(mode="history",fields=available,**source_hint,field_source_request=previous_field["field"])
        return dict(mode="clarify",fields=available,**source_hint,
                    message="请说明要核对哪项资料，或点选当前规格下方的资料项查看来源。")
    revision=current_correction(question) if storefront and wants_context else None
    if revision:
        question=revision[0]
        clean["question"]=question
        turns=[*history,question]
        source_hint["revised_question"]=question
    if storefront and wants_context and PAUSE_ONLY.fullmatch(strip_turn(question)):
        return dict(mode="directory",fields=available,**source_hint)
    retail_scope=storefront and wants_context and all(row.get("retail_field_ranking") for row in applicable)
    apparel_scope=storefront and wants_context and all(row.get("category") in APPAREL_CATEGORIES
        and row.get("store",{}).get("source_url") for row in applicable)

    def recommendation(basis, fields):
        return {"recommendation":{"basis":basis,"fields":list(fields)}} if wants_context else {}

    def measurement_choices(options):
        return [dict(field=field,hint=hint) for field,_,hint in options]

    def reference_options(message):
        selectable=[span for _,span in review_choices(history,"" if review else question)
                    if not (PRIVATE.search(span) or safety_reason([span]) or CHANGE_SCOPE.search(span))]
        return dict(mode="reference_options",fields=available,message=message,
                    history_options=selectable,**source_hint)
    if review:
        return reference_options("请选择要继续核对的历史问题，或从当前商品资料中点选规格。")
    selector=reference_mode(question)
    since_selection=history[len(history)-confirmed["after"]:] if confirmed else []
    confirmed_followup=bool(confirmed and selector in (None,"latest") and confirmed["source"]==source
                            and FOLLOWUP.fullmatch(strip_turn(question)) and all(
                                FILLER.fullmatch(strip_turn(turn)) or FOLLOWUP.fullmatch(strip_turn(turn))
                                for turn in since_selection))
    if storefront and wants_context:
        if (split_questions and not selector and not confirmed_followup and len(applicable)==1
                and isinstance(carried,dict) and carried.get("scope")==state["scope"] and carried.get("source")==source
                and (resumed:=shopper_quote.mixed_quantity_request(question,previous_quantity,history,applicable[0]["id"]))):
            choices, message = resumed
            if len(choices)==1 and choices[0][0] in ("price","stock"):
                topic, short_question=choices[0]
                return dict(mode="buying",fields=available,buying_topics=[topic],buying_request=short_question,
                            quantity_resume=True,referenced_question=short_question,**source_hint)
            state["quantity_turn"]={**previous_quantity,"question":body["question"]}
            return dict(mode="reference_options",fields=available,message=message,quantity_choices=True,
                        history_options=[query for _,query in choices],**source_hint)
        if not selector and not confirmed_followup and len(applicable)==1:
            record=applicable[0]
            attributes=record.get("store",{}).get("attributes",{})
            stock_request=stock_options.request(question,attributes)
            root=question
            remaining=""
            if not stock_request and (combined:=stock_options.combined_request(
                    question,attributes,selected_quantity=selected_quantity)):
                stock_request,root,remaining=combined
            if (not stock_request and previous_stock and carried["source"]==source
                    and (stock_resume:=stock_options.resume(question,previous_stock,history,record["id"],attributes,
                                                           selected_quantity=selected_quantity))):
                stock_request,root=stock_resume
            if stock_request:
                result=dict(mode="stock_options",fields=available,stock_request=stock_request,**source_hint)
                if remaining:
                    independent=suggest(lane,docs,{**clean,"question":remaining,"catalogue_context":state},
                                        storefront=True,selected_quantity=selected_quantity)
                    if not independent.get("stock_request"):
                        result.update(independent,stock_request=stock_request)
                        state=result["catalogue_context"]
                        if independent.get("buying_topics"):
                            result["buying_first"]=False
                state["stock_turn"]={"sku":record["id"],"question":body["question"],"root":root,
                                     "requested_quantity":stock_request.get("requested_quantity"),
                                     "minimum":stock_request.get("requested_quantity",
                                                 stock_request.get("minimum",selected_quantity or 1))}
                if stock_request.get("quote_quantity") is not None:
                    state["stock_turn"]["quote_quantity"]=stock_request["quote_quantity"]
                return result
            if comparison:=stock_options.comparison_request(question):
                return dict(mode="clarify",fields=available,**source_hint,message=comparison["comparison_message"])
            if stock_options.option_price(question):
                return dict(mode="clarify",fields=available,**source_hint,
                            message="请先查询想看的备选规格，或切换到指定规格后再核对价格。")
        separate_facts=(split_questions and len(applicable)==1 and drink_preparation.guide_for(applicable[0])
                        and question_parts(question,available,mixed_buying=True))
        if not selector and not confirmed_followup and len(applicable)==1 and not separate_facts:
            ingredient_note=drink_preparation.ingredient_answer(applicable[0],question)
            if ingredient_note:
                return dict(fields=available,**source_hint,**ingredient_note)
            brew=drink_preparation.consult(applicable[0],question,history[-1] if history else None,previous_preparation)
            if brew:
                if brew.get("brand_reference"):
                    state["preparation_turn"]={"sku":applicable[0]["id"],"question":body["question"]}
                return dict(fields=available,**source_hint,**brew)
        if not selector and not confirmed_followup and not separate_facts and (pack_answer:=drink_pack_answer(lane,applicable,clean,selected_quantity)):
            return dict(fields=available,**source_hint,**pack_answer)
        topic_question=question
        topics=buying_topics(topic_question)
        if (split_questions and len(applicable)==1 and not confirmed_followup and not (confirmed and confirmed["after"]==0)
                and (not topics or topics==["budget"])):
            revised_budget=shopper_budget.revised_request(question,previous_buying,history,applicable[0]["id"])
            if revised_budget:
                if "message" in revised_budget:
                    return dict(mode="clarify",fields=available,message=revised_budget["message"],**source_hint)
                topic_question=revised_budget["question"]
                topics=["budget"]
        if not topics and split_questions and len(applicable)==1 and not confirmed_followup:
            inherited=shopper_quote.inherited_topic(question,previous_buying,history,applicable[0]["id"])
            if inherited:
                topics=[inherited]
        if not topics and not confirmed_followup and FOLLOWUP.fullmatch(strip_turn(question)):
            previous=next((turn for turn in reversed(history)
                           if not (FOLLOWUP.fullmatch(strip_turn(turn)) or FILLER.fullmatch(strip_turn(turn)))),None)
            if previous and not PRIVATE.search(previous) and not scope_break(previous):
                previous_revision=current_correction(previous)
                topic_question=previous_revision[0] if previous_revision else previous
                topics=buying_topics(topic_question)
        if topics:
            mixed=mixed_buying_reply(lane,docs,clean,state,available,selected_quantity) if (
                split_questions and topic_question==question) else {}
            buying_question=mixed.get("buying_request",topic_question)
            if BUYING_OTHER_SCOPE.search(shopper_budget.purchase_scope_text(buying_question) if "budget" in topics else buying_question):
                mixed.pop("buying_request",None)
                mixed.pop("buying_first",None)
                return {**dict(mode="clarify",fields=available,**source_hint,
                               message="请先选中要核对的商品规格，再查价格或库存。"),**mixed}
            return {**dict(mode="buying",fields=available,buying_topics=topics,buying_request=topic_question),
                    **source_hint,**mixed}
    if confirmed_followup:
        field=confirmed["field"]
        if field in available:
            return dict(mode="history",fields=[field,*(item for item in available if item!=field)],
                        **source_hint,**recommendation("history",[field]))
    if storefront and wants_context and split_questions:
        if (len(applicable)==1 and previous_restatement and carried["source"]==source
                and (restatement:=restored_restatement(previous_restatement,history,question,available,applicable[0]))):
            previous,outside=restatement
            if outside:
                state["restated_turn"]=previous_restatement
                return dict(mode="reference_options",fields=available,history_options=[previous.query],
                            message="刚才合并核对了一项资料。可继续核对这项，或直接提出新问题。",**source_hint)
            result=suggest_part(lane,docs,clean,state,previous,selected_quantity)
            return {**result,"referenced_question":previous.text,
                    "catalogue_context":{**result["catalogue_context"],"restated_turn":previous_restatement}}
        clauses,index=recent_parts(history,question,selector,available)
        if clauses:
            if index is None or index>=len(clauses):
                message=("上一轮有多个问题，请选择要继续核对的一项。" if index is None else
                         f"上一轮有 {len(clauses)} 项，请选择要继续核对的问题。")
                return dict(mode="reference_options",fields=available,message=message,
                            history_options=[clause.query for clause in clauses],**source_hint)
            previous=clauses[index]
            result=suggest_part(lane,docs,clean,state,previous,selected_quantity)
            output=result.get("recommendation")
            if output and not result.get("measurement_choices"):
                output["fields"]=output["fields"][:1]
            return {**result,"referenced_question":previous.text}
    recovered=None
    latest_segment=[]
    for turn in reversed(history):
        if scope_break(turn):
            break
        latest_segment.append(turn)
    segment=[*reversed(latest_segment),question]
    if selector:
        history_blocked=truncated and selector in ("first","ordinal")
        if selector=="latest" and available:
            active_segment=[correction[0] if (correction:=current_correction(turn)) else turn for turn in segment]
            ordered,reason=choose_field_from_turns(active_segment,available,available)
            if reason=="confirmed_field_followup":
                return dict(mode="history",fields=list(ordered),**source_hint,**recommendation("history",ordered[:1]))
        position=None if history_blocked else resolve_reference(turns)[0]
        if position is not None:
            previous_revision=current_correction(turns[position])
            recovered=previous_revision[0] if previous_revision else question_span(turns[position])
        elif not history_blocked and selector in ("correction","latest"):
            if selector=="correction":
                recovered=corrected_request(segment)
            else:
                identified=intent(segment)
                if identified and identified[1]:
                    recovered=identified[0]
        if not recovered and selector!="correction":
            message=("最初的问题已超出当前对话记录。可以点选保留的问题，或重新描述。"
                     if history_blocked else "请点选你指的问题，或从当前商品资料中点选规格。")
            return reference_options(message)
    else:
        recovered=corrected_request(segment)
    if recovered and (PRIVATE.search(recovered) or safety_reason([recovered]) or CHANGE_SCOPE.search(recovered)):
        return dict(mode="clarify",fields=[],message="请重新说明要核对的商品规格。涉及订单可在订单与售后查看。",**source_hint)
    if (selector=="correction" or CORRECTED_REFERENCE.search(question)) and not recovered:
        if review_choices(history):
            return reference_options("没能确定你后来改问的规格。请点选你指的问题，或重新描述。")
        return dict(mode="clarify",fields=[],message="没能确定你后来改问的规格，请把想核对的内容再说一次。",**source_hint)
    ranking_turns=[recovered] if recovered else turns
    parts=re.split(r"[,，；;]",strip_turn(question))
    if wants_context and not recovered and (SOURCE_ONLY.fullmatch(strip_turn(question)) or
            all(FILLER.fullmatch(part.strip()) or PAUSE_ONLY.fullmatch(part.strip()) for part in parts)):
        return dict(mode="directory",fields=available,**source_hint)
    # Independent questions can specify different pack counts for the same SKU. Only
    # aggregate numbers after each complete question has had a chance to resolve.
    if storefront and wants_context and not recovered and not selector:
        bundle = bundle_reply(applicable, question, selected_quantity, latest_segment[0] if latest_segment else "")
        if split_questions and (not bundle or re.search(r"[？?；;].+\S",question.strip(" 。！？!?"))):
            reply=multiple_fields(lane,docs,clean,state,available,allow_partial=retail_scope,selected_quantity=selected_quantity,
                                  retail_record=applicable[0] if retail_scope and len(applicable)==1 else None)
            if reply:
                return {**reply,**source_hint}
        if bundle:
            if bundle.get("recommendation",{}).get("fields")==["内含物品"]:
                bundle["quantity_topic"]="bundle"
            return dict(fields=available, **source_hint, **bundle)
    prompt=dict(clean,question=ranking_turns[-1])
    hint={}
    material_fields=None
    growing_place=False
    package_field=None
    rank_docs=applicable
    scoped_field = (scoped_retail_field(applicable, prompt["question"], available)
                    if retail_scope and not (recovered or selector or confirmed_followup) else None)
    if storefront and wants_context:
        retail_question=prompt["question"]
        code_question = MANUFACTURER_CODE_ASK.sub("",normalize("NFKC",retail_question).strip(),count=1)
        code_check = MANUFACTURER_CODE_CHECK.fullmatch(code_question)
        if (len(applicable)==1 and applicable[0].get("store",{}).get("source_url")
                and (code_check or MANUFACTURER_CODE_FIELD.fullmatch(code_question))):
            code=applicable[0]["fields"].get("品牌货号")
            if not code:
                return dict(mode="clarify",fields=available,**source_hint,
                            message="当前所选规格的品牌资料未列出厂商货号。")
            ranked=lane.suggest(applicable,prompt,acceptance=(-2.0,3.0))
            learned=ranked["mode"]=="model" and ranked["fields"][0]=="品牌货号"
            message=f"当前规格的品牌货号是 {code['value']}。"
            if code_check:
                documented=" ".join(normalize("NFKC",str(code["value"])).casefold().split())
                supplied=" ".join(code_check["code"].casefold().split())
                message=("货号一致。" if documented==supplied else "货号不同。")+message
            return dict(mode="model" if learned else "directory",fields=available,**source_hint,
                        qualification=message,brand_reference=True,
                        **recommendation("model" if learned else "matched",["品牌货号"]))
        if nutrition:=net_measure_price.missing_nutrition(applicable,retail_question):
            return dict(mode="clarify",fields=available,message=nutrition,**source_hint)
        if absent:=writing_unavailable(applicable,retail_question,available):
            return dict(mode="clarify",fields=available,message=absent,**source_hint)
        previous=latest_segment[0] if latest_segment and not recovered and not confirmed else ""
        stationery_reply=None
        if len(applicable)==1 and (applicable[0].get("art_evidence") or applicable[0].get("writing_evidence")):
            if split_questions and not recovered and not selector:
                stationery_reply=next_count(applicable[0],question,previous,previous_count)
            if not stationery_reply:
                stationery_reply=(writing_advice(lane,applicable,prompt,selected_quantity)
                                  or art_advice(lane,applicable,prompt,selected_quantity))
            if stationery_reply:
                if split_questions and (memo:=pending_count(stationery_reply,applicable[0],question)):
                    source_hint["catalogue_context"]={**state,"stationery_count":memo}
                return dict(fields=available,**source_hint,**stationery_reply)
        travel_reply=travel_boundary(applicable,retail_question)
        if travel_reply:
            return dict(fields=available,**source_hint,**travel_reply)
        infant_reply=infant_fit(applicable,retail_question,previous)
        if infant_reply:
            return dict(fields=available,**source_hint,**infant_reply)
        if missing:=missing_lighting_detail(applicable,retail_question,available):
            return dict(mode="clarify",fields=available,message=missing,**source_hint)
        pendant_reply=pendant_guidance(applicable,retail_question)
        if pendant_reply:
            return dict(fields=available,**source_hint,**pendant_reply)
        wall_light_reply=wall_light_guidance(applicable,retail_question)
        if wall_light_reply:
            return dict(fields=available,**source_hint,**wall_light_reply)
        peripheral_reply=peripheral_guidance(applicable,retail_question,scoped_field=scoped_field)
        if peripheral_reply:
            return dict(fields=available,**source_hint,**peripheral_reply)
        bottle_reply=bottle_guidance(applicable,retail_question)
        if bottle_reply:
            return dict(fields=available,**source_hint,**bottle_reply)
        garment_reply=garment_guidance(applicable,retail_question,available,history)
        if garment_reply:
            return dict(fields=available,**source_hint,**garment_reply)
        material_check=re.search(r"是不是(?:用)?(?:棉布|纯棉|真丝|羊毛)(?:做|织)(?:成)?的[。?？ ]*$|(?:全棉|纯棉|是棉|全麻|纯麻|羊毛|纯羊毛|化纤|聚酯纤维|真丝|棉混纺)(?:的)?(?:吗|么|吧|是不是)[?？。 ]*$",retail_question)
        if apparel_scope and len(applicable)==1 and ((material_check and not re.search(
                r"袖口|领口|里料|内衬|纽扣|口袋|拉链|(?<!是)不是|不要.{0,3}(?:全棉|纯棉)",retail_question)) or re.fullmatch(
                r"(?:请问|想问|这件|这款|商品|它|的|衣服|用的?|是|什么|哪种)*"
                r"(?:面料成分|面料|布料|料子|纤维成分|成分|材质)(?:做的?|织的?)?(?:是什么|有哪些|是什么呢|呢)?[?？。 ]*",retail_question)):
            labels=[field for field in available if field in WHOLE_MATERIAL_FIELDS]
            if len(labels)==1:
                field=labels[0]
                value=applicable[0]["fields"][field]["value"]
                ranking=lane.suggest(applicable,dict(clean,question=retail_question),history=[],acceptance=(-5.0,2.5))
                confirmed=ranking.get("mode")=="model" and ranking.get("fields",[None])[0]==field
                return dict(mode="model" if confirmed else "directory",fields=[field,*(name for name in available if name!=field)],
                            qualification=f"{field}为 {value}。",brand_reference=True,
                            **source_hint,**recommendation("model" if confirmed else "matched",[field]))
        home_reply=home_guidance(applicable,retail_question,previous)
        if home_reply:
            return dict(fields=available,**source_hint,**home_reply)
        if boxes:=retail_box_count(applicable,retail_question,selected_quantity):
            return dict(fields=available,**source_hint,**boxes)
        clauses=re.split(r"[，,。；;？！?]",retail_question.rstrip("，,。；;？！? "))
        final_clause=clauses[-1]
        tea_question=final_clause if any(DEFERRED_QUESTION.match(clause.strip()) for clause in clauses[:-1]) else retail_question
        asks_bag_count=TEA_BAG_COUNT.search(tea_question)
        tea_count=all(row.get("tea_bag_count") for row in applicable)
        if tea_count and TEA_CUP_YIELD.search(tea_question) and not asks_bag_count and not any("冲泡份数" in row["fields"] for row in applicable):
            return dict(mode="clarify",fields=available,**source_hint,
                        message="商品规格标的是茶包个数。当前规格资料未列出可冲泡的杯数。")
        if tea_count and (asks_bag_count or re.search(r"一共|总共|合计|数量|包数",tea_question)):
            count_role=("一份商品内的茶包数量","每盒或每袋里有几个茶包","按选购份数折算一共收到多少小包茶")
            rank_docs=[dict(row,roles={**row.get("roles",{}),"包装规格":count_role}) for row in applicable]
        if asks_bag_count:
            if tea_count and not re.search(r"克|毫升|盎司|咖啡因|赠送|附赠|送的",retail_question):
                package_field="包装规格"
                if len(applicable)==1:
                    hint["quantity_topic"]="tea_bags"
                    each=applicable[0]["tea_bag_count"]
                    packs=[match[1] for match in shopper_quote.QUANTITY.finditer(tea_question)
                           if match[2] in ("盒","份")]
                    count=number(packs[0]) if len(packs)==1 and not shopper_quote.UNCERTAIN.search(tea_question) else None
                    hint["qualification"]=f"当前规格每份含 {each} 个茶包。"
                    if count and count>1:
                        hint["qualification"]+=f"按提问中的 {count} 份计算，共 {count*each} 个茶包。"
            if tea_count and re.search(r"(?:如果|假如|要是|买|选|拍).{0,4}[零一二两三四五六七八九十百\d]+\s*(?:份|套|组|盒)",retail_question):
                hint.setdefault("qualification","下方合计按当前所选份数计算。可在商品数量处调整后核对。")
            if not tea_count and all("产品形态" in row["fields"] for row in applicable):
                return dict(mode="clarify",fields=available,**source_hint,
                            message="当前规格没有标明每份有几个茶包，可核对包装规格和产品形态。")
        if {"单罐标示重量","每份罐数"}.issubset(available):
            if JAR_WEIGHT.search(retail_question) and PACKED_WEIGHT.search(retail_question):
                return dict(mode="clarify",fields=available,**source_hint,
                            message="当前资料只有酱料的净含量，未提供含罐子和外包装的毛重。")
            if NUTRIENT_QUANTITY.search(retail_question):
                return dict(mode="clarify",fields=available,**source_hint,
                            message="当前规格的资料未列出所问的营养成分含量。")
            if JAR_COUNT.search(retail_question):
                package_field="每份罐数"
            elif JAR_WEIGHT.search(retail_question):
                package_field="单罐标示重量"
            elif "风味" in available and SAUCE_TASTE.search(final_clause):
                package_field="风味"
            if package_field in ("单罐标示重量","每份罐数") and re.search(r"(?:如果|假如|要是|打算|要买|想买).{0,8}[0-9一二两三四五六七八九十]+\s*(?:份|套|组)",retail_question):
                hint["qualification"]="合计按商品页当前所选数量折算。要核对其他数量，可先调整购买数量。"
        if ORIGIN_DOCUMENT.search(final_clause) and not any(ORIGIN_DOCUMENT.search(f) for f in available):
            return dict(mode="clarify",fields=available,**source_hint,
                        message="当前商品资料未提供可核对的产地证明文件。")
        if (INGREDIENT_SOURCE.search(final_clause) and all(row.get("category")=="调味酱" for row in applicable)
                and not any(re.search(r"(?:原料|配料).*产(?:地|区)",field) for field in available)):
            note="当前资料未单列这项配料的产地。"
            if "产地" in available:
                note+="商品页的产地标示对应整罐调味酱。"
            return dict(mode="clarify",fields=available,message=note,**source_hint)
        asked_origin=(GROWING_PLACE.search(final_clause) or
                      (GROWER_PREFERENCE.search(retail_question) and PLACE_REFERENCE.fullmatch(final_clause.strip())))
        growing_place=(asked_origin and
                       all(row.get("category")=="调味料" for row in applicable) and
                       bool({"形态","品种"}.intersection(available)))
        if growing_place and "产地" not in available:
            return dict(mode="clarify",fields=available,**source_hint,
                        message="当前规格的商品资料未列出种植产地。")
        duration_fields=[field for field in available if field in {"标示电池续航","电池续航","续航时间"}]
        if (duration_fields or "电池容量" in available or "电池规格" in available):
            request=strip_turn(re.split(r"[,，]",retail_question)[-1])
            if ((RUN_DURATION.search(request) or BATTERY_LIFE_LABEL.fullmatch(request))
                    and re.search(r"续航|满电|充满|充一次|一次充电|电池|背光|开灯|待机|不插电|无线播放|电(?:还)?能",retail_question)
                    and not re.search(r"保修|寿命|充电(?:要|得|需要|时间|速度|能用)|充满(?:要|需要)|售后",request)):
                if len(duration_fields)==1:
                    return dict(mode="directory",fields=available,**source_hint,
                                qualification="可核对品牌标示的续航，实际时长取决于使用条件。",
                                **recommendation("matched",duration_fields))
                if not duration_fields:
                    return dict(mode="clarify",fields=available,**source_hint,
                                message="当前规格未列出续航时长，无法根据电池规格确定能使用多少小时。")
        if MOUNTING_VARIATION.search(retail_question) and MOUNTING_LOAD.search(retail_question):
            return dict(mode="clarify",fields=available,**source_hint,
                        message="现有资料无法确认你描述的安装方式能承受多少重量。商品页的承重标示只适用于品牌说明的安装条件。")
        if PHOTO_REFERENCE.search(retail_question) and PHOTO_PACKAGE_REQUEST.search(retail_question):
            contents=[field for field in available if PACKAGE_CONTENTS.search(field)]
            if contents:
                return dict(mode="directory",fields=available,**source_hint,**recommendation("matched",contents[:1]))
            return dict(mode="clarify",fields=available,**source_hint,
                        message="当前规格的资料未列出包装内容，无法确认图中物品是否随货附带。")
        if bound_field:=exact_reference(applicable,retail_question,available):
            ranked=lane.suggest(applicable,prompt,history=[],acceptance=(-5.0,1.5))
            learned=ranked["mode"]=="model" and ranked["fields"][0]==bound_field
            return dict(mode="model" if learned else "directory",fields=available,**source_hint,
                        **recommendation("model" if learned else "matched",[bound_field]))
        if MATERIAL_REQUEST.search(retail_question):
            component=component_material(retail_question,available)
            if component is not None:
                labels,note=component
                if labels:
                    ordered=[*labels,*(field for field in available if field not in labels)]
                    return dict(mode="directory",fields=ordered,qualification=note,**source_hint,
                                **recommendation("matched",labels))
                return dict(mode="clarify",fields=available,message=note,**source_hint)
            material_fields={field for field in available if MATERIAL_FIELDS.search(field)}
        if fixture:=retail_fixture_advice(lane,applicable,prompt,material=bool(material_fields)):
            return dict(fields=available,**source_hint,**fixture)
        if material_fields is not None and not material_fields:
            return dict(mode="clarify",fields=available,**source_hint,
                        message="当前规格的资料没有公布所问材质。")
        if absent:=unavailable_topic(applicable,retail_question,available):
            return dict(mode="clarify",fields=available,message=absent,**source_hint)
        if (apparel_scope and APPAREL_FIT_REQUEST.search(retail_question)
                and not any(APPAREL_FIT_EVIDENCE.search(field) for field in available)):
            return dict(mode="clarify",fields=available,**source_hint,
                        message="当前只列出品牌的尺码标示，缺少核对这项合身、换算或实测问题所需的资料。")
        if retail_scope:
            if "咖啡因标示" in available and "咖啡因含量" not in available and CAFFEINE_AMOUNT.search(retail_question):
                return dict(mode="clarify",fields=available,**source_hint,
                            message="品牌资料仅给出咖啡因标示，未列明每杯或每份的具体含量。")
            if "袜筒高度" in available and SOCK_HEIGHT_AMOUNT.search(retail_question):
                sock_heights=[row["fields"]["袜筒高度"] for row in applicable if "袜筒高度" in row["fields"]]
                if all(not re.search(r"[0-9]",str(height["value"])) for height in sock_heights):
                    return dict(mode="clarify",fields=available,**source_hint,
                                message="当前规格的资料列出的是袜筒类型，未提供该规格的实测长度。")
            if "纤维标示" in available and FIBER_FRACTION.search(retail_question):
                fibers=[row["fields"]["纤维标示"] for row in applicable if "纤维标示" in row["fields"]]
                if all(not re.search(r"[%％]",str(fiber["value"])) for fiber in fibers):
                    return dict(mode="clarify",fields=available,**source_hint,
                                message="当前规格的资料列出了纤维名称，未提供成分比例。")
        missing=[part for part,fields in part_quantities(prompt["question"],available).items() if not fields]
        if missing:
            return dict(mode="clarify",fields=available,**source_hint,
                        message=f"现有资料未列明{'、'.join(missing)}的数量，可继续核对下方已公布的项目。")
    if wants_context and not source and not recovered and not selector:
        tip=fit_advice(question)
        tools=check_inputs(applicable)
        sale_units={path["sale_unit"] for path in tools["paths"]}
        if sale_units and fits_published_sale_unit(question,sale_units) and pack_advice(question):
            hint["fit_help"]="purchase"
        elif compatibility_advice(question) and any(row.get("interface_profile") for row in applicable):
            hint["fit_help"]="interface"
        elif tip=="space" and tools["space"]:
            hint["fit_help"]="space"
        elif tip=="accessory" and any("接口" in row["fields"] and row["fields"]["接口"]["unit"]=="code"
                                      for row in applicable):
            hint["fit_help"]="accessory"
        if storefront:
            if PATH_OR_LOAD.search(question):
                return dict(mode="clarify",fields=available,**source_hint,
                            message="搬运、承重和安装条件需单独核对。可先点选下方已公布的商品资料。")
            if UNKNOWN_VERSION.search(question) and RELATION.search(question) and any(
                    row.get("interface_profile") for row in applicable):
                return dict(mode="clarify",fields=available,**source_hint,
                            message="请先核对另一件商品铭牌上的型号或版本，再选择对应规格。")
            tool=hint.get("fit_help")
            if tool=="interface" or (tool in (None,"accessory") and compatibility_eligible(question)):
                pairs=counterpart_options(docs,applicable)
                if pairs and pairs["options"]:
                    preferred=mentioned_counterpart(question,pairs["options"])
                    if tool=="interface" or preferred:
                        check=dict(kind="interface",basis="model" if tool=="interface" else "catalogue",**pairs)
                        if preferred:
                            check["preferred"]=preferred
                        return dict(mode="calculation",fields=available,calculation=check,**source_hint)
                elif tool=="interface":
                    return dict(mode="clarify",fields=available,**source_hint,
                                message="当前规格缺少可核对的配件和主体版本资料。")
            if tool in ("space","purchase"):
                check=dict(kind=tool,basis="model")
                if tool=="purchase":
                    check["paths"]=tools["paths"]
                return dict(mode="calculation",fields=available,calculation=check,**source_hint)
            if tip=="space":
                return dict(mode="clarify",fields=available,**source_hint,
                            message="当前规格的外宽、外高和外深资料不齐，暂无法核算摆放空间。")
            if tools["space"] and NO_MEASURE.search(question) and fit_rule(question)=="space":
                return dict(mode="calculation",fields=available,
                            calculation=dict(kind="space",basis="measure"),**source_hint)
    if storefront and wants_context:
        if MEASUREMENT_DEPENDENCY.search(prompt["question"]):
            return dict(mode="clarify",fields=available,**source_hint,
                        message="需要先核对计算依据。现有资料无法确认这个换算在所述条件下成立。")
        if CONDITIONAL_START.match(prompt["question"]) and asks_use_outcome(prompt["question"]):
            return dict(mode="clarify",fields=available,**source_hint,
                        message="当前规格的资料无法确认你描述的使用情况。可以继续核对已公布的规格。")
    measurement_record=(applicable[0] if storefront and wants_context and not source and not recovered
                        and not selector and not confirmed_followup and len(applicable)==1
                        and applicable[0]["id"].startswith("SIM-PLUS-") else None)
    if measurement_record:
        if unavailable:=missing_information(question,available):
            return dict(mode="clarify",fields=available,message=unavailable,**source_hint)
        measurements=[(field,answer) for field,datum in measurement_record["fields"].items()
                      if (answer:=scoped_quantity(question,field,datum))]
        if len(measurements)==1:
            field,answer=measurements[0]
            # An explicit dimension starts a new scope within the same product.
            # Short follow-ups still use the ordinary history-aware ranker.
            ranking=lane.suggest(applicable,dict(clean,question=question),history=[])
            learned=ranking["mode"]=="model" and ranking["fields"][0]==field
            ordered=[field,*(name for name in available if name!=field)]
            return dict(mode="model" if learned else "directory",fields=ordered,qualification=answer,
                        **source_hint,**recommendation("model" if learned else "matched",[field]))
    if storefront and not recovered and not selector and scoped_field not in RETAIL_HEIGHT_FIELDS:
        measure=measurement_scope(question,available)
        if measure:
            decision, options=measure
            candidates=[field for field,_,_ in options]
            ordered=[*candidates,*(field for field in available if field not in candidates)]
            if decision=="missing":
                return dict(mode="clarify",fields=available,**source_hint,
                            message="当前规格的资料未明确列出这一测量范围。可以核对其他已公布的项目。")
            if decision=="matched":
                return dict(mode="directory",fields=ordered,**source_hint,**recommendation("matched",candidates))
            return dict(mode="measurement_choices",fields=ordered,measurement_choices=measurement_choices(options),**source_hint,
                        message="这些项目的测量范围不同。请选你要核对的一项。")
    _, directory_reason=choose_field_from_turns(ranking_turns,available,available)
    # The margin is required only for the newly described public retail fields.
    apparel_label=apparel_label_ranking(prompt["question"],available) if apparel_scope and retail_scope else None
    if (apparel_label and apparel_label[0] in {"尺码","尺寸"} and not recovered and not selector
            and APPAREL_UNAMBIGUOUS_SIZE_LABEL.search(prompt["question"])):
        field=apparel_label[0]
        return dict(mode="directory",fields=[field,*(name for name in available if name!=field)],
                    **source_hint,**recommendation("matched",[field]))
    acceptance=apparel_label[1] if apparel_label else (-2.0,3.0)
    if len(applicable)==1 and applicable[0].get("travel_evidence") and travel_evidence_query(prompt["question"],applicable[0]):
        acceptance=(-5.0,1.5)
    ranking_options={"acceptance":acceptance} if retail_scope else {}
    standalone = not FOLLOWUP.fullmatch(strip_turn(prompt["question"]))
    if scoped_field and standalone:
        ranking_options["scoped_field"] = scoped_field
    relevance_check = bool(measurement_record and standalone
                           and (not history or len(strip_turn(question)) >= 8))
    if relevance_check:
        ranking_options["verify_relevance"]=True
    # Explicit retail questions refer to the selected SKU and should not inherit
    # an unrelated previous specification. Resolved references already use one turn.
    model_turns=ranking_turns[-1:] if standalone and (retail_scope or relevance_check) else ranking_turns
    if (storefront and wants_context and len(applicable)==1 and not (selector or recovered or confirmed_followup)
            and not FOLLOWUP.fullmatch(strip_turn(question))):
        method=preparation_ranking.suggest_method(lane,applicable[0],clean)
        if method:
            state["preparation_turn"]={"sku":applicable[0]["id"],"question":body["question"]}
            return dict(fields=available,**source_hint,**method)
    initial=(dict(mode="directory",fields=available) if wants_context and directory_reason!="v169"
             else lane.suggest(rank_docs,prompt,history=model_turns[:-1],**ranking_options))
    if scoped_field == "传感器" and standalone and not initial.get("model_preparing"):
        record=applicable[0]
        sensor=record["store"]["attributes"].get(scoped_field)
        if sensor and sensor==record["fields"][scoped_field]["value"]:
            learned=initial["mode"]=="model" and initial["fields"][:1]==[scoped_field]
            return dict(mode="model" if learned else "directory",fields=available,**source_hint,
                        qualification=f"当前所选规格标注的传感器为 {sensor}。",brand_reference=True,
                        **recommendation("model" if learned else "matched",[scoped_field]))
    if package_field and (initial["mode"]!="model" or not initial["fields"] or initial["fields"][0]!=package_field):
        return dict(mode="directory",fields=[package_field,*(f for f in available if f!=package_field)],
                    **source_hint,**hint,**recommendation("matched",[package_field]))
    if growing_place and (initial["mode"]!="model" or not initial["fields"] or initial["fields"][0]!="产地"):
        return dict(mode="directory",fields=["产地",*(f for f in available if f!="产地")],**source_hint,
                    **recommendation("matched",["产地"]))
    if initial["mode"]=="model" and (
            (apparel_label and initial["fields"][0]!=apparel_label[0]) or
            (material_fields is not None and initial["fields"][0] not in material_fields)):
        initial=dict(mode="directory",fields=available)
    if initial.get("field_scope_unresolved"):
        return dict(mode="directory",fields=available,field_scope_unresolved=True,
                    message="当前规格暂未找到能回答这条问题的资料。可以换个问法，或点选目录中的资料核对。",
                    **source_hint)
    if storefront and wants_context and initial.get("model_preparing"):
        return dict(mode="directory",fields=available,model_preparing=True,**source_hint,
                    message=MODEL_PREPARING_MESSAGE)
    fields=initial["fields"]
    if not fields:
        return dict(mode="clarify",fields=[],message="当前资料没有可核对的规格字段。",**source_hint)
    order,reason=choose_field_from_turns(ranking_turns,fields,fields)
    mode="history" if reason=="confirmed_field_followup" else initial["mode"]
    if reason=="v169":
        descriptions={name:role[1] for row in applicable for name,role in row.get("roles",{}).items()}
        order,carried=promote(model_turns,order,descriptions)
        if carried:
            mode="history"
    resolved_mode="history" if recovered and selector=="latest" else "recovered" if recovered else mode
    model_fields=order[:1] if retail_scope else order[:2]
    if material_fields is not None:
        model_fields=tuple(field for field in model_fields if field in material_fields)
    if revision:
        model_fields=tuple(field for field in model_fields if field not in revision[1] or field in question)[:1]
    suggested = (recommendation("history",order[:1]) if reason=="confirmed_field_followup" else
                 recommendation("matched",order[:1]) if reason=="explicit_quantity" else
                 recommendation("model",model_fields) if initial["mode"]=="model" and order[0]==fields[0] and model_fields else {})
    if storefront and not retail_scope and suggested.get("recommendation",{}).get("basis")=="model":
        pair=measurement_pair(order[:2])
        if pair:
            hint.update(measurement_choices=measurement_choices(pair),
                        message="模型找到了两个测量范围不同的项目。请选择一项核对。")
    if (storefront and wants_context and resolved_mode=="directory" and not suggested
            and (QUESTION_CUE.search(prompt["question"]) or prompt["question"].rstrip().endswith(("？","?")))
            and not DIRECTORY_CHOICE.search(prompt["question"])):
        hint["message"]=DIRECTORY_FALLBACK_MESSAGE
    if (apparel_scope and retail_scope and len(applicable)==1 and not recovered and not selector
            and suggested.get("recommendation")=={"basis":"model","fields":["品牌页标示成分"]}
            and re.search(r"(?:面料|成分|水洗)(?:标签|标).{0,8}(?:写|标|列)",question)
            and not re.search(r"袖口|领口|里料|内衬|纽扣|口袋|拉链|填充",question)):
        label=applicable[0]["fields"]["品牌页标示成分"]["value"]
        hint.update(qualification=f"品牌页标示成分为 {label}。",brand_reference=True)
    result=dict(mode=resolved_mode,fields=list(order),**source_hint,**hint,**suggested)
    if storefront and wants_context:
        return art_qualify(applicable,travel_qualify(applicable,prompt["question"],result))
    return result
