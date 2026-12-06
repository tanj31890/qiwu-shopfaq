"""Archived public propositions and literal arguments in an atomic buyer question."""
from hashlib import sha256
from html.parser import HTMLParser
import re
import unicodedata


KINDS={"included":"membership","inclusion":"membership","included_model":"component_model",
       "included_count":"count","compatible":"compatibility","product_number":"product_number"}

def canonical(text):
    return " ".join(unicodedata.normalize("NFKC",str(text)).casefold().split())

def compact(text):
    return canonical(text).replace(" ","").strip("。?？！!，,")


class ArchiveText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.fragments=[]
        self.hidden=[]
        self.headings={}
        self.heading=None
        self.pending=None
        self.current_list=None
        self.item=None
        self.lists=[]

    def handle_starttag(self,tag,attrs):
        if tag in {"style","script","svg","noscript","template"}:self.hidden.append(tag)
        if self.hidden:return
        if re.fullmatch(r"h[1-6]",tag):
            self.heading=(int(tag[1]),[])
        if tag in {"ul","ol"}:
            if self.current_list is not None:self.current_list["nested"]=True
            elif self.pending:
                self.current_list=dict(heading=self.pending,owners=tuple(self.headings.values()),items=[],nested=False)
            self.pending=None
        if tag=="li" and self.current_list is not None:self.item=[]

    def handle_endtag(self,tag):
        if self.hidden:
            if self.hidden[-1]==tag:self.hidden.pop()
            return
        if self.heading and tag=="h"+str(self.heading[0]):
            level,fragments=self.heading;text=canonical(" ".join(fragments))
            self.headings={k:v for k,v in self.headings.items() if k<level}
            self.headings[level]=text;self.heading=None
            self.pending=text if LIST_HEADER.search(text) and not ADVERSE.search(text) else None
        if self.current_list is not None:
            if tag=="li" and self.item is not None:
                self.current_list["items"].append(canonical(" ".join(self.item)));self.item=None
            if tag in {"ol","ul"}:
                if not self.current_list["nested"]:self.lists.append(self.current_list)
                self.current_list=None;self.item=None

    def handle_data(self,text):
        if self.hidden or not text.strip():return
        self.fragments.append(text)
        if self.heading:self.heading[1].append(text)
        elif self.item is not None:self.item.append(text)
        elif self.pending and text.strip(" :：\n\t"):self.pending=None

def original_text(path,digest):
    raw=path.read_bytes()
    if sha256(raw).hexdigest()!=digest:raise ValueError("Changed typed evidence archive")
    source=raw.decode("utf-8")
    parser=ArchiveText();parser.feed(source);parser.close()
    return canonical(source),canonical(" ".join(parser.fragments)),parser.lists

LIST_HEADER=re.compile(r"what['’]s included|in the box|package contents|随箱清单|包装清单|标准配件")
ADVERSE=re.compile(r"\b(?:not included|sold separately|optional|except|excluding|not supplied)\b|不随附|不含|另购|选配")

def listed(row,quote,head,archive):
    if ADVERSE.search(quote):return False
    if "packagecontents" in quote:
        # Bind a complete entry under the package array, never an unrelated
        # string in the same JSON/JS document or another variant's array.
        return (archive[0].count("packagecontents:{row:")==1 and "packagecontents:{row:[" in quote
                and bool(re.search(r'\bitem\s*:\s*["\x27]'+re.escape(head)+r'["\x27]',quote)))
    header=LIST_HEADER.search(quote)
    if not header:return False
    title=canonical(row["product_name"])
    names={title}
    if len(title.split())>=4:names.add(title.split(" ",1)[1])
    lists=archive[2]
    for section in lists:
        if not quote.startswith(section["heading"]) or head not in quote:continue
        if len(lists)>1 and not names.intersection(section["owners"]):continue
        for item in section["items"]:
            if (item in quote and re.fullmatch(re.escape(head)+r"(?:\s*\(\d+\s*[x×]\))?",item)
                    and not ADVERSE.search(item)):return True
    entries=quote[header.end():]
    if not re.search(r"(?:^|\s)\d+\s*[.、)]\s*"+re.escape(head)+r"(?=\s*(?:\(|\d+\s*[.、)]|$))",entries):
        return False
    visible=archive[1]
    other_lists=[m.start() for m in re.finditer(re.escape(header[0]),visible)]
    if len(other_lists)==1:return True
    # An archive may compare multiple editions. Its list must be headed by
    # the registered variant, with only an optional publisher token omitted.
    return any(any(visible[:m.start()].rstrip(" :：-").endswith(name) for name in names)
               for m in re.finditer(re.escape(quote),visible))

