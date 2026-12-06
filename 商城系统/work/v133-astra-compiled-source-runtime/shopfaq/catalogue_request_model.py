"""Source-blind request understanding on the local CPU.

The learner sees buyer text, a question position from the public router, and
generic descriptions of request meanings. No catalogue row or value enters
the encoder. Archives are checked separately by the ordinary service.
"""
import hashlib
import json
from pathlib import Path
import re
import threading
import time

import torch
from torch import nn
from torch.nn import functional as F

from catalogue_reviewed_request import ReviewedRequest


MEANINGS = {
    "subject": {"product":"商品本体和整台机器", "packaged_product":"包装后供运输的整件产品",
        "carton":"商品包装纸箱本身", "armrest":"椅子的扶手", "network_port":"插网线的实体接口",
        "network_link":"通信链路或无线频段", "imaging_sensor":"成像感光传感器",
        "operating_environment":"设备正常运行的环境", "handle":"手柄或把手", "other":"对象无法确定或属于其它对象"},
    "measure": {"mass":"称量所得的重量", "dimensions":"外形的三个方向的尺寸",
        "length":"一端到另一端的长度", "width":"左右宽度", "height":"上下高度",
        "depth":"前后深度", "separation":"两个物体之间的距离", "count":"物品个数",
        "protocols":"通信协议或制式的清单", "pixels":"成像像素数量", "humidity":"空气湿度范围",
        "other":"没有询问以上物理或技术属性"},
    "reading": {"nominal":"查已公布的标准参数", "verbatim":"逐字抄录原文数值，可保留未给出的单位",
        "instance":"要求判断某一件实物的当前表现或改装后结果", "undecided":"还没有决定要哪一种口径"},
    "document": {"any":"不限定特定的原厂文献类型", "product_page":"厂商介绍该产品的网页",
        "manual":"随附或使用手册说明书", "specification_sheet":"专门的技术规格书",
        "brochure":"原厂宣传册或产品型录", "catalogue":"厂商出版的目录", "other":"其它特定资料"},
    "unresolved": {"yes":"还有需要澄清的型号、条件、单位或文档约束", "no":"所有影响此问的限定都可以确定"},
    "energy_source": {"battery_installed":"安装电池的状态","battery_removed":"卸掉电池的状态"},
    "link": {"lan":"局域网接口","wan":"广域网上行接口","wired":"有线连接","wireless":"无线连接"},
    "quantity_basis":{"total":"全部的总数，含未实际使用的部分","effective":"有效、可用的那部分数量"},
    "dimension_axes":{"ordered_whd":"分别需要带名称的宽、高、深","ordered_wdh":"分别需要带名称的宽、深、高",
        "printed_order":"只需按厂商印刷顺序抄录，无须判断各方向","three_dimensions":"核对外形三维尺寸"},
    "accessory":{"stock":"原配附件状态","added":"后来加装的附件","detached":"拆下原附件","other":"其它特殊装配"},
    "side":{"horizontal":"水平方向","vertical":"垂直方向","front_back":"从前到后的方向"},
    "relative_to":{"armrest_pair":"重点是两个扶手的相互关系","single_armrest":"单只扶手自身","whole_product":"完整商品整体"},
    "band_ghz":{"2.4":"2.4 GHz 的无线频段","5":"5 GHz 的无线频段"},
}
BASE_FIELDS = ("subject","measure","reading","document","unresolved")
for name, values in MEANINGS.items():
    if name not in BASE_FIELDS:
        values["absent"] = "这个问题未指定这项限制"

WIDTH=160
PIECE=re.compile(r"[^，,。；;？！?!\n]+")


def digest(path):
    with Path(path).open("rb") as fh:
        return hashlib.file_digest(fh,"sha256").hexdigest()


