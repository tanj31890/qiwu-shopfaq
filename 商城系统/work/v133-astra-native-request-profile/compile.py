"""Native causal-LM dataset for a source-independent, original-span request frame."""
from collections import Counter
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import runpy
import sys

HERE=Path(__file__).resolve().parent
WORK=HERE.parent
PARSE=WORK/"v133-astra-final-applicability/shopfaq"
NATIVE=WORK/"v132-astra-integrated/scope_profile.py"


def h(p):return sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_bytes())
def rows(p):return [json.loads(x) for x in p.read_bytes().splitlines()]
def write(p,d):
    if p.exists():
        if p.read_bytes()!=d:raise ValueError("Frozen output differs; rebuild in a new directory")
    else:p.write_bytes(d)


def envelope(keys):
    spec=importlib.util.spec_from_file_location("original_native_scope",NATIVE)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    def prompt(row,slot):
        if slot!="request":raise ValueError("Unknown request learning target")
        return ("把买家所指的商品部分、询问的量、读数口径、所指文献和生效条件放入同一记录。"
                "引用买家原话时使用[话轮,起点,终点]，终点不含该字符；无法确定的限制保留待核。"
                "输入只有原始买家话轮及系统定位的当前子问。\n"+
                mod.payload_string({"话轮":row["turns"],"当前子问":row["focus"],
                                    "输出顺序":keys})+"\n")
    mod.prompt=prompt
    return mod


FIELDS=["subject","quantity","reading","document","conditions","open_conditions","review_state","original_spans"]


def checked(span,turns):
    t,a,b=[span[k] for k in ("turn","start","end")]
    if (any(type(x) is not int for x in (t,a,b)) or
            not(0<=t<len(turns) and 0<=a<b<=len(turns[t]))):raise ValueError("Invalid original coordinate")
    return [t,a,b]


def decode(target,turns,focus,index):
    """Map a generated request to the verification ABI. No source lookup or values."""
    if not isinstance(target,list) or len(target)!=len(FIELDS):raise ValueError("Wrong request frame")
    subj,q,reading,doc,axes,open_args,pending,witness=target
    if not all(isinstance(v,str) and 0<len(v)<=90 for v in (subj,q,reading,doc)):
        raise ValueError("Malformed request identifiers")
    if reading not in {"nominal","verbatim","instance","undecided"}:
        raise ValueError("Invalid requested reading")
    if (not isinstance(pending,dict) or set(pending)!={"buyer_uncertain","legacy_unsupported","unclassified"}
            or pending["buyer_uncertain"] is not None and type(pending["buyer_uncertain"]) is not bool
            or any(type(pending[k]) is not bool for k in ("legacy_unsupported","unclassified"))):
        raise ValueError("Indeterminate request status")
    if not isinstance(axes,dict) or len(axes)>24 or not isinstance(open_args,list) or len(open_args)>24:
        raise ValueError("Invalid constraint record")
    def scalar(v):
        return isinstance(v,(str,bool,int,float)) and 0<len(str(v))<=144
    if any(not isinstance(k,str) or not 0<len(k)<=72 or not scalar(v) for k,v in axes.items()):
        raise ValueError("Unusable factual axis")
    if not isinstance(witness,list) or len(witness)>96:raise ValueError("Oversized anchor record")
    anchors=[]
    for item in witness:
        if not isinstance(item,list) or len(item)!=4 or item[0] not in {"subject","measure","scope","document","unresolved"}:
            raise ValueError("Unknown witness role")
        x=dict(zip(("role","turn","start","end"),item))
        checked(x,turns);anchors.append(x)
    for item in open_args:
        if (not isinstance(item,list) or len(item)!=5 or not isinstance(item[0],str)
                or not 0<len(item[0])<=72 or not scalar(item[1])):
            raise ValueError("Malformed open condition")
        checked(dict(zip(("turn","start","end"),item[2:])),turns)
    if len(focus)!=3 or focus[0]!=len(turns)-1:raise ValueError("Non-current question")
    position=dict(zip(("turn","start","end"),focus))
    checked(position,turns)
    return dict(index=index,focus=position,
        subject=subj,measure=q,reading=reading,document=doc,axes=axes,witnesses=anchors,
        unresolved=any(v is True for v in pending.values()),review_state=pending,open_conditions=open_args)


def encode(f,opened,turns,dataset,focus):
    anchors=[[s["role"],*checked(s,turns)] for s in f["witnesses"]]
    args=[[o["key"],o["value"],*checked(o["witness"],turns)] for o in opened]
    unsupported=any(o.get("represented_in_frozen_abi") is False for o in opened)
    explicit=dataset=="source-conditioned"
    # Old annotations say whether some demand exceeded the old ABI. They do not
    # say a buyer expressly deferred it. Preserve the loss of attribution.
    pending={"buyer_uncertain":bool(f["unresolved"]) if explicit else (True if f["reading"]=="undecided" else None),
             "legacy_unsupported":unsupported,
             "unclassified":not explicit and f["unresolved"]}
    value=[f["subject"],f["measure"],f["reading"],f["document"],f["axes"],args,pending,anchors]
    view=decode(value,turns,focus,f["index"])
    assert view["subject"]==f["subject"] and view["witnesses"]==[dict(role=x[0],turn=x[1],start=x[2],end=x[3]) for x in anchors]
    return value


def group_members(all_groups):
    found={}
    for g in all_groups:
        ids=g.get("member_ids",g.get("ids"))
        pubs=g.get("all_publishers",g.get("publishers"))
        if not pubs:
            pubs={p.split()[0].casefold() for p in g["applies_to_models"].split(" | ")}
        for ident in ids:
            if ident in found:raise ValueError("Overlapping group")
            found[ident]=(g["group"],sorted(pubs),g.get("source_hashes",[]),g.get("applies_to_models",""))
    return found


