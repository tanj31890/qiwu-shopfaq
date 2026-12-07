"""Operator-reviewed readings of a single archived catalogue proposition."""
import re

from semantic_measurement import UNIT_BY_NAME, canonical


SPLIT = re.compile(r"[，,。；;？！?!\n]+")
POS = r"(?:包含|包括|计入|算上|算进|算入|装着|装上|装有|带着|带上|带有|带|含|加上|安装|装)"
NEG = r"(?:不包括|不包含|不计入|不计|不算上|不算|不含|不带|不装|没装|未装|去掉|除去|去除|拆下来|拆下|卸下|排除)"
ORIGINAL = r"(?:原厂|原配|原装|出厂|随附|随箱|原箱配的)"
PUBLIC = r"(?:厂家|厂商|官网|官方|出厂|原配|原厂|说明书|说明页|手册|产品表|规格|标称)"
INACTIVE = re.compile(r"撤回|作废|取消|不采用|不按|别按|别用|不看|不再按|假如|假设|如果|可能|不确定|没核实|不是说|"
                      r"是否|能否|要不要|有没有|尚未|没确定|还没定|未确定|不清楚|拿不准|含不含|算不算|装不装|带不带")
QUANTITY = r"(?:多少|几|多重|多沉|多高|多宽|多长|多深|哪一种|哪种|什么)"
SEPARATOR = r"(?:、|和|与|以及|加上|及)"
FILL = re.compile(r"(?:官方网站|原厂资料|生产商|厂家|厂商|官网|官方|出厂|原配|原厂|说明书|说明页|手册|产品表|规格表|规格|"
                  r"技术表|标称|额定|按|的|这款|这台|那款|那台|这行|一行|这项|这格|口径|条件下|情况下|情况|"
                  r"时|后|下|里面|里|来|请问|请|抄|照|写|填|标|列|为|是|有|应|该|得|值|为|大约|大概|约|究竟|呢|呀|[：:\s])+")
UNIT_RX = re.compile("|".join(map(re.escape,sorted(UNIT_BY_NAME,key=len,reverse=True))))
ONLY = r"(?:仅限|仅计|只计|仅算|只算|仅含|只含|仅包括|只包括|只有|仅)"
PHRASE_INACTIVE = re.compile(r"不是|并非|不要|别用|没说|没有说|没确定|尚未|待定|作废|不算数|撤销|取消|不再|所谓")


def normalized(text):
    return re.sub(r"\s+","",canonical(text)).strip("。？！?!，,；; ")


def predicate(phrase,member,subject):
    text=normalized(phrase)
    if member["state"]=="excluded":
        # 'Only the body' is an exclusion predicate on this reviewed member.
        # Keep its subject available for independent field verification.
        if m:=re.fullmatch(rf"({ONLY})({expression(subject['aliases'])})",text):
            if not re.fullmatch(expression(member["aliases"]),m[2]):
                return m[2]
    operator={"included":POS,"excluded":NEG}.get(member["state"])
    if operator and re.fullmatch(operator+expression(member["aliases"]),text):return ""
    return None


