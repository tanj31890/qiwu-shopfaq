"""Closed, bilingual property and qualifier vocabulary backed by installed source contracts."""
from dataclasses import dataclass
import re
import unicodedata

from catalogue_html_specs import MATERIALS
from catalogue_source_table import field_forms


def norm(text):
    return unicodedata.normalize('NFKC',text).strip().casefold()


def literal(form):
    return re.escape(form).replace(r'\ ',r'\s*')


AXES={
    'frequency':(r'(?<![\w.])\d+(?:\.\d+)?\s*ghz\b',),
    'network_role':(r'(?<![a-z])lan(?![a-z])',r'(?<![a-z])wan(?![a-z])'),
    'material':tuple(MATERIALS.values()),
}
VALUE=re.compile(r'(?<![a-z0-9.])(\d+(?:\.\d+)?)\s*ghz(?![a-z])|(?<![a-z])(lan|wan)(?![a-z])',re.I)
QUALIFIER_SPEECH=re.compile(r'确认|选定|选择|核对|核实|查询|只问|选|看|查|问|指|按|取|用|材料|材质|频段|频率|波段|网络|网口|接口|类型|工况|条件|口径|这次|这回|此次|本次|当前|现在|我们|我|这条|那条|一栏|这栏|那栏|这一项|这一|为准|定为|就是|的是|的|是|为|按|只|在|下|用|[\s:：。.]')
PROMPT=re.compile(r'麻烦|帮我|请问|请查|想问|想看|想知道|想确认|想核对|请|我|我们|想|知道|核实|核对|查一下|提供|给出|列出|写的|标明|标注|标称|公布|标的|厂商|制造商|厂家|原厂|官方|官网|说明书|产品页|规格表|规格|资料|表中|页面|机型|型号|这一栏|这一项|这款|这台|该款|该型号|它|其|那|这|实际可用的字段名|的|在|上|里|中|按|是|为|有|会|能|可以|需要|是否|支持|具备|带有|记作|列作|填|标|写|说|对应|这个|正常|从|到|至|几|各|个|哪种|哪类|什么|多少|多大|最多|最高|最大|上限|范围|数值|数量|一共|总共|是多少|吗|呢|呀|么|[\s:：?？。]')
UNSAFE=re.compile(r'存储温度|储存温度|仓储|运输|最低速率|最低速度|下限.*速|最慢|均速|实测|保证|一般能跑|净增|兼容性|改造|自制|第三方')


@dataclass(frozen=True)
class State:
    axis:str
    value:str
    raw:str


def axis_tokens(text):
    matches=[]
    for m in VALUE.finditer(text):
        matches.append((m.span(),'frequency' if m[1] else 'network_role',m[1] or m[2].casefold()))
    for value,pattern in MATERIALS.items():
        for m in re.finditer(pattern,text,re.I):
            matches.append((m.span(),'material',value))
    return matches


def declaration(raw):
    text=norm(raw)
    tokens=axis_tokens(text)
    if len(tokens)!=1:return None
    (a,b),axis,value=tokens[0]
    if QUALIFIER_SPEECH.sub('',text[:a]+text[b:]).strip():return None
    return State(axis,value,raw)


@dataclass(frozen=True)
class Meaning:
    role:str
    axis:str=''
    value:str=''


def source_meaning(entry):
    s=entry.contract.get('source_table',{})
    pdf=entry.contract.get('pdf_spec',{})
    if pdf:return Meaning('pdf_'+pdf['kind'])
    if entry.contract.get('html_spec') and set(entry.contract['conditions'])=={'material'} and entry.contract['relation']=='material_capacity':
        return Meaning('drill_capacity','material',entry.contract['conditions']['material'])
    if not s:return None
    key=norm(s['key'])
    selector=norm(s.get('selector','').strip(':'))
    if key=='ethernet ports' and selector in ('wan','lan') and entry.contract['relation']=='count':
        return Meaning('port_count','network_role',selector)
    band=VALUE.fullmatch(selector)
    if band and band[1] and key in ('wifi speeds','standards and protocols'):
        return Meaning('radio_speed' if key=='wifi speeds' else 'radio_protocol','frequency',band[1])
    if s.get('selector') or entry.contract['conditions']:return None
    return Meaning('table_heading')