def build(sources):
    sys.path.insert(0,str(PARSE))
    from catalogue_question_positions import positions
    privacy=runpy.run_path(str(WORK/"v133-astra-applicability/supervision/compile.py"))["privacy"]
    registry=read(WORK/"v133-astra-applicability/registry.json")["rows"]
    old_families={r["product"].casefold():(r["product"],r["source_sha256"]) for r in registry}
    out=[];excluded=[]
    for name,inp,frames,opened,groups in sources:
        by_id={r["id"]:r for r in rows(inp)}
        extras={(s["id"],s["index"]):s["slots"] for s in rows(opened)} if opened else {}
        gmap=group_members(read(groups)) if groups else {}
        for frame in rows(frames):
            ident=frame["id"];index=frame["index"];row=by_id[ident];turns=row["turns"]
            group,owners,documents,models=gmap[ident] if groups else (row["group"],[row["publisher"]],[],"")
            if name in ("initial","augmentation"):
                matched=[v for k,v in old_families.items() if (not models or k in models.casefold())
                         and v[0].split()[0].casefold() in owners]
                if not matched:raise ValueError("Ordinary group has no source provenance: "+ident)
                documents=sorted({v[1] for v in matched})
                models=" | ".join(sorted({v[0] for v in matched}))
            meta={"dataset":name,"id":ident,"index":index,"group":name+"/"+group,"publishers":owners}
            meta["original_documents"]=sorted(set(documents))
            meta["families"]=sorted({v.strip() for v in models.split(" | ") if v.strip()}) if isinstance(models,str) else sorted(models)
            if not documents or not meta["families"]:raise ValueError("Empty original document/family in "+ident)
            if privacy(turns):
                excluded.append(dict(**meta,reason="private_envelope_before_tokenization"));continue
            cells=positions(turns,combine_axes=True,project_pairs=True)
            if index>=len(cells):
                excluded.append(dict(**meta,reason="question_position_absent"));continue
            cell=cells[index];span=frame["focus"]
            if (span["turn"]!=len(turns)-1 or not span["start"]<=cell.target[0]<cell.target[1]<=span["end"]
                    or sum(span["start"]<=c.target[0]<c.target[1]<=span["end"] for c in cells)!=1):
                excluded.append(dict(**meta,reason="unmapped_original_question"));continue
            focus=[len(turns)-1,*cell.target]
            value=encode(frame,extras.get((ident,index),[]),turns,name,focus)
            out.append(dict(**meta,turns=turns,focus=focus,targets=[["request",value]]))
    return out,excluded


def inputs(include_new):
    c=WORK/"v133-astra-request-contract"; a=WORK/"v133-astra-applicability"
    aug=c/"augmentation"
    cross=WORK/"v133-astra-cross-family-training"
    specs=[("initial",a/"buyer/inputs.jsonl",c/"buyer/frames.jsonl",None,None),
           ("augmentation",aug/"inputs.jsonl",aug/"buyer-supervision/frames.jsonl",None,aug/"groups.json"),
           ("cross-family",cross/"inputs.jsonl",cross/"frames.jsonl",cross/"open-slots.jsonl",cross/"groups.json")]
    if include_new:
        new=WORK/"v133-astra-source-conditioned-data"
        specs.append(("source-conditioned",new/"inputs.jsonl",new/"frames.jsonl",new/"open-slots.jsonl",new/"groups.json"))
    return specs


def compile_folder(outdir,include_new):
    outdir.mkdir(exist_ok=True)
    paths=inputs(include_new);samples,skip=build(paths)
    doc=lambda v:(json.dumps(v,ensure_ascii=False,indent=2)+"\n").encode()
    jl=lambda v:b"".join((json.dumps(x,ensure_ascii=False,separators=(",",":"))+"\n").encode() for x in v)
    write(outdir/"profile.jsonl",jl(samples));write(outdir/"excluded-coordinates.jsonl",jl(skip))
    folds=[]
    for issuer in sorted({p for r in samples for p in r["publishers"]}):
        train={r["group"] for r in samples if issuer not in r["publishers"]}
        val={r["group"] for r in samples if issuer in r["publishers"]}
        assert not train&val
        folds.append(dict(issuer=issuer,train_groups=sorted(train),holdout_groups=sorted(val)))
    write(outdir/"folds.json",doc(folds))
    files={str(p.relative_to(WORK)):h(p) for spec in paths for p in spec[1:] if p}
    write(outdir/"receipt.json",doc(dict(native=h(NATIVE),compiler=h(Path(__file__)),
        profile=h(outdir/"profile.jsonl"),folds=h(outdir/"folds.json"),inputs=files,
        original_asks=len(samples)+len(skip),retained=len(samples),exclusions=Counter(s["reason"] for s in skip),
        per_dataset=Counter(s["dataset"] for s in samples),publishers=len(folds),groups=len({s["group"] for s in samples}),
        open_conditions=sum(bool(s["targets"][0][1][5]) for s in samples),private_inputs_tokenized=0,
        customer_conversations=0,optimizer_steps=0,source_ref_in_completion=False)))


def open_dataset(tokenizer,folder):
    p=Path(folder)
    pin=read(p/"receipt.json")
    if pin["native"]!=h(NATIVE) or pin["profile"]!=h(p/"profile.jsonl"):
        raise ValueError("Native training profile digest mismatch")
    return envelope(FIELDS).SlotDataset(rows(p/"profile.jsonl"),tokenizer)


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--include-new",action="store_true")
    a=parser.parse_args();compile_folder(a.out,a.include_new)