def same_subject(contract,row,head):
    if contract["relation"]=="product_number":return True
    prior=contract.get("reading",{}).get("subject",{}).get("source")
    seeds=[contract["subject"].replace("_"," ")]
    if prior:seeds.append(prior)
    for seed in seeds:
        terms=re.findall(r"[a-z0-9]+|[\u3400-\u9fff]+",canonical(seed))
        if terms and re.search(r"(?<![a-z0-9])"+r"(?:\W+\w+)*?\W+".join(re.escape(t) for t in terms)+r"(?![a-z0-9])",head):return True
    return head==canonical(row["value"])


def validate(contract,row,archive):
    typed=contract["typed"]
    kind=KINDS.get(contract["relation"])
    keys={"kind","subject","source_quote"}
    if kind=="compatibility":keys.add("direction")
    if (not kind or not isinstance(typed,dict) or set(typed)!=keys or typed["kind"]!=kind
            or kind=="compatibility" and typed["direction"]!="product_uses_accessory"):
        raise ValueError("Invalid typed publication relation")
    entity=typed["subject"]
    if not isinstance(entity,dict) or set(entity)!={"source","aliases"} or not isinstance(entity["aliases"],list):
        raise ValueError("Invalid typed publication subject")
    names=entity["aliases"];source=entity["source"];literal=typed["source_quote"]
    if (not 1<=len(names)<=20 or not isinstance(source,str) or not 1<=len(source.strip())<=100
            or not isinstance(literal,str) or not 1<=len(literal.strip())<=800 or any(
                not isinstance(w,str) or not 1<=len(w.strip())<=80 or re.search(r"[?!？！，,。；;\n#]",w)
                or not re.search(r"\w",w) for w in names)):
        raise ValueError("Invalid source-bound subject names")
    quote=canonical(literal);head=canonical(source)
    labels=canonical(" ".join([row["label"],row["source_section"],row["value"],contract["subject"].replace("_"," ")]))
    if not any(quote in text for text in archive[:2]) or not any(head in text for text in archive[:2]) or (head not in quote and head not in labels):
        raise ValueError("Typed fact is missing its original quotation or named subject")
    if not same_subject(contract,row,head):
        raise ValueError("Typed subject disagrees with the archived field subject")
    value=canonical(row["value"])
    if kind in {"membership","count"} and not listed(row,quote,head,archive):
        raise ValueError("Typed item lacks a source-specific package listing")
    if kind=="count":
        # A product number or another component's count cannot be the count of this item.
        number=re.escape(value)
        if not re.fullmatch(r"[0-9]+",value) or head not in quote or not re.search(
                rf"(?:{re.escape(head)}\s*[:：(（x×]?\s*{number}(?:\s*[x×)）件只个块张]|$)|"
                rf"(?<!\w){number}\s*[x×件只个块张]\s*{re.escape(head)})",quote):
            raise ValueError("Typed item count is not attached to the original item")
    if kind in {"component_model","product_number"}:
        marker=r"(?:model\s*(?:number|no\.?)?|m/n|型号)" if kind=="component_model" else r"(?:sku|part\s*number|mpn|货号|料号)"
        if not re.search(marker+r"[^\w\n]{0,12}(?:\(m/n\)\s*[:：]?\s*)?[\x22']?"
                         +re.escape(value)+r"(?![a-z0-9-])",quote):
            raise ValueError("Typed identifier lacks its source-labelled value")
    if kind=="compatibility":
        if head not in quote or value not in {"yes","no","是","否","兼容","不兼容"}:raise ValueError("Unsupported typed compatibility claim")
        verbs=list(re.finditer(r"\b(?:fits?|compatible with|supports?)\b|兼容|适配",quote))
        if len(verbs)!=1:raise ValueError("Typed compatibility needs one directional relation")
        positive,=verbs
        before=quote[:positive.start()]
        after=quote[positive.end():]
        negative=bool(re.search(r"(?:\b(?:not|cannot)\s+(?:be\s+)?|不)$",before))
        if (negative!=(value in {"no","否","不兼容"}) or
                re.search(r"\b(?:not|cannot|except|excluding|unless|but)\b|除外|但|不适配|不兼容",after)):
            raise ValueError("Typed compatibility polarity mismatch")
        # A source quote can begin in the middle of a negation. Never accept
        # a shortened positive slice of a negative original.
        if not negative and any(re.search(r"(?:\bnot\s+|\bcannot\s+|不)$",text[max(0,m.start()-18):m.start()])
                for text in archive[:2] for m in re.finditer(re.escape(quote),text)):
            raise ValueError("Typed compatibility excerpt drops original polarity")
        # The accessory is the object of the source relation. An accessory
        # preceding 'fits the camera' cannot certify the opposite direction.
        if head not in quote[positive.end():]:raise ValueError("Typed compatibility direction lacks an attested accessory object")
    if kind=="membership" and head not in quote and value not in quote:raise ValueError("Included item absent from original quote")


