"""Answer selection and installation questions using the selected wall light's published facts."""

from pathlib import Path
import json
import re


SPECS = json.loads(Path(__file__).with_name("wall-light-specs.json").read_text("utf8"))
MOUNT = re.compile(r"插(?:座|头|电|上就)|接线盒|硬接线|直连|(?:接|预留|留好|布|出|走|没|没有|没留)(?:电源|墙内)?线|"
                   r"壁挂配件|(?:插电|挂墙|安装)套件|供电|明线|暗线|安装方式|怎么(?:上墙|挂墙|安装)|pin[ -]?up|hard[ -]?wired", re.I)
CORD = re.compile(r"(?:线|插座).{0,12}(?:长|够|远|一米|两米|半米|\d\s*米)|(?:电源|插头)线|(?:插座|床头).{0,6}(?:离|到).{0,6}(?:灯|墙)")
DIAMETER = re.compile(r"直径|多宽|多大|多胖|占墙|横着|尺寸|多少(?:厘米|公分)|几(?:厘米|公分)")
DIM = re.compile(r"调光|调[亮暗低高]|(?:变|调|压|再|更|亮|暗)(?:亮度|暗一点|亮一点)|亮度|调光器|普通开关|调亮度|三档")
COLOUR = re.compile(r"色温|冷暖|冷光|暖光|光色|暖白|切到白光|换.{0,3}(?:色调|色光)|\d{4}\s*k\b", re.I)
WET = re.compile(r"防水|溅水|潮湿|浴室|卫生间|洗手间|淋浴|花洒|室外|户外|露天|雨淋|ip\s?44", re.I)
RISK = re.compile(r"花洒|淋浴|直冲|冲到|喷到|露天|雨淋|室外|户外")
OTHER = re.compile(r"另(?:一|外一)[款个盏]|别(?:的|款)|其他(?:款|灯)", re.I)
CODE = re.compile(r"(?:品牌|厂商|厂家|原厂)(?:货号|编号|料号)|(?<![a-z])sku\b", re.I)
SIZE_OPTION = re.compile(r"(?<!\d)(12|15|22)\s*(?:号|(?:英寸|寸)(?:款|规格))")
PART = re.compile(r"包装|纸箱|接线盒|底座|底盘|外露|伸出|深度|厚度|离墙")
MULTI_MODEL = re.compile(r"\b(?:pixo|ciro|pantaya|totem)\b", re.I)


def select_mount(spec, attrs):
    mount = spec["mount"]
    if mount == "model":
        return {"Pin-up": "corded", "Hard-wired": "hardwired"}.get(attrs.get("型号"))
    if mount == "kit":
        return {"None": "hardwired", "Black": "corded", "White": "corded"}.get(attrs.get("壁挂配件"))
    return mount


