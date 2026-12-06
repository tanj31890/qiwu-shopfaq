"""Recognize a requested object, property and basis for reviewed catalogue fields."""

from dataclasses import dataclass
import re


INTRODUCTION = re.compile(
    r"^(?:[\s,，:：]+|请(?:问|帮我)?|麻烦(?:帮我)?|帮我(?:看下|核对|查一下)?|"
    r"(?:我)?(?:只想|就想|想)(?:知道|确认|问|查|核对)(?:一下)?|"
    r"我就问|只问|只查|另问|再问|改问|更正为|改成|换成|核对|确认|顺便(?:问)?|(?:这|该)(?:一)?款(?:的)?|的|"
    r"(?:原厂|厂家|官方)(?:的)?(?:页面|资料)(?:上|里)(?:标的|写的|列的)?[，,\s]*)+"
)
JOIN = r"[\s,，]*(?:(?:的|它|本身|本体)[\s,，]*)?(?:(?:究竟|到底|具体)[\s,，]*)?"
DEICTIC = r"(?:(?:这|那)(?:一)?(?:块|片|个|只|条)(?:的)?)?"
CAPACITY_LIMIT = r"(?:(?:标称|额定|参考|大概|大约|最多|最高|顶多|最大|能|可(?:以)?)){0,5}"
MASS = r"公斤|千克|kg|克|斤"
WEIGHT_LIMIT = (rf"(?:一整[块片]|整[块片]|单[块片])?{CAPACITY_LIMIT}(?:承重|承受|负担|承托|承载|支撑|"
                rf"撑得住|顶得住|顶住|放置?|摆|压|压重|搁|托|托得住)(?:上限|的上限|得下|得住|得动|上)?"
                rf"(?:是|为|有|大约|大概|约)?(?:几\s*(?:{MASS})|多少(?:\s*(?:{MASS}))?|多重)(?:的?(?:书|书本|东西))?")
MATERIAL = (r"(?:(?:的)?(?:材质|材料|用料|面料|布料|织物|成分)(?:是|用的)?|"
            r"(?:是)?(?:由|用|拿)?(?:的是|的是用)?)(?:什么|啥|哪(?:一)?种)"
            r"(?:纤维|织物|布(?:料)?|面料|材料|塑料|料子?|成分|材质)?(?:织成|织的|做(?:出来)?(?:的|成)|制成|制作的)?的?")
CAPACITY = (r"(?:(?:按(?:标称|额定)?体积|一起|合起来|一共|总共|总的|正常装载时|能|可以|"
            r"标称|额定|最多|最高|大约|大概|总的)){0,6}(?:容积|容量|能容纳|容纳|装|收纳|放|算)"
            r"(?:的上限|上限|得下|能有)?(?:是|为|有|大概|约)?(?:几|多少)\s*(?:公?升|l)")
LENGTH = (r"(?:标称)?(?:长度|内长|全长)?(?:是|为|有|(?:能)?量到|大约|大概)?"
          r"(?:多长|(?:多少|几)\s*(?:英寸|厘米|公分|毫米|寸))")
BARE_MASS = rf"(?:总重|净重|重量|自重)?(?:是|为|有|大概|约)?(?:多重|多沉|(?:多少|几)\s*(?:{MASS}))"

SHELF = (rf"(?:(?:书架|书柜)(?:里|里面|上|中)(?:的)?)?(?:(?:每|单)(?:一)?(?:块|片|层)?(?:隔板|层板|搁板)|"
         rf"{DEICTIC}(?:托(?:着|住)|承托|用来(?:摆|放|搁)|摆|放|搁放|搁)(?:书(?:本|籍)?|东西)(?:用)?的"
         rf"{DEICTIC}(?:横板|层板|隔板|搁板|板子|板)|(?:每|单)(?:个|一)?(?:横格|层格)的(?:横板|层板))")
SHORTS = r"(?:(?:原装|原来的)?(?:短裤|裤子|裤腿|裤身)(?:的|上)?|外裤(?:的)?)?"
FABRIC = r"(?:的)?(?:(?:这|那)(?:一)?(?:层|面|块)(?:布|织物|网布|料子?|面料)?)?"
OUTER = rf"{SHORTS}(?:最?外(?:层|面|头|侧)|朝外|露在外面|在外面挡风|摸在外面){FABRIC}(?:的?主布)?"
LINER = (rf"{SHORTS}(?:里衬|内衬|里面(?:直接)?贴(?:着|住)(?:腿|皮肤)|贴(?:着|住)(?:大腿|腿|皮肤)){FABRIC}|"
         rf"{SHORTS}外层(?:布料|面料|布|织物)里面(?:那|这)(?:一)?层贴(?:着)?(?:大腿|腿|皮肤)(?:的)?(?:网布|布|织物)")
