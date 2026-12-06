"""Resolve a registered family and a separate, source-checked SKU discriminator."""
from hashlib import sha256
import json
from pathlib import Path
import re

from catalogue_candidate_plan import SECRET
from catalogue_objects import UNCERTAIN,WITHDRAW,NEG
from inquiry_parts import MODEL_GUESS,MODEL_HYPOTHESIS,MODEL_OWNER,UNCONFIRMED_SELECTION
from public_scope_shadow import ORDER_REFERENCE,PRIVATE


FRAGMENT=re.compile(r"[^，,。；;！？?!\n]+")
IDENTITY=re.compile(r"型号|货号|款式|哪款|产品行|这一行|这款|这个系列|该系列|所选")
ASSIGNED=re.compile(r"(?:我(?:现在|已经)?(?:选|选定|确认|核对)|(?:这|那|该)(?:一)?(?:行|款|型号)|"
                    r"(?:当前|选中|选定|目标)?(?:型号|款式|货号)|我(?:问|查|指)的|改选|改为|更正为)"
                    r"(?:的是|定为|标为|写的|写着|的是|是|为|的|了|\s){0,5}$")
ALTERNATIVE=re.compile(r"还是|或者|二选一|之一|相比|比较|是否|说不准|不清楚|"
                       r"不(?:知道|晓得|确定)|没(?:写|说|标|定|确认)[^，。]{0,8}(?:是|哪)")
OTHER=re.compile(r"别人|朋友|同事|对方|第三方|赠送给|拿来比较")
NONCOMMITTING=re.compile(r"引用|摘录|举例|例如|比如|假设|假如|如果|要是|听说|[“”「」]")
RETRACT_SELECTION=re.compile(r"(?:不是|并非|不再)(?:我|本人)(?:现在)?(?:要|所)?(?:选|查|问|买|那款|这款)")
DEPENDENT=re.compile(r"适配|兼容|用于|给.{0,12}(?:用|装)|配套|配件|零件|另配|加装|改装|替换|"
                     r"(?:装|换|拆|卸)(?:上|掉|下|过|了)|仿制")
SPACE=re.compile(r"[\s\u3000]+")


def normalized(s):return SPACE.sub(" ",s.strip()).casefold()


def word(s):
    left=r"(?<![a-z0-9-])" if s[0].isascii() and s[0].isalnum() else ""
    right=r"(?![a-z0-9-])" if s[-1].isascii() and s[-1].isalnum() else ""
    return re.compile(left+re.escape(s)+right,re.I)


class FamilyBindings:
    def __init__(self,catalogue,path):
        self.catalogue=catalogue
        src=json.loads(Path(path).read_bytes())
        if src.get("schema")!=1:raise ValueError("Unknown family contract")
        self.groups=[]
        for g in src["families"]:
            anchor=normalized(g["registered_prefix"])
            if len(anchor)<5 or not anchor.isascii() or len(anchor.split())<2:
                raise ValueError("Needs a complete registered family designation")
            members={}; modifiers=set()
            for related in g["members"]:
                key=related["product"]
                if key in members:raise ValueError("Duplicate product discriminator")
                printed=normalized(related["printed_variant"])
                accepted=set()
                for alias in related["aliases"]:
                    row=catalogue.docs[alias["ref"]]
                    proof=catalogue.evidence("PUBLIC/"+row["id"],catalogue.version)
                    if (not proof or row["product_id"]!=key or proof["source_record"]["source_sha256"]!=alias["sha"]
                            or proof["source_section"]!=alias["locator"] or not word(printed).search(proof["source_section"])):
                        raise ValueError("Variant source receipt mismatch")
                    term=normalized(alias["term"])
                    complete=anchor+" "+term
                    names={normalized(s) for s in [row["product_name"],*row.get("aliases",[])]}
                    if complete not in names:raise ValueError("Variant is not a registered product name")
                    # The panel/row or approved product qualifier must also
                    # ground this term. Arbitrary OCR/string fragments cannot become aliases.
                    basis=normalized(alias["source_basis"])
                    if not basis or basis not in normalized(row["source_section"]+" "+row.get("qualifier","")):
                        raise ValueError("Variant source selector is missing")
                    if term not in basis:raise ValueError("Variant term has no archived basis")
                    accepted.add(term)
                if not accepted:raise ValueError("Product has no unique variant terms")
                members[key]=tuple((t,word(t)) for t in sorted(accepted,key=len,reverse=True))
                for item in related.get("modifiers",[]):
                    row=catalogue.docs[item["ref"]]
                    literal=item["term"]
                    if (row["product_id"]!=key or len(literal)<2 or not any(literal in row[col]
                            for col in ("source_section","label","qualifier"))):
                        raise ValueError("Unreviewed nominal modifier")
                    modifiers.add(literal)
            if len(members)<2 or len({t for v in members.values() for t,_ in v})!=sum(map(len,members.values())):
                raise ValueError("Family choices do not distinguish separate SKUs")
            nouns="|".join(map(re.escape,sorted(modifiers,key=len,reverse=True)))
            gap=(rf"\s*(?:(?:带有|带|含有|含|配有|配)\s*(?:{nouns})\s*的?\s*)?" if nouns else r"\s*")
            self.groups.append((anchor,word(anchor),members,re.compile(gap,re.I)))

    def resolve(self,history,question):
        texts=[*history,question]
        if any(SECRET.search(t) or ORDER_REFERENCE.search(t) or PRIVATE.search(t) for t in texts):return None
        groups=[g for g in self.groups if any(g[1].search(normalized(t)) for t in texts)]
        if len(groups)!=1:return None
        _,family,members,gap=groups[0]
        selected=None;introduced=False
        for text in texts:
            whole=normalized(text)
            mentions_family=family.search(whole) or any(rx.search(whole) for terms in members.values() for _,rx in terms)
            if (mentions_family and NONCOMMITTING.search(whole)) or RETRACT_SELECTION.search(whole):
                selected=None;introduced=False;continue
            for fragment in FRAGMENT.finditer(normalized(text)):
                t=fragment[0].strip();names=list(family.finditer(t))
                hits=[(m,k) for k,terms in members.items() for _,rx in terms for m in rx.finditer(t)]
                known={k for _,_,ids in self.catalogue._dialogue_mentions(t) for k in ids}
                if known-set(members):return None
                if not (names or hits or IDENTITY.search(t) or WITHDRAW.search(t)):continue
                if (OTHER.search(t) or ALTERNATIVE.search(t) or
                        any(rx.search(t) for rx in (NEG,UNCERTAIN,WITHDRAW,MODEL_GUESS,MODEL_HYPOTHESIS,
                                                    MODEL_OWNER,UNCONFIRMED_SELECTION))):
                    selected=None;introduced=False;continue
                if names:introduced=True
                if not introduced:continue
                choices={key for _,key in hits}
                if not choices:continue
                if len(choices)!=1 or DEPENDENT.search(t):
                    selected=None;introduced=False;continue
                direct=any(n.end()<=m.start() and gap.fullmatch(t[n.end():m.start()]) for n in names for m,_ in hits)
                assigned=False
                for m,_ in hits:
                    before=t[:m.start()]
                    if any(ASSIGNED.search(before[:a]) and gap.fullmatch(before[a:]) for a in range(len(before)+1)):
                        assigned=True;break
                if direct or assigned:
                    selected=next(iter(choices))
                elif selected is not None and selected not in choices:
                    selected=None;introduced=False
        return selected
