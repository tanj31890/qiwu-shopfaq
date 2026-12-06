"""Reviewed public question operators and literal matching from the source ledger."""
import re
WHOLE = re.compile(r"整(?:台|个|机|品|件)|机身本体|机器本身|整机本身|本机")
QUERY = re.compile(r"(?:请问|麻烦|请|我想(?:知道|查|问)|想(?:知道|查|问)|帮我|能不能告诉我|能否告诉我|告诉我|给我|"
                   r"是多少|有多少|多少|几个|是什么|是哪些|有哪些|哪几种|有几种|有多|什么|怎么写|如何标注|怎么标的|"
                   r"分别|大概|大约|大致|一共|合计|总共|标称|标准值|数值|数字|原文|原表|照抄|逐字|这一栏|这一项|那一项|"
                   r"参数表|规格表|技术规格|产品页面|打印出来|印着|印的|给出|标注|标的|标为|写着|一款|这款|那款|这个|"
                   r"我|只|想|要|看|问|查|的|是|为|有|请|按|上|中|里|呢|吗|下|它|和|及|与|[\s，,。；;：:！？?!、（）()]|"
                   r"官方|原厂|厂家|厂商|制造商|公开|公布|资料|规格|标称|出厂|原本|原来的)")
FORMAT_ONLY=re.compile(r"逐字|照抄|原文|原表|原样|印的数字|按原单位")
YESNO=re.compile(r"是否|有没有|有无|能否|支持吗|可以吗")
PHYSICAL=re.compile(r"我(?:这|那)(?:台|只|把|件|个)|实物|实测|实际使用|实际装|测出来|改装|换装|收到的|我收到")
SCOPE_CHANGE=re.compile(r"撤回|作废|改口|改成|改选|换型号|没确定|未确认|不确定|另一个型号|另外一款|不知道型号")
MEDIUM=((re.compile(r"说明书|使用手册|维修手册|用户手册"),"manual"),
        (re.compile(r"宣传册|型录|宣传画册"),"brochure"),
        (re.compile(r"官网页面|产品页|网页|官网"),"product_page"),
        (re.compile(r"规格表|规格书|技术表|参数表"),"specification_sheet"))

def phrases(items,text):
    hits=[]
    for item in set(items):
        if not item:continue
        pattern=re.escape(item)
        if item[0].isascii() and item[0].isalnum():pattern=r"(?<![a-z0-9])"+pattern
        if item[-1].isascii() and item[-1].isalnum():pattern+=r"(?![a-z0-9])"
        hits.extend(m.span() for m in re.finditer(pattern,text,re.I))
    return hits

def strip_intervals(text,hits):
    retained=list(text)
    for start,end in hits:retained[start:end]=[" "]*(end-start)
    return "".join(retained)

def residue(text):
    return QUERY.sub("",text).strip()