def validate(reading,contract,row):
    if not isinstance(reading,dict) or set(reading)!={"subject","relation","members"}:
        raise ValueError("Invalid reviewed public reading")
    sources=[row["label"],row.get("qualifier",""),row["source_section"]]
    def witness(item,keys):
        if not isinstance(item,dict) or set(item)!=keys:
            raise ValueError("Invalid reviewed source witness")
        source=item["source"]
        if not isinstance(source,str) or not source.strip() or len(source)>300 or not any(source in s for s in sources):
            raise ValueError("Reviewed excerpt absent from archived field")
        aliases=item["aliases"]
        if not isinstance(aliases,list) or not 1<=len(aliases)<=20 or any(
                not isinstance(t,str) or not 1<=len(t.strip())<=60 or not re.search(r"[\w]",t)
                or re.search(r"[?!？！，,。；;\n]",t) for t in aliases):
            raise ValueError("Invalid reviewed terminology")
    for k in ("subject","relation"):
        witness(reading[k],{"source","aliases"})
    members=reading["members"]
    if not isinstance(members,list) or len(members)>20:
        raise ValueError("Invalid reviewed member list")
    seen_phrases=set()
    for m in members:
        options=set(m).intersection({"phrases","basis"}) if isinstance(m,dict) else set()
        witness(m,{"axis","value","state","source","aliases"}|options)
        if "basis" in m and m["basis"]!="published_definition":
            raise ValueError("Invalid reviewed public definition basis")
        if (not isinstance(m["axis"],str) or m["axis"] not in contract["conditions"] or
            m["value"]!=contract["conditions"][m["axis"]] or m["state"] not in {"included","excluded","original","published"}):
            raise ValueError("Reviewed member does not match raw source conditions")
        if m["state"] in {"included","excluded"}:
            text=normalized(m["source"])
            marked=re.match(r"(?:without|detached|excluded|不包括|不包含|不含|未装|去掉|拆下|卸下|排除)",text)
            if marked and m["state"]=="included" and not re.search(r"[,，;；、]",text):
                raise ValueError("Reviewed inclusion contradicts the quoted exclusion")
        if "phrases" in m:
            phrases=m["phrases"]
            if not isinstance(phrases,list) or not 1<=len(phrases)<=12:
                raise ValueError("Invalid complete member predicates")
            for p in phrases:
                if (not isinstance(p,str) or not p.strip() or len(p)>60 or p not in m["source"] or
                    predicate(p,m,reading["subject"]) is None or normalized(p) in seen_phrases):
                    raise ValueError("Member predicate must have a unique signed source witness")
                seen_phrases.add(normalized(p))


def expression(terms):
    return "(?:"+"|".join(re.escape(normalized(t)) for t in sorted(set(terms),key=len,reverse=True))+")"