def consult(rows, question):
    if len(rows) != 1 or rows[0].get("category") != "壁灯" or OTHER.search(question):
        return None
    store = rows[0].get("store", {})
    source = store.get("source_url", "")
    spec = SPECS.get(source)
    if store.get("brand") != "Pablo Designs" or not spec:
        return None
    attrs = store["attributes"]
    ask_mount, ask_cord, ask_dia = MOUNT.search(question), CORD.search(question), DIAMETER.search(question)
    ask_dim, ask_colour, ask_wet = DIM.search(question), COLOUR.search(question), WET.search(question)
    ask_code = CODE.search(question)
    if not any((ask_mount, ask_cord, ask_dia, ask_dim, ask_colour, ask_wet, ask_code)):
        return None
    different = any(name.lower() not in source for name in MULTI_MODEL.findall(question))
    if different:
        return dict(mode="clarify", brand_reference=True, message="请先打开你要核对的那款壁灯，再查它的安装方式和规格。")
    mount = select_mount(spec, attrs)
    kit = attrs.get("壁挂配件")
    notes, fields = [], []
    if ask_code:
        code = rows[0]["fields"].get("品牌货号", {}).get("value", "")
        if code and not code.startswith("RETAIL-"):
            notes.append(f"当前规格的品牌货号为 {code}。")
            fields.append("品牌货号")
        else:
            notes.append("当前资料只有商城规格编号，未核实独立的厂商货号。")
    if ask_mount:
        if spec["mount"] == "kit" and kit in {"Black", "White"}:
            color = {"Black": "黑色", "White": "白色"}[kit]
            notes.append(f"当前规格含{color}插电壁挂套件，可在没有墙内接线盒的位置固定壁灯并接插座。套件有线控调光器。")
        elif spec["mount"] == "kit" and kit == "None":
            notes.append("当前选择未加插电壁挂套件，按硬接线使用。没预留接线盒时，可以先在此商品的配件选项选择插电套件。")
        elif spec["mount"] == "model" and mount == "corded":
            notes.append("当前是插电壁挂版。灯体要固定在墙上，电源线接插座。")
        elif spec["mount"] == "model" and mount == "hardwired":
            notes.append("当前是硬接线版，需要预留墙内供电。若只想接附近插座，请切换到这款的插电壁挂版。")
        elif mount == "corded":
            notes.append("这款是插电壁挂灯，灯体固定在墙上，电源线接插座。")
        elif mount == "hardwired":
            notes.append("当前目录规格为硬接线，需要预留墙内供电。")
            if spec.get("separate_kit"):
                notes.append("品牌另有插电壁挂套件，当前商品的可选规格里没有这套配件。")
        else:
            notes.append("当前选项的供电安装方式尚未核实，请查看品牌的该款安装资料。")
        fields.extend(name for name in ("型号", "壁挂配件") if name in attrs)
    if ask_cord:
        if mount == "corded" and spec.get("cord_cm"):
            cm = spec["cord_cm"]
            notes.append(f"品牌标注电源线约 {cm} 厘米。从灯的出线处沿实际走线路径量到插座，并留出插头和转弯余量。")
        elif mount == "hardwired":
            notes.append("所选硬接线规格的安装位置由墙内供电点决定。")
        else:
            notes.append("品牌资料没有列出此插电套件的线长。")
    if ask_dia and not (PART.search(question) or ask_cord):
        sizes = spec.get("diameter_cm", {})
        size = attrs.get("尺寸")
        wanted = set(SIZE_OPTION.findall(question))
        if sizes and wanted - {size}:
            notes.append(f"当前页面选的是 {size} 号。请先切换到要核对的尺寸。")
        elif width := sizes.get(size):
            notes.append(f"所选型号是 {attrs['尺寸']} 号。品牌尺寸图标示灯罩直径约 {width} 厘米。")
            fields.append("尺寸")
        elif not notes:
            notes.append("当前目录未列出你问的实物尺寸，请核对品牌图中的产品尺寸和安装范围。")
    if ask_colour or ("三档" in question and spec.get("colour_temperatures")):
        options = spec.get("colour_temperatures")
        if options:
            labels = "、".join(f"{temp} K" for temp in options)
            notes.append(f"{labels} 是安装时选的色温。亮度另由调光器控制。")
        elif temperature := spec.get("colour_temperature"):
            notes.append(f"品牌标注的色温为 {temperature} K。")
    if ask_dim and not ("三档" in question and spec.get("colour_temperatures")):
        if mount == "corded" and spec["mount"] == "kit":
            notes.append("所选插电套件配线控调光器。")
        elif spec["dimming"] == "fixture":
            notes.append("这款用灯具自带的调光控制，墙上普通开关只能控制通断。")
        else:
            notes.append("需要兼容的调光器才能调节亮度。品牌列出 TRIAC/ELV 或 0–10 V，普通通断开关不能调光。")
    if ask_wet:
        if spec.get("ip"):
            place = "不能据此判断可装在直接冲淋的位置。" if RISK.search(question) else "要按实际受水情况核对是否适合安装。"
            notes.append("品牌标注 IP44。" + place + "请由安装人员按当地规定核对具体位置。")
        else:
            notes.append("现有资料未核实该款可用于潮湿或受水的位置。请先核对具体安装位置与品牌规定。")
    if not notes:
        return None
    message = "".join(dict.fromkeys(notes))
    if fields:
        return dict(mode="directory", brand_reference=True, qualification=message,
                    recommendation={"basis": "matched", "fields": fields})
    return dict(mode="clarify", brand_reference=True, message=message)
