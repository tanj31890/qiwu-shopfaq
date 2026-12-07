"""Opt-in navigation of manufacturer fields with an archived original and sealed contract."""
from collections import defaultdict
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import re
import secrets
import sys

from catalogue_field_contracts import seal
from catalogue_document_integrity import permits, requests
from catalogue_record import requested_record
from product_guidance import norm

ROOT=Path(__file__).resolve().parent
WHEEL=ROOT/"vendor/itsdangerous-2.2.0-py3-none-any.whl"
if sha256(WHEEL.read_bytes()).hexdigest()!="c6242fc49e35958c8b15141343aa660db5fc54d4f13a1db01a3f5891b98700ef":
    raise ValueError("Timed signer wheel differs from its release")
sys.path.insert(0,str(WHEEL))
from itsdangerous import BadData, URLSafeTimedSerializer
from itsdangerous.encoding import base64_decode, base64_encode

PROFILE="029497f74f0e196a595a1e8ae16c3276aea4f673ec95ae016340d0408c168114"
ROOT_REQUEST=re.compile(r"请浏览[「《](.+?)[」》]的厂商资料目录[。.]?")
COMMAND="选择厂商资料"
# Avoid accidental digit strings or order-number prefixes in an opaque signed
# transport. Earlier application routers inspect all ordinary customer turns.
ALPHABET="bcdfghjklmnpqrst"
TO_TRANSPORT=str.maketrans("0123456789abcdef",ALPHABET)
FROM_TRANSPORT=str.maketrans(ALPHABET,"0123456789abcdef")
SIGNED_ACTION=re.compile("选择厂商资料〔(["+ALPHABET+"]{2,1050})〕")
GROUP_LABEL={
    "dimensions":"尺寸","weight":"重量","mass":"质量","count":"数量","length":"长度","functions":"功能",
    "inclusion":"包含项目","explicit_exclusion":"明确排除项","voltage":"电压","included_model":"所附型号",
    "product_number":"产品编号","material_capacity":"材料加工能力","torque":"扭矩","chuck_size":"夹头规格",
    "speed_range":"转速","impact_rate_range":"冲击频率","pressure":"压力","capacity":"容量",
    "compatible_target":"兼容对象","supported_media":"支持介质","protocol":"协议","interfaces":"接口",
    "duplex":"双面打印","duty_cycle":"打印负荷","print_speed":"打印速度","processor":"处理器",
    "frequency":"频率","memory":"内存","included_items":"随附物品","electrical_input":"输入电源",
    "resolution":"分辨率","duration":"时长","volume":"容积","connector":"连接器","certification":"认证"}