# Each expression names a source field, independently of the model and SKU.
# Unit expressions narrow a field only when the source's printed field has that unit.
TERMS={
    'port_count':r'(?:以太网|千兆|有线|网络)?(?:端口|网口|网络接口|插口|以太网接口)',
    'radio_speed':r'(?:无线|wi-?fi|无线网络)?(?:最高|最大|标称|理论)?(?:传输|连接)?(?:速率|速度)',
    'radio_protocol':r'(?:无线|wi-?fi)?(?:协议(?:标准)?|标准(?:和协议)?)',
    'drill_capacity':r'(?:最大)?(?:钻孔(?:能力|直径|孔径)?|打孔(?:能力|直径|孔径)?|孔径)',
    'pdf_temperature':r'(?:正常)?(?:工作|运行|操作|使用)(?:环境)?(?:的)?温度(?:范围|区间)?',
    'pdf_humidity':r'(?:正常)?(?:工作|运行|操作|使用)(?:环境)?(?:的)?(?:相对)?湿度(?:范围|上限)?',
    'pdf_effective_pixels':r'有效(?:成像|感光)?像素(?:数|量)?',
    'pdf_total_pixels':r'(?:总像素(?:数|量)?|像素总数)',
    'pdf_lens_mount':r'镜头(?:安装)?卡口(?:类型|规格)?',
}
QUALIFIED_UNITS={
    'radio_speed':r'mbps|兆比特每秒','port_count':r'个',
    'drill_capacity':r'英寸|英吋|inches?',
    'pdf_humidity':r'百分之|百分比|%', 'pdf_temperature':r'摄氏度|°c|℃',
    'pdf_effective_pixels':r'百万像素|megapixels?', 'pdf_total_pixels':r'百万像素|megapixels?',
}


def ask_matches(entry,ask,history):
    meaning=source_meaning(entry)
    if not meaning:return False
    text=norm(ask)
    if UNSAFE.search(text):return False
    if meaning.role=='table_heading':
        table=entry.contract['source_table']
        if table.get('quote_only'):return False
        forms=field_forms(table['key'])
        terms='|'.join(literal(v.casefold()) for v in sorted(forms,key=len,reverse=True))
    else:
        terms=TERMS.get(meaning.role)
        if not terms:return False
    tokens=axis_tokens(text)
    values={(s.axis,s.value) for s in history}|{(axis,v) for _,axis,v in tokens}
    if meaning.axis and values!={(meaning.axis,meaning.value)} or not meaning.axis and values:return False
    for (a,b),_,_ in sorted(tokens,reverse=True):text=text[:a]+' '+text[b:]
    m=re.search(terms,text,re.I)
    if not m:return False
    if meaning.role=='port_count' and not re.search(r'几个|多少个|数量|几只|几个|一共几|共几',text):return False
    if meaning.role=='port_count' and '千兆' in text and not re.search(r'\bgigabit\s+'+re.escape(meaning.value)+r'\s+ports?\b',entry.row['value'],re.I):return False
    if meaning.role=='radio_speed' and re.search(r'最低|最小|平均|下载|上行|上传|实测',text):return False
    residue=text[:m.start()]+' '+text[m.end():]
    units=QUALIFIED_UNITS.get(meaning.role)
    if meaning.role=='pdf_temperature' and re.search(r'摄氏度|°c|℃',residue) and not re.search(r'°c|℃',entry.contract['pdf_spec']['locator']['cell'],re.I):return False
    if meaning.role=='pdf_humidity' and re.search(r'百分之|百分比|%',residue) and '%' not in entry.contract['pdf_spec']['locator']['cell']:return False
    if units:residue=re.sub(units,' ',residue,flags=re.I)
    if meaning.axis:residue=re.sub(r'频段|波段|条件|这种|这个|该|这一|一栏|这一项',' ',residue)
    return not PROMPT.sub('',residue).strip()