PANTS_LEG = r"(?:(?:这|那|任意)?一条)?裤腿(?:的)?"
INNER_SEAM = (rf"{PANTS_LEG}(?:内边|里边|里侧|内侧|靠(?:近|着)另一条腿)(?:的)?"
              rf"(?:(?:那|这)(?:条|道)缝(?:线)?)?(?:从(?:裆底|裤裆|裆部)(?:往下)?(?:量|一直)?到(?:裤脚|裤口|脚口|下摆))?")
BAG = r"(?:(?:这|那)(?:一)?(?:只|个|款))?(?:整个背包|背包|包身|包体|包的主体|包)"
BOTTLE_POCKETS = (
    r"(?:(?:原厂|出厂)(?:自带)?(?:的)?|自带(?:的)?)?(?:左右(?:两边|两侧)?|两边|两侧)"
    r"(?:原厂(?:的)?|原配(?:的)?|自带(?:的)?|的)?(?:那|这)?(?:两[只个])?"
    r"(?:水[壶瓶杯]袋|瓶袋|(?:插|装|放)水[壶瓶杯]用?(?:的)?(?:兜|袋|口袋))"
)
INCLUDE = (rf"(?:(?:把|连(?:着|同)?)?{BOTTLE_POCKETS}(?:也|都)?(?:算(?:上|进来|在内)|"
           rf"计(?:入|在内)|并(?:入|进来|进去)|一块算)|(?:算上|含|包括|一块算进去){BOTTLE_POCKETS})")
EXCLUDE = (rf"(?:{BOTTLE_POCKETS}(?:都)?(?:不(?:算|计)(?:在内|进去|入)?|"
           rf"除外)|不(?:算|计入|包括|含){BOTTLE_POCKETS})")
BAG_VOLUME_FIELDS = frozenset({"bag_volume_core", "bag_volume_all"})
TEXTILE_FIELDS = frozenset({"shell_fiber", "liner_fiber"})
TEXTILE_COMPONENT = re.compile(rf"(?:车线|缝线|接缝|缝合线|裤绳|抽绳|腰绳|松紧带|包边|缝边|粘合层|胶条){JOIN}{MATERIAL}$")
POCKET_VOLUME = re.compile(
    rf"(?:(?:只|仅)(?:计算|算|问|看|查|量))?"
    rf"(?:{BOTTLE_POCKETS}|水[壶瓶杯]袋|侧边(?:袋|兜)){JOIN}(?:单独|各自|自身|自己)?{CAPACITY}"
)
GENERAL_BAG_VOLUME = re.compile(
    rf"(?:(?:{BAG}){JOIN})?(?:{CAPACITY}|(?:容量|容积)(?:是)?(?:多[大小]|多少|分别是多少|怎么量的)?)"
)
LID = (rf"(?:(?:收纳盒|储物箱|储物盒|盒子)(?:上|口|的)?)?(?:盒盖|盖子|"
       rf"(?:合在|扣住|盖住|压在)(?:盒子|盒口|箱口|盒身)(?:上|顶部)?的{DEICTIC}(?:盖|盖片|盖板|整片))")
BARE_TOOL = (rf"(?:(?:(?:这|那)(?:一)?台)?{DEICTIC}(?:机身|机器|工具|电钻)(?:本体|本身)?[\s,，]*"
             rf"(?:不(?:带|装|计|加|算)(?:上)?电池|电池不计入)|"
             rf"不(?:带|含|装)电池的?{DEICTIC}(?:机身|机器|工具|电钻)|(?:裸机|空机))")

# These questions state the object and the property separately, often with a
# manufacturer attribution in between. Preserve the original object and basis.
RANKED_INTRODUCTION = re.compile(r"^(?:[\s，,:：]+|我(?:想|只想)?(?:看|问|查)(?:一下|下)?|"
                                 r"(?:想|请)?(?:请教|问问)|请帮忙(?:看|查|核对)(?:一下)?)+")
MANUFACTURER_VALUE = r"(?:(?:厂里|厂家|品牌方|原厂|厂商|官方)(?:给|刊载|标明|标注|选(?:用)?|公布|登记|写|标)的?)?"
RANKED_SHELF = (rf"(?:{SHELF}|(?:(?:书架|书柜)(?:里|里面|中)(?:的)?)?"
                rf"(?:中间|里面|内侧)?(?:水平|横着|平着)?(?:用来)?(?:放|搁|摆|托着|承托)"
                rf"(?:书本?|书籍|东西)(?:用)?的?{DEICTIC}(?:横板|层板|隔板|搁板|板子|板))")
PROPERTY_VALUE = r"(?:到底|具体|究竟)?(?:能有|标的是|标为|写的是|是为|是|为|有|大约|约)?"
RANKED_LOAD = (rf"(?:额定|标称|标准|最大|最高)(?:承重|负重|载荷|负荷|承载(?:量|上限)|承受重量)"
               rf"(?:的)?{PROPERTY_VALUE}(?:多少\s*(?:{MASS})?|几\s*(?:{MASS})|多重)")