class ReviewedReading:
    def __init__(self,contract):
        self.reading=contract["reading"]
        self.members=self.reading["members"]
        self.definitions={i for i,m in enumerate(self.members) if m.get("basis")=="published_definition"}
        self.covered={m["axis"] for m in self.members}
        self.subject=re.compile(expression(self.reading["subject"]["aliases"]))
        self.relation=re.compile(expression(self.reading["relation"]["aliases"]))
        self.terms=[re.compile(expression(m["aliases"])) for m in self.members]
        predicates={}
        for i,m in enumerate(self.members):
            for phrase in {*m.get("phrases",()),m["source"]}:
                keep=predicate(phrase,m,self.reading["subject"])
                if keep is not None:
                    predicates.setdefault(normalized(phrase),set()).add((i,keep))
        self.predicates={p:next(iter(items)) for p,items in predicates.items() if len(items)==1}

    def scope(self,focus,context,*,use_definition=False):
        """Return residual buyer question and proven member indexes, or abstain."""
        state=[set() for _ in self.members]
        unnamed=set()
        active_phrase=False
        leftovers=[]
        phrases=[]
        for t in [*context,focus]:
            phrases.append([normalized(c) for c in SPLIT.split(t) if normalized(c)])
        for n,clauses in enumerate(phrases):
            for clause in clauses:
                if INACTIVE.search(clause):
                    if (any(term.search(clause) for term in self.terms) or any(p in clause for p in self.predicates)
                        or active_phrase and re.search(r"口径|条件|范围|这项|上述|上面",clause) or n==len(phrases)-1):return
                    continue
                remainder=clause
                spans=[]
                if use_definition:
                    nouns=[m.span() for m in self.subject.finditer(clause)]
                    for i in self.definitions:
                        if any(not any(a<=m.start() and m.end()<=b for a,b in nouns)
                               for m in self.terms[i].finditer(clause)):unnamed.add(i)
                for phrase,(i,keep) in self.predicates.items():
                    # Direct signed member aliases already use the list parser.
                    if not keep:continue
                    for occurrence in re.finditer(re.escape(phrase),clause):
                        if PHRASE_INACTIVE.search(clause):return
                        tail=clause[occurrence.end():]
                        # Distinguish 'only the body weight' from 'only the
                        # body cover weight'. An adjacent unknown noun cannot
                        # establish a complete source predicate.
                        if tail and not (FILL.fullmatch(tail) or self.relation.match(re.sub(r"^(?:的|按|标称)*","",tail))):
                            continue
                        state[i].add(self.members[i]["state"])
                        active_phrase=True
                        spans.append((occurrence.start(),occurrence.end()-len(keep)))
                normal_members=[i for i,m in enumerate(self.members) if m["state"] in {"included","excluded"}]
                if normal_members:
                    token=expression([t for i in normal_members for t in self.members[i]["aliases"]])
                    group=token+"(?:"+SEPARATOR+token+")*"
                    pattern=rf"(?P<pre>{NEG}|{POS})(?P<items>{group})|(?P<tail>{group})(?:都|均|全部)?(?P<post>{NEG}|{POS})"
                    for match in re.finditer(pattern,clause):
                        if re.search(r"(?:没说|没有说|不是|并非|没有|未|不|没)$",clause[:match.start()]):return
                        sign=match["pre"] or match["post"]
                        polarity="excluded" if re.fullmatch(NEG,sign) else "included"
                        terms=match["items"] or match["tail"]
                        for token_match in re.finditer(token,terms):
                            for i in normal_members:
                                if self.terms[i].fullmatch(token_match[0]):state[i].add(polarity)
                        spans.append(match.span())
                for i,m in enumerate(self.members):
                    if m["state"]=="original":
                        qualifier=re.search(ORIGINAL,clause)
                        if qualifier and (self.terms[i].search(clause) or self.subject.search(clause)):
                            state[i].add("original")
                    elif m["state"]=="published" and re.search(PUBLIC,clause):
                        state[i].add("published")
                for a,b in sorted(spans,reverse=True):remainder=remainder[:a]+remainder[b:]
                # Unrecognised coordinated or opposed members cannot disappear
                # when an earlier explicit scope is carried into a short ask.
                if spans and (re.search(SEPARATOR,remainder) or re.search(NEG+"|"+POS,remainder)):
                    return
                if self.members and not spans and re.search(NEG+r"|(?:包含|计入|算上|装上|拆下|带上)",remainder):
                    return
                if n==len(phrases)-1:leftovers.append(remainder)
        if any(active!={m["state"]} and not (use_definition and i in self.definitions and not active and i not in unnamed)
               for i,(m,active) in enumerate(zip(self.members,state))):return
        return "".join(leftovers)

    def matches(self,focus,context,unit,allow_unit_only):
        rest=self.scope(focus,context)
        if rest is None:return False
        local_subject=bool(self.subject.search(rest))
        relation=bool(self.relation.search(rest))
        named=local_subject or any(self.subject.search(normalized(t)) for t in context)
        if not named and not self.members:return False
        if not re.search(QUANTITY,rest) and not relation:return False
        # Strip complete terms only; extra nouns, residual operations and
        # operators prevent a sibling or modified physical item being admitted.
        quantities=UNIT_RX.findall(rest)
        if any(UNIT_BY_NAME[u]!=UNIT_BY_NAME.get(canonical(unit)) for u in quantities):return False
        if not relation and not (quantities and allow_unit_only):return False
        if not local_subject and not named and not (self.members and quantities and allow_unit_only):return False
        rest=re.sub(QUANTITY,"",rest) if not relation else rest
        rest=self.subject.sub("",rest)
        rest=self.relation.sub("",rest)
        rest=re.sub(QUANTITY,"",rest)
        rest=UNIT_RX.sub("",rest)
        return not FILL.sub("",rest)