FACTORY=r"(?:原厂|原配|标配|官方|原装|出厂|标准|随箱|随附|盒内|盒中|包装内|包装中|套装|套餐|清单|页面|官网)"
PREFIX=r"(?:(?:请问|请查|请|另外|还有|再问|它的|它|这款|该款|这个|这只|这一款|这一项|所列|写的|的|也|还|这|那)|"+FACTORY+r")*"
TAIL=r"(?:吗|么|呢)?"
N=r"(?:[0-9]+|[零〇一二两三四五六七八九十百]+)"
MEASURE=r"(?:件|块|个|只|台|根|颗|张|份|枚|支|套|本|组)"
MODEL=r"(?:型号(?:编号|代码)?|型号号码|型号是什么|型号是|m/n|modelnumber|编号)"
PRODUCT_NUMBER=r"(?:商品|产品|套装|零售|厂家|官方)*(?:sku|料号|货号|商品编号|产品编号)"
ID=r"[a-z0-9](?:[a-z0-9._/-]{0,39})"
COMPARE=r"(?:(?:是|为|写作|写成|标为|是不是|是否为)?(?:"+ID+r"|哪个|哪款|什么|多少))?"
END=r"(?:是多少|是什么|是哪个|是多少个|为多少|有几个|有几件|有多少)"
MARK="#"
PATTERNS={
 "membership":(
     r"(?:有|有没有|含|含有|包括|包含|附带|配有|带不带|会附带|配不配|随附|随箱有|带有)#"+TAIL,
     r"#(?:有吗|有没有|会随附吗|是否随附|随附吗|在清单里吗)",
 ),
 "component_model":(r"#(?:的)?"+MODEL+COMPARE+TAIL,
                    r"(?:配的|随附的)?#(?:该填|是|为)?(?:什么型号|哪款型号|哪个型号)"+TAIL),
 "product_number":(PRODUCT_NUMBER+COMPARE+TAIL,),
 "count":(r"#(?:的)?(?:数量|件数|个数)?(?:是|为|配|有|随附|包括|附带|是不是|是否为)?(?:"+N+r"|几|多少)"+MEASURE+TAIL,
          r"(?:有|包括|含有|配有|配|附带|随附|还列了|列了|装有)?(?:几|多少|"+N+r")"+MEASURE+r"#"+TAIL,
          r"#(?:的)?(?:数量|件数)"+END+TAIL),
 "compatibility":(r"(?:能装|能用|是否能装|是否支持|能否安装|支持|兼容|适配|可装)#"+TAIL,
                  r"#(?:也)?(?:兼容吗|适配吗|能用吗|可以用吗)"),
}
FORBIDDEN=re.compile(r"卖家|店铺|店里|批次|订单|发来的|收到|寄了|实物|实际|现场|改装|换回|序列号|"
                     r"未决定|没确认|没确定|不确定|未确认|没保留|撤回|作废|别查|不要查|不再按|不看原厂|假设|假如")
SOURCE=re.compile(FACTORY)

class Proposition:
    def __init__(self,contract,row):
        self.kind=KINDS.get(contract["relation"])
        typed=contract.get("typed")
        reading=contract.get("reading",{})
        if typed:entity=typed["subject"]
        elif self.kind in {"membership","component_model"} and reading:entity=reading["subject"]
        else:self.kind=None;return
        aliases=[*entity["aliases"],entity["source"]]
        if self.kind=="membership" and canonical(row["value"]) not in {"yes","no","随附","附带","有","是","不随附","无","否"}:
            aliases.append(row["value"])
        self.names=sorted({compact(x) for x in aliases if compact(x)},key=len,reverse=True)
        self.patterns=[re.compile(PREFIX+p) for p in PATTERNS[self.kind]]

    def matches(self,focus,predicate=""):
        if not self.kind or FORBIDDEN.search(focus+predicate):return False
        text=compact(focus)
        if not text or "#" in text:return False
        if self.kind=="product_number":forms=[text]
        else:
            forms=[]
            for term in self.names:
                if term in text and text.count(term)==1:
                    forms.append(text.replace(term,MARK))
        if predicate:
            # A shared predicate may act only on a complete, source-attested operand.
            suffix=re.sub(r"^(?:分别|各自|各)(?:都)?","",compact(predicate))
            forms=[form+suffix for form in forms if re.fullmatch(PREFIX+"#",form)]
        return any(pattern.fullmatch(line) for line in forms for pattern in self.patterns)
