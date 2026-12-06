"""Keep the prior replay recipe and vary the catalogue aliases across training families."""

from hashlib import sha256
import json
from pathlib import Path
import re
import zipfile

from build_everyday_fit import add_card, encoded
from build_targeted import ATTR, DEVICES
from build_unseen import wire

HERE=Path(__file__).resolve().parent
WORK=HERE.parent
PARENT=WORK/"v169-targeted-fit"
BASELINE="7982385b480172bb28af80e0f7360c0f876321f23c44aeca2d6ceae50e8bb662"
NAMES=(
    ("托板外探距离","两耳锁孔中距","总竖幅"),
    ("挡板至架沿","固定孔眼间隔","装后架体全高"),
    ("挂篮前沿离墙","双挂耳孔心距","上下外缘距离"),
    ("杯架装配进深","钢座紧固孔距","杯槽完整外高"),
    ("托沿露出长","双吸座定位跨距","竖置最高尺寸"),
    ("板前占地纵距","连接眼中轴距","连座总高度"),
    ("架前悬挑","挂座螺位中心距","悬架顶底间隔"),
    ("挡面到前缘距","两枚安装眼中心间隔","碗架垂向外尺寸"),
    ("展板前伸长度","两紧固点中心跨距","固定后整体竖长"),
    ("竖面到托尖","背座销孔分距","墙挂件外部高度"),
    ("安装面至最前端","固定眼基准节距","整只托架的高度"),
    ("皂座前侧突出量","两个夹轴的中心跨度","挂架顶底差"),
)
DEFINITIONS=(
    ("从柜体背侧的接触面平量到{}最先碰到人的前缘","两处连接眼定位线的交点之间距离","托与座装好后上下最大外边界"),
    ("整个{}相对于接触面沿法线向前占用的空间","安装面两个紧固位置正中间连线的长度","完整装置下沿到最高外表面的垂直总量"),
    ("由{}紧靠的后侧表面起，到器件最前方所占水平进深","钻两个螺孔时两处圆心的距离","装好后自底脚向上至顶端外缘的尺寸"),
    ("以{}承靠的竖面为零点，向通道一侧量到前侧凸出处","两个扣固点沿所在板面量的中点到中点距离","产品在垂直方向上完整外壳跨越的距离"),
)


def dataset():
    all_cards=json.loads((PARENT/"cards.json").read_bytes())
    generated={}
    new_ids={}
    for i,(product,_,condition,part) in enumerate(DEVICES):
        code=f"TGT{4801+i}"
        target={}
        for index,(old,_) in enumerate(ATTR):
            field=NAMES[i][index]
            desc=DEFINITIONS[i%len(DEFINITIONS)][index].format(part)
            message=(f"商品规格字段：{field}。含义：{desc}。测量部件：{product}。"
                     f"参照边界：{desc}。测量方向和量：{field}。测量状态：{condition}")
            alias=add_card(generated,"role",message)
            target[old]=alias
        new_ids[code]=target
    files={}
    for split in ("train","dev"):
        rows=[]
        for line in (PARENT/f"{split}.jsonl").read_bytes().splitlines():
            row=json.loads(line)
            aliases=new_ids.get(row.get("scope_family"))
            if aliases:
                lookup={key:aliases[re.match(r"商品规格字段：([^。]+)。",all_cards[key])[1]] for key in row["ids"]}
                row["ids"]=sorted(lookup.values())
                row["gold"]=[lookup[key] for key in row["gold"]]
            rows.append(row)
        files[f"dataset/{split}.jsonl"]=b"".join(map(encoded,rows))
    files["dataset/cards.json"]=encoded(all_cards|generated)
    files["dataset/descriptions.json"]=(PARENT/"descriptions.json").read_bytes()
    return files


def public_panel():
    old=json.loads((WORK/"v169-targeted-panel/public.json").read_bytes())
    definitions=json.loads((HERE/"boundary-regression-descriptions.json").read_bytes())
    for row in old:
        for field,meaning in definitions.get(row["family"],{}).items():
            row["fields"][field]=meaning
            row["roles"][field]["reference"]=meaning
    new=[]
    labels={}
    for i,line in enumerate((HERE/"boundary-holdout.jsonl").read_bytes().splitlines(),1):
        item=json.loads(line)
        family=f"ALH{8000+i}"
        source=item["family"]+"厂家规格页"
        cases=[]
        for index,field in enumerate(item["fields"],1):
            value=f"{30+14*index}mm" if field["kind"]!="other" else f"PT-{index}"
            cases.append((field,f"{family}/r{index}",value))
        role={f["name"]:dict(object=item["family"],reference=f["meaning"],measurement=f["name"],state="厂装使用")
              for f,_,_ in cases}
        turns=[f"型号 {family}，修订 R701，工况为厂装使用。",f"请以《{source}》为准。",*item["turns"]]
        for version in ("full","missing"):
            menu={}
            accepted={}
            key=f"ind-{i:02}-{version}"
            for index,(field,ref,value) in enumerate(cases,1):
                is_current=version=="full" or index!=1
                revision="R701" if is_current else "R700"
                menu[ref]=f"模拟资料｜{source}｜型号 {family}｜修订 {revision}｜适用工况：厂装使用。{field['name']}：{value}。"
                accepted[field["name"]]=[ref] if is_current else []
            new.append(dict(id=key,family=family,turns=turns,fields={k:v["reference"] for k,v in role.items()},roles=role,menu=menu))
            labels[key]=dict(target_field=item["gold"],evidence_by_field=accepted,
                             scenario="null" if item["gold"] is None else "followup" if len(item["turns"])>=4 else "direct")
    public=wire(old+new)
    labels=json.loads((WORK/"v169-targeted-panel/labels.json").read_bytes())|labels
    return public,wire(labels)


def package():
    dest=WORK/"v169-alias-panel"
    dest.mkdir(exist_ok=True)
    public,labels=public_panel()
    (dest/"public.json").write_bytes(public)
    (dest/"labels.json").write_bytes(labels)
    (dest/"seal.json").write_bytes(wire({"public.json":sha256(public).hexdigest(),"labels.json":sha256(labels).hexdigest()}))
    source=WORK.parent/"outputs/ShopFAQ-v169-targeted-107.zip"
    with zipfile.ZipFile(source) as z:
        scripts={n:z.read(n).decode("utf8") for n in ("launch107.sh","score107.sh","score_models.py","train-and-score.sh")}
    scripts["launch107.sh"]=scripts["launch107.sh"].replace('launch_continuation107.sh','launch107.sh')
    files={**dataset(),"public.json":public,
           **{name:data.replace("v169-targeted-fit","v169-alias-fit").replace("v169-targeted-assessment","v169-alias-assessment").encode()
              for name,data in scripts.items()}}
    files["INPUTS.sha256"]="".join(f"{sha256(data).hexdigest()}  {name}\n" for name,data in sorted(files.items())).encode()
    out=WORK.parent/"outputs/ShopFAQ-v169-alias-107.zip"
    with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED) as z:
        for name,data in files.items():
            z.writestr(name,data)
        assert z.testzip() is None
    print(out, out.stat().st_size, "public",len(json.loads(public)))


if __name__=="__main__":
    package()