def digest(value):
    return sha256(json.dumps(value,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()


@dataclass(frozen=True)
class Entry:
    ref: str
    row: dict
    contract: dict
    record: object
    original: Path

    @property
    def sku(self):
        return self.row["product_id"]

    @property
    def group(self):
        return self.contract["relation"]

    @property
    def description(self):
        parts=[self.row["label"],self.record.document_id,self.row["source_section"]]
        if self.row.get("qualifier"):
            parts.append(self.row["qualifier"])
        if self.contract["conditions"]:
            parts.append("、".join(f"{k}={v}" for k,v in self.contract["conditions"].items()))
        return " · ".join(parts)


class ManufacturerBrowser:
    def __init__(self,cat,site):
        self.cat=cat
        self.signer=URLSafeTimedSerializer(secrets.token_bytes(32),salt="shopfaq.public-archive-browser.1",
                                         signer_kwargs={"digest_method":sha256})
        self.ttl=300
        self.by_sku=defaultdict(dict)
        self.names=defaultdict(set)
        profile=(site/"native-catalogue-profile.json").read_bytes()
        if sha256(profile).hexdigest()!=PROFILE:
            raise ValueError("Unexpected installed catalogue profile")
        self.version=digest([PROFILE,cat.version])
        all_refs=set()
        for layer in json.loads(profile)["catalogues"]:
            facts_info=layer["facts"]
            blob=(site/facts_info["path"]).read_bytes()
            if sha256(blob).hexdigest()!=facts_info["sha256"]:
                raise ValueError("Fact list differs from installed profile")
            all_refs.update(r["id"] for r in map(json.loads,blob.splitlines()))
            if "inventory" not in layer or "contracts" not in layer:
                continue
            info=layer["inventory"]
            manifest=site/info["path"]
            raw=manifest.read_bytes()
            if sha256(raw).hexdigest()!=info["sha256"]:
                raise ValueError("Unexpected original inventory")
            for source in json.loads(raw)["sources"].values():
                path=(manifest.parent/source["archive"]).resolve()
                if not path.is_relative_to(manifest.parent.resolve()) or sha256(path.read_bytes()).hexdigest()!=source["source_sha256"]:
                    raise ValueError("Original differs from inventory")
                for f in source["facts"]:
                    ident=f["ref"].removeprefix("PUBLIC/")
                    row=cat.docs[ident]
                    rec=cat.catalogue_records[ident]
                    contracts=[c for c in cat.semantic_contracts.by_product.get(f["product_id"],()) if c["fact_id"]==ident]
                    if len(contracts)!=1 or rec.issuer!="manufacturer":
                        continue
                    c=contracts[0]
                    if ((seal(row),rec,seal(c))!=cat.semantic_contracts.sealed.get(ident)
                            or row["product_id"]!=f["product_id"] or row["source_url"]!=source["source_url"]
                            or (rec.source_sha256,row["source_section"])!=(source["source_sha256"],f["source_section"])):
                        raise ValueError("Archive inventory, field contract and catalogue disagree")
                    self.by_sku[row["product_id"]][ident]=Entry(ident,row,c,rec,path)
                    for name in (row["product_name"],*row.get("aliases",())):
                        if name:
                            self.names[norm(name)].add(row["product_id"])
        if set().union(*(set(values) for values in self.by_sku.values()))-all_refs:
            raise ValueError("Field is outside the installed profile")

    def token(self,route,turns,sku,stage,field,anchor):
        signed=self.signer.dumps([self.version,route,digest(turns),sku,stage,field,anchor])
        token=signed.encode("ascii").hex().translate(TO_TRANSPORT)
        return COMMAND+"〔"+token+"〕"

    def decision(self,route,turns):
        match=SIGNED_ACTION.fullmatch(turns[-1])
        if not match:
            return
        try:
            signed=bytes.fromhex(match[1].translate(FROM_TRANSPORT))
            signature=signed.rsplit(b".",1)[-1]
            if base64_encode(base64_decode(signature))!=signature:
                return
            version,bound,conv,sku,stage,field,anchor=self.signer.loads(signed,max_age=self.ttl)
            if (version==self.version and bound==route and conv==digest(turns[:-1]) and sku in self.by_sku
                    and stage in ("browse","group","read") and len(anchor)==4):
                return sku,stage,field,anchor
        except (BadData,ValueError,TypeError):
            return

    def applicable(self,sku,turns,anchor):
        count,start,end,ordinal=anchor
        if not 1<=count<=len(turns):
            return {}
        base=turns[:count]
        if (start,end,ordinal)==(0,0,0):
            direct=ROOT_REQUEST.fullmatch(base[-1])
            if not direct or self.names.get(norm(direct[1]))!={sku}:
                return {}
            return self.by_sku[sku]
        if not 0<=start<end<=len(base[-1]) or ordinal<1:
            return {}
        # Only a source selector from the applicable question/premises can
        # qualify a row. A new browse action never authorizes a private item.
        from catalogue_question_positions import positions
        layout=positions(base,combine_axes=True,project_pairs=True)
        if not 1<=ordinal<=len(layout) or layout[ordinal-1].target!=(start,end):
            return {}
        cell=layout[ordinal-1]
        segments=[*base[:-1],*(base[-1][a:b] for a,b in cell.premises),base[-1][slice(*cell.host)]]
        selectors=requests(self.cat,segments,sku,ordinal)
        requirements=[requested_record(norm(s)) for s in segments]
        return {k:v for k,v in self.by_sku[sku].items()
                if permits(v.record,selectors) and all(r.permits(v.record,v.row) for r in requirements)}

    def action(self,route,turns,sku,stage,field,anchor,label):
        return dict(kind="reply",label=label,text=self.token(route,turns,sku,stage,field,anchor))

    def browse_action(self,route,turns,sku,anchor):
        return self.action(route,turns,sku,"browse","",anchor,"另查 "+self.cat.products[sku]["name"]+" 的厂商资料")

    def list_rows(self,route,turns,sku,stage,group,anchor,eligible,*,flat=False):
        title=self.cat.products[sku]["name"]
        groups=sorted({a.group for a in eligible.values()})
        if stage=="browse" and len(eligible)>8 and len(groups)>1 and not flat:
            actions=[self.action(route,turns,sku,"group",g,anchor,GROUP_LABEL.get(g,g)) for g in groups]
            return f"{title} 的原件收录了以下规格类别。请选择要查的一项。",actions
        rows=sorted((r for r in eligible.values() if stage=="browse" or r.group==group),
                    key=lambda r:(r.row["label"],r.record.document_id,r.row["source_section"],r.ref))
        actions=[self.action(route,turns,sku,"read",r.ref,anchor,r.description) for r in rows]
        return f"请选择要查看的 {title} 厂商原件条目。每项列出对应字段、出处和适用口径。",actions

    def read(self,entry):
        cat=self.cat
        row,rec,c=entry.row,entry.record,entry.contract
        if ((seal(row),rec,seal(c))!=cat.semantic_contracts.sealed.get(entry.ref)
                or cat.catalogue_records.get(entry.ref)!=rec or cat.docs.get(entry.ref)!=row
                or sha256(entry.original.read_bytes()).hexdigest()!=rec.source_sha256):
            return
        ref=cat.evidence("PUBLIC/"+entry.ref,cat.version)
        if (not ref or ref["source_url"]!=row["source_url"] or ref.get("source_section")!=row["source_section"]
                or ref.get("source_record",{}).get("source_sha256")!=rec.source_sha256):
            return
        part=cat._render_fields(entry.sku,{row["field"]:[row]})
        if part["citations"]!=[ref]:
            return
        part["text"]="所选厂商原件条目。"+part["text"]
        if row.get("qualifier") and row["qualifier"] not in part["text"]:
            part["text"]+="。适用口径："+row["qualifier"]
        part["facts"]["selected_manufacturer_entry"]=dict(version=cat.version,ref=ref["id"],document=rec.document_id,
                    locator=row["source_section"],source_sha256=rec.source_sha256,explicit_selection=True)
        return part
