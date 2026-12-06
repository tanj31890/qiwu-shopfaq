"""Supplement routing text with reusable speech-act and comparison features."""
import re
from unicodedata import normalize

from variant_frames import semantic_text

# Each cue is a model feature; co-occurring observations remain available.
CUES = (
    ("设想", r"如果|假如|假设|要是|万一|倘若|的话|还没(?:有)?(?:买|下单|决定)|购买前"),
    ("转述", r"听说|据说|评价|评论|有人说|别人|同事说|朋友说"),
    ("查询", r"库存|有货|现货|多少钱|价格|发货时间|什么时候发|尺寸参数|怎么清洁|水洗|怎么护理|怎么保养|推荐|下载|是什么意思"),
    ("相符", r"对得[上起]|一致无误|正合适|没有问题|没有差别|照单发|没发错|完全相同|一模一样"),
    ("责任", r"手滑|选错|点错|拍错|买错|勾错|按错|错点|我自己|怪我|我本来|本来想|原本想"),
    ("冲突", r"不一致|不一样|对不上|却是|却成|变成|却给|明明|并非|反而"),
)
CUES = tuple((tag, re.compile(pattern)) for tag, pattern in CUES)


CHOICE_VALUE = re.compile(r"蓝色|绿色|金色|银色|小码|大码|短款|长款|圆领|方领|一升装|半升装|白色|黑色|灰色|杏色|酒红|藏青|亮面|哑光|短袖|长袖|中号|小号|大号|(?<![A-Za-z])[SML](?![A-Za-z])")
RELATIONS = (
    ("追问商品", r"怎么洗|怎么保养|怎么保温|价钱|护理|能不能洗|适合|保修|退换条件|有什么区别"),
    ("双方相符", r"一致|相符|相同|就是|都写|都是|合适|发得对|发对|按单|没发错|没弄错|没毛病"),
    ("实物损伤", r"裂|碎|破|压扁|缺|少一件"),
    ("页面信息", r"展示|详情图|网页|示意图|图片"),
    ("预期情况", r"要是|如果|万一|的话|担心|还没|怕|听说|评论"),
)
RELATIONS = tuple((tag, re.compile(pattern)) for tag, pattern in RELATIONS)

def routing_text(text):
    normalized = semantic_text(normalize("NFKC", text))
    cues = [tag for tag, pattern in CUES if pattern.search(normalized)]
    values = CHOICE_VALUE.findall(text)
    if len(values) >= 2:
        cues.append("重复取值" if len(set(values)) == 1 else "多个取值")
    cues.extend(tag for tag, pattern in RELATIONS if pattern.search(text))
    return " ".join([normalized, *cues])