class Encoder:
    def __init__(self, model_dir):
        from transformers import AutoModel, AutoTokenizer
        self.tok=AutoTokenizer.from_pretrained(model_dir,local_files_only=True,use_fast=True)
        self.model=AutoModel.from_pretrained(model_dir,local_files_only=True,
            dtype=torch.bfloat16 if torch.cpu._is_avx512_bf16_supported() else torch.float32).eval().requires_grad_(False)
        gen=torch.Generator().manual_seed(11337)
        self.projection=(torch.randint(2,(self.model.config.hidden_size,WIDTH),generator=gen).float()*2-1)/(WIDTH**.5)

    def vectors(self, prefix, phrases):
        text=prefix
        offsets=[]
        for phrase in phrases:
            text+="\n"
            offsets.append((len(text),len(text)+len(phrase)))
            text+=phrase
        t=self.tok(text,return_tensors="pt",add_special_tokens=False,return_offsets_mapping=True)
        spans=t.pop("offset_mapping")[0].tolist()
        if len(spans)>2800 or any(a==b for a,b in offsets):
            raise ValueError("Unscorable request span")
        with torch.inference_mode():
            hidden=self.model(**t,use_cache=False).last_hidden_state[0].float()
            v=[]
            for a,b in offsets:
                pieces=[i for i,(lo,hi) in enumerate(spans) if lo<b and a<hi]
                if not pieces:raise ValueError("Missing token alignment")
                v.append(hidden[pieces].mean(0))
            return F.normalize(torch.stack(v)@self.projection,dim=-1).clone()

    def meanings(self):
        # Each candidate is embedded alone to keep its vector independent of
        # publisher, catalogue entry, neighbouring labels and presentation order.
        return {k:torch.cat([self.vectors("这句话表达的含义：",[s]) for s in values.values()])
                for k,values in MEANINGS.items()}

    def question(self,turns,layout,index):
        cell=layout[index]
        start,end=cell.host
        raw=turns[-1]
        if sum(q.host==cell.host for q in layout)!=1:
            raise ValueError("Shared host requires an independently verified binding")
        current=raw[start:end]
        spans=[]
        for i,text in enumerate(turns):
            lo,hi=(start,end) if i==len(turns)-1 else (0,len(text))
            for m in PIECE.finditer(text,lo,hi):
                if m[0].strip():spans.append((i,*m.span()))
        if not spans or len(spans)>32:raise ValueError("Too many candidate clauses")
        prefix="买家的完整对话\n"+"\n".join(turns)+"\n这次只解析其中这一问："+current+"\n原句位置"
        vs=self.vectors(prefix,[current,*[turns[t][a:b] for t,a,b in spans]])
        return dict(focus=vs[0],clauses=vs[1:],spans=spans,host=cell.host,
                    latest=[i for i,x in enumerate(spans) if x[0]==len(turns)-1],turn=len(turns)-1)


class MeaningAdapter(nn.Module):
    def __init__(self):
        super().__init__()
        self.align=nn.Linear(WIDTH,24,bias=False)
        self.read=nn.Linear(WIDTH,24,bias=False)
        self.focus_mix=nn.Parameter(torch.zeros(len(MEANINGS)))
        self.none=nn.Parameter(torch.zeros(len(MEANINGS)))

    def forward(self,x,options,key):
        i=list(MEANINGS).index(key)
        cells=x["clauses"]
        all_values=torch.cat([x["focus"][None],cells])
        similarities=(all_values @ options.T +
                      (self.read(all_values) @ self.align(options).T)) * 9
        pointer=similarities[1:,:]
        weights=pointer.softmax(0)
        mix=self.focus_mix[i].sigmoid()
        scores=mix*similarities[0]+(1-mix)*(weights*pointer).sum(0)
        if "absent" in MEANINGS[key]:
            bias=torch.zeros_like(scores)
            bias[-1]=self.none[i]
            scores=scores+bias
        return scores,pointer

    def decode(self,x,prototypes):
        picks={};witness=[]
        roles={"subject":"subject","measure":"measure","document":"document","reading":"scope","unresolved":"unresolved"}
        with torch.inference_mode():
            for key in MEANINGS:
                scores,pointers=self(x,prototypes[key],key)
                idx=int(scores.argmax())
                meaning=list(MEANINGS[key])[idx];picks[key]=meaning
                if meaning=="absent" or key=="document" and meaning=="any" or key=="unresolved" and meaning=="no":
                    continue
                at=int(pointers[:,idx].argmax())
                t,a,b=x["spans"][at]
                obj={"role":roles.get(key,"scope"),"turn":t,"start":a,"end":b}
                if obj not in witness:witness.append(obj)
        axes={k:(float(v) if k=="band_ghz" else v) for k,v in picks.items() if k not in BASE_FIELDS and v!="absent"}
        return {**{k:picks[k] for k in BASE_FIELDS[:-1]},"unresolved":picks["unresolved"]=="yes","axes":axes,
                "witnesses":witness,"focus":{"turn":x["turn"],"start":x["host"][0],"end":x["host"][1]}}


