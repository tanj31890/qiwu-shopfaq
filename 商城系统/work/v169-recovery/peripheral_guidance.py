"""Selected-SKU keyboard and mouse facts with product-specific brand evidence."""

import json
from pathlib import Path
import re


SPECS=json.loads(Path(__file__).with_name("peripheral-specs.json").read_text("utf8"))
LAYOUTS=(
    ("DE",r"iso[- ]?(?:de|ger(?:man|many))\b","德语 ISO"),
    ("FR",r"french[- ]?iso\b|iso[- ]?(?:fr|french)\b","法语 ISO"),
    ("ES",r"spanish[- ]?iso\b|iso[- ]?(?:es|spanish)\b","西班牙语 ISO"),
    ("CH",r"iso[- ]?swiss\b","瑞士 ISO"),("UK",r"iso[- ]?uk\b","英式 ISO"),
    ("NO",r"iso[- ]?nordic\b","北欧 ISO"),("JIS",r"\bjis\b|日规","日规 JIS"),
    ("ANSI",r"\bansi\b","美式 ANSI"),("ISO",r"\biso\b","ISO"),
)
LABELS={code:label for code,_,label in LAYOUTS}
CONNECTION={"wired":"有线","bluetooth":"蓝牙","receiver":"2.4 GHz 接收器"}
LAYOUT=re.compile(r"键位|布局|配列|美规|日规|德语键|键帽.{0,8}(?:ansi|iso|jis)|\b(?:ansi|iso|jis)\b",re.I)
ASSEMBLY=re.compile(r"裸套件|裸板|裸壳|成品|整机|组装|散件|(?:另|单独|还要).{0,5}(?:买|配|装).{0,4}(?:轴|键帽)|装好了吗")
SWAP=re.compile(r"热插拔|换轴|拔轴|换(?:上|装|成).{0,7}(?:磁轴|机械轴|青轴|红轴|茶轴)|能装.{0,6}(?:磁轴|机械轴|mx轴)")
POLL=re.compile(r"回报率|轮询率|刷新率|每秒.{0,8}上报(?:几|多少)次|(?<!\d)(?:8,?000|1,?000|125)\s*hz\b|"
                r"(?:到|跑|开|满|支持|有)\s*(?:到\s*)?(?:8|1)\s*k(?:hz)?",re.I)
CONNECT=re.compile(r"蓝牙|bluetooth|2\.4\s*g|接收器|无线怎么连|连接方式|只能插线|只能接线|要插线吗",re.I)
WIRELESS_CONTEXT=re.compile(r"蓝牙|bluetooth|无线|接收(?:器|头)|隔墙|穿墙",re.I)
WIRELESS_RANGE=re.compile(r"(?:能|可|最远|稳定).{0,8}(?:接收|连接|接|连|用).{0,5}(?:多远|(?:几|多少)米)|"
                          r"(?:连接|接收|传输|通信)距离|(?:隔墙|穿墙).{0,14}(?:多远|(?:几|多少)米)")
RANGE_FIELD=re.compile(r"(?:无线|蓝牙|接收器|穿墙|隔墙)?(?:实测)?(?:连接|接收|通信|传输)距离")
OTHER=re.compile(r"另一[款个]|别的款|其他键盘|另一个链接|货号|厂家编号|\bsku\b",re.I)


def consult(rows,question,*,scoped_field=None):
    if len(rows)!=1 or rows[0].get("category")!="电脑外设":
        return None
    row=rows[0]
    store=row.get("store",{})
    if store.get("brand")!="Keychron" or OTHER.search(question):
        return None
    attrs=store["attributes"]
    if (WIRELESS_CONTEXT.search(question) and WIRELESS_RANGE.search(question)
            and not any(RANGE_FIELD.fullmatch(field) for field in row["fields"])):
        return dict(mode="clarify", message="当前规格的品牌资料未给出所问条件下的无线实测距离。")
    docs=SPECS.get(store["group"],{})
    if docs.get("source")!=store.get("source_url"):
        docs={}
    fields=[]
    notes=[]
    keyboard=bool(re.search(r"键盘|keyboard|keypad|number pad",store.get("name","")+" "+row["product"],re.I))
    switches=next((key for key in ("轴体选项","轴体类型","磁轴配置","轴体") if key in attrs),None)

    if keyboard and LAYOUT.search(question) and scoped_field!="键盘布局":
        layout=next((code for name in ("键位版本","颜色","类型") for code,pattern,_ in LAYOUTS
                     if re.search(pattern,attrs.get(name,""),re.I)),None)
        if not layout:
            layout=next((code for code,pattern,_ in LAYOUTS
                         if re.search(pattern,store.get("name",""),re.I)),docs.get("layout"))
        notes.append("所选规格的实体键位为 "+LABELS[layout]+"。" if layout else "当前资料未核实所选规格的实体键位。")
        if "键位版本" in attrs:
            fields.append("键位版本")
    if keyboard and ASSEMBLY.search(question):
        assembled=docs.get("assembled") or "fully assembled" in attrs.get("类型","").casefold()
        if assembled:
            notes.append("当前所选是成品版，随键盘装好轴体和键帽。")
            if "类型" in attrs:
                fields.append("类型")
            if switches:
                fields.append(switches)
        else:
            notes.append("当前规格资料未核实是否为裸套件。")
    if keyboard and SWAP.search(question):
        hot=next((key for key,value in attrs.items() if "hot-swappable" in value.casefold()),None)
        notes.append("所选款标明支持热插拔。兼容轴体需对照品牌说明。" if hot or docs.get("hot_swap") else
                     "当前所选规格未标注热插拔，请核对品牌的该版本说明和兼容轴体。")
        if hot:
            fields.append(hot)
        if switches:
            fields.append(switches)
    if (CONNECT.search(question) and scoped_field!="连接方式") or POLL.search(question):
        methods=docs.get("connections",[])
        if methods:
            notes.append("品牌列出的连接方式为 "+"、".join(CONNECTION[k] for k in methods)+"。")
        if POLL.search(question):
            polling=docs.get("polling",{})
            if polling:
                notes.append("品牌标示的回报率最高为 "+"、".join(CONNECTION[key]+f" {hz:,} Hz" for key,hz in polling.items())+"。")
                if re.search(r"蓝牙|Bluetooth",question,re.I) and "bluetooth" in methods and "bluetooth" not in polling:
                    notes.append("品牌这页没有给出蓝牙回报率。")
            elif attrs.get("传感器"):
                notes.append("所选传感器标注为 "+attrs["传感器"].replace("Polling Rate","回报率")+"，各连接方式的实际标示需核对品牌表。")
                fields.append("传感器")
            else:
                notes.append("当前资料未核实所选规格在各连接方式下的回报率。")
        elif not methods:
            notes.append("所选规格尚未核实具体无线协议或连接方式，请对照品牌页面。")
    if not notes:
        return None
    message="".join(notes)
    if fields:
        return dict(mode="directory",qualification=message,brand_reference=True,
                    recommendation={"basis":"matched","fields":list(dict.fromkeys(fields))})
    return dict(mode="clarify",message=message,brand_reference=True)