RANKED_MATERIAL = (r"(?:所选|选用|采用)?(?:构成|主要)?(?:面料|材料|材质|织物成分|纤维(?:原料|成分)|塑料类型|原料)"
                   r"(?:的)?(?:用的是|选的是|是|为)?(?:什么|啥|哪一种|哪种|哪一类)(?:料|材料|纤维|布料|材质|塑料)?")
RANKED_VOLUME = rf"(?:额定|标称|标准|最大|合计|总)?(?:容量|容积|体积){PROPERTY_VALUE}(?:几|多少)\s*(?:公?升|l)"
RANKED_MASS = rf"(?:额定|标称|出厂)?(?:整机|本体)?(?:净质量|净重|自重|重量){PROPERTY_VALUE}(?:多重|几\s*(?:{MASS})|多少\s*(?:{MASS})?)"
RANKED_LENGTH = rf"(?:沿缝|标称)?(?:长度|内长|全长){PROPERTY_VALUE}(?:多长|(?:多少|几)\s*(?:英寸|厘米|公分|毫米|寸))"


@dataclass(frozen=True)
class DocumentedField:
    publisher: str
    section: str
    label: str
    unit: str
    request: re.Pattern
    ranked_request: re.Pattern | None

    def describes(self, row):
        return (row.get("source_group"), row.get("source_section"), row["label"], row["unit"]) == (
            self.publisher, self.section, self.label, self.unit
        )

    def matches(self, row, question):
        return self.describes(row) and self.request.fullmatch(question) is not None


def _field(publisher, section, label, unit, owner, predicate, *, basis="", ranked=None, ranked_owner=None):
    # An explicit basis belongs between the owner and the requested quantity.
    condition = rf"{JOIN}(?:{basis})" if basis else ""
    request = re.compile(rf"(?:{owner}){condition}{JOIN}(?:{predicate})")
    ranked_request = (re.compile(rf"(?:{ranked_owner or owner}){condition}{JOIN}{MANUFACTURER_VALUE}(?:{ranked})")
                      if ranked else None)
    return DocumentedField(publisher, section, label, unit, request, ranked_request)


FIELDS = {
    "shelf_load": _field("ikea-cn", "商品尺寸", "每块搁板承重上限", "公斤", SHELF, WEIGHT_LIMIT,
                         ranked=RANKED_LOAD, ranked_owner=RANKED_SHELF),
    "shell_fiber": _field("patagonia-us", "Fabric Details", "表层织物", "", OUTER, MATERIAL, ranked=RANKED_MATERIAL),
    "liner_fiber": _field("patagonia-us", "Quick-Dry Mesh Liner", "内衬构成", "", LINER, MATERIAL, ranked=RANKED_MATERIAL),
    "inseam": _field("patagonia-us", "Inseam Length", "裤腿内长", "英寸", INNER_SEAM, LENGTH, ranked=RANKED_LENGTH),
    "bag_volume_core": _field("decathlon-uk", "How is volume measured?", "主体计量容积", "升", BAG, CAPACITY,
                              basis=EXCLUDE, ranked=RANKED_VOLUME),
    "bag_volume_all": _field("decathlon-uk", "How is volume measured?", "含外侧水壶袋的总容量", "升", BAG, CAPACITY,
                             basis=INCLUDE, ranked=RANKED_VOLUME),
    "lid_material": _field("ikea-cn", "环境和材料", "盒盖材质", "", LID, MATERIAL, ranked=RANKED_MATERIAL),
    "tool_body_mass": _field("bosch-jo", "Technical data / Weight excl. battery", "不带电池的工具重量", "公斤", BARE_TOOL,
                             BARE_MASS, ranked=RANKED_MASS),
}


def documented_field(row, text):
    """An attested role and value request must account for the entire question."""
    field = FIELDS.get(row["field"])
    if field is None:
        return False
    return field.matches(row, _question(text))


def ranked_documented_field(row, text):
    field = FIELDS.get(row["field"])
    if field is None or field.ranked_request is None or not field.describes(row):
        return False
    if row["field"] == "shelf_load":
        text = re.sub(r"^[\s,，]*(?:宜家\s*)?(?:毕利|billy)(?=[\s,，:：])[\s,，:：]+", "", text, count=1)
    question = _question(RANKED_INTRODUCTION.sub("", text))
    return field.ranked_request.fullmatch(question) is not None


def _question(text):
    return INTRODUCTION.sub("", text).strip(" ，,。？！?!呢吗啊呀")


def undocumented_component_fields(text):
    """Prevent a nested component from using the enclosing part's record."""
    question = _question(text)
    if POCKET_VOLUME.fullmatch(question):
        return BAG_VOLUME_FIELDS
    if TEXTILE_COMPONENT.search(question):
        return TEXTILE_FIELDS
    return frozenset()


def general_bag_volume_request(text):
    return GENERAL_BAG_VOLUME.fullmatch(_question(text)) is not None