class LearnedRequest(ReviewedRequest):
    mode="out_of_publisher_model"

    def __init__(self,judge,path):
        self.root=Path(path).resolve().parent
        profile=json.loads(Path(path).read_bytes())
        bound=self.root/profile["source_only"]
        if digest(bound)!=profile["source_sha"]:raise ValueError("Wrong reviewed source snapshot")
        super().__init__(judge,bound)
        if self.frames:raise ValueError("Learned inference cannot load a request tape")
        model_dir=(self.root/profile["base"]).resolve()
        if digest(model_dir/"model.safetensors")!=profile["base_sha"]:raise ValueError("Wrong language weights")
        torch.set_num_threads(4)
        self.encoder=Encoder(model_dir)
        self.heads={}
        for name,entry in profile["folds"].items():
            file=self.root/entry["weights"]
            if digest(file)!=entry["sha"]:raise ValueError("Wrong fold weights")
            head=MeaningAdapter()
            state=torch.load(file,map_location="cpu",weights_only=True)
            if name in state["train_publishers"]:raise ValueError("Publisher appeared in its own training fold")
            head.load_state_dict(state["head"])
            self.heads[name]=head.eval()
        proto=self.root/profile["prototypes"]
        if digest(proto)!=profile["prototypes_sha"]:raise ValueError("Wrong language options")
        self.prototypes=torch.load(proto,map_location="cpu",weights_only=True)
        self.lock=threading.Lock()
        self.counts={"calls":0,"frame":0,"bound_source":0}

    def lookup(self,judge,sku,turns,layout,index):
        if not sku or sku not in self.by_product:return
        row=self.by_product[sku][0]
        issuer=self.catalogue.catalogue_records[row["ref"]].publisher_id
        head=self.heads.get(issuer)
        if head is None:return
        with self.lock:
            self.counts["calls"]+=1
            try:x=self.encoder.question(turns,layout,index)
            except ValueError:return
            frame=head.decode(x,self.prototypes)
            frame["index"]=index
            self.counts["frame"]+=1
            return [frame]

    def extra_checks(self,judge,sku,frame,target,turns,layout,index):
        # The learned roles never establish a field, the polarity of a
        # configuration, a source choice or an actual-instance state.
        from catalogue_adjudication import PRIVATE_SOURCE,physical
        from catalogue_context import requirements
        from catalogue_scope_certificate import UNSAFE
        from catalogue_document_integrity import requests,permits
        current=turns[-1][slice(*layout[index].host)]
        scopes=[turns[w["turn"]][w["start"]:w["end"]] for w in frame["witnesses"]]
        history=[*turns[:-1],*(turns[-1][a:b] for a,b in layout[index].premises)]
        if any(UNSAFE.search(t) or physical(t) or PRIVATE_SOURCE.search(t) for t in [*history,current]):
            return False
        row=self.catalogue.docs[target["ref"]]
        record=self.catalogue.catalogue_records[target["ref"]]
        if not permits(record,requests(self.catalogue,[*history,current],sku,index+1)):
            return False
        if any(not req.permits(self.catalogue,row) for t in [*history,current] for req in requirements(t,self.catalogue)):
            return False
        def present(terms,pieces):
            return any(re.search(re.escape(term),part,re.I) for term in terms if term for part in pieces)
        terms=target["archive_terms"]
        if not present(terms["attribute"],[current]):return False
        if not all(present(group,[current,*scopes]) for group in terms["required_groups"]):return False
        if not terms["subject"] and any(present(other["archive_terms"]["subject"],[current,*scopes])
                for other in self.by_product[sku] if other["ref"]!=target["ref"]):return False
        self.counts["bound_source"]+=1
        return True
